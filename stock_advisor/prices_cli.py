"""Fill and inspect the price store: ``python -m stock_advisor.prices_cli refresh|status``."""
from __future__ import annotations

import argparse
import logging
import queue
import threading
import time
from datetime import date
from pathlib import Path
from typing import NamedTuple

import pandas as pd

from stock_advisor import price_compare, price_store
from stock_advisor.price_sources import SOURCES
from stock_advisor.price_sources.futu import QuotaExhausted
from stock_advisor.watchlist import load_watchlist

PAUSE_SECONDS = 0.5
HOURLY_OVERLAP_DAYS = 7  # refetch this much before the last stored hourly bar
# One fetch that never answers is cut off after this long and the walk goes on. A normal fetch
# takes 2-4 s; a throttled Yahoo daily fetch with price repair took up to 107 s (round 23).
FETCH_LIMIT_SECONDS = 180
# Each cut-off fetch leaves its thread behind; after this many in a row the source is stopped
# for the night (round 27), and the next night starts with the stocks it did not reach.
CUT_OFFS_IN_A_ROW = 5
log = logging.getLogger(__name__)
# Holdings first, then index funds: Futu's history quota covers a limited number of symbols.
_KIND_ORDER = {"holding": 0, "index_fund": 1}


class RefreshResult(NamedTuple):
    done: int
    failed: int
    cut_off: int  # fetches stopped by FETCH_LIMIT_SECONDS
    added: int  # bars added
    left: int  # fetches not reached before the deadline or the stop
    stopped: bool = False  # stopped after CUT_OFFS_IN_A_ROW cut-off fetches in a row
    first_error: str = ""  # the first failed fetch's error, so the log line names the fault


class FetchCutOff(Exception):
    """A fetch did not answer within its limit; its thread is left to finish on its own."""


def _clock() -> float:
    return time.monotonic()


def _serves(module, item) -> bool:
    """False for symbols a one-market source cannot serve (they are skipped, not failures)."""
    market = getattr(module, "MARKET", None)
    kinds = getattr(module, "ELIGIBLE_KINDS", None)
    return (market is None or item.market == market) and (kinds is None or item.kind in kinds)


class _FetchThread:
    """One daemon thread that runs a walk's fetches in turn.

    curl_cffi (under yfinance) keeps one connection per thread, and a new connection to Yahoo
    took 12-14 s on the owner's PC (round 28), so the fetches share a thread. A thread whose
    fetch was cut off is left to finish on its own and the walk starts a new one."""

    def __init__(self) -> None:
        self.jobs: queue.SimpleQueue = queue.SimpleQueue()
        threading.Thread(target=self._run, name="fetch", daemon=True).start()

    def _run(self) -> None:
        while (job := self.jobs.get()) is not None:
            call, result, answered = job
            try:
                result["bars"] = call()
            except BaseException as exc:  # handed to the walk, which decides what it means
                result["error"] = exc
            answered.set()

    def stop(self) -> None:
        self.jobs.put(None)  # ends the thread once its current fetch, if any, returns


def _fetch_with_limit(worker: _FetchThread, module, symbol: str, interval: str, start,
                      limit_seconds: float):
    """``module.fetch`` on ``worker``; raise FetchCutOff if it has not answered in time.

    yfinance and the Futu SDK have no hard deadline of their own. A late answer is dropped:
    only this walk writes to the store."""
    result: dict = {}
    answered = threading.Event()
    worker.jobs.put((lambda: module.fetch(symbol, interval, start, None), result, answered))
    if not answered.wait(limit_seconds):
        raise FetchCutOff(f"cut off after {limit_seconds:.0f} s")
    if "error" in result:
        raise result["error"]
    return result["bars"]


def _stored_at(source: str, interval: str, symbol: str) -> float:
    """When this source last wrote the symbol's raw file; 0 if never."""
    try:
        return price_store._path(source, interval, "raw", symbol).stat().st_mtime
    except OSError:
        return 0.0


