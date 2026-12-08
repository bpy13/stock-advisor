"""News events, similar past events, predicted moves and suggested actions.

    python -m stock_advisor.news_cli                 # events of the last 24 h from the store
    python -m stock_advisor.news_cli --collect       # fetch every source first, then show
    python -m stock_advisor.news_cli --watch         # keep polling; print new severe events

For each event: time, category, headline and link, outlets, the 5 most similar past events with
their 1-day reaction, the predicted move per target for 1 minute, 1 hour and 1 day with an 80%
range, the action (add / hold; never sell advice) and the profitable window. A prediction is marked
"unproven" unless the walk-forward backtest (results.json) proved that target and horizon.
With too little history the predictions read "n/a" and the report says so.

Watch mode polls EDGAR, RSS (without CISA) and yfinance news every 60 s; CISA, Guardian, NYT and
GDELT every 15 min (GDELT is skipped while a backfill is running it). Ctrl+C stops it cleanly.
`watch(..., on_new_events=callback)` calls `callback(analyses)` with the new severe events;
the Telegram notifier (Task 5.4) plugs in there. All numbers come from `news.analysis`.
"""

from __future__ import annotations

import argparse
import logging
import math
import sys
import threading
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Callable, Iterable, List, Optional, Sequence

from stock_advisor import memory_guard
from stock_advisor.config import normalize_target
from stock_advisor.news import analysis as A
from stock_advisor.news.analysis import EventAnalysis, NewsAnalyzer
from stock_advisor.news.settings import DEFAULT_DB_PATH
from stock_advisor.proven import NEWS_TEST_PASSED, NOT_FIVE_GATES, UNPROVEN_WORD

logger = logging.getLogger(__name__)

FAST_INTERVAL = 60.0  # seconds between polls of EDGAR, RSS and yfinance
SLOW_INTERVAL = 15 * 60.0  # Guardian, NYT, GDELT, CISA
MODEL_REFRESH = timedelta(hours=6)  # rebuild the model so it sees newly saved reactions
# About 1 GB of 4 KB pages. A WAL this long has not restarted for a long while: some connection
# holds a read (docs/research/2026-12-08-news-db-wal.md).
WAL_WARN_FRAMES = 250_000
PROCESS_LOOKBACK = timedelta(days=3)  # score only items this recent in a live run
DEFAULT_HOURS = 24
DEFAULT_LIMIT = 10  # events printed in full

NewEventsHook = Callable[[List[EventAnalysis]], None]


# ---- formatting ---------------------------------------------------------------------------------


def fmt_pct(value: float, signed: bool = True) -> str:
    if value is None or math.isnan(value):
        return "n/a"
    return f"{value * 100:+.2f}%" if signed else f"{value * 100:.2f}%"


def fmt_time(moment: datetime) -> str:
    return moment.astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")


def format_forecast(forecast: A.HorizonForecast) -> str:
    if not forecast.available:
        return f"{forecast.horizon} n/a"
    text = (f"{forecast.horizon} {fmt_pct(forecast.predicted)} "
            f"(80% range {fmt_pct(forecast.low)} to {fmt_pct(forecast.high)})")
    return f"{text} ({NEWS_TEST_PASSED}; {NOT_FIVE_GATES})" if forecast.proven else f"{text} ⚠ {UNPROVEN_WORD}"


def format_outlook(outlook: A.TargetOutlook) -> List[str]:
    cells = " | ".join(format_forecast(f) for f in outlook.forecasts.values())
    if outlook.has_prediction:
        flag = f" ({NEWS_TEST_PASSED}; {NOT_FIVE_GATES})" if outlook.action_proven else f" ⚠ {UNPROVEN_WORD}"
        action = f"action: {outlook.action}{flag}"
    else:
        action = "action: hold (no prediction yet)"
    return [f"    {outlook.target}: {cells}", f"        {action}; window: {outlook.window_text}"]


