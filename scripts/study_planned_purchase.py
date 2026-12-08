"""Picking a planned purchase by the rankers (round 7, Task 1.3).

The question: on a day the owner buys one watchlist stock with new cash and then holds it, does
choosing from the top group of a ranker beat choosing any stock of the same market? For each
session and market, the mean return of the top 10% by score minus the mean return of every
stock of that market the ranker scored, from the next open over 5, 20, 60 and 250 sessions.
No cost is subtracted on either side: the purchase is made either way.

The table is cut before HOLDOUT_START before anything is computed, so the hold-out is never
read and a forward window that would reach past the cut has no return. The t-stat is taken on
periods that do not overlap (every h-th session for a horizon of h sessions).

Facts only: no ledger row, no pass mark, no bench change. Reads `table_1d.parquet` only.

Run: python scripts/study_planned_purchase.py [--table PATH] [--out FILE]
"""

from __future__ import annotations

import argparse
import math
import sys
from datetime import date
from pathlib import Path

_ROOT = Path(__file__).resolve().parent.parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from stock_advisor.bench import signals  # noqa: E402
from stock_advisor.bench.config import HOLDOUT_START  # noqa: E402

RANKERS = [("reversal", "1w"), ("peer_lag", "top10")]
HORIZONS = (5, 20, 60, 250)  # sessions held after the next open
TOP_FRACTION = 0.1
MIN_STOCKS = 10  # a market-session needs this many scored stocks so the top 10% holds one


def forward_returns(table: pd.DataFrame, horizons=HORIZONS) -> pd.DataFrame:
    """`fwd_<h>` per row: from the next open to the open h sessions after it, per symbol.

    Same rule as `bench.table.price_columns` (an open of 0 or below is no trade), extended to
    250 sessions; NaN where the window runs past the table's last row."""
    ordered = table.sort_values(["symbol", "date"], kind="stable")
    tradable = ordered["open"].where(ordered["open"] > 0)
    by = tradable.groupby(ordered["symbol"])
    entry = by.shift(-1)
    out = pd.DataFrame(index=ordered.index)
    for h in horizons:
        out[f"fwd_{h}"] = by.shift(-1 - h) / entry - 1
    return out.reindex(table.index)


def session_excess(table: pd.DataFrame, scores: pd.Series, fwd: pd.Series) -> pd.DataFrame:
    """One row per (date, market): top 10% mean return minus the mean of all scored stocks."""
    frame = pd.DataFrame({"date": pd.to_datetime(table["date"]), "market": table["market"],
                          "score": scores.reindex(table.index).astype(float), "fwd": fwd})
    frame = frame.dropna(subset=["score", "fwd"])
    groups = frame.groupby(["date", "market"])
    n = groups["fwd"].transform("size")
    frame = frame[n >= MIN_STOCKS]
    n = n[frame.index]
    rank = frame.groupby(["date", "market"])["score"].rank(ascending=False, method="first")
    k = np.maximum(1, np.round(n * TOP_FRACTION))
    keys = ["date", "market"]
    all_mean = frame.groupby(keys)["fwd"].mean()
    top_mean = frame[rank <= k].groupby(keys)["fwd"].mean()
    return (top_mean - all_mean).rename("excess").reset_index()


def _stats(series: pd.Series, step: int) -> tuple[int, float, float, float]:
    """(periods, mean, t-stat, share above 0) of a date-sorted series of `step`-session returns.

    The mean is over every session. The t-stat and the share are taken on periods that do not
    overlap (every `step`-th session) and averaged over the `step` possible starting sessions:
    with 250 sessions a single start leaves about 20 periods, and which start is used moved
    the mean by several points between slices."""
    values = series.sort_index().to_numpy()
    if len(values) == 0:
        return 0, math.nan, math.nan, math.nan
    ts, shares = [], []
    for start in range(min(step, len(values))):
        part = values[start::step]
        sd = part.std(ddof=1) if len(part) > 1 else 0.0
        ts.append(part.mean() / (sd / math.sqrt(len(part))) if sd > 0 else math.nan)
        shares.append((part > 0).mean())
    t = float(np.nanmean(ts)) if not all(math.isnan(x) for x in ts) else math.nan
    return len(values[::step]), float(values.mean()), t, float(np.mean(shares))


def summarise(excess: pd.DataFrame, horizon: int) -> list[tuple[str, int, float, float, float]]:
    """Rows (slice, periods, mean extra return, t-stat, share ahead) for one horizon.

    "All": per session, the mean over the markets that traded. Halves split the pooled
    sessions at the middle date of their range."""
    pooled = excess.groupby("date")["excess"].mean()
    rows = [("All",) + _stats(pooled, horizon)]
    for market in sorted(excess["market"].unique()):
        rows.append((market,) + _stats(excess[excess["market"] == market].set_index("date")["excess"],
                                       horizon))
    if len(pooled):
        middle = pooled.index.min() + (pooled.index.max() - pooled.index.min()) / 2
        first, second = pooled[pooled.index < middle], pooled[pooled.index >= middle]
        rows.append((f"First half (to {middle:%Y-%m})",) + _stats(first, horizon))
        rows.append((f"Second half (from {middle:%Y-%m})",) + _stats(second, horizon))
    return rows


