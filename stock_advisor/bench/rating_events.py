"""Analyst rating event study: the drift after upgrades and downgrades of US stocks (round 22,
Task 1.2 of `docs/plans/2026-12-08-round-22.md`).

Signal `analyst_rating_change`, family `analyst`, four ledger rows: variants `upgrade` and
`downgrade`, horizons 5d and 20d. The idea (Womack 1996): a stock keeps drifting for weeks in the
direction of an analyst's rating change. The stored stamps (`analyst_ratings.py`) carry no sure
meaning (client note, wire or Yahoo's provider), so the test starts the session after the
stamp's date: it measures the drift, not the first-day jump.

Rules, fixed before any run (the plan's "Rules of this round"):
- Events: rows of the rating store with action `up` or `down` (keep, repeat and start rows are no
  events), stamp before 2024-12-01 and US calendar date from 2016-01-01 to 2024-11-30. A stamp
  with a time of day is UTC and is read as its New York date; a date-only stamp keeps its date.
- One stock on one date is one event: all up is one upgrade, all down is one downgrade; up and
  down on one date is left out and counted (under both variants).
- Entry at the open of the first US session strictly after that date (also for a stamp before
  the open); the return runs open to open over 5 or 20 sessions.
- Abnormal return (log): the stock's return minus the mean return over the same span of the
  other US watchlist stocks whose opens exist at both ends.
- Scale: the standard deviation of the stock's daily open-to-open abnormal returns (stock minus
  the mean of all US watchlist stocks that session) over up to 250 sessions before the stamp's
  date, times the square root of the horizon. At least 60 such returns are needed.
- Left out and counted, in this order: mixed up and down on one date; no bars for the stock;
  the horizon reaches past the last session before the hold-out; a missing bar in the horizon;
  fewer than 60 returns before; a one-day move (open to open, or close to close) beyond 40% in
  the estimation window or the horizon.
- Test: Boehmer-Musumeci-Poulsen t of the standardised CARs times the Kolari-Pynnönen factor
  (the bench's `event_study` helpers, as `index_events.py` uses them), so events of many stocks
  on one day are corrected for. One-sided: upgrades up, downgrades down. Benjamini-Yekutieli at
  5% across the job's four rows; under 100 events tested fails "too few events".
- This round stops at gate 2: a row that clears it is `failed` at gate 3 with the note
  ``CLEARED``; the bench has no event version of gates 3 to 5 yet.
- In-sample only: no bar and no stamp from 2024-12-01 on is read (`HOLDOUT_START`).

    python -m stock_advisor.bench.rating_events plan     # add the four planned ledger rows
    python -m stock_advisor.bench.rating_events count    # events per row and why left out
    python -m stock_advisor.bench.rating_events run --out DIR [--end 2019-12-31]
"""

from __future__ import annotations

import argparse
import os
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional

import numpy as np
import pandas as pd
from scipy import stats as sps

from . import ledger
from .analyst_ratings import STORE_NAME
from .config import GATE_FALSE_FINDS, GATE_T_STAT, HOLDOUT_START, LEDGER_PATH
from .event_study import (
    _mean_pair_correlation,
    _residual_correlation,
    bmp_t,
    kolari_pynnonen_factor,
)
from .stats import benjamini_yekutieli

SIGNAL = "analyst_rating_change"
FAMILY = "analyst"
UNIVERSE = "watchlist US"
ASKED_BY = "plan 2026-12-08 round 22, Task 1.2"
FIRST, LAST = "2016-01-01", "2024-11-30"  # US calendar dates of the events tested
HORIZONS = {"5d": 5, "20d": 20}
ESTIMATION = 250
MIN_ESTIMATION = 60
MAX_DAILY_MOVE = 0.40
MIN_EVENTS = 100
CLEARED = "cleared gate 2; gates 3 to 5 not built for rating events"
US_TZ = "America/New_York"

REASONS = {
    "upgrade": ("a stock keeps rising for weeks after analysts upgrade it (Womack 1996, as read in "
                "`docs/research/2026-12-08-new-data-candidates.md`); the test starts the day after "
                "the stamp, since the stamp's meaning is doubtful"),
    "downgrade": ("a stock keeps falling for months after a downgrade (the same source); the "
                  "larger and longer of the two effects"),
}
ACTION = {"upgrade": "up", "downgrade": "down"}
DIRECTION = {"upgrade": 1, "downgrade": -1}  # the one-sided test's fixed direction

