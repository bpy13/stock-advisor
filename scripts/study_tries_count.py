"""How many tries should the money gate count (round 9, Task 1.2).

Gate 3's deflated Sharpe lowers a row's Sharpe for the number of tries made; the bench passes
`ledger.count_tries()` (distinct signal families up to round 9; now `count_families()`). This study gives the facts to choose that count:

1. The ledger's counts at five levels: families; signals; signal and variant pairs; signal,
   variant and horizon rows; all rows not skipped (skipped rows never ran and are left out of
   every count, as `count_tries` does).
2. An estimate from the data: every ledger row that reached gate 3 has its buy-only
   out-of-sample period returns rebuilt with the bench's own code (`gates.purged_portfolio`, the
   row's exit mark, broker cost and basket size); the series are put on the shared 5-day periods
   (a 1-day series is summed over each 5-day period) and their correlation matrix gives the
   effective number of independent series by Galwey (2009) and Li and Ji (2005).
3. The deflated Sharpe of the two rows that cleared gate 3 and the two best that did not, under
   each count of step 1 and each estimate of step 2.

The two estimators, as given by the poolr package's `meff` documentation (Cinar and Viechtbauer
2022, J Stat Softw 101(1)), with lambda the eigenvalues of the k x k correlation matrix:
- Galwey (2009), Genet Epidemiol 33(7) 559-568: (sum of sqrt(lambda'))^2 / sum of lambda',
  lambda' = max(0, lambda).
- Li and Ji (2005), Heredity 95(3) 221-227: sum of f(|lambda_i|), f(x) = I(x >= 1) + (x - floor(x)).
poolr rounds both down to a whole number; this study reports them unrounded. Li and Ji counts a
tight cluster of near-copies as nearly 2 (an eigenvalue of 9.98 gives 1 + 0.98), so it reads high
for clusters. Nyholt (2004), the third common method, was dropped: on two groups of five copies
it gives 6.0, not 2 (eigenvalues 5, 5 and eight 0s).

The table is cut before HOLDOUT_START before anything is computed, so the hold-out is never read.
Facts only: no ledger row, no change to `count_tries`.

Run: python scripts/study_tries_count.py [--table PATH] [--news-db PATH] [--ids L0245,...] [--out FILE]
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parent.parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from stock_advisor.bench import gates, ledger, signals  # noqa: E402
from stock_advisor.bench.config import HOLDOUT_START  # noqa: E402

CLEARED = ("L0245", "L0249")  # round 8's two rows that cleared gate 3
MIN_SHARED = 30  # fewest shared periods for a correlation


# --- Counts and estimators (pure; tested on synthetic series) ------------------------------

def ledger_counts(rows: list[dict]) -> list[tuple[str, int]]:
    """Step 1: the ledger's counts at five levels, skipped rows left out."""
    ran = [r for r in rows if r["status"] != "skipped"]
    return [
        ("distinct families (`count_families`, the count up to round 9)", len({r["family"] for r in ran})),
        ("distinct signals", len({r["signal"] for r in ran})),
        ("distinct signal and variant pairs", len({(r["signal"], r["variant"]) for r in ran})),
        ("distinct signal, variant and horizon rows",
         len({(r["signal"], r["variant"], r["horizon"]) for r in ran})),
        ("all rows not skipped", len(ran)),
    ]


def galwey(corr: np.ndarray) -> float:
    """Galwey (2009): (sum of sqrt(eigenvalue))^2 / sum of eigenvalue, negatives set to 0."""
    lam = np.clip(np.linalg.eigvalsh(corr), 0.0, None)
    return float(np.sqrt(lam).sum() ** 2 / lam.sum())


def li_ji(corr: np.ndarray) -> float:
    """Li and Ji (2005): sum of f(|eigenvalue|), f(x) = I(x >= 1) + (x - floor(x))."""
    lam = np.round(np.abs(np.linalg.eigvalsh(corr)), 9)  # 9.999999999 is 10: exact copies count 1
    return float(np.sum((lam >= 1) + (lam - np.floor(lam))))


