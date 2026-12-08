"""Hourly per-stock news event study (round 6, Task 1.3 of the 2026-12-07 round 6 plan).

Round 2's per-stock news signals (`news_severe`, `news_results`, `news_deal_rating`), tested on
hourly bars instead of daily opens: a story's effect may be over by the next day's open.

Rules (the plan's "Rules of this round", written before any run):
- Stories: labelled, relevant, new, linked to a stock, not `edgar` (as round 2), published
  before ``HOLDOUT_START``. A story with no time of day is left out, and so is one stamped
  exactly on the hour (amended before any run: such stamps are mostly dates).
- Entry: the open of the first hourly bar of the stock's own session (US: the store's Alpaca
  bars; Hong Kong: Futu) that opens at least 15 minutes after the story. A story more than
  ``MAX_WAIT`` before its entry bar (a gap in the stock's bars) is left out.
- Horizons: `1h` runs from the entry to the open of the next hourly bar; `1d` to the open of
  the bar one session later at the same time of day (left out when that bar is missing).
- Abnormal return: the stock's log return over the span minus its market's. The market is the
  index (^HSI, ^GSPC) when the store holds its hourly bars over the whole panel; otherwise the
  mean of the market's other stocks with bars at both ends. The result header says which.
- One event per stock and entry bar; its direction is the sign of the mean FinBERT tone of the
  kind's stories there (positive minus negative). No tone, or tone 0, is no event.
- Test: each abnormal return is divided by the stock's hourly abnormal-return deviation over
  the 250 bars before entry (at least 60), times the root of the bars spanned; the
  Boehmer-Musumeci-Poulsen t of the directed values, one-sided, with the Kolari-Pynnönen
  correction for events whose spans overlap across stocks (``news_events.combine``).
- At least ``MIN_EVENTS`` events tested, else `failed` ("too few events"). Benjamini-Yekutieli
  at ``GATE_FALSE_FINDS`` across the job's rows. A row that clears gate 2 stops there in round
  6: gates 3 to 5 are not built for hourly events.
- No bar from ``HOLDOUT_START`` on is read: the panel ends before it.

    python -m stock_advisor.bench.news_hourly plan [--dry]   # counts for the board; ledger rows
    python -m stock_advisor.bench.news_hourly run --out DIR [--start 2023-01-01 --end 2024-01-01]
"""

from __future__ import annotations

import argparse
import json
import os
import sqlite3
import time
from pathlib import Path
from typing import Dict, List, Optional

import numpy as np
import pandas as pd

from .. import price_store, quality
from ..news.label import PROMPT_VERSION
from ..watchlist import load_watchlist
from . import ledger
from .config import GATE_FALSE_FINDS, GATE_T_STAT, HOLDOUT_START, LEDGER_PATH
from .event_study import _fit_before, _mean_pair_correlation, _residual_correlation
from .news_events import MIN_EVENTS, STOCK_INDEX, STOCK_NEWS_SIGNALS, combine
from .stats import benjamini_yekutieli
from .table import data_root

FAMILY = "news"
VARIANT = "tone_hourly"
HOURLY_HORIZONS = ("1h", "1d")
ASKED_BY = "plan 2026-12-07 round 6, Task 1.3"
REASON = ("a story's effect may be over by the next day's open, where rounds 2 and 3 found no "
          "drift; the first hourly bar after the story is the first price the owner could trade at")
CLEARED = "cleared gate 2; gates 3 to 5 not built for hourly events"
ENTRY_DELAY = pd.Timedelta(minutes=15)
MAX_WAIT = pd.Timedelta(days=7)
ESTIMATION_BARS, MIN_ESTIMATION_BARS = 250, 60
INDEX_COVER = 0.9  # share of panel bars the index must cover to be the benchmark
# Market -> (hourly source in the price store, local time zone, regular session hours).
MARKETS = {
    "HK": ("futu", "Asia/Hong_Kong", (("09:30", "12:00"), ("13:00", "16:00"))),
    "US": ("alpaca", "America/New_York", (("09:30", "16:00"),)),
}
KIND_TYPES = {"news_results": ("results", "guidance"), "news_deal_rating": ("deal", "rating")}


