"""Round 1 market-level news event study (Task 4.3a of the signals-bench plan).

Does a kind of news event move the Hang Seng Index or the S&P 500 over the next hour, day or
five days? Each event kind is tested on its own index series with ``event_study.event_study``
(constant-mean model, Boehmer-Musumeci-Poulsen t, Kolari-Pynnönen correction). All events of
one kind that start on the same index bar count once.

Event kinds, one dimension at a time: each event category (``news.categories``, the plan's
"FinBERT category"), the tone sign (mean member tone above or below 0) and the source count (1, 2 to 4, 5 or more).

Rules (orchestrator's calls, 2026-12-06; Brian may change them):
- An event starts at the first bar open after it was published, for every horizon: the first
  price Brian could have traded at.
- Daily rows use bars and events before ``HOLDOUT_START`` only; the hold-out stays closed.
- Hourly rows use Yahoo's 60m index bars, which reach back about two years, so they fall after
  ``HOLDOUT_START``. They are exploratory: they cannot pass, promote nothing, and do not count
  as opening the hold-out for the daily rows. Events with day-precision times only are left out
  of them.
- Pass: |Kolari-Pynnönen t| >= ``GATE_T_STAT`` and Benjamini-Yekutieli at ``GATE_FALSE_FINDS``
  across all daily rows of the round.

Reads ``events``, ``scores`` and ``items`` of ``news.db`` read-only. Writes ``result.md`` and
``results.csv`` to an output folder; the ledger is only read by ``run`` (Task 4.3b fills it).

    python -m stock_advisor.bench.news_events plan            # add the planned ledger rows
    python -m stock_advisor.bench.news_events run --out DIR [--start 2024-10-01 --end 2024-11-01]
"""

from __future__ import annotations

import argparse
import os
import sqlite3
import time
from pathlib import Path
from typing import Dict, List, Optional

import numpy as np
import pandas as pd

from .. import calendars, market_data, price_store
from ..news.categories import CATEGORIES
from . import ledger
from .config import GATE_FALSE_FINDS, GATE_T_STAT, HOLDOUT_START, LEDGER_PATH
from .event_study import HORIZONS, event_study, locate_events
from .stats import benjamini_yekutieli
from .table import data_root

SIGNAL = "market_news_event"
FAMILY = "news"
INDEXES = {"^HSI": ("HK", "Hang Seng Index"), "^GSPC": ("US", "S&P 500 index")}
EXPLORATORY_HORIZONS = ("1h",)
SOURCE_BUCKETS = {"sources=1": (1, 1), "sources=2-4": (2, 4), "sources=5+": (5, 10**9)}

KINDS: List[str] = ([f"category={c}" for c in CATEGORIES] + ["tone=positive", "tone=negative"]
                    + list(SOURCE_BUCKETS))

_REASONS = {
    "category": "news of this category may move the whole market (research file "
                "section 2f; Brian 2026-11-10: capture news-induced swings)",
    "tone": "the tone of the day's news may set the market's direction",
    "sources": "a story carried by more sources may be bigger news and move the market more",
}
_EXPLORATORY_NOTE = ("exploratory only: Yahoo 60m bars start after the hold-out start, so this "
                     "row cannot pass or promote anything and does not open the daily hold-out")


def variant(kind: str, index: str) -> str:
    return f"{kind} on {index}"


def kind_mask(events: pd.DataFrame, kind: str) -> np.ndarray:
    """Which events belong to ``kind``."""
    dim, value = kind.split("=", 1)
    if dim == "category":
        return (events["category"] == value).to_numpy()
    if dim == "tone":
        tone = events["tone"].to_numpy(float)
        return tone > 0 if value == "positive" else tone < 0
    lo, hi = SOURCE_BUCKETS[kind]
    n = events["n_sources"].to_numpy(int)
    return (n >= lo) & (n <= hi)


# --- Ledger --------------------------------------------------------------------------------------