# Reasons an event is left out, in the order they are checked.
MIXED = "up and down on one date"
NO_BARS = "no bars"
HOLDOUT = "horizon reaches the hold-out"
MISSING = "a bar missing in the horizon"
SHORT = "fewer than 60 sessions before"
SPIKE = "one-day move beyond 40%"
TESTED = "tested"
REASON_ORDER = [MIXED, NO_BARS, HOLDOUT, MISSING, SHORT, SPIKE]


@dataclass
class Inputs:
    """Everything the study reads, all before ``HOLDOUT_START``."""
    sessions: pd.DatetimeIndex  # US sessions
    open_: pd.DataFrame  # session x symbol, US watchlist stocks
    close: pd.DataFrame
    ratings: pd.DataFrame  # store rows with a stamp before HOLDOUT_START


def prepare(bars: pd.DataFrame, ratings: pd.DataFrame, symbols: List[str]) -> Inputs:
    """Cut bars and stamps at ``HOLDOUT_START`` and lay the bars out by session and symbol.

    ``bars``: long table (symbol, date, open, close), such as the bench table; only ``symbols``
    are kept. ``ratings``: the rating store (`analyst_ratings.py` columns).
    """
    cut = pd.Timestamp(HOLDOUT_START)
    day = pd.to_datetime(bars["date"])
    bars = bars[(day < cut) & bars["symbol"].isin(symbols)]
    sessions = pd.DatetimeIndex(sorted(pd.to_datetime(bars["date"]).unique()))
    cols = sorted(set(symbols))

    def wide(field: str) -> pd.DataFrame:
        w = bars.pivot_table(index="date", columns="symbol", values=field, aggfunc="first")
        w.index = pd.to_datetime(w.index)
        w = w.reindex(index=sessions, columns=cols).astype(float)
        return w.where(w > 0)

    ratings = ratings[ratings["stamp"].astype(str).str[:10] < HOLDOUT_START]
    return Inputs(sessions, wide("open"), wide("close"), ratings.reset_index(drop=True))


def us_date(stamp: str, has_time: bool) -> str:
    """The stamp's US calendar date: a UTC time of day is read in New York; a date-only stamp
    (midnight New York stored as midnight, 04:00 or 05:00 UTC) keeps its own date."""
    if not has_time:
        return stamp[:10]
    return pd.Timestamp(stamp, tz="UTC").tz_convert(US_TZ).strftime("%Y-%m-%d")


def events(ratings: pd.DataFrame, first: str = FIRST, last: str = LAST) -> pd.DataFrame:
    """One row per stock and US date with an up or down row in the window: symbol, date and
    kind (``upgrade``, ``downgrade`` or ``mixed``)."""
    r = ratings[ratings["action"].isin(ACTION.values())]
    r = r[r["stamp"].astype(str).str[:10] < HOLDOUT_START]
    dates = [us_date(s, bool(t)) for s, t in zip(r["stamp"].astype(str), r["has_time"])]
    r = r.assign(date=dates)
    r = r[(r["date"] >= first) & (r["date"] <= last)]
    kinds = r.groupby(["symbol", "date"])["action"].agg(lambda a: frozenset(a))
    kind = kinds.map(lambda s: "mixed" if len(s) > 1 else
                     ("upgrade" if "up" in s else "downgrade"))
    out = kind.rename("kind").reset_index()
    out["date"] = pd.to_datetime(out["date"])
    return out.sort_values(["date", "symbol"], ignore_index=True)


def _daily_abnormal(inp: Inputs) -> tuple[pd.DataFrame, pd.Series]:
    """Daily open-to-open log returns minus that session's mean over the US stocks, and the mean."""
    r = np.log(inp.open_).diff()
    m = r.mean(axis=1)
    return r.sub(m, axis=0), m


def _max_move(open_: np.ndarray, close: np.ndarray) -> float:
    """Largest absolute one-day simple move, open to open or close to close (NaN-safe)."""
    with np.errstate(invalid="ignore", divide="ignore"):
        moves = np.concatenate([open_[1:] / open_[:-1] - 1, close[1:] / close[:-1] - 1])
    moves = moves[np.isfinite(moves)]
    return float(np.abs(moves).max()) if len(moves) else 0.0