def _pct(x: float) -> str:
    return "n/a" if math.isnan(x) else f"{x * 100:+.2f}%"


def _num(x: float, fmt: str) -> str:
    return "n/a" if math.isnan(x) else format(x, fmt)


def study(table: pd.DataFrame) -> dict[tuple[str, str], dict[int, list]]:
    """{(signal, variant): {horizon: summarise rows}} on a stock table already cut at the hold-out."""
    fwd = forward_returns(table)
    results = {}
    for name, variant in RANKERS:
        scores = signals.get(name).variants[variant](table, "5d")
        results[(name, variant)] = {h: summarise(session_excess(table, scores, fwd[f"fwd_{h}"]), h)
                                    for h in HORIZONS}
        print(f"{name} / {variant} done", file=sys.stderr, flush=True)
    return results


def markdown_table(by_horizon: dict[int, list]) -> str:
    lines = ["| Horizon (sessions) | Slice | Periods | Mean extra return | t-stat | Share ahead |",
             "|---|---|---|---|---|---|"]
    for h, rows in by_horizon.items():
        for label, n, mean, t, share in rows:
            lines.append(f"| {h} | {label} | {n} | {_pct(mean)} | {_num(t, '.2f')} | "
                         f"{_num(share * 100 if not math.isnan(share) else share, '.0f')}% |")
    return "\n".join(lines)


def plain_sentences(results) -> list[str]:
    """Three sentences on what the tables show, built from the pooled rows."""
    def pooled(key, h):
        return results[key][h][0]
    out = []
    for name, variant in RANKERS:
        _, _, m5, t5, _ = pooled((name, variant), 5)
        _, _, m250, t250, s250 = pooled((name, variant), 250)
        out.append(f"Choosing from the top 10% of `{name}` / `{variant}` beat the market's average "
                   f"stock by {_pct(m5)} over 5 sessions (t {_num(t5, '.1f')}) and by {_pct(m250)} "
                   f"over 250 sessions (t {_num(t250, '.1f')}, ahead in "
                   f"{_num(s250 * 100, '.0f')}% of years).")
    def t_of(key, h, label):
        return next((_num(r[3], ".1f") for r in results[key][h] if r[0] == label), "n/a")
    strong = [f"`{k[0]}`" for k in results if results[k][250][0][3] >= 2]
    out.append("At 5 sessions the t-stat is "
               + ", ".join(f"{t_of(k, 5, 'HK')} in Hong Kong and {t_of(k, 5, 'US')} in the US for "
                           f"`{k[0]}`" for k in results)
               + "; at 250 sessions it reaches 2 for "
               + (" and ".join(strong) if strong else "neither ranker in any slice"
                  if all(r[3] < 2 for k in results for r in results[k][250]) else "neither ranker pooled")
               + ".")
    return out


def main(argv: list[str] | None = None) -> int:
    default_data = _ROOT.parents[1] / "stock_advisor" / "data"
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--table", type=Path, default=default_data / "bench" / "table_1d.parquet")
    parser.add_argument("--out", type=Path, default=None, help="also write the output to this file")
    args = parser.parse_args(argv)

    table = pd.read_parquet(args.table)
    table = table[table["market"].isin(signals.STOCK_MARKETS)
                  & ~table["symbol"].isin(signals.INDEX_SYMBOLS)]
    table = table[pd.to_datetime(table["date"]) < pd.Timestamp(HOLDOUT_START)]  # hold-out never read
    table = table.reset_index(drop=True)
    results = study(table)

    parts = [f"# Picking a planned purchase by the rankers ({date.today():%Y-%m-%d})", "",
             "Round 7, Task 1.3. Facts only: no ledger row, no pass mark. "
             "Script: `scripts/study_planned_purchase.py`.", "",
             "Each row: for every session and market, the mean return of the top 10% of stocks by "
             "the ranker's score minus the mean return of every stock of that market the ranker "
             "scored, from the next open over the horizon. No cost on either side. The mean is over "
             "every session. Periods: every h-th session, so windows do not overlap; the t-stat "
             "and the share of periods with the top group ahead are on those, averaged over the h "
             f"possible first sessions. In-sample only: the table is cut at {HOLDOUT_START} "
             "first, so the hold-out is never read. \"All\" averages the two markets each session.",
             ""]
    for (name, variant), by_horizon in results.items():
        parts += [f"## `{name}` / `{variant}`", "", markdown_table(by_horizon), ""]
    parts += ["## Caveat", "",
              "The watchlist holds today's index members only. Stocks that fell out of the indices "
              "or failed are missing from the past, which flatters every stock's past return; it "
              "flatters the 250-session rows most, and a ranker that buys recent losers "
              "(`reversal`, `peer_lag`) may gain from it more than the average stock does.", "",
              "## What they show", ""] + plain_sentences(results) + [""]
    text = "\n".join(parts)
    print(text)
    if args.out:
        args.out.write_text(text, encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
