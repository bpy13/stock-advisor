"""Index-change event study: S&P 500 additions and removals after the effective date (round 12,
Task 1.2 of `docs/plans/2026-12-07-round-12.md`).

Signal `index_change`, family `index_change`, four ledger rows: variants `add_post` and
`del_post`, horizons 5d and 20d. The idea: index funds must buy a stock that joins the S&P 500
(and sell one that leaves) whatever it costs; the price may keep moving once that trading ends.
Announcement dates are not available (`docs/research/2026-12-07-index-announcement-dates.md`),
so the test starts after the effective date, the later and weaker part of the move.

Rules, fixed before any run (plan and the stock lead's answer of 2026-12-07):
- Events: each change in the stored change list (`index_changes.load()`) with an effective date
  from 2016-01-04 to 2024-11-29. The changed ticker is matched to its membership spell
  (`members.parquet`), through `earlier_name` for a renamed company.
- Entry at the open of the first session strictly after the effective date; the return runs
  open to open over 5 or 20 sessions.
- Abnormal return (log): the stock's return minus the mean return over the same span of the
  members on the effective date (the event stock excluded) whose opens exist at both ends.
- Scale: the standard deviation of the stock's daily open-to-open abnormal returns (stock minus
  the mean of that session's members) over up to 250 sessions ending before the effective
  date, times the square root of the horizon. At least 60 such returns are needed. The window
  reads the served bars (`universe/served/`, volume-0 bars dropped as the guard does): the
  guard keeps only 30 sessions before a spell, so an addition would never have 60. The horizon
  reads the guarded bars only.
- Left out and counted, in this order: no membership spell; `suspect` in the universe guard;
  no guarded bars; the horizon reaches past the last session before the hold-out; a removal
  with no bar after the effective date (bought out or delisted); a missing bar in the horizon;
  a gap of more than 10 sessions inside the estimation window or between its last bar and the
  effective date (a reused ticker's older bars); fewer than 60 returns in the window; a one-day
  move (open to open, or close to close) beyond 40% in the window or the horizon (spin-offs
  are not adjusted in the stored bars).
- Test: Boehmer-Musumeci-Poulsen t of the standardised CARs, times the Kolari-Pynnönen factor
  with r the mean pairwise correlation of the events' CARs (the bench's `event_study` helpers:
  correlation of the symbols' daily abnormal returns times the share of the window two events
  overlap), so changes bunched on one review date are corrected for. One-sided, both variants
  up. Pass: corrected t >= 3 and a Benjamini-Yekutieli find at 5% across the four rows; under
  100 events tested is `failed`, "too few events".
- In-sample only: no bar from 2024-12-01 on is read (`HOLDOUT_START`).

    python -m stock_advisor.bench.index_events plan     # add the four planned ledger rows
    python -m stock_advisor.bench.index_events count    # events per row and why left out
    python -m stock_advisor.bench.index_events run --out DIR [--end 2020-01-01]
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

from . import index_changes, ledger, universe
from .config import GATE_FALSE_FINDS, GATE_T_STAT, HOLDOUT_START, LEDGER_PATH
from .event_study import (
    _mean_pair_correlation,
    _residual_correlation,
    bmp_t,
    kolari_pynnonen_factor,
)
from .stats import benjamini_yekutieli

SIGNAL = "index_change"
FAMILY = "index_change"
UNIVERSE = "S&P 500 members 2016 to 2024"
ASKED_BY = "plan 2026-12-07 round 12, Task 1.2"
FIRST, LAST = "2016-01-04", "2024-11-29"  # effective dates of the events tested
HORIZONS = {"5d": 5, "20d": 20}
ESTIMATION = 250
MIN_ESTIMATION = 60
MAX_WINDOW_GAP = 10  # sessions without a bar allowed inside the estimation window
MAX_DAILY_MOVE = 0.40
MIN_EVENTS = 100
CLEARED = "cleared gate 2; gates 3 to 5 not built for the index universe"

_SOURCE = ("published source (checked): Greenwood and Sammon, 'The Disappearing Index Effect', "
           "Journal of Finance 80(2), 2025 (NBER w30748): in 2010-2020 the return from the day "
           "before to the day after the effective date was 0.2% for additions and 0.2% for "
           "removals, not significant (Table 2), and the post-change return 'stays near zero' "
           "for both (section 2.4)")
REASONS = {
    "add_post": ("index funds must buy a stock that joins the S&P 500, and it may keep drifting "
                 "up after the day it joins; this tests the later part of the move, after the "
                 "effective date, since announcement dates are not available; " + _SOURCE),
    "del_post": ("index funds must sell a stock that leaves the S&P 500 whatever it is worth, and "
                 "it may recover once that selling ends; only removed names that kept trading "
                 "can be tested, a chosen subset; " + _SOURCE),
}
VARIANT_KIND = {"add_post": "added", "del_post": "removed"}

# Reasons an event is left out, in the order they are checked.
NO_SPELL = "no membership spell"
SUSPECT = "suspect in the universe guard"
NO_BARS = "no guarded bars"
HOLDOUT = "horizon reaches the hold-out"
NO_BARS_AFTER = "no bars after removal (bought out or delisted)"
MISSING = "a bar missing in the horizon"
WINDOW_GAP = "gap of over 10 sessions in the estimation window"
SHORT = "fewer than 60 sessions before"
SPIKE = "one-day move beyond 40%"
TESTED = "tested"
REASON_ORDER = [NO_SPELL, SUSPECT, NO_BARS, HOLDOUT, NO_BARS_AFTER, MISSING, WINDOW_GAP, SHORT,
                SPIKE]


@dataclass
class Inputs:
    """Everything the study reads, all before ``HOLDOUT_START``."""
    sessions: pd.DatetimeIndex
    open_: pd.DataFrame  # guarded bars: session x symbol
    close: pd.DataFrame
    served_open: pd.DataFrame  # served bars (volume-0 dropped), same shape
    served_close: pd.DataFrame
    member: pd.DataFrame  # True where the symbol is a member that session
    spells: pd.DataFrame
    suspect: set
    changes: pd.DataFrame


def prepare(bars: pd.DataFrame, served: Dict[str, pd.DataFrame], spells: pd.DataFrame,
            symbols: pd.DataFrame, changes: pd.DataFrame) -> Inputs:
    """Cut every bar at ``HOLDOUT_START`` and lay the bars out by session and symbol.

    ``bars``: the guarded long table (symbol, date, open, close, ...); ``served``: symbol ->
    bars as served (date index); ``symbols``: the guard's result (symbol, suspect).
    """
    cut = pd.Timestamp(HOLDOUT_START)
    bars = bars[pd.to_datetime(bars["date"]) < cut]
    sessions = pd.DatetimeIndex(sorted(pd.to_datetime(bars["date"]).unique()))
    cols = sorted(set(bars["symbol"]) | set(served))

    def wide(field: str) -> pd.DataFrame:
        w = bars.pivot_table(index="date", columns="symbol", values=field, aggfunc="first")
        w.index = pd.to_datetime(w.index)
        w = w.reindex(index=sessions, columns=cols).astype(float)
        return w.where(w > 0)

    s_open, s_close = {}, {}
    for sym, df in served.items():
        df = df[(df.index < cut) & (df["volume"] != 0)]
        s_open[sym], s_close[sym] = df["open"], df["close"]
    s_open = pd.DataFrame(s_open).reindex(index=sessions, columns=cols).astype(float)
    s_close = pd.DataFrame(s_close).reindex(index=sessions, columns=cols).astype(float)

    member = pd.DataFrame(False, index=sessions, columns=cols)
    for r in spells.itertuples(index=False):
        if r.symbol not in member.columns:
            continue
        a = sessions.searchsorted(pd.Timestamp(r.member_from))
        b = sessions.searchsorted(pd.Timestamp(r.member_until)) if r.member_until else len(sessions)
        member.iloc[a:b, member.columns.get_loc(r.symbol)] = True
    suspect = set(symbols.loc[symbols["suspect"].astype(str).str.lower() == "true", "symbol"])
    return Inputs(sessions, wide("open"), wide("close"), s_open.where(s_open > 0),
                  s_close.where(s_close > 0), member, spells, suspect, changes)


def events(changes: pd.DataFrame, variant: str, first: str = FIRST, last: str = LAST
           ) -> pd.DataFrame:
    """The variant's changes in the window: effective date and ticker, one row each."""
    col = VARIANT_KIND[variant]
    d = changes["effective_date"].astype(str)
    keep = (d >= first) & (d <= last) & (changes[col].astype(str) != "")
    out = pd.DataFrame({"date": pd.to_datetime(d[keep]), "ticker": changes.loc[keep, col]})
    return out.drop_duplicates().sort_values(["date", "ticker"], ignore_index=True)