def study(inp: Inputs, variant: str, horizon: str, first: str = FIRST, last: str = LAST,
          m: Optional[pd.Series] = None) -> pd.DataFrame:
    """One row per event of the variant (mixed dates included, left out): date, symbol, outcome
    (``TESTED`` or the reason it was left out), entry bar, car, sd, scar."""
    h = HORIZONS[horizon]
    sessions, n = inp.sessions, len(inp.sessions)
    if m is None:
        _, m = _daily_abnormal(inp)
    m_v = m.to_numpy(float)
    cols = {c: i for i, c in enumerate(inp.open_.columns)}
    op, cl = inp.open_.to_numpy(float), inp.close.to_numpy(float)
    ev_all = events(inp.ratings, first, last)
    ev_all = ev_all[ev_all["kind"].isin([variant, "mixed"])]
    rows = []
    for ev in ev_all.itertuples(index=False):
        row = {"date": ev.date, "symbol": ev.symbol, "outcome": "", "bar": -1,
               "car": np.nan, "sd": np.nan, "scar": np.nan}
        rows.append(row)
        if ev.kind == "mixed":
            row["outcome"] = MIXED
            continue
        j = cols.get(ev.symbol)
        if j is None or not np.isfinite(op[:, j]).any():
            row["outcome"] = NO_BARS
            continue
        d0 = int(sessions.searchsorted(ev.date))  # first session on or after the stamp's date
        e = int(sessions.searchsorted(ev.date, side="right"))  # entry: first session after it
        row["bar"] = e
        if e + h >= n:
            row["outcome"] = HOLDOUT
            continue
        if not np.isfinite(op[e:e + h + 1, j]).all():
            row["outcome"] = MISSING
            continue
        # Daily abnormal returns before the stamp's date: return at t is open t-1 to open t.
        lo = max(d0 - ESTIMATION, 0)
        t = np.arange(max(lo, 1), d0)
        with np.errstate(invalid="ignore", divide="ignore"):
            ar = np.log(op[t, j] / op[t - 1, j]) - m_v[t]
        ar = ar[np.isfinite(ar)]
        if len(ar) < MIN_ESTIMATION:
            row["outcome"] = SHORT
            continue
        move = max(_max_move(op[lo:d0, j], cl[lo:d0, j]),
                   _max_move(op[e:e + h + 1, j], cl[e:e + h + 1, j]))
        if move > MAX_DAILY_MOVE:
            row["outcome"] = SPIKE
            continue
        peers = np.ones(op.shape[1], bool)
        peers[j] = False
        with np.errstate(invalid="ignore", divide="ignore"):
            peer_r = np.log(op[e + h, peers] / op[e, peers])
        car = np.log(op[e + h, j] / op[e, j]) - np.nanmean(peer_r)
        sd = ar.std(ddof=1) * np.sqrt(h)
        row.update(outcome=TESTED, car=car, sd=sd, scar=car / sd)
    return pd.DataFrame(rows, columns=["date", "symbol", "outcome", "bar", "car", "sd", "scar"])


def score_events(inp: Inputs, ev: pd.DataFrame, variant: str, horizon: str,
                 abnormal: Optional[pd.DataFrame] = None) -> dict:
    """BMP t, the Kolari-Pynnönen correction and the one-sided p in the variant's direction."""
    h = HORIZONS[horizon]
    done = ev[ev["outcome"] == TESTED]
    n = len(done)
    t = bmp_t(done["scar"])
    r = 0.0
    if n >= 2:
        if abnormal is None:
            abnormal, _ = _daily_abnormal(inp)
        syms = sorted(set(done["symbol"]))
        corr = _residual_correlation(abnormal[syms].reset_index(drop=True), None)
        idx = done["symbol"].map({s: i for i, s in enumerate(syms)}).to_numpy(int)
        r = max(_mean_pair_correlation(idx, done["bar"].to_numpy(int), h, corr,
                                       len(inp.sessions)), 0.0)
    t_kp = t * kolari_pynnonen_factor(r, n) if n >= 2 else float("nan")
    p = float(sps.norm.sf(DIRECTION[variant] * t_kp)) if np.isfinite(t_kp) else float("nan")
    return {"n": n, "mean_car": float(done["car"].mean()) if n else float("nan"),
            "t_bmp": t, "r": r, "t_kp": t_kp, "p": p}