def kind_mask(stories: pd.DataFrame, kind: str) -> np.ndarray:
    """Stories of one kind: top severity, or one of the kind's event types (as round 2)."""
    if kind == "news_severe":
        return (stories["severity"] == 3).to_numpy()
    return stories["event_type"].isin(KIND_TYPES[kind]).to_numpy()


# --- Data ----------------------------------------------------------------------------------------

STORIES_SQL = """
SELECT i.id AS item_id, i.symbols, i.published_at, i.time_precision, i.source, l.severity,
       l.event_type, s.tone_pos - s.tone_neg AS tone
FROM items i JOIN labels l ON l.item_id = i.id AND l.prompt_version = ?
LEFT JOIN scores s ON s.item_id = i.id
WHERE i.link_state = 'linked' AND i.source != 'edgar' AND l.status = 'ok' AND l.relevant = 1
  AND l.novelty = 'new' AND i.published_at < ?
"""


def load_stories(conn: sqlite3.Connection) -> pd.DataFrame:
    """One row per story and linked Hong Kong or US symbol before ``HOLDOUT_START``: item_id,
    symbol, market, time (UTC), timed (has a time of day), source, severity, event_type, tone.
    Untimed stories are kept here only so the board can count them."""
    rows = pd.read_sql_query(STORIES_SQL, conn, params=(PROMPT_VERSION, HOLDOUT_START))
    out = [(r.item_id, sym, r.published_at, r.time_precision, r.source, r.severity,
            r.event_type, r.tone)
           for r in rows.itertuples(index=False) for sym in json.loads(r.symbols or "[]")]
    df = pd.DataFrame(out, columns=["item_id", "symbol", "published_at", "time_precision",
                                    "source", "severity", "event_type", "tone"])
    df["market"] = df["symbol"].map(quality.market_of)
    df["time"] = pd.to_datetime(df["published_at"], utc=True, format="ISO8601")
    df["timed"] = has_time_of_day(df["time_precision"], df["time"])
    df["tone"] = df["tone"].astype(float)
    return df[df["market"].isin(MARKETS)].drop(columns=["published_at", "time_precision"])


def has_time_of_day(precision: pd.Series, times: pd.Series) -> np.ndarray:
    """A story has a time of day unless its precision is `day` or it is stamped exactly on the
    hour (minute and second zero). Round 6 amended rule: most such stamps are dates (62% of
    timed New York Times stories sit at 05:00 UTC, midnight in New York), and a stamp earlier
    than the true publication would let a test buy before the story existed."""
    t = pd.DatetimeIndex(times)
    on_hour = (t.minute == 0) & (t.second == 0)
    return (precision.to_numpy() != "day") & ~np.asarray(on_hour)


def build_panel(symbols: List[str], market: str, reader=price_store.read_bars) -> pd.DataFrame:
    """Hourly opens of ``symbols`` from the market's source, one column each, indexed by bar
    start (UTC), bars before ``HOLDOUT_START`` only. An open of 0 or below stays NaN."""
    source = MARKETS[market][0]
    cut = pd.Timestamp(HOLDOUT_START, tz="UTC")
    cols = {}
    for sym in symbols:
        bars = reader(sym, "60m", source=source)
        if len(bars):
            opens = bars["open"].astype(float)
            cols[sym] = opens[(opens.index < cut) & (opens > 0)]
    return pd.DataFrame(cols).sort_index()


def index_opens(market: str, panel: pd.DataFrame, reader=price_store.read_bars
                ) -> Optional[pd.Series]:
    """The market index's hourly opens on the panel's bars when they cover at least
    ``INDEX_COVER`` of them; None otherwise (the benchmark is then the other stocks' mean)."""
    bars = reader(STOCK_INDEX[market], "60m")
    if not len(bars) or panel.empty:
        return None
    opens = bars["open"].astype(float).reindex(panel.index)
    return opens if opens.notna().mean() >= INDEX_COVER else None


# --- Entry and exit ------------------------------------------------------------------------------

