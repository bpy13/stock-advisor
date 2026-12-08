"""News event studies: round 1's market-level kinds (Task 4.3a of the signals-bench plan) and
round 2's rare market-level news plus per-stock news signals (Task 3.2a of the 2026-12-07 plan;
the section "Round 2" below says how they differ: open-to-open, one-sided, directed).

Does a kind of news event move the Hang Seng Index or the S&P 500 over the next hour, day or
five days? Each event kind is tested on its own index series with ``event_study.event_study``
(constant-mean model, Boehmer-Musumeci-Poulsen t, Kolari-Pynnönen correction). All events of
one kind that start on the same index bar count once.

Event kinds, one dimension at a time: each event category (``news.categories``, the plan's
"FinBERT category"), the tone sign (mean member tone above or below 0) and the source count (1, 2 to 4, 5 or more).

Rules (orchestrator's calls, 2026-12-06; the owner may change them):
- An event starts at the first bar open after it was published, for every horizon: the first
  price the owner could have traded at.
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
    python -m stock_advisor.bench.news_events plan2 [--dry]    # round 2: counts, ledger rows
    python -m stock_advisor.bench.news_events run2 --out DIR [--start 2020-01-01 --end 2021-01-01]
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
from scipy import stats as sps

from .. import calendars, market_data, price_store
from ..news.categories import CATEGORIES
from . import ledger, signals
from .config import GATE_FALSE_FINDS, GATE_T_STAT, HOLDOUT_START, LEDGER_PATH
from .event_study import (
    HORIZONS,
    bmp_t,
    event_study,
    kolari_pynnonen_factor,
    locate_events,
)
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
                "section 2f; the owner 2026-11-10: capture news-induced swings)",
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


# --- Round 2 (plan 2026-12-07, Task 3.2a) ---------------------------------------------------
# Two families of rows, one false-find cap across all of them (the stock lead, 2026-12-07):
# - `market_news_rare`: rare market-level stories (top severity, new, exact time, type macro or
#   regulation), split by FinBERT tone sign, tested on ^GSPC and ^HSI.
# - the per-stock `news_*` signals of round 2 (`signals.py`): too few stocks a session for the
#   rank test, so each stock-session with a score is an event on that stock.
# Every abnormal return runs open to open: from the first open after the event to the open 1, 5
# or 20 sessions later, times the direction fixed before the run (the tone sign of the kind, or
# the sign of the stock's score). The test is one-sided: only the expected sign can be a find.
# Round 1's market study was two-sided.

ROUND2_RARE_ASKED_BY = "plan 2026-12-07 round 2, Task 3.2a"
RARE_SIGNAL = "market_news_rare"
RARE_KINDS = {
    "severe macro, positive tone": ("macro", 1), "severe macro, negative tone": ("macro", -1),
    "severe regulation, positive tone": ("regulation", 1),
    "severe regulation, negative tone": ("regulation", -1),
}
RARE_HORIZONS = ("1d", "5d")
RARE_REASON = ("a rare, severe, new macro or regulation story is live information that may move "
               "the whole market (the owner 2026-11-10: capture news-induced swings); round 1's kinds "
               "were too common to test")
STOCK_NEWS_SIGNALS = ("news_severe", "news_results", "news_deal_rating")
STOCK_INDEX = {"HK": "^HSI", "US": "^GSPC"}  # each stock's market model runs on its own index
SESSIONS = {"1d": 1, "5d": 5, "20d": 20}
MIN_EVENTS = 100
ONE_SIDED_NOTE = ("one-sided, direction fixed before the run: by tone, or by the session's move for "
                  "move variants (round 1's market study was two-sided)")
CLEARED = "cleared gate 2; gates 3 to 5 for event signals are not built"

RARE_SQL = """
SELECT i.published_at, l.event_type, s.tone_pos - s.tone_neg AS tone
FROM labels l JOIN items i ON i.id = l.item_id LEFT JOIN scores s ON s.item_id = i.id
WHERE l.prompt_version = ? AND l.status = 'ok' AND l.relevant = 1 AND l.severity = 3
  AND l.novelty = 'new' AND i.time_precision = 'exact'
  AND l.event_type IN ('macro', 'regulation') AND i.published_at < ?