def counts(ev: pd.DataFrame) -> Dict[str, int]:
    """Events in the window, events tested and each reason left out (zeros kept)."""
    c = Counter(ev["outcome"])
    return {"events": len(ev), TESTED: c.get(TESTED, 0), **{k: c.get(k, 0) for k in REASON_ORDER}}


def run(inp: Inputs, rows: List[Dict[str, str]], first: str = FIRST, last: str = LAST
        ) -> pd.DataFrame:
    """One line per ledger row (signal, variant, horizon): counts, the test, status and gate."""
    abnormal, m = _daily_abnormal(inp)
    out = []
    for r in rows:
        ev = study(inp, r["variant"], r["horizon"], first, last, m)
        line = {"ledger_id": r["id"], "variant": r["variant"], "horizon": r["horizon"],
                **counts(ev), **score_events(inp, ev, r["variant"], r["horizon"], abnormal),
                "status": "", "gate": 2, "note": ""}
        if line["n"] < MIN_EVENTS:
            line.update(status="failed", note=f"too few events ({line['n']} tested)")
        out.append(line)
    table = pd.DataFrame(out)
    # The false-find cap counts every row with a test, floor or not ("across the job's four
    # rows"); a row under the event floor still fails on the floor.
    has_p = table["p"].notna()
    tested = (table["status"] == "") & has_p
    table["by_pass"] = False
    if has_p.any():
        table.loc[has_p, "by_pass"] = benjamini_yekutieli(table.loc[has_p, "p"].to_numpy(),
                                                          GATE_FALSE_FINDS)
    signed_t = table["t_kp"] * table["variant"].map(DIRECTION)
    cleared = tested & table["by_pass"] & (signed_t >= GATE_T_STAT)
    # This round stops at gate 2: a row that clears it is failed at gate 3 (plan rules).
    table.loc[cleared, ["status", "gate", "note"]] = ["failed", 3, CLEARED]
    table.loc[tested & ~cleared, "status"] = "failed"
    table.loc[table["status"] == "", ["status", "note"]] = ["failed", "no test"]
    return table


def ledger_rows(path: Path = LEDGER_PATH, rerun: bool = False) -> List[Dict[str, str]]:
    return [r for r in ledger.read_rows(path) if r["signal"] == SIGNAL
            and (r["status"] == "planned" or (rerun and r["status"] in ("running", "failed")))]


def plan(path: Path = LEDGER_PATH, **kwargs) -> List[str]:
    """Add the four `planned` rows (those already there are skipped); returns the new ids."""
    have = {(r["signal"], r["variant"], r["horizon"]) for r in ledger.read_rows(path)}
    added = []
    for variant, reason in REASONS.items():
        for horizon in HORIZONS:
            if (SIGNAL, variant, horizon) in have:
                continue
            added.append(ledger.append_planned(SIGNAL, FAMILY, variant, horizon, UNIVERSE,
                                               reason=reason, asked_by=ASKED_BY, path=path,
                                               **kwargs))
    return added


def _fmt(x, digits: int = 3) -> str:
    return "" if pd.isna(x) else f"{x:.{digits}f}"


