"""How much did survivors flatter the price rankers (round 11, Task 2.1).

Every bench test so far ranked today's watchlist, which holds only stocks that survived. This
study ranks the S&P 500 as it stood on each session from 2016-01-04 (Task 1.1's spells,
Task 1.2's guarded bars) two ways:

- side A, members on the date: each session ranks the stocks that were members that session;
- side B, survivors only: each session ranks only the stocks that are members today (an open
  spell in `members.parquet`) and were members that session.

For three scores with the bench's own definitions (`reversal` / `1w`, `past_year_winners` /
`12_1`, `rule_zscore` / `z`, computed on each symbol's stored bars by `table.price_columns`)
and two horizons (5 and 20 sessions), on periods that do not overlap (`gates.non_overlapping`):
the mean rank correlation and its Newey-West t-stat (gate 2's code); the top 10% minus the
side's universe per period before costs and after Futu's US cost at HK$10,000 a trade
(`gates.period_returns`). The gap is B minus A: what the survivors-only view adds.

A stock that stops trading while held is sold at its last stored close (its forward return
runs from the entry open to that close). Bars from 2024-12-01 on are cut before anything is
computed, so the hold-out is never read. `suspect` symbols (Task 1.2's guard) are left out of
both sides. A study, not a try: no ledger row, no pass mark.

Run: python scripts/study_survivor_bias.py [--store DIR] [--members FILE] [--out FILE]
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parent.parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from stock_advisor.bench import gates, signals, stats, universe  # noqa: E402
from stock_advisor.bench.config import HOLDOUT_START  # noqa: E402
from stock_advisor.bench.table import price_columns  # noqa: E402

START, END = "2016-01-04", "2024-11-29"  # signal sessions of the study
HORIZONS = (5, 20)
SCORES = (("reversal", "1w"), ("past_year_winners", "12_1"), ("rule_zscore", "z"))
TOP = 0.1
FUTU = ("futu", 10_000.0)  # Futu's fees at HK$10,000 a trade (gates.cost_pct, US at its US$ value)
MIN_COVERAGE = 0.90
MEMBERS = _ROOT / "data" / "cache" / "index_changes" / "members.parquet"


# --- Building blocks (pure; tested on synthetic bars) -----------------------------------------

def wide(long: pd.DataFrame, column: str, sessions: pd.DatetimeIndex, symbols) -> pd.DataFrame:
    return (long.pivot(index="date", columns="symbol", values=column)
            .reindex(index=sessions, columns=symbols).astype(float))


def forward_returns(rows: pd.DataFrame, h: int, ends_early: bool) -> pd.Series:
    """`price_columns`' forward return (next open to the open h sessions later); when the
    symbol stops trading before the data ends, a holding still open at its last bar is sold at
    that bar's close."""
    tradable = rows["open"].where(rows["open"] > 0)
    entry = tradable.shift(-1)
    exit_ = tradable.shift(-1 - h)
    if ends_early:
        beyond = np.arange(len(rows)) + 1 + h >= len(rows)
        exit_ = exit_.where(~(beyond & entry.notna()), rows["close"].iloc[-1])
    return exit_ / entry - 1


def member_mask(spells: pd.DataFrame, sessions: pd.DatetimeIndex, symbols) -> pd.DataFrame:
    """True where the symbol is a member on the session ([member_from, member_until))."""
    mask = pd.DataFrame(False, index=sessions, columns=symbols)
    for r in spells.itertuples(index=False):
        if r.symbol not in mask.columns:
            continue
        a = sessions.searchsorted(pd.Timestamp(r.member_from))
        b = sessions.searchsorted(pd.Timestamp(r.member_until)) if r.member_until else len(sessions)
        mask.iloc[a:b, mask.columns.get_loc(r.symbol)] = True
    return mask


def score_table(bars: pd.DataFrame, sessions: pd.DatetimeIndex) -> pd.DataFrame:
    """One row per symbol and session: the bench's price columns, the forward returns of
    HORIZONS (last-bar exit) and the three scores.

    Lookbacks shift by rows, so a symbol's bars are split where more than `universe.MAX_GAP`
    sessions hold none (a removed symbol added again years later): no score or return reaches
    across that gap, and a block that ends before the data does exits at its last close."""
    frames = []
    for symbol, rows in bars.groupby("symbol", sort=True):
        rows = rows.set_index("date").sort_index()
        pos = sessions.get_indexer(rows.index)
        block = np.cumsum(np.diff(pos, prepend=pos[0]) > universe.MAX_GAP + 1)
        for _, part in rows.groupby(block):
            frame = price_columns(part)
            ends_early = part.index[-1] < sessions[-1]
            for h in HORIZONS:
                frame[f"fwd_{h}d"] = forward_returns(part, h, ends_early)
            frame = frame.assign(symbol=symbol, market="US").rename_axis("date").reset_index()
            # The three scores are per symbol (no cross-section), so each block is scored alone.
            for name, variant in SCORES:
                frame[f"{name}/{variant}"] = signals.get(name).variants[variant](frame, f"{HORIZONS[0]}d")
            frames.append(frame)
    return pd.concat(frames, ignore_index=True)