def format_analysis(analysis: EventAnalysis, targets: Optional[Sequence[str]] = None) -> str:
    """The text block for one event. Guardian items show the headline and link only."""
    tag = "SEVERE" if analysis.severe else "event"
    lines = [
        f"[{fmt_time(analysis.started_at)}] {analysis.category or 'uncategorized'} "
        f"({tag}; {analysis.n_items} headlines, {analysis.n_sources} sources)",
        f"  {analysis.title}",
    ]
    if analysis.link:
        lines.append(f"  {analysis.link}")
    others = [h for h in analysis.headlines if h.title != analysis.title][:2]
    for h in others:
        lines.append(f"  also: {h.title}" + (f" - {h.url}" if h.url else ""))
    if analysis.sources:
        lines.append(f"  sources: {', '.join(analysis.sources)}")
    shown = list(targets) if targets is not None else list(analysis.outlooks)
    lines.append("  similar past events (1-day reaction):")
    if analysis.similar:
        for s in analysis.similar:
            moves = "  ".join(f"{t} {fmt_pct(s.reactions.get(t, math.nan))}"
                              for t in shown if t in s.reactions)
            lines.append(f"    {s.started_at.date()}  {s.title}  [{moves}]  sim {s.similarity:.2f}")
    else:
        lines.append("    none yet (not enough history in the store)")
    lines.append("  predicted move:")
    for target in shown:
        outlook = analysis.outlooks.get(target)
        if outlook is not None:
            lines.extend(format_outlook(outlook))
    for warning in analysis.warnings:
        lines.append(f"  note: {warning}")
    return "\n".join(lines)


def history_note(analyzer: NewsAnalyzer) -> str:
    n = analyzer.history_events
    fitted = 0 if analyzer.model is None else len(analyzer.model.models)
    if fitted == 0:
        return (f"Note: {n} past events in the store and no fitted model yet, so predictions "
                "show n/a. Run news_backtest_cli once enough events have prices.")
    return f"History: {n} past events, {fitted} fitted target/horizon pairs."


def print_report(analyses: Sequence[EventAnalysis], total: int, hours: float,
                 analyzer: NewsAnalyzer, targets: Sequence[str], out=print) -> None:
    out(f"News events, last {hours:g} h: {total} found, showing {len(analyses)} "
        f"(targets: {', '.join(targets)})")
    out(history_note(analyzer))
    for analysis in analyses:
        out("")
        out(format_analysis(analysis, targets))
    if total > len(analyses):
        out(f"\n{total - len(analyses)} more events not shown (raise --limit).")
    if total == 0:
        out("No events in this period. Run with --collect to fetch the latest headlines.")


# ---- one shot -----------------------------------------------------------------------------------


def process(store, analyzer: NewsAnalyzer, finbert=None, embedder=None) -> A.ProcessResult:
    return A.process_new(
        store, since=analyzer.clock() - PROCESS_LOOKBACK, finbert=finbert, embedder=embedder)


def collect_all(store, sources: A.WatchSources, out=print) -> None:
    results = A.collect_group(store, sources.fast + sources.slow, skip_gdelt=A.gdelt_busy())
    new = sum(r.new for r in results)
    failed = [r.name for r in results if r.status == "failed"]
    out(f"Collected {new} new headlines from {len(results)} sources"
        + (f" (failed: {', '.join(failed)})" if failed else "") + ".")


def run_once(store, analyzer: NewsAnalyzer, hours: float, limit: int, targets: Sequence[str],
             out=print) -> List[EventAnalysis]:
    events = analyzer.recent_events(hours)
    analyzer.refresh()
    analyses = analyzer.analyze_recent(hours, limit=limit)
    print_report(analyses, len(events), hours, analyzer, targets, out)
    return analyses


# ---- watch mode ---------------------------------------------------------------------------------


def fetched_per_source(results) -> str:
    """'fetched rss 12, yahoo 0': stories each source returned this poll (new or already stored)."""
    return "fetched " + (", ".join(f"{r.name} {r.fetched}" for r in results) or "nothing")