def plan_rows(path: Path = LEDGER_PATH, **kwargs) -> List[str]:
    """Add one ``planned`` ledger row per kind, index and horizon not yet in the ledger."""
    have = {(r["signal"], r["variant"], r["horizon"]) for r in ledger.read_rows(path)}
    added = []
    for index, (_, universe) in INDEXES.items():
        for horizon in HORIZONS:
            for kind in KINDS:
                v = variant(kind, index)
                if (SIGNAL, v, horizon) in have:
                    continue
                reason = _REASONS[kind.split("=", 1)[0]]
                if horizon in EXPLORATORY_HORIZONS:
                    reason += "; " + _EXPLORATORY_NOTE
                added.append(ledger.append_planned(
                    SIGNAL, FAMILY, v, horizon, universe, reason=reason,
                    asked_by="plan 2026-12-05 Task 4.3a", path=path, **kwargs))
    return added


# --- Data ----------------------------------------------------------------------------------------

EVENTS_SQL = """
SELECT e.started_at AS started_at, e.category AS category, e.n_sources AS n_sources,
       AVG(s.tone) AS tone, MAX(i.time_precision <> 'day') AS timed
FROM events e {join} scores s ON s.event_id = e.id JOIN items i ON i.id = s.item_id
{where}
GROUP BY e.id
"""


def load_events(conn: sqlite3.Connection, start: Optional[str] = None,
                end: Optional[str] = None) -> pd.DataFrame:
    """Events with their time (UTC), category, source count, mean member tone and whether any
    member has a time of day (``timed``)."""
    clauses, args = [], []
    if start:
        clauses.append("e.started_at >= ?")
        args.append(pd.Timestamp(start).strftime("%Y-%m-%d"))
    if end:
        clauses.append("e.started_at < ?")
        args.append(pd.Timestamp(end).strftime("%Y-%m-%d"))
    where = "WHERE " + " AND ".join(clauses) if clauses else ""
    # With a date range, SQLite walks the events time index first; without one, a scan
    # of scores (in file order) reads the 6 GB store faster than one lookup per event.
    join = "INDEXED BY idx_events_time CROSS JOIN" if clauses else "JOIN"
    df = pd.read_sql_query(EVENTS_SQL.format(join=join, where=where), conn, params=args)
    df["time"] = pd.to_datetime(df["started_at"], utc=True, format="ISO8601")
    df["n_sources"] = df["n_sources"].fillna(1).clip(lower=1).astype(int)
    df["timed"] = df["timed"].fillna(0).astype(bool)
    return df.drop(columns="started_at").sort_values("time", ignore_index=True)


def daily_bars(symbol: str, market: str, before: Optional[str] = HOLDOUT_START) -> pd.DataFrame:
    """Daily open/close of ``symbol`` with each session's open time in UTC (``opens_at``),
    sessions before ``before`` only."""
    bars = price_store.read_bars(symbol, "1d")[["open", "close"]].dropna()
    bars.index = pd.DatetimeIndex(bars.index).tz_localize(None).normalize()
    if before:
        bars = bars[bars.index < pd.Timestamp(before)]
    opens = calendars._calendar(market).opens
    opens.index = pd.DatetimeIndex(opens.index).tz_localize(None)
    bars["opens_at"] = opens.reindex(bars.index).to_numpy()
    return bars.dropna(subset=["opens_at"])


def hourly_bars(symbol: str) -> pd.DataFrame:
    """Yahoo's 60m bars of ``symbol`` (cached), indexed and ``opens_at`` by bar start in UTC."""
    bars = market_data.fetch_intraday(symbol, "60m")
    bars = bars.rename(columns=str.lower)[["open", "close"]].dropna()
    bars = bars[(bars["open"] > 0) & (bars["close"] > 0)]
    bars["opens_at"] = bars.index
    return bars


# --- Study ---------------------------------------------------------------------------------------

def start_bars(events: pd.DataFrame, bars: pd.DataFrame) -> np.ndarray:
    """Row of ``bars`` whose open is the first after each event; -1 when none is, or when the
    event is older than the first bar (the bars do not cover it).

    An event with a date only (``timed`` false, stamped 00:00 UTC) may have happened late that
    day, so it starts at the first open after the end of its date, never at that day's own
    open (Task 5.1 review: Hang Seng mornings were credited with news from later that day)."""
    opens = pd.DatetimeIndex(bars["opens_at"]).as_unit("ns")
    times = pd.DatetimeIndex(events["time"]).as_unit("ns")
    if "timed" in events:
        times = times.where(events["timed"].to_numpy(bool), times + pd.Timedelta(days=1))
    return np.where(times >= opens[0], locate_events(opens, times), -1)