def entry_rows(opens: pd.DataFrame, symbols, times) -> np.ndarray:
    """Panel row of each story's entry bar: the stock's first bar opening at least
    ``ENTRY_DELAY`` after the story; -1 when none, when the story is older than the stock's
    first bar, or when the wait exceeds ``MAX_WAIT``."""
    grid = pd.DatetimeIndex(opens.index).as_unit("ns").asi8
    t = pd.DatetimeIndex(times).as_unit("ns").asi8
    sym = np.asarray(symbols)
    out = np.full(len(t), -1)
    for s in np.unique(sym):
        if s not in opens:
            continue
        rows = np.flatnonzero(opens[s].notna().to_numpy())
        if not len(rows):
            continue
        mine = np.flatnonzero(sym == s)
        pos = np.searchsorted(grid[rows], t[mine] + ENTRY_DELAY.value, side="left")
        e = rows[np.minimum(pos, len(rows) - 1)]
        ok = ((pos < len(rows)) & (t[mine] >= grid[rows[0]])
              & (grid[e] - t[mine] <= MAX_WAIT.value))
        out[mine[ok]] = e[ok]
    return out


def exit_rows(index: pd.DatetimeIndex, tz: str, entry: np.ndarray, horizon: str) -> np.ndarray:
    """Panel row of each exit open: the next bar (`1h`), or the bar one session later at the
    same local time (`1d`); -1 when the entry is -1 or the exit is not in the panel."""
    entry = np.asarray(entry, int)
    if horizon == "1h":
        x = entry + 1
    else:
        local = pd.DatetimeIndex(index).tz_convert(tz)
        _, session = np.unique(local.normalize().tz_localize(None).asi8, return_inverse=True)
        minute = (local.hour * 60 + local.minute).to_numpy()
        key = session * 1440 + minute
        lookup = pd.Series(np.arange(len(index)), index=key)
        e = np.maximum(entry, 0)
        x = lookup.reindex((session[e] + 1) * 1440 + minute[e]).fillna(-1).to_numpy(int)
    return np.where((entry >= 0) & (x >= 0) & (x < len(index)), x, -1)


def market_events(stories: pd.DataFrame, opens: pd.DataFrame) -> pd.DataFrame:
    """One event per stock and entry bar from timed stories with a tone: symbol, entry,
    direction (sign of the mean tone; 0 dropped), inside (its first story fell inside the
    stock's session)."""
    st = stories[stories["timed"].to_numpy(bool) & np.isfinite(stories["tone"].to_numpy(float))]
    st = st[st["time"] < pd.Timestamp(HOLDOUT_START, tz="UTC")].sort_values("time")
    st = st.assign(entry=entry_rows(opens, st["symbol"].to_numpy(), st["time"]),
                   inside=in_session(st))
    ev = (st[st["entry"] >= 0].groupby(["symbol", "entry"], as_index=False)
          .agg(tone=("tone", "mean"), inside=("inside", "first")))
    ev["direction"] = np.sign(ev["tone"])
    return ev[ev["direction"] != 0].drop(columns="tone").reset_index(drop=True)


# --- Study ---------------------------------------------------------------------------------------

def study_part(opens: pd.DataFrame, index_open: Optional[pd.Series], events: pd.DataFrame,
               exit_: np.ndarray) -> dict:
    """Directed abnormal returns of one market's events from entry to ``exit_`` (panel rows),
    in the form ``news_events.combine`` takes."""
    keep = exit_ >= 0
    ev, x = events[keep], exit_[keep]
    if ev.empty:
        return {"n": 0, "n_in": 0, "car": np.array([]), "scar": np.array([]), "r": 0.0}
    log_o = np.log(opens.to_numpy(float))
    cols = {s: i for i, s in enumerate(opens.columns)}
    si, e = ev["symbol"].map(cols).to_numpy(int), ev["entry"].to_numpy(int)
    lr = np.vstack([log_o[1:] - log_o[:-1], np.full((1, log_o.shape[1]), np.nan)])
    span = log_o[x] - log_o[e]  # every stock's return over each event's span
    if index_open is not None:
        log_i = np.log(index_open.to_numpy(float))
        bench1 = np.append(log_i[1:] - log_i[:-1], np.nan)[:, None]
        bench = log_i[x] - log_i[e]
    else:  # the mean of the market's other stocks
        bench1 = _leave_one_out_mean(lr)
        bench = _leave_one_out_mean(span)[np.arange(len(si)), si]
    ar1 = lr - bench1
    car = span[np.arange(len(si)), si] - bench
    s2 = _fit_before(ar1, None, e, si, ESTIMATION_BARS, MIN_ESTIMATION_BARS)[2]
    scar = car / np.sqrt(s2 * (x - e))
    ok = np.isfinite(scar)
    r = 0.0
    if ok.sum() >= 2:
        corr = _residual_correlation(pd.DataFrame(ar1), None)
        width = max(int(np.median(x[ok] - e[ok])), 1)
        r = max(_mean_pair_correlation(si[ok], e[ok], width, corr, len(opens)), 0.0)
    d = ev["direction"].to_numpy(float)[ok]
    return {"n": int(ok.sum()), "n_in": int(ev["inside"].to_numpy(bool)[ok].sum()),
            "car": car[ok] * d, "scar": scar[ok] * d, "r": r}