class SlowPoller:
    """Runs the 15-minute sources (Guardian, NYT, GDELT, CISA) on a side thread.

    GDELT can answer 429 for ten minutes or more; on the main thread that would stall the
    60-second polls. The thread uses its own store connection (SQLite connections are not shared
    between threads) and only stores new items; the main cycle scores and clusters them. A new
    run is skipped while the previous one is still going. The thread is a daemon, so Ctrl+C never
    waits for it. `background=False` runs the job at once (tests).
    """

    def __init__(self, store_path, background: bool = True, labeller=None,
                 searcher=None) -> None:
        self.store_path = store_path
        self.labeller = labeller
        self.searcher = searcher
        self.background = background
        self._thread: Optional[threading.Thread] = None

    def start(self, sources: Sequence) -> bool:
        if not sources or (self._thread is not None and self._thread.is_alive()):
            return False
        if not self.background:
            self._job(sources)
            return True
        self._thread = threading.Thread(target=self._job, args=(sources,), daemon=True,
                                        name="news-slow-poll")
        self._thread.start()
        return True

    def _job(self, sources: Sequence) -> None:
        try:
            with A.open_store(self.store_path) as store:
                results = A.collect_group(store, sources, skip_gdelt=A.gdelt_busy())
                for r in results:
                    if r.status != "ok":
                        logger.warning("%s %s: %s", r.name, r.status, r.error)
                logger.info("slow poll: %d new; %s", sum(r.new for r in results),
                            fetched_per_source(results))
                if self.labeller is not None:  # also labels the fast sources' new linked stories
                    self.labeller.run(store)
                if self.searcher is not None:  # after labels: a severity-3 label is a trigger
                    self.searcher.run(store)
        except Exception as exc:
            logger.warning("slow poll failed (%s: %s)", type(exc).__name__, exc)


GROWTH_WARN_CYCLES = 10  # warn after this many cycles in a row ...
GROWTH_WARN_MB = 20.0  # ... each adding more than this much private memory


class MemoryTrend:
    """The process's private memory for each cycle's log line, and its change since the last
    cycle. Logs a warning when memory rose by more than GROWTH_WARN_MB in each of
    GROWTH_WARN_CYCLES cycles in a row, then counts again (round 26 Task 1.2: the 4.7 GB of
    Task R29 was only seen hours later)."""

    def __init__(self, reader: Callable[[], Optional[int]] = memory_guard.private_bytes) -> None:
        self.reader = reader
        self.last_mb: Optional[float] = None
        self.run_start_mb: Optional[float] = None
        self.rises = 0

    def note(self) -> str:
        size = self.reader()
        if size is None:
            return "memory n/a"
        mb = size / 2**20
        change = 0.0 if self.last_mb is None else mb - self.last_mb
        if change > GROWTH_WARN_MB:
            if self.rises == 0:
                self.run_start_mb = self.last_mb
            self.rises += 1
        else:
            self.rises = 0
        if self.rises >= GROWTH_WARN_CYCLES:
            logger.warning("memory grew %d cycles in a row by more than %.0f MB each: "
                           "%.0f to %.0f MB", self.rises, GROWTH_WARN_MB, self.run_start_mb, mb)
            self.rises = 0
        self.last_mb = mb
        return f"memory {mb:.0f} MB ({change:+.0f})"


def watch(
    store,
    analyzer: NewsAnalyzer,
    sources: A.WatchSources,
    on_new_events: Optional[NewEventsHook] = None,
    hours: float = DEFAULT_HOURS,
    finbert=None,
    embedder=None,
    out=print,
    clock: Callable[[], float] = time.monotonic,
    sleep: Callable[[float], None] = time.sleep,
    max_cycles: Optional[int] = None,
    fast_interval: float = FAST_INTERVAL,
    slow_interval: float = SLOW_INTERVAL,
    background_slow: bool = True,
    daily_job: Optional[Callable[[], object]] = None,
    labeller=None,
    searcher=None,
    isolate: bool = False,
    memory_trend: Optional[MemoryTrend] = None,
) -> int:
    """Poll until Ctrl+C (or `max_cycles`). Prints only severe events not seen before.

    Events already stored when the watch starts count as seen. Each new severe event is
    analyzed, printed and passed to `on_new_events(analyses)` (errors in the hook are logged).
    `daily_job()` runs once per cycle (the 11:00 morning digest decides itself whether it is due).
    `labeller.run(store)` runs after each slow poll, on the slow thread (Claude labels, Task 7.1),
    then `searcher.run(store)` (triggered web search, Task 3.6). `isolate` analyzes new severe
    events in a child process, so the model's 2.5 GB never stays in the watcher (Task R29).
    Each cycle's log line ends with the process's memory (`MemoryTrend`).
    """
    seen = {e.id for e in analyzer.recent_events(hours, severe_only=True)}
    out(f"Watching (Ctrl+C to stop). {len(seen)} severe events already known; "
        "printing only new ones.")
    next_slow = clock()  # the slow group runs on the first cycle
    slow = SlowPoller(store.path, background_slow, labeller, searcher)
    cycles = 0
    memory_trend = memory_trend or MemoryTrend()
    try:
        while max_cycles is None or cycles < max_cycles:
            began = clock()
            if began >= next_slow:
                slow.start(sources.slow)
                next_slow = began + slow_interval
            try:
                _cycle(store, analyzer, list(sources.fast), seen, on_new_events, hours, finbert,
                       embedder, out, isolate, memory_trend)
            except Exception as exc:  # a failed cycle (locked file, network) must not end the watcher
                logger.warning("watch cycle failed (%s: %s); trying again next cycle",
                               type(exc).__name__, exc)
            _check_wal(store)
            if daily_job is not None:
                try:
                    daily_job()
                except Exception as exc:
                    logger.warning("daily job failed (%s)", type(exc).__name__)
            cycles += 1
            if max_cycles is not None and cycles >= max_cycles:
                break
            sleep(max(1.0, fast_interval - (clock() - began)))
    except KeyboardInterrupt:
        out("\nStopped.")
    return 0