def spell_symbol(spells: pd.DataFrame, ticker: str, day: pd.Timestamp, variant: str
                 ) -> Optional[str]:
    """The member-table symbol of a changed ticker: its own spell starting (addition) or ending
    (removal) on the day, else a renamed company's spell with that ``earlier_name`` and date,
    else any spell of the ticker; None when the ticker has no spell."""
    edge = "member_from" if variant == "add_post" else "member_until"
    on_day = spells[edge].astype(str) == day.strftime("%Y-%m-%d")
    for match in (spells["symbol"] == ticker, spells["earlier_name"].astype(str) == ticker):
        hit = spells[match & on_day]
        if len(hit):
            return str(hit["symbol"].iloc[0])
    return ticker if (spells["symbol"] == ticker).any() else None


def _daily_abnormal(inp: Inputs) -> tuple[pd.DataFrame, pd.Series]:
    """Daily open-to-open log returns of the guarded bars minus the mean of that session's members,
    and that member mean."""
    r = np.log(inp.open_).diff()
    m = r.where(inp.member).mean(axis=1)
    return r.sub(m, axis=0), m


def _max_move(open_: np.ndarray, close: np.ndarray) -> float:
    """Largest absolute one-day simple move, open to open or close to close (NaN-safe)."""
    with np.errstate(invalid="ignore", divide="ignore"):
        moves = np.concatenate([open_[1:] / open_[:-1] - 1, close[1:] / close[:-1] - 1])
    moves = moves[np.isfinite(moves)]
    return float(np.abs(moves).max()) if len(moves) else 0.0


