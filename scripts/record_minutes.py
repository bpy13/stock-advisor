"""Record the latest 1m and 60m bars for every news target and holding.

Yahoo keeps 1m bars for only about 30 days, so a daily run builds our own history.
Run: python scripts/record_minutes.py
Then it reads today's stock-loan rates from Futu OpenD (read-only; needs no prices), the US
watchlist's analyst ratings and option-chain summaries (round 30), refreshes
the price store from every source (daily, then hourly) within one shared time budget, stores
today's labels and, last, logs the proven signals' recommendations (one line while the proven
set is empty). The labels and proven steps run whatever the price steps did (round 23); the
minute-bar, stock-loan and labels steps each run under their own time limit (round 27).
Writes a one-line summary, plus one line per store source, to data/cache/prices_intraday/recorder_log.txt.
"""

from __future__ import annotations

import os
import sys
import threading
import time
from datetime import date, datetime
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parents[1]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

# Each BLAS/OpenMP thread reserves tens of MB of private memory as numpy and scipy load (about
# 1.5 GB on this PC's 20 logical CPUs, measured in R30); the nightly run does no heavy maths.
for _var in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS", "NUMEXPR_NUM_THREADS"):
    os.environ.setdefault(_var, "2")

import pandas as pd  # noqa: E402

from stock_advisor import market_data, prices_cli  # noqa: E402
from stock_advisor.bench import analyst_ratings, borrow_rates, option_chains  # noqa: E402
from stock_advisor.config import news_targets  # noqa: E402
from stock_advisor.job_process import run_unthrottled_on_job_cpus  # noqa: E402
from stock_advisor.price_sources import SOURCES  # noqa: E402
from stock_advisor.price_store import INTERVALS as STORE_INTERVALS  # noqa: E402
from stock_advisor.report import resolve_symbols_and_portfolio  # noqa: E402

INTERVALS = ("1m", "60m")
# Time limits. A normal night takes about 40 minutes (measured 2026-11-16); the scheduled
# task's own limit (register_recorder_task.ps1) is 4 hours, above RUN_LIMIT_SECONDS.
SOURCE_LIMIT_SECONDS = 60 * 60
RUN_LIMIT_SECONDS = 3 * 60 * 60
RATINGS_LIMIT_SECONDS = 20 * 60  # the first full load took 880 s on a busy PC; a nightly read adds few rows
RATINGS_DIR = _REPO_ROOT / "data" / "cache" / "analyst_ratings"
# About 3 requests a stock 0.5 s apart; the by-hand run of round 30 Task 1.2 sets the estimate.
OPTIONS_LIMIT_SECONDS = 30 * 60
OPTIONS_DIR = _REPO_ROOT / "data" / "cache" / "option_chains"
RATES_LIMIT_SECONDS = 10 * 60  # the Futu trade SDK has no deadline of its own
# Round 27, from recorder_log.txt (2026-10-28 to 2026-12-09): the minute bars took 1-5 min on
# most nights, 21 min once and 49 min once; the labels step took 16 s to 3.6 min.
MINUTE_LIMIT_SECONDS = 60 * 60
LABELS_LIMIT_SECONDS = 15 * 60
# The price steps stop this long before RUN_LIMIT_SECONDS, so the labels and proven steps
# (seconds to a few minutes in the log, 2026-12) always run before the watchdog (round 23).
TAIL_RESERVE_SECONDS = 30 * 60
BUDGET_USED_UP = "skipped: the run's time budget is used up"
STOPPED_AT_LIMIT = "stopped at the time limit"
STOPPED_CUT_OFFS = f"stopped: {prices_cli.CUT_OFFS_IN_A_ROW} fetches in a row were cut off"
# The walk stops itself at its limit; the thread is abandoned only if it is still busy this
# long after (one fetch is cut off by prices_cli.FETCH_LIMIT_SECONDS).
BACKSTOP_SECONDS = 5 * 60


def _cached_rows(symbol: str, interval: str) -> int:
    """Count the rows now stored in the disk cache for one symbol and interval."""
    path = market_data._intraday_cache_file(market_data.normalize_symbol(symbol), interval)
    if not path.exists():
        return 0
    try:
        return len(pd.read_parquet(path))
    except Exception:
        return 0