def _check_wal(store) -> None:
    """Checkpoint without blocking anyone, and warn while the WAL keeps growing, so the log
    dates any reader that pins it. A failure is logged and never stops the watcher."""
    try:
        frames, copied = store.checkpoint()
    except Exception as exc:
        logger.warning("WAL checkpoint failed (%s: %s)", type(exc).__name__, exc)
        return
    if frames >= WAL_WARN_FRAMES:
        logger.warning("news.db-wal holds %d frames (%d copied) and has not restarted: "
                       "some connection holds a read open", frames, copied)


def _raise_candidates(store, since: datetime) -> None:
    """Raise candidates from this cycle's new filings, official feed items and shares, then
    check open ones against the stories that followed (Task 3.4). A failure is logged and never
    stops the cycle."""
    from stock_advisor.news.candidates import check_candidates, raise_candidates

    try:
        raised = raise_candidates(store, since)
        checked = check_candidates(store)
    except Exception as exc:
        logger.warning("candidates failed (%s: %s)", type(exc).__name__, exc)
        return
    if raised or checked:
        logger.info("candidates: %d raised; %s", raised,
                    ", ".join(f"{n} {k}" for k, n in sorted(checked.items())) or "none changed")


def _cycle(store, analyzer, group, seen, on_new_events, hours, finbert, embedder, out,
           isolate=False, memory_trend: Optional[MemoryTrend] = None) -> None:
    began = datetime.now(timezone.utc)
    results = A.collect_group(store, group, skip_gdelt=A.gdelt_busy())
    for r in results:
        if r.status != "ok":
            logger.warning("%s %s: %s", r.name, r.status, r.error)
    _raise_candidates(store, began)
    done = process(store, analyzer, finbert, embedder)
    # One line per poll, always: scripts/run_watcher.ps1 restarts a watcher whose log goes quiet.
    logger.info("cycle: %d new, scored %d, clustered %d; %s%s", sum(r.new for r in results),
                done.scored, done.clustered, fetched_per_source(results),
                f"; {memory_trend.note()}" if memory_trend is not None else "")
    new = [e for e in analyzer.recent_events(hours, severe_only=True) if e.id not in seen]
    if not new:
        return
    new.sort(key=lambda e: (e.started_at, e.id))
    if isolate:
        analyses = analyzer.analyze_in_child(new)
    else:
        if (analyzer.refreshed_at is None
                or analyzer.clock() - analyzer.refreshed_at > MODEL_REFRESH):
            analyzer.refresh()
        analyses = analyzer.analyze_events(new)
    seen.update(e.id for e in new)
    for analysis in analyses:
        out("")
        out(format_analysis(analysis, analyzer.targets))
    if analyses and on_new_events is not None:
        try:
            on_new_events(analyses)
        except Exception as exc:
            logger.warning("on_new_events failed (%s: %s)", type(exc).__name__, exc)


def _morning_digest(store, holdings: Iterable[str]):
    """The 11:00 Hong Kong digest job (Task R8), or None without Telegram settings."""
    from stock_advisor.news.digest import build_digest_job

    try:
        from stock_advisor.watchlist import load_watchlist

        watchlist = [w.symbol for w in load_watchlist(include_holdings=False)]
    except Exception as exc:  # a missing or bad watchlist file must not stop the watcher
        logger.warning("Could not read the watchlist for the digest (%s)", type(exc).__name__)
        watchlist = []
    return build_digest_job(store, list(holdings), watchlist)