def side_stats(score: pd.DataFrame, fwd: pd.DataFrame, h: int) -> dict:
    """Gate 2's rank IC and the top-10% return, before and after Futu's cost, on periods
    that do not overlap. Each series is kept so the gap can be tested period by period."""
    panel = gates.non_overlapping(gates.Panel(
        score.index.to_numpy(), score.columns.to_numpy(), np.full(score.shape[1], "US"),
        score.to_numpy(), fwd.to_numpy()), f"{h}d")
    return {"ic": stats.rank_ic(panel.score, panel.fwd),
            "gross": gates.period_returns(panel, TOP, cost_multiplier=0.0),
            "net": gates.period_returns(panel, TOP, cost=FUTU)}


def mean_t(series: np.ndarray) -> tuple[float, float, int]:
    ok = series[~np.isnan(series)]
    if len(ok) < 3:
        return float("nan"), float("nan"), len(ok)
    mean, _, t = stats.newey_west_tstat(ok, lag=1)
    return mean, t, len(ok)


def run_study(bars: pd.DataFrame, spells: pd.DataFrame, start: str = START, end: str = END) -> dict:
    """Everything the fact sheet prints. `bars` are the kept bars of the non-suspect symbols
    (long form), `spells` the membership spells (member_until "" while still a member)."""
    bars = bars[bars["date"] < pd.Timestamp(end) + pd.Timedelta(days=1)]
    sessions = pd.DatetimeIndex(sorted(bars["date"].unique()))
    symbols = sorted(bars["symbol"].unique())
    table = score_table(bars, sessions)
    in_a = member_mask(spells, sessions, symbols)
    today = set(spells.loc[spells["member_until"].fillna("") == "", "symbol"])
    in_b = in_a.copy()
    in_b.loc[:, [s not in today for s in symbols]] = False
    # Signal sessions: from `start`, and only where the whole forward window is in the data.
    has_bar = wide(table, "close", sessions, symbols).notna()
    results = {}
    for h in HORIZONS:
        keep = (sessions >= pd.Timestamp(start)) & (np.arange(len(sessions)) + 1 + h < len(sessions))
        fwd = wide(table, f"fwd_{h}d", sessions, symbols)[keep]
        for name, variant in SCORES:
            score = wide(table, f"{name}/{variant}", sessions, symbols)[keep]
            results[(name, variant, h)] = {
                side: side_stats(score.where(mask[keep]), fwd, h) for side, mask in (("A", in_a), ("B", in_b))}
    window = sessions >= pd.Timestamp(start)
    return {"results": results, "sessions": sessions[window],
            "counts": {side: (mask & has_bar)[window].sum(axis=1) for side, mask in (("A", in_a), ("B", in_b))}}


# --- Real data -------------------------------------------------------------------------------

def coverage_by_year(spells: pd.DataFrame, bars: pd.DataFrame, sessions: pd.DatetimeIndex) -> pd.DataFrame:
    """Member-sessions per year against those with a kept bar of a non-suspect symbol."""
    all_symbols = sorted(spells["symbol"].unique())
    members = member_mask(spells, sessions, all_symbols)
    stored = members & wide(bars.assign(one=1.0), "one", sessions, all_symbols).notna()
    year = sessions.year
    out = pd.DataFrame({"member_sessions": members.sum(axis=1).groupby(year).sum(),
                        "with_bars": stored.sum(axis=1).groupby(year).sum()})
    out["coverage"] = out["with_bars"] / out["member_sessions"]
    return out.rename_axis("year").reset_index()


def _pct(x: float) -> str:
    return "n/a" if np.isnan(x) else f"{100 * x:+.3f}%"


def _num(x: float, d: int = 4) -> str:
    return "n/a" if np.isnan(x) else f"{x:+.{d}f}"