def _holdings() -> list[str]:
    try:
        symbols, portfolio = resolve_symbols_and_portfolio()
    except Exception as exc:
        print(f"Could not resolve holdings ({type(exc).__name__}); using fixed targets only.")
        return []
    # Without a portfolio the symbols are only the default universe, not holdings.
    return list(portfolio.positions) if portfolio is not None else []


def record(symbols: list[str]) -> tuple[dict[str, int], list[str]]:
    """Fetch every symbol; return (rows added per symbol, failed symbols)."""
    added: dict[str, int] = {}
    failed: list[str] = []
    for symbol in symbols:
        total = 0
        try:
            for interval in INTERVALS:
                before = _cached_rows(symbol, interval)
                market_data.fetch_intraday(symbol, interval)
                total += _cached_rows(symbol, interval) - before
        except Exception as exc:
            print(f"FAILED {symbol}: {type(exc).__name__}: {exc}")
            failed.append(symbol)
            continue
        added[symbol] = total
        print(f"{symbol}: {total} rows added")
    return added, failed


def _log_path() -> Path:
    return market_data.INTRADAY_CACHE_DIR / "recorder_log.txt"


def write_log(line: str) -> None:
    """Append one time-stamped line to the recorder log at once, so a later hang loses nothing."""
    log = _log_path()
    log.parent.mkdir(parents=True, exist_ok=True)
    with log.open("a", encoding="utf-8") as handle:
        handle.write(f"{datetime.now().isoformat(timespec='seconds')} {line}\n")


def _refresh_with_limit(source: str, limit_seconds: float) -> str:
    """Run one source's refresh in a daemon thread; the walk stops itself after ``limit_seconds``.

    The walk checks its deadline before each fetch and cuts off any one fetch that hangs, so it
    ends near the limit with its counts (round 23). If the thread is still busy
    BACKSTOP_SECONDS later, it is left running in its daemon thread and dies with the process.
    The line gives wall and process CPU seconds: low CPU on a slow step points to a slow server,
    high CPU to the work itself (round 23 Task 1.1).
    """
    result: dict[str, str] = {}
    began, cpu_began = time.monotonic(), time.process_time()

    def work() -> None:
        try:
            deadline = prices_cli._clock() + limit_seconds
            r = prices_cli.refresh(source, list(STORE_INTERVALS), deadline=deadline)
            # The first error alone: a whole night of one fault reads as one cause (round 28).
            first = f" (first error: {r.first_error})" if r.first_error else ""
            line = (f"store {source}: done={r.done} failed={r.failed}{first} cut_off={r.cut_off} "
                    f"bars_added={r.added}")
            if r.stopped:
                line += f" {STOPPED_CUT_OFFS}; {r.left} fetches left for the next night"
            elif r.left:
                line += f" {STOPPED_AT_LIMIT}; {r.left} fetches left for the next night"
            result["line"] = line
        except Exception as exc:
            result["line"] = f"store {source}: ERROR {type(exc).__name__}: {exc}"
        finally:
            close = getattr(SOURCES[source], "close", None)
            if close is not None:
                try:
                    close()
                except Exception as exc:
                    print(f"store {source}: close failed: {type(exc).__name__}: {exc}")

    thread = threading.Thread(target=work, name=f"refresh-{source}", daemon=True)
    thread.start()
    thread.join(limit_seconds + BACKSTOP_SECONDS)
    line = result.get("line", f"store {source}: ERROR timeout after {limit_seconds:.0f} s")
    return (f"{line} wall={time.monotonic() - began:.0f}s "
            f"cpu={time.process_time() - cpu_began:.0f}s")


def _clock() -> float:
    return time.monotonic()


def refresh_store(deadline: float | None = None) -> list[str]:
    """Refresh the price store from every source, daily then hourly; one log line per source.

    Each source has its own try block and time limit, so a failure or a hang (Futu OpenD
    closed, no Alpaca key, a call that never returns) does not stop the others. The sources
    share one budget ending at ``deadline`` (a ``_clock()`` value): a source gets at most what
    is left, and once nothing is left the rest are skipped. Each line goes to the log as soon
    as its source ends.
    """
    lines = []
    for source in SOURCES:
        left = SOURCE_LIMIT_SECONDS if deadline is None else deadline - _clock()
        if left <= 0:
            line = f"store {source}: {BUDGET_USED_UP}"
        else:
            try:
                line = _refresh_with_limit(source, min(SOURCE_LIMIT_SECONDS, left))
            except Exception as exc:
                line = f"store {source}: ERROR {type(exc).__name__}: {exc}"
        print(line)
        write_log(line)
        lines.append(line)
    return lines