def _leave_one_out_mean(values: np.ndarray) -> np.ndarray:
    """Each cell's row mean over the other finite cells (NaN when there are none)."""
    ok = np.isfinite(values)
    total = np.where(ok, values, 0.0).sum(axis=1, keepdims=True)
    count = ok.sum(axis=1, keepdims=True)
    with np.errstate(invalid="ignore", divide="ignore"):
        return (total - np.where(ok, values, 0.0)) / (count - ok)


def run(rows: List[Dict[str, str]], stories: pd.DataFrame, panels: Dict[str, tuple]
        ) -> pd.DataFrame:
    """One line per ledger row: events located, events tested, the test, BY and the status.

    ``panels``: market -> (opens, index opens or None) from ``build_panel`` / ``index_opens``.
    Status: `cleared gate 2` (corrected t >= ``GATE_T_STAT`` and a BY find), `failed`, or
    `failed` with "too few events" under ``MIN_EVENTS`` events tested.
    """
    out = []
    for r in rows:
        mine = stories[kind_mask(stories, r["signal"])]
        parts, located = [], 0
        for market, (opens, index_open) in panels.items():
            ev = market_events(mine[mine["market"] == market], opens)
            located += len(ev)
            x = exit_rows(opens.index, MARKETS[market][1], ev["entry"].to_numpy(), r["horizon"])
            parts.append(study_part(opens, index_open, ev, x))
        line = {"ledger_id": r["id"], "signal": r["signal"], "variant": r["variant"],
                "horizon": r["horizon"], "events": located, **combine(parts),
                "status": "", "note": ""}
        line["n_in"] = sum(p["n_in"] for p in parts)
        line["n_out"] = line["n"] - line["n_in"]
        if line["n"] < MIN_EVENTS:
            line.update(status="failed", note=f"too few events ({line['n']} of {located})")
        out.append(line)
    table = pd.DataFrame(out)
    tested = (table["status"] == "") & table["p"].notna()
    table["by_pass"] = False
    table.loc[tested, "by_pass"] = benjamini_yekutieli(table.loc[tested, "p"].to_numpy(),
                                                       GATE_FALSE_FINDS)
    cleared = table["by_pass"] & (table["t_kp"] >= GATE_T_STAT)
    table.loc[tested, "status"] = np.where(cleared[tested], "cleared gate 2", "failed")
    table.loc[table["status"] == "cleared gate 2", "note"] = CLEARED
    table.loc[table["status"] == "", ["status", "note"]] = ["failed", "no test"]
    return table


# --- Ledger and board counts ---------------------------------------------------------------------

def hourly_rows(ledger_rows: List[Dict[str, str]], rerun: bool = False) -> List[Dict[str, str]]:
    return [r for r in ledger_rows if r["signal"] in STOCK_NEWS_SIGNALS
            and r["variant"] == VARIANT
            and (r["status"] == "planned" or (rerun and r["status"] in ("running", "failed")))]


def plan_rows(path: Path = LEDGER_PATH, **kwargs) -> List[str]:
    """Add the 6 `planned` rows (three kinds, two horizons) not yet in the ledger."""
    have = {(r["signal"], r["variant"], r["horizon"]) for r in ledger.read_rows(path)}
    return [ledger.append_planned(kind, FAMILY, VARIANT, horizon, "watchlist", reason=REASON,
                                  asked_by=ASKED_BY, path=path, **kwargs)
            for kind in STOCK_NEWS_SIGNALS for horizon in HOURLY_HORIZONS
            if (kind, VARIANT, horizon) not in have]