def write_result(table: pd.DataFrame, out_dir: Path, header: List[str]) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    table.to_csv(out_dir / "results.csv", index=False)
    lines = ["# Analyst rating event study, round 22", "", *header, "",
             "| Ledger | Variant | Horizon | Events | Tested | Mean abnormal return | t (BMP) | r "
             "| Corrected t | p (one-sided) | BY | Status | Gate |",
             "|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for r in table.itertuples(index=False):
        status = r.status + (f" ({r.note})" if r.note else "")
        lines.append(f"| {r.ledger_id} | {r.variant} | {r.horizon} | {r.events} | {r.n} | "
                     f"{_fmt(r.mean_car, 5)} | {_fmt(r.t_bmp, 2)} | {_fmt(r.r, 3)} | "
                     f"{_fmt(r.t_kp, 2)} | {_fmt(r.p, 4)} | {'yes' if r.by_pass else ''} | "
                     f"{status} | {r.gate} |")
    lines += ["", "## Events left out", "", "| Variant | Horizon | " + " | ".join(REASON_ORDER)
              + " |", "|---|---|" + "---|" * len(REASON_ORDER)]
    for r in table.to_dict("records"):
        lines.append(f"| {r['variant']} | {r['horizon']} | "
                     + " | ".join(str(r[k]) for k in REASON_ORDER) + " |")
    path = out_dir / "result.md"
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def us_stocks() -> List[str]:
    """The watchlist's US stocks from `config/watchlist.csv` only (no funds, indices or
    holdings), the list the rating load read."""
    from ..watchlist import load_watchlist

    return [i.symbol for i in load_watchlist(include_holdings=False)
            if i.market == "US" and i.kind == "stock"]


def load_inputs(root: Path) -> Inputs:
    """Bench table bars and the rating store under the data root, cut at ``HOLDOUT_START``."""
    bars = pd.read_parquet(root / "bench" / "table_1d.parquet",
                           columns=["symbol", "market", "date", "open", "close"])
    bars = bars[bars["market"] == "US"]
    ratings = pd.read_parquet(root / "cache" / "analyst_ratings" / STORE_NAME)
    return prepare(bars, ratings, us_stocks())


def _header(first: str, last: str) -> List[str]:
    return [
        f"Run {pd.Timestamp.now(tz='UTC'):%Y-%m-%d %H:%M} UTC; stamp dates {first} to {last} "
        # Names the store without its absolute path: the report is copied into this public repo.
        f"(US calendar); store {'STOCK_DATA_ROOT' if os.environ.get('STOCK_DATA_ROOT') else 'checkout data'}. No bar "
        f"or stamp from {HOLDOUT_START} on is read (hold-out closed).",
        "Entry at the open of the first session after the stamp's date; open-to-open log return "
        "minus the mean of the other US watchlist stocks over the same span. Scale: daily "
        "abnormal returns over up to 250 sessions before the stamp's date.",
        "Caveats: the test starts the day after the stamp (its meaning is doubtful), so the "
        "first-day jump is not measured. Past rows may have been edited or dropped before the "
        "first load (2026-12-08). The watchlist holds today's stocks only, which flatters the "
        "past.",
        f"Pass: corrected t (Kolari-Pynnönen) at least {GATE_T_STAT} in the fixed direction "
        f"(upgrades up, downgrades down), one-sided, and a Benjamini-Yekutieli find at "
        f"{GATE_FALSE_FINDS:.0%} across the rows; under {MIN_EVENTS} events tested fails. A row "
        "that clears gate 2 is recorded failed at gate 3 (gates 3 to 5 not built for rating "
        "events).",
    ]


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m stock_advisor.bench.rating_events")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("plan", help="add the four planned ledger rows")
    c = sub.add_parser("count", help="events per row and why each was left out (no test)")
    c.add_argument("--end", help="last stamp date counted (US calendar)")
    r = sub.add_parser("run", help="run the event study, write result.md and results.csv")
    r.add_argument("--out", required=True, help="output folder (the job's HKQ_RUN_DIR)")
    r.add_argument("--end", help="last stamp date tested, US calendar (dry run on a cut)")
    r.add_argument("--rerun", action="store_true",
                   help="re-test rows that already hold a result (a bug-fix rerun)")
    args = ap.parse_args(argv)

    if args.cmd == "plan":
        added = plan()
        print(f"ledger: {len(added)} rows added" + (f" ({', '.join(added)})" if added else ""))
        return 0
    root = Path(os.environ.get("STOCK_DATA_ROOT") or Path(__file__).resolve().parents[2] / "data")
    inp = load_inputs(root)
    last = min(args.end or LAST, LAST)
    if args.cmd == "count":
        _, m = _daily_abnormal(inp)
        for variant in REASONS:
            for horizon in HORIZONS:
                cnt = counts(study(inp, variant, horizon, FIRST, last, m))
                print(f"{variant} {horizon}: " + "; ".join(f"{k}: {v}" for k, v in cnt.items()))
        return 0
    rows = ledger_rows(rerun=args.rerun)
    if not rows:
        print(f"no planned {SIGNAL} rows in the ledger")
        return 1
    table = run(inp, rows, FIRST, last)
    path = write_result(table, Path(args.out), _header(FIRST, last))
    print(f"wrote {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