def on_grid(series: dict[str, pd.Series], grid: np.ndarray) -> pd.DataFrame:
    """Each series summed into the periods that start at each `grid` date (a series already on
    the grid is unchanged); values before the first grid date are dropped."""
    out = {}
    for name, s in series.items():
        s = s.dropna()
        bucket = np.searchsorted(grid, s.index.to_numpy(), side="right") - 1
        keep = bucket >= 0
        out[name] = s[keep].groupby(grid[bucket[keep]]).sum()
    return pd.DataFrame(out).sort_index()


def correlation(frame: pd.DataFrame) -> np.ndarray:
    """Pairwise correlation on shared periods; a pair with too few shared periods counts as 0."""
    return frame.corr(min_periods=MIN_SHARED).fillna(0.0).to_numpy()


def effective_tries(frame: pd.DataFrame) -> dict[str, float]:
    corr = correlation(frame)
    return {"Galwey (2009)": galwey(corr), "Li and Ji (2005)": li_ji(corr)}


# --- Rebuilding the gate-3 series -----------------------------------------------------------

def gate3_rows(rows: list[dict], ids: set[str] | None = None) -> list[dict]:
    """Ledger rows that reached gate 3 or later (or the `ids` given)."""
    picked = [r for r in rows if r["status"] != "skipped" and r["gate_reached"].isdigit()
              and int(r["gate_reached"]) >= 3]
    return [r for r in picked if not ids or r["id"] in ids]


def ledger_sharpe(row: dict) -> float:
    """The buy-only per-period Sharpe the ledger recorded at gate 3 (NaN if absent)."""
    m = re.search(r"g3 deflated Sharpe, buy-only: [\d.n/a]+ \(Sharpe (-?[\d.]+)/period", row["result"])
    return float(m.group(1)) if m else float("nan")


def rebuild(row: dict, full: pd.DataFrame) -> pd.Series:
    """The row's buy-only out-of-sample period returns, as gate 3 builds them."""
    signal = signals.get(row["signal"])
    variant, horizon = row["variant"], row["horizon"]
    scores = signal.variants[variant](full, horizon)
    insample, _ = gates.split_holdout(full, horizon)
    panel = gates.non_overlapping(gates.make_panel(insample, scores, horizon), horizon)
    fit = gates.purged_portfolio(panel, event=signal.event, exit_mark=signal.exits.get(variant),
                                 cost=signal.costs.get(variant), positions=signal.positions.get(variant))
    return pd.Series(fit.oos, index=pd.to_datetime(panel.dates))


def load_table(table_path: Path, news_db: Path) -> pd.DataFrame:
    table = pd.read_parquet(table_path)
    table = table[table["market"].isin(signals.STOCK_MARKETS)]
    table = table[pd.to_datetime(table["date"]) < pd.Timestamp(HOLDOUT_START)]  # the hold-out is never read
    full = signals.stock_table(table, news_db)
    return full[~full["symbol"].isin(signals.INDEX_SYMBOLS)].reset_index(drop=True)


# --- The study ------------------------------------------------------------------------------

def _label(r: dict) -> str:
    return f"{r['id']} {r['signal']} / {r['variant']} / {r['horizon']}"