def _not_refreshed(lines: list[str]) -> list[str]:
    """The sources not refreshed tonight: an error, stopped, skipped, or nothing done (round 27:
    a source where every fetch failed added nothing, so the labels use its old prices)."""
    return [source for source, line in zip(SOURCES, lines)
            if " done=" not in line or " done=0 " in line or " stopped" in line]


def record_live(stale_sources: list[str] | tuple[str, ...] = ()) -> None:
    """Store today's shown labels (live record); a failure is logged and never fails the run.

    ``stale_sources`` are the price sources not refreshed tonight; the line names them."""
    try:
        from stock_advisor import live_record

        line = f"live record: {live_record.record()} rows"
        if stale_sources:
            line += f" (from prices not refreshed tonight: {', '.join(stale_sources)})"
    except Exception as exc:
        line = f"live record: ERROR {type(exc).__name__}: {exc}"
    print(line)
    write_log(line)
    try:  # the recommendations' first prices; fill_line itself never raises
        from stock_advisor import live_record

        line = live_record.fill_line()
    except Exception as exc:
        line = f"recommendations: fill ERROR {type(exc).__name__}: {exc}"
    print(line)
    write_log(line)


def record_proven() -> None:
    """Compute and log the proven signals' recommendations, once a night at the end of the run
    (round 21). The report and the dashboard only read this log. A failure is logged and never
    fails the run."""
    try:
        from stock_advisor import proven_recommendations

        lines = proven_recommendations.nightly_lines()
    except Exception as exc:
        lines = [f"proven recommendations: ERROR {type(exc).__name__}: {exc}"]
    for line in lines:
        print(line)
        write_log(line)


def send_reports() -> None:
    """Send each new weekly report (docs/reports) to Telegram, once. A failure is one log line."""
    from stock_advisor import report_telegram

    line = report_telegram.nightly_line()
    print(line)
    write_log(line)


def _now() -> datetime:
    return datetime.now()


def record_borrow_rates(run_date: date) -> None:
    """Read today's stock-loan rates (round 17 Task 1.5) in a daemon thread with its own limit.

    The rows carry `run_date`, the day the 22:00 run began: the read itself often starts after
    midnight (round 18 decision 5). Any failure or a hang gives one ERROR line in the log; it
    never fails the nightly run."""
    result: dict[str, str] = {}

    def work() -> None:
        try:
            result["line"] = f"stock-loan rates: {borrow_rates.read_today(run_date=run_date)}"
        except Exception as exc:
            result["line"] = f"stock-loan rates: ERROR {type(exc).__name__}: {exc}"

    thread = threading.Thread(target=work, name="borrow-rates", daemon=True)
    thread.start()
    thread.join(RATES_LIMIT_SECONDS)
    line = result.get("line", f"stock-loan rates: ERROR timeout after {RATES_LIMIT_SECONDS:.0f} s")
    print(line)
    write_log(line)


def record_analyst_ratings(run_date: date) -> None:
    """Read each US watchlist stock's analyst rating history into the rating store (round 30).

    One log line with counts and no symbols; an error is one ERROR line and never fails the run.
    The loader saves after every stock, so a cut-off leaves a readable file and the next load
    skips the stocks the progress file lists."""
    began = _clock()
    try:
        symbols = analyst_ratings.watchlist_symbols()
        r = analyst_ratings.load(symbols, RATINGS_DIR, run_date.isoformat())
        line = (f"analyst ratings: asked={len(symbols)} answered={len(r.loaded)} "
                f"no_answer={len(r.no_answer)} rows_added={r.added} marked_gone={r.marked_gone} "
                f"wall={_clock() - began:.0f}s")
    except Exception as exc:
        line = f"analyst ratings: ERROR {type(exc).__name__}: {exc}"
    print(line)
    write_log(line)