"""


def load_rare_events(conn: sqlite3.Connection) -> pd.DataFrame:
    """Severe, new, exactly timed macro and regulation stories before ``HOLDOUT_START``:
    time (UTC), event_type, tone (FinBERT positive minus negative; NaN when unscored)."""
    from ..news.label import PROMPT_VERSION
    df = pd.read_sql_query(RARE_SQL, conn, params=(PROMPT_VERSION, HOLDOUT_START))
    df["time"] = pd.to_datetime(df["published_at"], utc=True, format="ISO8601")
    df["tone"] = df["tone"].astype(float)
    df["timed"] = True
    return df.drop(columns="published_at").sort_values("time", ignore_index=True)


def rare_kind_mask(events: pd.DataFrame, kind: str) -> np.ndarray:
    event_type, sign = RARE_KINDS[kind]
    tone = events["tone"].to_numpy(float)
    return (events["event_type"] == event_type).to_numpy() & (np.sign(tone) == sign)


def directed_study(open_: pd.DataFrame, events: pd.DataFrame, sessions: int,
                   market_open: Optional[pd.Series] = None) -> dict:
    """Open-to-open event study with each CAR times its event's ``direction`` (+1 or -1).

    ``events``: symbol, bar (row of ``open_`` holding the first open after the event),
    direction. Passing the next open as the "close" makes ``event_study`` run every return,
    the model fit included, open to open (its gap term is then 0). The estimation window ends
    at the event's start open. Kolari-Pynnönen's r is the unsigned one: exact when all events
    share a direction, otherwise it over-states the correlation, so the t only shrinks.
    """
    ev = events.drop_duplicates(["symbol", "bar"])
    res = event_study(open_, open_.shift(-1), ev[["symbol", "bar"]], sessions,
                      market_open, None if market_open is None else market_open.shift(-1))
    hit = res.events.merge(ev[["symbol", "bar", "direction"]], on=["symbol", "bar"])
    return {"n": len(hit), "car": (hit["car"] * hit["direction"]).to_numpy(),
            "scar": (hit["scar"] * hit["direction"]).to_numpy(), "r": res.r}


def combine(parts: List[dict]) -> dict:
    """One test from studies on separate calendars (Hong Kong and US stocks): the BMP t of all
    directed SCARs; r pooled within each part, pairs across parts counted as uncorrelated
    (each part's returns are already net of its own index)."""
    n = sum(p["n"] for p in parts)
    scar = np.concatenate([p["scar"] for p in parts]) if parts else np.array([])
    car = np.concatenate([p["car"] for p in parts]) if parts else np.array([])
    r = (sum(p["r"] * p["n"] * (p["n"] - 1) for p in parts) / (n * (n - 1))) if n >= 2 else 0.0
    t = bmp_t(scar)
    t_kp = t * kolari_pynnonen_factor(r, n) if n >= 2 else float("nan")
    p = float(sps.norm.sf(t_kp)) if np.isfinite(t_kp) else float("nan")
    return {"n": n, "mean_car": float(car.mean()) if n else float("nan"), "t_bmp": t, "r": r,
            "t_kp": t_kp, "p": p}


def rare_events_on(events: pd.DataFrame, kind: str, bars: pd.DataFrame, index: str
                   ) -> pd.DataFrame:
    """Events of ``kind`` as (symbol, bar, direction) on one index's daily bars."""
    starts = start_bars(events, bars)
    keep = rare_kind_mask(events, kind) & (starts >= 0)
    return pd.DataFrame({"symbol": index, "bar": np.unique(starts[keep]),
                         "direction": RARE_KINDS[kind][1]})


def stock_panels(table: pd.DataFrame, index_bars: Dict[str, pd.DataFrame]) -> Dict[str, tuple]:
    """Per market: (dates, stock opens one column per symbol, index opens, index open times in
    UTC) on the index's own
    sessions. ``table`` is the stock table (before ``HOLDOUT_START``); an open of 0 or below is
    a data error and stays NaN."""
    out = {}
    for market, index in STOCK_INDEX.items():
        bars = index_bars[index]
        rows = table[table["market"] == market]
        opens = (rows.assign(date=pd.to_datetime(rows["date"]).dt.tz_localize(None).dt.normalize())
                 .pivot_table(index="date", columns="symbol", values="open", aggfunc="first")
                 .reindex(bars.index))
        out[market] = (bars.index, opens.where(opens > 0), bars["open"], bars["opens_at"])
    return out


def stock_events(table: pd.DataFrame, signal: str, variant: str, horizon: str) -> pd.DataFrame:
    """Stock-sessions where the variant's score is set and not 0: symbol, market, date and the
    direction (the score's sign). A tone variant also carries ``after``, the session's last
    story time (`news_last`), from which its score is known."""
    score = signals.get(signal).variants[variant](table, horizon)
    keep = (score.notna() & (score != 0)).to_numpy()
    out = pd.DataFrame({"symbol": table["symbol"].to_numpy()[keep],
                        "market": table["market"].to_numpy()[keep],
                        "date": pd.to_datetime(table["date"].to_numpy()[keep]),
                        "direction": np.sign(score.to_numpy(float)[keep])})
    if variant == "tone" and "news_last" in table:
        out["after"] = pd.DatetimeIndex(table["news_last"])[keep]
    return out


def event_bars(events: pd.DataFrame, dates, opens_at) -> np.ndarray:
    """Row of ``dates`` (index sessions, open times ``opens_at`` in UTC) holding each event's
    first tradable open; ``len(dates)`` when none is left.

    A tone event starts at the first open after its session's last story (``after``): a story
    after the 16:00 close or before the open is tradable at the next open, not one session
    later (round 3, decision 1). A move event starts at the open after its session: the
    session's move is known only at its close."""
    # Same unit on both sides: the store's dates are ms, the table's us (asi8 is raw ints).
    day = pd.DatetimeIndex(events["date"]).tz_localize(None).normalize().as_unit("ns")
    bar = np.searchsorted(pd.DatetimeIndex(dates).as_unit("ns").asi8, day.asi8, side="right")
    if "after" in events:
        after = pd.DatetimeIndex(events["after"]).as_unit("ns")
        first_open = np.searchsorted(pd.DatetimeIndex(opens_at).as_unit("ns").asi8, after.asi8,
                                     side="right")
        bar = np.where(after.notna(), first_open, bar)
    return bar


def stock_study(events: pd.DataFrame, panels: Dict[str, tuple], sessions: int) -> dict:
    """Per-stock event study: each event starts at its first tradable open (``event_bars``),
    against a market model on the stock's own index."""
    parts = []
    for market, (dates, opens, index_open, opens_at) in panels.items():
        ev = events[events["market"] == market]
        if ev.empty:
            continue
        bar = event_bars(ev, dates, opens_at)
        ev = ev.assign(bar=bar)[(bar < len(dates)) & ev["symbol"].isin(opens.columns).to_numpy()]
        parts.append(directed_study(opens.reset_index(drop=True), ev, sessions,
                                    index_open.reset_index(drop=True)))
    return combine(parts)


def round2_rows(ledger_rows: List[Dict[str, str]], rerun: bool = False) -> List[Dict[str, str]]:
    """The job's ledger rows: `market_news_rare` and the per-stock news signals, `planned` (or,
    with ``rerun``, holding a result)."""
    return [r for r in ledger_rows
            if r["signal"] in (RARE_SIGNAL, *STOCK_NEWS_SIGNALS)
            and (r["status"] == "planned" or (rerun and r["status"] in ("running", "failed")))]


def count_round2(events: pd.DataFrame, index_bars: Dict[str, pd.DataFrame],
                 table: Optional[pd.DataFrame], rows: List[Dict[str, str]]) -> Dict[str, int]:
    """Events per ledger row before the hold-out: event days for a market kind (distinct start
    bars on its index), stock-sessions with a score for a per-stock row."""
    out = {}
    for r in rows:
        if r["signal"] == RARE_SIGNAL:
            kind, index = r["variant"].rsplit(" on ", 1)
            out[r["id"]] = len(rare_events_on(events, kind, index_bars[index], index))
        elif table is not None:
            out[r["id"]] = len(stock_events(table, r["signal"], r["variant"], r["horizon"]))
    return out


def run_round2(rows: List[Dict[str, str]], events: pd.DataFrame,
               index_bars: Dict[str, pd.DataFrame], table: Optional[pd.DataFrame]
               ) -> pd.DataFrame:
    """One line per ledger row: events, the directed test, the BY decision and the status.

    Status: `cleared gate 2` (corrected t >= ``GATE_T_STAT`` and a Benjamini-Yekutieli find at
    ``GATE_FALSE_FINDS`` across the rows tested here), `failed`, or `skipped` with the reason.
    """
    panels = stock_panels(table, index_bars) if table is not None else None
    out = []
    for r in rows:
        line = {"ledger_id": r["id"], "signal": r["signal"], "variant": r["variant"],
                "horizon": r["horizon"], "status": "", "note": ""}
        sessions = SESSIONS[r["horizon"]]
        if r["signal"] == RARE_SIGNAL:
            kind, index = r["variant"].rsplit(" on ", 1)
            ev = rare_events_on(events, kind, index_bars[index], index)
            line["events"] = len(ev)
            open_ = index_bars[index][["open"]].set_axis([index], axis=1).reset_index(drop=True)
            res = combine([directed_study(open_, ev, sessions)]) if len(ev) else combine([])
        elif panels is None:
            line.update(status="skipped", note="no stock table")
            out.append(line)
            continue
        else:
            ev = stock_events(table, r["signal"], r["variant"], r["horizon"])
            line["events"] = len(ev)
            res = stock_study(ev, panels, sessions)
        line.update(res)
        # Events tested: those with a full window and fit (round 3, decision 2).
        if line["n"] < MIN_EVENTS:
            line.update(status="skipped",
                        note=f"too few events tested ({line['n']} of {line['events']})")
        out.append(line)
    table_out = pd.DataFrame(out)
    for col in ("events", "n", "mean_car", "t_bmp", "r", "t_kp", "p"):
        if col not in table_out:
            table_out[col] = np.nan
    tested = (table_out["status"] == "") & table_out["p"].notna()
    table_out["by_pass"] = False
    table_out.loc[tested, "by_pass"] = benjamini_yekutieli(
        table_out.loc[tested, "p"].to_numpy(), GATE_FALSE_FINDS)
    cleared = table_out["by_pass"] & (table_out["t_kp"] >= GATE_T_STAT)
    table_out.loc[tested, "status"] = np.where(cleared[tested], "cleared gate 2", "failed")
    table_out.loc[table_out["status"] == "", ["status", "note"]] = ["skipped", "no test"]
    return table_out


def plan_round2(counts: Dict[str, int], index_bars: Dict[str, pd.DataFrame],
                events: pd.DataFrame, path: Path = LEDGER_PATH, **kwargs) -> List[str]:
    """Add the 16 `market_news_rare` rows; a kind with under ``MIN_EVENTS`` event days on an
    index is written `skipped`. A per-stock news row with under ``MIN_EVENTS`` events in
    ``counts`` is set `skipped` too. Returns the new row ids."""
    have = {(r["signal"], r["variant"], r["horizon"]) for r in ledger.read_rows(path)}
    added = []
    for index, (_, universe) in INDEXES.items():
        for kind in RARE_KINDS:
            n = len(rare_events_on(events, kind, index_bars[index], index))
            for horizon in RARE_HORIZONS:
                v = variant(kind, index)
                if (RARE_SIGNAL, v, horizon) in have:
                    continue
                row_id = ledger.append_planned(
                    RARE_SIGNAL, FAMILY, v, horizon, universe, reason=RARE_REASON,
                    asked_by=ROUND2_RARE_ASKED_BY, path=path, **kwargs)
                if n < MIN_EVENTS:
                    ledger.update_row(row_id, path, status="skipped",
                                      result=f"skipped: too few events ({n})")
                added.append(row_id)
    for r in ledger.read_rows(path):
        n = counts.get(r["id"])
        if r["signal"] in STOCK_NEWS_SIGNALS and r["status"] == "planned" and n is not None \
                and n < MIN_EVENTS:
            ledger.update_row(r["id"], path, status="skipped",
                              result=f"skipped: too few events ({n})")
    return added


def write_round2(table: pd.DataFrame, out_dir: Path, header: List[str]) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    table.to_csv(out_dir / "results.csv", index=False)
    tested = table["status"].isin(["cleared gate 2", "failed"])
    lines = ["# News event study, round 2 (Task 3.2a)", "", *header, "",
             f"Rows tested: {int(tested.sum())}; cleared gate 2: "
             f"{int((table['status'] == 'cleared gate 2').sum())}. Pass: corrected t (Kolari-"
             f"Pynnönen) >= {GATE_T_STAT}, {ONE_SIDED_NOTE}, and a Benjamini-Yekutieli find at "
             f"{GATE_FALSE_FINDS:.0%} across the rows tested here. A row that clears it: "
             f"{CLEARED}.", ""]
    for title, mine in (("Rare market-level news on the index", table["signal"] == RARE_SIGNAL),
                        ("Per-stock news", table["signal"] != RARE_SIGNAL)):
        lines += [f"## {title}", "",
                  "| Ledger | Signal | Variant | Horizon | Events | Tested | Mean abnormal return "
                  "| t (BMP) | r | Corrected t | p (one-sided) | BY | Status |",
                  "|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
        for r in table[mine].itertuples(index=False):
            events = "" if pd.isna(r.events) else int(r.events)
            n = "" if pd.isna(r.n) else int(r.n)
            status = r.status + (f" ({r.note})" if r.note else "")
            lines.append(f"| {r.ledger_id} | {r.signal} | {r.variant} | {r.horizon} | {events} | "
                         f"{n} | {_fmt(r.mean_car, 5)} | {_fmt(r.t_bmp, 2)} | {_fmt(r.r, 3)} | "
                         f"{_fmt(r.t_kp, 2)} | {_fmt(r.p, 4)} | {'yes' if r.by_pass else ''} | "
                         f"{status} |")
        lines.append("")
    path = out_dir / "result.md"
    path.write_text("\n".join(lines), encoding="utf-8")
    return path


def _round2_inputs(root: Path, with_table: bool, start: Optional[str], end: Optional[str]):
    """Rare events, index bars and (optionally) the stock table, all before ``HOLDOUT_START``;
    ``start``/``end`` cut the events (and stock sessions) for a dry run."""
    price_store.STORE_ROOT = root / "cache" / "store"
    db = root / "cache" / "news" / "news.db"
    conn = sqlite3.connect(f"file:{db.as_posix()}?mode=ro", uri=True)
    try:
        events = load_rare_events(conn)
    finally:
        conn.close()
    index_bars = {index: daily_bars(index, market) for index, (market, _) in INDEXES.items()}
    table = None
    if with_table:
        raw = pd.read_parquet(root / "bench" / "table_1d.parquet")
        raw = raw[pd.to_datetime(raw["date"]) < pd.Timestamp(HOLDOUT_START)]
        table = signals.stock_table(raw, db)
    if start or end:
        lo = pd.Timestamp(start or "1900-01-01", tz="UTC")
        hi = pd.Timestamp(end or HOLDOUT_START, tz="UTC")
        events = events[(events["time"] >= lo) & (events["time"] < hi)]
        if table is not None:
            day = pd.to_datetime(table["date"])
            # Score columns read past sessions, so cut after scoring: keep every row, blank
            # the news outside the window.
            outside = (day < lo.tz_localize(None)) | (day >= hi.tz_localize(None))
            table.loc[outside.to_numpy(), "news_tone"] = np.nan
            table.loc[outside.to_numpy(), ["news_sev", "news_n"]] = 0
            table.loc[outside.to_numpy(), "news_types"] = ""
            table.loc[outside.to_numpy(), "news_last"] = pd.NaT
    return events, index_bars, table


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
    p2 = sub.add_parser("plan2", help="round 2: print event counts, write the ledger rows")
    p2.add_argument("--dry", action="store_true", help="print the counts only")
    r2 = sub.add_parser("run2", help="round 2: run the news event study, write result.md")
    r2.add_argument("--out", required=True, help="output folder (the job's HKQ_RUN_DIR)")
    r2.add_argument("--start", help="first event date (dry run: one year)")
    r2.add_argument("--end", help="end date of the events, exclusive")
    r2.add_argument("--rerun", action="store_true",
                    help="re-test the rows that already hold a result (a bug-fix rerun)")
    args = ap.parse_args(argv)

    if args.cmd in ("plan2", "run2"):
        t0 = time.time()
        start, end = getattr(args, "start", None), getattr(args, "end", None)
        events, index_bars, table = _round2_inputs(data_root(), True, start, end)
        print(f"inputs: {len(events)} rare stories, {0 if table is None else len(table)} stock "
              f"rows ({time.time() - t0:.0f} s)", flush=True)
        rows = round2_rows(ledger.read_rows(), rerun=getattr(args, "rerun", False))
        if args.cmd == "plan2":
            for index in INDEXES:
                for kind in RARE_KINDS:
                    n = len(rare_events_on(events, kind, index_bars[index], index))
                    print(f"{RARE_SIGNAL} | {variant(kind, index)}: {n} event days")
            counts = count_round2(events, index_bars, table, rows)
            for r in rows:
                if r["id"] in counts and r["signal"] != RARE_SIGNAL:
                    print(f"{r['id']} {r['signal']} | {r['variant']} | {r['horizon']}: "
                          f"{counts[r['id']]} events")
            if not args.dry:
                added = plan_round2(counts, index_bars, events)
                print(f"ledger: {len(added)} {RARE_SIGNAL} rows added"
                      + (f" ({added[0]} to {added[-1]})" if added else ""))
            return 0
        result = run_round2(rows, events, index_bars, table)
        span = f"events {start or 'all'} to {end or HOLDOUT_START}"
        header = [
            f"Run {pd.Timestamp.now(tz='UTC'):%Y-%m-%d %H:%M} UTC; {span}; store "
            f"{'STOCK_DATA_ROOT' if os.environ.get('STOCK_DATA_ROOT') else 'checkout data'}.",
            f"Daily bars, events and stock sessions before {HOLDOUT_START} only (hold-out "
            "closed). Each abnormal return runs open to open: from the first open after the event "
            "to the open 1, 5 or 20 sessions later, times the direction fixed before the run.",
            "Market rows (`market_news_rare`): the target is the index itself; the expected "
            "return is the index's own mean open-to-open return over the 250 sessions before the "
            "event (constant-mean model). All stories of a kind that start on one session count "
            "once. Direction: +1 for a positive-tone kind, -1 for a negative-tone kind.",
            "Per-stock rows (`news_*`): an event is a stock-session where the variant's score is "
            "set and not 0; direction is the score's sign (tone, or the session's move). The "
            "expected return comes from a market model on the stock's own index (^HSI for Hong "
            "Kong, ^GSPC for US), fitted on open-to-open returns over the 250 sessions before the "
            "event. Hong Kong and US are fitted apart; pairs across them count as uncorrelated.",
            "The watchlist holds today's index members only, which flatters the past. The news "
            "store holds today's sources only; early years have fewer stories.",
        ]
        path = write_round2(result, Path(args.out), header)
        print(result["status"].value_counts().to_string(), flush=True)
        print(f"wrote {path} ({time.time() - t0:.0f} s)")
        return 0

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
        f"({span}); store {'STOCK_DATA_ROOT' if os.environ.get('STOCK_DATA_ROOT') else 'checkout data'}.",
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