def score_lines(name: str, variant: str, study: dict) -> list[str]:
    lines = [f"### `{name}` / `{variant}`", "",
             "| horizon | measure | A: members on the date | B: survivors only | gap (B - A) |",
             "|---|---|---|---|---|"]
    for h in HORIZONS:
        r = study["results"][(name, variant, h)]
        for key, label, fmt in (("ic", "mean rank IC", _num), ("gross", "top 10% minus universe, before costs", _pct),
                                ("net", "top 10% minus universe, after Futu's cost", _pct)):
            a, b = r["A"][key], r["B"][key]
            ma, ta, na = mean_t(a)
            mb, tb, nb = mean_t(b)
            mg, tg, ng = mean_t(b - a)
            lines.append(f"| {h} sessions | {label} | {fmt(ma)} (t {_num(ta, 2)}, {na} periods) "
                         f"| {fmt(mb)} (t {_num(tb, 2)}, {nb} periods) | {fmt(mg)} (t {_num(tg, 2)}) |")
    return lines + [""]


def report(study: dict, coverage: pd.DataFrame, suspect: pd.DataFrame, spells: pd.DataFrame,
           futu_trip: float) -> str:
    sessions = study["sessions"]
    picks = [sessions[0], sessions[len(sessions) // 2], sessions[-1]]
    suspect_in = suspect[suspect["symbol"].isin(
        spells.loc[(spells["member_from"] <= END)
                   & ((spells["member_until"].fillna("") == "") | (spells["member_until"] > START)), "symbol"])]
    low = coverage[coverage["coverage"] < MIN_COVERAGE]
    lines = [
        f"# Survivor bias in the price rankers, S&P 500 {START} to {END} (round 11, Task 2.1)", "",
        "Made by `scripts/study_survivor_bias.py`. A study, not a try: no ledger row, no pass mark.",
        "Side A ranks the members on each session; side B only those of them that are members today.",
        "The gap is B minus A, with the t-stat of the per-period difference (Newey-West, lag 1).",
        f"Periods do not overlap. Returns are per period; Futu's US round trip at HK$10,000 is {futu_trip:.3f}%.",
        "`past_year_winners` and `rule_zscore` need 252 sessions of bars, so they start in January",
        "2017 for the 2016 members and about a year after a later addition joins (its bars start",
        "30 sessions before its spell); `reversal` starts at once.", "",
        "## Stocks per side (members with a stored bar)", "",
        "| session | A: members on the date | B: survivors only |", "|---|---|---|",
        *[f"| {d.date()} | {int(study['counts']['A'][d])} | {int(study['counts']['B'][d])} |" for d in picks], "",
        f"`suspect` symbols left out (Task 1.2's guard): {len(suspect)} in all, {len(suspect_in)} with "
        f"member sessions in the study window ({', '.join(suspect_in['symbol'])}).", "",
        "## Coverage per year (member-sessions with a stored bar)", "",
        "| year | member-sessions | with bars | coverage |", "|---|---|---|---|",
        *[f"| {r.year} | {r.member_sessions} | {r.with_bars} | {r.coverage:.1%} |" for r in coverage.itertuples()], "",
        ("Every year is covered at 90% or more." if low.empty else
         f"Years under 90%: {', '.join(str(y) for y in low['year'])}."), "",
        "## Tables", "",
    ]
    for name, variant in SCORES:
        lines += score_lines(name, variant, study)
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--store", type=Path, default=universe.STORE_DIR)
    ap.add_argument("--members", type=Path, default=MEMBERS)
    ap.add_argument("--out", type=Path)
    args = ap.parse_args(argv)
    # The hold-out starts after END; this guard keeps it that way if either moves.
    assert pd.Timestamp(END) < pd.Timestamp(HOLDOUT_START)
    spells = pd.read_parquet(args.members)
    spells["member_until"] = spells["member_until"].fillna("")
    bars = pd.read_parquet(args.store / "bars.parquet")
    bars = bars[bars["date"] < pd.Timestamp("2024-12-01")]
    symbol_rows = pd.read_csv(args.store / "symbols.csv", keep_default_na=False)
    suspect = symbol_rows[symbol_rows["suspect"].astype(str) == "True"]
    bars = bars[~bars["symbol"].isin(suspect["symbol"])]
    study = run_study(bars, spells)
    window = pd.DatetimeIndex(sorted(bars["date"].unique()))
    window = window[(window >= pd.Timestamp(START)) & (window <= pd.Timestamp(END))]
    coverage = coverage_by_year(spells, bars, window)
    trip = gates.cost_pct("US", "buy", FUTU) + gates.cost_pct("US", "sell", FUTU)
    text = report(study, coverage, suspect, spells, trip)
    print(text)
    if args.out:
        args.out.write_text(text + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