# ---- command line -------------------------------------------------------------------------------


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Current news events with similar past events, predicted moves and actions.")
    parser.add_argument("--watch", action="store_true",
                        help="keep polling the sources and print new severe events")
    parser.add_argument("--no-alerts", action="store_true",
                        help="with --watch: do not send Telegram alerts")
    parser.add_argument("--collect", action="store_true",
                        help="fetch every source and score new items before showing events")
    parser.add_argument("--hours", type=float, default=DEFAULT_HOURS,
                        help="how far back to look (default: %(default)s)")
    parser.add_argument("--limit", type=int, default=DEFAULT_LIMIT,
                        help="events shown in full (default: %(default)s)")
    parser.add_argument("--targets", nargs="+", default=None,
                        help="targets to predict (default: ^HSI, ^GSPC and your holdings)")
    parser.add_argument("--db", type=Path, default=DEFAULT_DB_PATH,
                        help="news store (default: %(default)s)")
    parser.add_argument("-v", "--verbose", action="store_true", help="log each watch cycle")
    return parser


def main(
    argv: Optional[Sequence[str]] = None,
    *,
    sources: Optional[A.WatchSources] = None,
    price_loader=None,
    results=None,
    reactions=None,
    fitted=None,
    finbert=None,
    embedder=None,
    on_new_events: Optional[NewEventsHook] = None,
    out=print,
    **watch_options,
) -> int:
    """Run the CLI. Everything after `argv` can be injected for tests; `watch_options` go to
    `watch` (clock, sleep, max_cycles, intervals)."""
    args = build_arg_parser().parse_args(argv)
    for stream in (sys.stdout, sys.stderr):  # headlines hold characters a Windows console lacks
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    if not logging.getLogger().handlers:  # as basicConfig: only when nothing is set up yet
        from tg_bot import setup_logging

        from stock_advisor.news import settings
        setup_logging(None, settings.telegram_bot_token(),  # no token in any log line or traceback
                      level=logging.INFO if args.verbose or args.watch else logging.WARNING)

    holdings: Iterable[str] = ()
    if args.targets:
        targets = [normalize_target(t) for t in args.targets]
    else:
        from stock_advisor.news.collect import holdings_symbols

        holdings = holdings_symbols()
        targets = A.alert_targets(holdings)
    injected_loader = price_loader
    if price_loader is None:
        from stock_advisor.news.reactions import default_price_loader

        price_loader = default_price_loader

    store = A.open_store(args.db)
    try:
        analyzer = NewsAnalyzer(store, targets, results=results, reactions=reactions,
                                fitted=fitted, price_loader=price_loader)
        if args.watch or args.collect:
            if sources is None:
                sources = A.build_watch_sources(holdings)
        if args.watch:
            # Only the long-running watcher gets a guard; the wrapper script restarts it on exit.
            memory_guard.start_memory_guard(
                "news watcher",
                memory_guard.limit_from_env(memory_guard.WATCHER_LIMIT_ENV,
                                            memory_guard.WATCHER_DEFAULT_GB))
            if on_new_events is None and not args.no_alerts:
                from stock_advisor.news.notify import build_notifier

                on_new_events = build_notifier(store)  # inert (one warning) without a token
            if "daily_job" not in watch_options and not args.no_alerts:
                watch_options["daily_job"] = _morning_digest(store, holdings)
            if "labeller" not in watch_options and not args.no_alerts:
                from stock_advisor.news.label import LiveLabeller

                watch_options["labeller"] = LiveLabeller()
            # The real watcher (no injected data) keeps the model out of its own memory.
            watch_options.setdefault("isolate", all(
                x is None for x in (results, reactions, fitted, injected_loader)))
            if "searcher" not in watch_options and not args.no_alerts:
                from stock_advisor.news.search import LiveSearcher

                watch_options["searcher"] = LiveSearcher()
            return watch(store, analyzer, sources, on_new_events, hours=args.hours,
                         finbert=finbert, embedder=embedder, out=out, **watch_options)
        if args.collect:
            collect_all(store, sources, out)
            done = process(store, analyzer, finbert, embedder)
            out(f"Scored {done.scored} items, categorized {done.categorized}, "
                f"placed {done.clustered} in events.")
        run_once(store, analyzer, args.hours, args.limit, targets, out)
        return 0
    finally:
        store.close()


if __name__ == "__main__":
    raise SystemExit(main())