def in_session(stories: pd.DataFrame) -> np.ndarray:
    """Whether each story falls inside its market's regular hours on a weekday (holidays are
    not checked: a share for the board, not a test input)."""
    inside = np.zeros(len(stories), bool)
    for market, (_, tz, hours) in MARKETS.items():
        m = (stories["market"] == market).to_numpy()
        local = pd.DatetimeIndex(stories["time"][m]).tz_convert(tz)
        hhmm = local.strftime("%H:%M")
        ok = np.zeros(m.sum(), bool)
        for lo, hi in hours:
            ok |= (hhmm >= lo) & (hhmm < hi)
        inside[m] = ok & (local.day_of_week < 5)
    return inside


def board_counts(stories: pd.DataFrame, panels: Dict[str, tuple]) -> List[str]:
    """Lines for the board file, with no symbols: per kind and market the events located,
    the untimed share, the in-session share, the event dates, and times by source."""
    lines = []
    kinds = np.zeros(len(stories), bool)
    for kind in STOCK_NEWS_SIGNALS:
        kinds |= kind_mask(stories, kind)
    st = stories[kinds]
    items = st.drop_duplicates("item_id")
    lines.append(f"stories of the three kinds: {len(items)}; no time of day: "
                 f"{(~items['timed']).mean():.1%}")
    timed = st[st["timed"].to_numpy(bool)]
    lines.append(f"story-stock pairs with a time: {len(timed)}; inside the session: "
                 f"{in_session(timed).mean():.1%}")
    first, last = [], []
    for kind in STOCK_NEWS_SIGNALS:
        mine = st[kind_mask(st, kind)]
        for market, (opens, index_open) in panels.items():
            ev = market_events(mine[mine["market"] == market], opens)
            n1 = (exit_rows(opens.index, MARKETS[market][1], ev["entry"].to_numpy(), "1h") >= 0)
            nd = (exit_rows(opens.index, MARKETS[market][1], ev["entry"].to_numpy(), "1d") >= 0)
            when = opens.index[ev["entry"].to_numpy()] if len(ev) else []
            if len(ev):
                first.append(when.min())
                last.append(when.max())
            bench = "index" if index_open is not None else "mean of the other stocks"
            lines.append(f"{kind} {market}: {len(ev)} events with an entry bar; with a 1h exit "
                         f"{int(n1.sum())}, with a 1d exit {int(nd.sum())}; benchmark: {bench}")
    if first:
        lines.append(f"entry bars from {min(first):%Y-%m-%d} to {max(last):%Y-%m-%d}")
    for source, g in timed.drop_duplicates("item_id").groupby("source"):
        hour = g["time"].dt.hour
        top = hour.value_counts(normalize=True)
        on_hour = ((g["time"].dt.minute == 0) & (g["time"].dt.second == 0)).mean()
        flag = "; suspect: times bunch on one hour" if max(top.iloc[0], on_hour) >= 0.5 else ""
        lines.append(f"source {source}: {len(g)} timed stories; top UTC hour {top.index[0]:02d} "
                     f"holds {top.iloc[0]:.0%}; exactly on the hour {on_hour:.0%}{flag}")
    return lines


# --- Inputs and command line ---------------------------------------------------------------------

def _inputs(root: Path, start: Optional[str] = None, end: Optional[str] = None):
    price_store.STORE_ROOT = root / "cache" / "store"
    db = root / "cache" / "news" / "news.db"
    conn = sqlite3.connect(f"file:{db.as_posix()}?mode=ro", uri=True)
    try:
        stories = load_stories(conn)
    finally:
        conn.close()
    if start or end:
        lo = pd.Timestamp(start or "1900-01-01", tz="UTC")
        hi = pd.Timestamp(end or HOLDOUT_START, tz="UTC")
        stories = stories[(stories["time"] >= lo) & (stories["time"] < hi)]
    watch = [w for w in load_watchlist(include_holdings=False) if w.market in MARKETS]
    panels = {}
    for market in MARKETS:
        opens = build_panel([w.symbol for w in watch if w.market == market], market)
        panels[market] = (opens, index_opens(market, opens))
    return stories, panels