def study(table_path: Path, news_db: Path, ledger_path: Path, ids: set[str] | None = None) -> str:
    all_rows = ledger.read_rows(ledger_path)
    counts = ledger_counts(all_rows)
    rows = gate3_rows(all_rows, ids)
    full = load_table(table_path, news_db)

    series, checks = {}, []
    for r in rows:
        if signals.get(r["signal"]).time_series:
            continue  # none today; a time-series row has no ranked portfolio to rebuild
        s = rebuild(r, full)
        series[r["id"]] = s
        n_obs = int(s.notna().sum())
        checks.append(f"| {_label(r)} | {n_obs} | {gates.sharpe(s.to_numpy()):.3f} | {ledger_sharpe(r):.3f} |")
        print(checks[-1], file=sys.stderr, flush=True)  # progress: each row takes a while

    five_day = [series[r["id"]] for r in rows if r["id"] in series and r["horizon"] == "5d"]
    grid = (five_day[0] if five_day else next(iter(series.values()))).index.to_numpy()
    frame = on_grid(series, grid)
    corr = correlation(frame)
    upper = corr[np.triu_indices(len(corr), 1)]
    estimates = {"Galwey (2009)": galwey(corr), "Li and Ji (2005)": li_ji(corr)}

    # Step 3: the two rows that cleared gate 3 and the two best by deflated Sharpe that did not.
    n_today = counts[0][1]
    dsr_today = {i: gates.deflated_sharpe(s.to_numpy(), n_today)[0] for i, s in series.items()}
    others = sorted((i for i in series if i not in CLEARED), key=lambda i: -np.nan_to_num(dsr_today[i], nan=-1))
    focus = [i for i in CLEARED if i in series] + others[:2]
    by_id = {r["id"]: r for r in rows}
    tries = [(f"{label.split(' (')[0]} ({n})", n) for label, n in counts]
    tries += [(f"{name} estimate ({v:.1f})", v) for name, v in estimates.items()]
    dsr_head = "| Row | Sharpe/period | " + " | ".join(t for t, _ in tries) + " |"
    dsr_lines = [dsr_head, "|---|---|" + "---|" * len(tries)]
    for i in focus:
        s = series[i].to_numpy()
        cells = [gates._fmt(gates.deflated_sharpe(s, n)[0]) for _, n in tries]
        dsr_lines.append(f"| {_label(by_id[i])} | {gates.sharpe(s):.3f} | " + " | ".join(cells) + " |")

    count_lines = ["| Count | Tries |", "|---|---|"] + [f"| {label} | {n} |" for label, n in counts]
    check_lines = ["| Row | Out-of-sample periods | Sharpe/period, rebuilt | Sharpe/period, ledger |",
                   "|---|---|---|---|"] + checks
    est_lines = ["| Method | Effective independent series |", "|---|---|"] + [
        f"| {name} | {v:.2f} of {len(series)} |" for name, v in estimates.items()]
    return "\n".join([
        "## Table 1: the ledger's counts", "", *count_lines, "",
        "## Table 2: effective independent tries among the rows that reached gate 3", "",
        *est_lines, "",
        f"{len(series)} buy-only series on {len(frame)} shared 5-day periods; mean pairwise "
        f"correlation {upper.mean():.2f}, median {np.median(upper):.2f}, range {upper.min():.2f} to "
        f"{upper.max():.2f}.", "",
        "Rebuild check (the rebuilt series against the Sharpe the ledger recorded):", "",
        *check_lines, "",
        "## Table 3: deflated Sharpe under each count (gate 3's mark is 0.95)", "",
        *dsr_lines, ""])


def main(argv: list[str] | None = None) -> int:
    default_data = _ROOT.parents[1] / "stock_advisor" / "data"
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--table", type=Path, default=default_data / "bench" / "table_1d.parquet")
    parser.add_argument("--news-db", type=Path, default=default_data / "cache" / "news" / "news.db")
    parser.add_argument("--ledger", type=Path, default=ledger.LEDGER_PATH)
    parser.add_argument("--ids", default="", help="comma-separated ledger ids (a quick cut)")
    parser.add_argument("--out", type=Path, default=None, help="also write the output to this file")
    args = parser.parse_args(argv)
    ids = {i.strip() for i in args.ids.split(",") if i.strip()} or None
    text = study(args.table, args.news_db, args.ledger, ids)
    print(text)
    if args.out:
        args.out.write_text(text, encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