def study(inp: Inputs, variant: str, horizon: str, first: str = FIRST, last: str = LAST,
          m: Optional[pd.Series] = None) -> pd.DataFrame:
    """One row per event: date, ticker, symbol, outcome (``TESTED`` or the reason it was left
    out), entry bar, car, sd, scar."""
    h = HORIZONS[horizon]
    sessions, n = inp.sessions, len(inp.sessions)
    if m is None:
        _, m = _daily_abnormal(inp)
    m_v = m.to_numpy(float)
    cols = {c: i for i, c in enumerate(inp.open_.columns)}
    op, cl = inp.open_.to_numpy(float), inp.close.to_numpy(float)
    s_op, s_cl = inp.served_open.to_numpy(float), inp.served_close.to_numpy(float)
    member = inp.member.to_numpy(bool)
    rows = []
    for ev in events(inp.changes, variant, first, last).itertuples(index=False):
        row = {"date": ev.date, "ticker": ev.ticker, "symbol": None, "outcome": "", "bar": -1,
               "car": np.nan, "sd": np.nan, "scar": np.nan}
        rows.append(row)
        sym = spell_symbol(inp.spells, ev.ticker, ev.date, variant)
        row["symbol"] = sym
        if sym is None:
            row["outcome"] = NO_SPELL
            continue
        if sym in inp.suspect:
            row["outcome"] = SUSPECT
            continue
        j = cols.get(sym)
        if j is None or not np.isfinite(op[:, j]).any():
            row["outcome"] = NO_BARS
            continue
        eff = int(sessions.searchsorted(ev.date))  # first session on or after the effective date
        e = int(sessions.searchsorted(ev.date, side="right"))  # entry: first session after it
        row["bar"] = e
        if e + h >= n:
            row["outcome"] = HOLDOUT
            continue
        # Only the horizon counts: a later company reusing the ticker must not look like trading.
        if variant == "del_post" and not np.isfinite(op[e:e + h + 1, j]).any():
            row["outcome"] = NO_BARS_AFTER
            continue
        if not np.isfinite(op[e:e + h + 1, j]).all():
            row["outcome"] = MISSING
            continue
        lo = max(eff - ESTIMATION, 0)
        have = np.flatnonzero(np.isfinite(s_op[lo:eff, j])) + lo
        if len(have) == 0 or (eff - 1 - have[-1]) > MAX_WINDOW_GAP or (
                len(have) > 1 and np.diff(have).max() - 1 > MAX_WINDOW_GAP):
            row["outcome"] = WINDOW_GAP if len(have) else SHORT
            continue
        # Daily abnormal returns ending before the effective date: return at t is open t-1 to t.
        t = np.arange(max(lo, 1), eff)
        ar = np.log(s_op[t, j] / s_op[t - 1, j]) - m_v[t]
        ar = ar[np.isfinite(ar)]
        if len(ar) < MIN_ESTIMATION:
            row["outcome"] = SHORT
            continue
        move = max(_max_move(s_op[lo:eff, j], s_cl[lo:eff, j]),
                   _max_move(op[e:e + h + 1, j], cl[e:e + h + 1, j]))
        if move > MAX_DAILY_MOVE:
            row["outcome"] = SPIKE
            continue
        peers = member[eff].copy() if eff < n else np.zeros(len(cols), bool)
        peers[j] = False
        with np.errstate(invalid="ignore", divide="ignore"):
            peer_r = np.log(op[e + h, peers] / op[e, peers])
        car = np.log(op[e + h, j] / op[e, j]) - np.nanmean(peer_r)
        sd = ar.std(ddof=1) * np.sqrt(h)
        row.update(outcome=TESTED, car=car, sd=sd, scar=car / sd)
    out = pd.DataFrame(rows, columns=["date", "ticker", "symbol", "outcome", "bar", "car", "sd",
                                      "scar"])
    return out