def write_result(table: pd.DataFrame, out_dir: Path, header: List[str]) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    table.to_csv(out_dir / "results.csv", index=False)
    lines = ["# Hourly news event study, round 6 (Task 1.3)", "", *header, "",
             "| Ledger | Signal | Horizon | Events | Tested | Tested, story in session | "
             "Tested, story outside | Mean abnormal return | t (BMP) | r | "
             "Corrected t | p (one-sided) | BY | Status |",
             "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for r in table.itertuples(index=False):
        status = r.status + (f" ({r.note})" if r.note else "")
        lines.append(f"| {r.ledger_id} | {r.signal} | {r.horizon} | {r.events} | {r.n} | "
                     f"{r.n_in} | {r.n_out} | "
                     f"{r.mean_car:.5f} | {r.t_bmp:.2f} | {r.r:.3f} | {r.t_kp:.2f} | {r.p:.4f} | "
                     f"{'yes' if r.by_pass else ''} | {status} |")
    path = out_dir / "result.md"
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m stock_advisor.bench.news_hourly")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("plan", help="print the board counts and add the 6 planned ledger rows")
    p.add_argument("--dry", action="store_true", help="print the counts only")
    r = sub.add_parser("run", help="run the hourly event study and write result.md")
    r.add_argument("--out", required=True, help="output folder (the job's HKQ_RUN_DIR)")
    r.add_argument("--start", help="first story date (dry run)")
    r.add_argument("--end", help="end date of the stories, exclusive")
    r.add_argument("--rerun", action="store_true",
                   help="re-test the rows that already hold a result (a bug-fix rerun)")
    args = ap.parse_args(argv)

    t0 = time.time()
    stories, panels = _inputs(data_root(), getattr(args, "start", None),
                              getattr(args, "end", None))
    print(f"inputs: {len(stories)} story-stock pairs; panels "
          + ", ".join(f"{m} {len(o)} bars x {o.shape[1]} stocks" for m, (o, _) in panels.items())
          + f" ({time.time() - t0:.0f} s)", flush=True)
    if args.cmd == "plan":
        print("\n".join(board_counts(stories, panels)))
        if not args.dry:
            added = plan_rows()
            print(f"ledger: {len(added)} rows added" + (f" ({added[0]} to {added[-1]})"
                                                         if added else ""))
        return 0
    table = run(hourly_rows(ledger.read_rows(), args.rerun), stories, panels)
    bench = "; ".join(f"{m}: {'index' if i is not None else 'mean of the other stocks'}"
                      for m, (_, i) in panels.items())
    header = [
        f"Run {pd.Timestamp.now(tz='UTC'):%Y-%m-%d %H:%M} UTC; stories {args.start or 'all'} to "
        f"{args.end or HOLDOUT_START}; store {'STOCK_DATA_ROOT' if os.environ.get('STOCK_DATA_ROOT') else 'checkout data'}.",
        f"Hourly bars (US: Alpaca, Hong Kong: Futu) before {HOLDOUT_START} only (hold-out "
        "closed). Entry: the first bar of the stock's session opening at least 15 minutes after "
        "the story; 1h exits at the next bar's open, 1d at the open one session later at the same "
        "time. Stories with no time of day, or stamped exactly on the hour (a date stamp), are "
        "left out. An event counts as in session when its first story fell inside the stock's "
        "regular hours.",
        f"Abnormal return: the stock's minus its market's over the same span ({bench}). One "
        "event per stock and entry bar, direction by the sign of the stories' mean tone; "
        f"one-sided, Kolari-Pynnönen corrected; Benjamini-Yekutieli at {GATE_FALSE_FINDS:.0%} "
        f"across these rows; pass at corrected t >= {GATE_T_STAT}.",
        "The watchlist holds today's index members only, which flatters the past. The labels "
        "were made in 2026 (hindsight rule of round 3).",
    ]
    path = write_result(table, Path(args.out), header)
    print(table["status"].value_counts().to_string(), flush=True)
    print(f"wrote {path} ({time.time() - t0:.0f} s)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