def refresh(source: str, intervals: list[str], limit: int | None = None,
            deadline: float | None = None) -> RefreshResult:
    """Fetch every watchlist symbol into the store.

    Symbols the source does not serve are skipped and not counted. Holdings come first, then
    the fetches stored longest ago, so a walk cut off one night continues with the rest first
    the next. Each symbol is written as soon as it is fetched. At ``deadline`` (a ``_clock()``
    value) the walk stops and counts the fetches left. When Futu's history quota runs out the
    walk stops, and every symbol not yet fetched counts as failed. After CUT_OFFS_IN_A_ROW
    cut-off fetches in a row the walk stops with ``stopped`` set and counts the fetches left."""
    items = load_watchlist()
    if limit is not None:
        items = items[:limit]
    module = SOURCES[source]
    items = sorted((i for i in items if _serves(module, i)), key=lambda i: _KIND_ORDER.get(i.kind, 2))
    jobs = [(interval, item) for interval in intervals for item in items
            if not (interval == "60m" and item.market == "OTHER")]
    # Holdings, then index funds, then the rest; within each, oldest stored first. The sort is
    # stable, so ties keep the order above.
    jobs.sort(key=lambda job: (_KIND_ORDER.get(job[1].kind, 2),
                               _stored_at(source, job[0], job[1].symbol)))
    done = failed = cut_off = added = cut_offs_in_a_row = 0
    waiting, stopped, first_error = 0, False, ""
    worker = _FetchThread()
    try:
        for n, (interval, item) in enumerate(jobs):
            left = None if deadline is None else deadline - _clock()
            if left is not None and left <= 0:
                waiting = len(jobs) - n
                log.warning("%s: time limit reached; %d symbol fetches wait", source, waiting)
                break
            stored = price_store.read_bars(item.symbol, interval, adjusted=False, source=source)
            before = len(stored)
            # Hourly bars have no adjusted form, so only recent bars need fetching; a full
            # re-download since 2016 took Alpaca 8 hours a night. Daily stays whole, because
            # the adjusted history changes after every dividend.
            start = None
            if interval == "60m" and before:
                start = stored.index.max() - pd.Timedelta(days=HOURLY_OVERLAP_DAYS)
            # Never log a holding's symbol: the console and logs are not private.
            name = "a holding" if item.kind == "holding" else item.symbol
            try:
                fetch_limit = FETCH_LIMIT_SECONDS if left is None else min(FETCH_LIMIT_SECONDS, left)
                raw, adjusted = _fetch_with_limit(worker, module, item.symbol, interval, start,
                                                  fetch_limit)
                if raw.empty:
                    raise ValueError("no bars returned")
                price_store.write_bars(source, interval, item.symbol, raw, adjusted)
            except QuotaExhausted:
                failed += len(jobs) - n  # counted as failed, not as left for later
                log.warning("%s: history quota used up; %d symbol fetches wait", source, len(jobs) - n)
                break
            except FetchCutOff as exc:
                cut_off += 1
                cut_offs_in_a_row += 1
                worker.stop()  # the cut-off fetch keeps the old thread busy until it returns
                worker = _FetchThread()
                log.warning("%s %s %s", name, interval, exc)
                if cut_offs_in_a_row >= CUT_OFFS_IN_A_ROW:
                    waiting = len(jobs) - n - 1
                    log.warning("%s: %d fetches in a row cut off; stopped, %d symbol fetches wait",
                                source, cut_offs_in_a_row, waiting)
                    stopped = True
                    break
                continue  # no pause: the cut-off itself took the fetch limit
            except Exception as exc:  # one bad symbol must not stop the walk
                failed += 1
                # yfinance's error text starts with the symbol ("$0700.HK: ..."); hide a holding's.
                error = str(exc).replace(item.symbol, name)
                first_error = first_error or f"{type(exc).__name__}: {error}"
                log.warning("%s %s failed: %s", name, interval, error)
            else:
                done += 1
                after = len(price_store.read_bars(item.symbol, interval, adjusted=False, source=source))
                added += after - before
            cut_offs_in_a_row = 0
            time.sleep(PAUSE_SECONDS)
    finally:
        worker.stop()
    return RefreshResult(done, failed, cut_off, added, waiting, stopped, first_error)


def compare(report_dir: Path | None = None) -> Path:
    """Write the per-symbol report, print the per-market totals and the suggested order."""
    symbols = [i.symbol for i in load_watchlist()]
    detail = price_compare.compare_all(symbols)
    if detail.empty:
        raise SystemExit("no symbol is held by two sources yet")
    summary = price_compare.totals(detail)
    today = date.today().isoformat()
    folder = report_dir or Path(__file__).resolve().parent.parent / "data" / "reports"
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"price-comparison-{today}.md"
    path.write_text(price_compare.report_markdown(detail, summary, today), encoding="utf-8")
    print(summary.to_string(index=False))
    print("suggested order:", price_compare.preferred_order(summary))
    print("report:", path)
    return path


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="prices_cli")
    sub = parser.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("refresh", help="fetch the watchlist into the price store")
    r.add_argument("--source", default="yahoo", choices=sorted(SOURCES))
    r.add_argument("--interval", choices=list(price_store.INTERVALS), help="default: both")
    r.add_argument("--limit", type=int, help="only the first N watchlist rows")
    sub.add_parser("status", help="what the store holds, by market (no symbols)")
    sub.add_parser("compare", help="compare Yahoo with Futu (HK) and Alpaca (US)")
    args = parser.parse_args(argv)
    if args.cmd == "compare":
        compare()
    elif args.cmd == "refresh":
        intervals = [args.interval] if args.interval else list(price_store.INTERVALS)
        done, failed, cut_off, added, *_ = refresh(args.source, intervals, args.limit)
        print(f"refresh {args.source}: {done} symbols done, {failed} failed, {cut_off} cut off, {added} bars added")
    else:
        table = price_store.status()
        print(table.to_string(index=False) if not table.empty else "store is empty")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