def study(start_bar: np.ndarray, bars: pd.DataFrame, horizon: str, symbol: str):
    """Event study on one index of events starting at ``start_bar`` (from ``start_bars``).

    Events on the same bar are one observation, so only the distinct bars are passed on;
    ``n_raw`` of the result therefore counts event bars, not events.
    """
    frame = pd.DataFrame({"symbol": symbol, "bar": np.unique(start_bar[start_bar >= 0])})
    open_ = bars[["open"]].set_axis([symbol], axis=1).reset_index(drop=True)
    close = bars[["close"]].set_axis([symbol], axis=1).reset_index(drop=True)
    return event_study(open_, close, frame, HORIZONS[horizon][1])


def run(events: pd.DataFrame, bars: Dict[tuple, pd.DataFrame],
        ledger_rows: List[Dict[str, str]], rerun: bool = False) -> pd.DataFrame:
    """One row per index, horizon and kind with the test, the BY decision and the pass mark.

    ``bars`` maps (index symbol, interval) to frames from ``daily_bars`` / ``hourly_bars``.
    Kinds without a ``planned`` ledger row are reported as ``skipped`` (gate 1). ``rerun``
    re-tests rows that already hold a result: a rerun that fixes a bug, which counts no new try.
    """
    planned = {(r["variant"], r["horizon"]): r["id"] for r in ledger_rows
               if r["signal"] == SIGNAL and (rerun or r["status"] == "planned")}
    masks = {kind: kind_mask(events, kind) for kind in KINDS}
    out = []
    for index in INDEXES:
        for horizon, (interval, _) in HORIZONS.items():
            exploratory = horizon in EXPLORATORY_HORIZONS
            frame = bars.get((index, interval))
            usable = events["timed"].to_numpy() if interval == "60m" else np.ones(len(events), bool)
            starts = start_bars(events, frame) if frame is not None and not frame.empty else None
            for kind in KINDS:
                row = {"index": index, "horizon": horizon, "kind": kind,
                       "ledger_id": planned.get((variant(kind, index), horizon), ""),
                       "exploratory": exploratory, "status": "", "note": ""}
                if not row["ledger_id"]:
                    row.update(status="skipped", note="no planned ledger row")
                elif frame is None or frame.empty:
                    row.update(status="skipped", note=f"no {interval} bars for {index}")
                else:
                    keep = masks[kind] & usable & (starts >= 0)
                    res = study(starts[keep], frame, horizon, index)
                    row.update(n_raw=int(keep.sum()), n=res.n, mean_car=res.mean_car,
                               t_bmp=res.t_bmp, r=res.r, t_kp=res.t_kp, p_kp=res.p_kp)
                    if res.n < 2:
                        row.update(status="skipped", note="fewer than 2 event days")
                out.append(row)
    table = pd.DataFrame(out)
    for col in ("n_raw", "n", "mean_car", "t_bmp", "r", "t_kp", "p_kp"):
        if col not in table:
            table[col] = np.nan
    tested = (table["status"] == "") & ~table["exploratory"] & table["p_kp"].notna()
    table["by_pass"] = False
    table.loc[tested, "by_pass"] = benjamini_yekutieli(table.loc[tested, "p_kp"].to_numpy(),
                                                       GATE_FALSE_FINDS)
    strong = table["t_kp"].abs() >= GATE_T_STAT
    table.loc[tested, "status"] = np.where(table.loc[tested, "by_pass"] & strong[tested],
                                           "passed", "failed")
    table.loc[(table["status"] == "") & table["exploratory"], "status"] = "exploratory"
    return table


def _fmt(x, digits: int = 3) -> str:
    return "" if pd.isna(x) else f"{x:.{digits}f}"