def score_events(inp: Inputs, ev: pd.DataFrame, horizon: str,
                abnormal: Optional[pd.DataFrame] = None) -> dict:
    """BMP t, the Kolari-Pynnönen correction and the one-sided p of the tested events."""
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
    p = float(sps.norm.sf(t_kp)) if np.isfinite(t_kp) else float("nan")
    return {"n": n, "mean_car": float(done["car"].mean()) if n else float("nan"),
            "t_bmp": t, "r": r, "t_kp": t_kp, "p": p}


def counts(ev: pd.DataFrame) -> Dict[str, int]:
    """Events in the window, events tested and each reason left out (zeros kept)."""
    c = Counter(ev["outcome"])
    return {"events": len(ev), TESTED: c.get(TESTED, 0), **{k: c.get(k, 0) for k in REASON_ORDER}}


def run(inp: Inputs, rows: List[Dict[str, str]], first: str = FIRST, last: str = LAST
        ) -> pd.DataFrame:
    """One line per ledger row (signal, variant, horizon): counts, the test and the status."""
    abnormal, m = _daily_abnormal(inp)
    out = []
    for r in rows:
        ev = study(inp, r["variant"], r["horizon"], first, last, m)
        line = {"ledger_id": r["id"], "variant": r["variant"], "horizon": r["horizon"],
                **counts(ev), **score_events(inp, ev, r["horizon"], abnormal),
                "status": "", "note": ""}
        if line["n"] < MIN_EVENTS:
            line.update(status="failed", note=f"too few events ({line['n']} tested)")
        out.append(line)
    table = pd.DataFrame(out)
    # The false-find cap counts every row with a test, floor or not (plan: "across the job's
    # four rows"); a row under the event floor still fails on the floor.
    has_p = table["p"].notna()
    tested = (table["status"] == "") & has_p
    table["by_pass"] = False
    if has_p.any():
        table.loc[has_p, "by_pass"] = benjamini_yekutieli(table.loc[has_p, "p"].to_numpy(),
                                                          GATE_FALSE_FINDS)
    cleared = tested & table["by_pass"] & (table["t_kp"] >= GATE_T_STAT)
    table.loc[cleared, "status"] = "cleared gate 2"
    table.loc[cleared, "note"] = CLEARED
    table.loc[tested & ~cleared, "status"] = "failed"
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
    lines = ["# Index-change event study, round 12", "", *header, "",
             "| Ledger | Variant | Horizon | Events | Tested | Mean abnormal return | t (BMP) | r "
             "| Corrected t | p (one-sided) | BY | Status |",
             "|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for r in table.itertuples(index=False):
        status = r.status + (f" ({r.note})" if r.note else "")
        lines.append(f"| {r.ledger_id} | {r.variant} | {r.horizon} | {r.events} | {r.n} | "
                     f"{_fmt(r.mean_car, 5)} | {_fmt(r.t_bmp, 2)} | {_fmt(r.r, 3)} | "
                     f"{_fmt(r.t_kp, 2)} | {_fmt(r.p, 4)} | {'yes' if r.by_pass else ''} | "
                     f"{status} |")
    lines += ["", "## Events left out", "", "| Variant | Horizon | " + " | ".join(REASON_ORDER)
              + " |", "|---|---|" + "---|" * len(REASON_ORDER)]
    for r in table.to_dict("records"):
        lines.append(f"| {r['variant']} | {r['horizon']} | "
                     + " | ".join(str(r[k]) for k in REASON_ORDER) + " |")
    path = out_dir / "result.md"
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def load_inputs(store: Path = universe.STORE_DIR,
                members: Path = index_changes.MEMBERS_PATH,
                changes: Path = index_changes.STORE_PATH) -> Inputs:
    return prepare(pd.read_parquet(store / "bars.parquet"), universe.read_served(store),
                   index_changes.load_members(members),
                   pd.read_csv(store / "symbols.csv"), index_changes.load(changes))


def _header(first: str, last: str) -> List[str]:
    return [
        f"Run {pd.Timestamp.now(tz='UTC'):%Y-%m-%d %H:%M} UTC; effective dates {first} to {last}; "
        f"store {'STOCK_DATA_ROOT' if os.environ.get('STOCK_DATA_ROOT') else 'checkout data'}. No bar from "
        f"{HOLDOUT_START} on is read (hold-out closed).",
        "Entry at the open of the first session after the effective date; open-to-open log "
        "return minus the mean of the members on the effective date over the same span. Scale: "
        "daily abnormal returns over up to 250 sessions before the effective date, from the "
        "served bars (the guard keeps only 30 sessions before a spell).",
        "Caveats: the test starts at the effective date, not the announcement (about 5 trading "
        "days earlier, where most of the move falls). Removals cover only names that kept "
        "trading after removal, a chosen subset; bought-out names are counted under 'no bars "
        "after removal'.",
        f"Pass: corrected t (Kolari-Pynnönen) >= {GATE_T_STAT}, one-sided (both variants up), "
        f"and a Benjamini-Yekutieli find at {GATE_FALSE_FINDS:.0%} across the rows; under "
        f"{MIN_EVENTS} events tested fails.",
    ]


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m stock_advisor.bench.index_events")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("plan", help="add the four planned ledger rows")
    sub.add_parser("count", help="events per row and why each was left out (no returns)")
    r = sub.add_parser("run", help="run the event study, write result.md and results.csv")
    r.add_argument("--out", required=True, help="output folder (the job's HKQ_RUN_DIR)")
    r.add_argument("--end", help="last effective date tested (dry run on a cut)")
    r.add_argument("--rerun", action="store_true",
                   help="re-test rows that already hold a result (a bug-fix rerun)")
    args = ap.parse_args(argv)

    if args.cmd == "plan":
        added = plan()
        print(f"ledger: {len(added)} rows added" + (f" ({', '.join(added)})" if added else ""))
        return 0
    root = Path(os.environ["STOCK_DATA_ROOT"]) if os.environ.get("STOCK_DATA_ROOT") else None
    inp = load_inputs() if root is None else load_inputs(
        root / "cache" / "universe", root / "cache" / "index_changes" / "members.parquet",
        root / "cache" / "index_changes" / "sp500_changes.csv")
    if args.cmd == "count":
        _, m = _daily_abnormal(inp)
        for variant in REASONS:
            for horizon in HORIZONS:
                c = counts(study(inp, variant, horizon, m=m))
                print(f"{variant} {horizon}: " + "; ".join(f"{k}: {v}" for k, v in c.items()))
        return 0
    last = args.end or LAST
    rows = ledger_rows(rerun=args.rerun)
    if not rows:
        print("no planned index_change rows in the ledger")
        return 1
    table = run(inp, rows, FIRST, last)
    path = write_result(table, Path(args.out), _header(FIRST, last))
    print(f"wrote {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