def record_option_chains(run_date: date) -> None:
    """Store a summary of each US watchlist stock's option chain for the run date (round 30).

    Runs right after the rating step, so in New York winter time the read comes before the US
    open (the stock lead, 2026-12-13). One log line with counts and no symbols; an error is one
    ERROR line and never fails the run. The loader saves after every stock and skips stocks it
    already holds for the run date, so a cut-off leaves a readable file and a rerun adds nothing."""
    began = _clock()
    try:
        symbols = analyst_ratings.watchlist_symbols()
        r = option_chains.load(symbols, OPTIONS_DIR, run_date.isoformat())
        line = (f"option chains: asked={len(symbols)} answered={len(r.loaded)} "
                f"no_answer={len(r.no_answer)} rows_added={r.added} wall={_clock() - began:.0f}s")
    except Exception as exc:
        line = f"option chains: ERROR {type(exc).__name__}: {exc}"
    print(line)
    write_log(line)


def _run_with_limit(name: str, step, limit_seconds: float) -> bool:
    """Run ``step()`` in a daemon thread for at most ``limit_seconds``; False if it was cut off.

    A cut-off step logs "<name>: stopped at the time limit" and is left running in its daemon
    thread, which dies with the process; the run goes on (round 27). The step logs its own
    lines and errors."""
    thread = threading.Thread(target=step, name=name, daemon=True)
    thread.start()
    thread.join(limit_seconds)
    if not thread.is_alive():
        return True
    line = f"{name}: {STOPPED_AT_LIMIT} ({limit_seconds:.0f} s)"
    print(line)
    write_log(line)
    return False


def _start_watchdog(limit_seconds: float) -> threading.Timer:
    """End the whole process after ``limit_seconds`` with an error line, whatever it is doing."""

    def stop() -> None:
        try:
            write_log(f"ERROR run limit of {limit_seconds:.0f} s reached; recorder stopped")
        finally:
            os._exit(3)

    timer = threading.Timer(limit_seconds, stop)
    timer.daemon = True
    timer.start()
    return timer


def main() -> int:
    run_date = _now().date()  # before any work: the rate read is dated by the run's start
    price_deadline = _clock() + RUN_LIMIT_SECONDS - TAIL_RESERVE_SECONDS
    _start_watchdog(RUN_LIMIT_SECONDS)
    symbols = news_targets(_holdings())
    added: dict[str, int] = {}

    def minute_bars() -> None:
        try:
            got, failed = record(symbols)
        except Exception as exc:
            line = f"minute bars: ERROR {type(exc).__name__}: {exc}"
        else:
            added.update(got)
            line = (f"symbols_ok={len(got)} symbols_failed={len(failed)} "
                    f"rows_added={sum(got.values())}")
            if failed:
                line += f" failed={','.join(failed)}"
        print(line)
        write_log(line)

    _run_with_limit("minute bars", minute_bars, MINUTE_LIMIT_SECONDS)
    # Short steps never wait behind the price steps (round 23): the rate read needs no prices,
    # and labels and proven run after the price budget, whatever the price steps did.
    record_borrow_rates(run_date)
    _run_with_limit("analyst ratings", lambda: record_analyst_ratings(run_date), RATINGS_LIMIT_SECONDS)
    _run_with_limit("option chains", lambda: record_option_chains(run_date), OPTIONS_LIMIT_SECONDS)
    store_lines = refresh_store(price_deadline)
    stale = _not_refreshed(store_lines)
    _run_with_limit("live record", lambda: record_live(stale), LABELS_LIMIT_SECONDS)
    record_proven()
    send_reports()
    return 1 if symbols and not added else 0


if __name__ == "__main__":
    # The 22:00 task runs headless; Windows throttling made its price steps 3-6 times slower
    # (round 23 Task 1.1). Here, not in main(), so the tests never pin their own process.
    run_unthrottled_on_job_cpus()
    code = main()
    sys.stdout.flush()
    sys.stderr.flush()
    # os._exit, not sys.exit: a thread left behind by a source (a timed-out refresh, an SDK
    # thread) must never keep the process alive and block the next night's run.
    os._exit(code)