def write_result(table: pd.DataFrame, out_dir: Path, header: List[str]) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    table.to_csv(out_dir / "results.csv", index=False)
    n_daily = int((~table["exploratory"] & table["status"].isin(["passed", "failed"])).sum())
    lines = ["# Market-level news event study, round 1", "", *header, "",
             f"Daily rows tested: {n_daily}; passed: {int((table['status'] == 'passed').sum())}. "
             f"Pass: |t (Kolari-Pynnönen)| >= {GATE_T_STAT} and Benjamini-Yekutieli at "
             f"{GATE_FALSE_FINDS:.0%} across the daily rows. Hourly rows are exploratory.", "",
             "| Index | Horizon | Kind | Ledger | Events | Event bars | Mean CAR | t (BMP) | r | "
             "t (KP) | p | BY | Status |",
             "|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for r in table.itertuples(index=False):
        n_raw = "" if pd.isna(r.n_raw) else int(r.n_raw)
        n = "" if pd.isna(r.n) else int(r.n)
        status = r.status + (f" ({r.note})" if r.note else "")
        lines.append(f"| {r.index} | {r.horizon} | {r.kind} | {r.ledger_id} | {n_raw} | {n} | "
                     f"{_fmt(r.mean_car, 5)} | {_fmt(r.t_bmp, 2)} | {_fmt(r.r, 3)} | "
                     f"{_fmt(r.t_kp, 2)} | {_fmt(r.p_kp, 4)} | {'yes' if r.by_pass else ''} | "
                     f"{status} |")
    path = out_dir / "result.md"
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m stock_advisor.bench.news_events")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("plan", help="add the planned ledger rows")
    r = sub.add_parser("run", help="run the event study and write result.md")
    r.add_argument("--out", required=True, help="output folder (the job's HKQ_RUN_DIR)")
    r.add_argument("--start", help="first event date (dry run: one month)")
    r.add_argument("--end", help="end date of the events, exclusive")
    r.add_argument("--rerun", action="store_true",
                   help="re-test the rows that already hold a result (a bug-fix rerun)")
    args = ap.parse_args(argv)

    if args.cmd == "plan":
        added = plan_rows()
        print(f"ledger: {len(added)} planned rows added"
              + (f" ({added[0]} to {added[-1]})" if added else ""))
        return 0

    t0 = time.time()
    root = data_root()
    price_store.STORE_ROOT = root / "cache" / "store"
    market_data.INTRADAY_CACHE_DIR = root / "cache" / "prices_intraday"
    db = root / "cache" / "news" / "news.db"
    conn = sqlite3.connect(f"file:{db.as_posix()}?mode=ro", uri=True)
    events = load_events(conn, args.start, args.end)
    conn.close()
    print(f"events: {len(events)} ({time.time() - t0:.0f} s)", flush=True)

    bars = {}
    for index, (market, _) in INDEXES.items():
        bars[(index, "1d")] = daily_bars(index, market)
        try:
            bars[(index, "60m")] = hourly_bars(index)
        except Exception as exc:  # network: report the hourly rows as skipped, keep the daily
            print(f"60m bars for {index} failed: {exc}", flush=True)
        for (sym, interval), frame in bars.items():
            if sym == index:
                first = frame.index[0] if len(frame) else "-"
                last = frame.index[-1] if len(frame) else "-"
                print(f"bars {index} {interval}: {len(frame)} ({first} to {last})", flush=True)

    table = run(events, bars, ledger.read_rows(), rerun=args.rerun)
    span = (f"{events['time'].min():%Y-%m-%d} to {events['time'].max():%Y-%m-%d}"
            if len(events) else "none")
    header = [
        f"Run {pd.Timestamp.now(tz='UTC'):%Y-%m-%d %H:%M} UTC; events {len(events):,} "
        f"({span}); store {os.environ.get('STOCK_DATA_ROOT') or 'checkout data'}.",
        f"Daily bars and events before {HOLDOUT_START} only (hold-out closed). Each event starts "
        "at the first bar open after it was published. Index on its own: constant-mean model, "
        "250-bar estimation window; all events of a kind on one bar count once.",
        "Hourly rows: Yahoo 60m bars (about two years, after the hold-out start); events with a "
        "time of day only; exploratory, they cannot pass.",
        "The news store holds today's sources only; coverage grows over the years, so early "
        "years have fewer events per kind.",
    ]
    path = write_result(table, Path(args.out), header)
    print(table["status"].value_counts().to_string(), flush=True)
    print(f"wrote {path} ({time.time() - t0:.0f} s)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
