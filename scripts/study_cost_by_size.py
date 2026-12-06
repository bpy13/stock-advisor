"""Round-trip cost by trade size, and round 1's gate 3 rows against it (round 3, Task 1.3).

Table 1: `fees.round_trip_pct` for a Hong Kong and a US stock at five trade sizes, per broker and
the dearer one (the rule of `gates.default_cost_pct`, which prices the bench at HK$10,000).
Table 2: for each round 1 row that reached gate 3 (read from the per-signal files in
docs/study-results), the top group's mean return over the universe before costs, its turnover,
and the smallest of the five sizes at which the return covers the cost. Worked out on the
in-sample table (rows whose forward window ends before HOLDOUT_START) with `gates.period_returns`,
as gate 3 does: non-overlapping periods, the top fraction that gate 3 reported.

Facts only: no pass mark, no ledger row, no gate change. Reads market data only.

Run: python scripts/study_cost_by_size.py [--table PATH] [--news-db PATH] [--out FILE]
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

from stock_advisor import fees  # noqa: E402
from stock_advisor.bench import gates, signals  # noqa: E402

SIZES_HKD = (10_000, 20_000, 50_000, 100_000, 200_000)
HKD_TO_USD = 1_300 / 10_000  # the bench's own pairing: HK$10,000 is US$1,300
PRICE = {"HK": 50.0, "US": 100.0}  # the bench's trade prices (gates.DEFAULT_TRADE)
STUDY_DIR = _ROOT / "docs" / "study-results"
ROUND_1_FILES = "2026-12-06-*.md"
HEADER = re.compile(r"^## Gate report: (\S+) / (\S+) / (\S+) \(")
FRACTION = re.compile(r"buy-only \(top (\d+)%")


def size_in(market: str, size_hkd: float) -> float:
    return size_hkd * (HKD_TO_USD if market == "US" else 1.0)


def round_trip(market: str, size_hkd: float, broker: str | None = None) -> float:
    """Round-trip cost in percent; the dearer broker when `broker` is None."""
    value, price = size_in(market, size_hkd), PRICE[market]
    brokers = [broker] if broker else list(fees.BROKERS)
    return max(fees.round_trip_pct(b, market, "stock", price, value / price) for b in brokers)


def cost_table() -> str:
    rows = ["| Trade size (HK$, US$ equivalent) | Market | " + " | ".join(fees.BROKERS) + " | Dearer (bench rule) |",
            "|---|---|" + "---|" * (len(fees.BROKERS) + 1)]
    for size in SIZES_HKD:
        for market in ("HK", "US"):
            per = [round_trip(market, size, b) for b in fees.BROKERS]
            label = f"{size:,} (US${size_in('US', size):,.0f})" if market == "HK" else ""
            rows.append(f"| {label} | {market} | " + " | ".join(f"{p:.2f}%" for p in per)
                        + f" | {max(per):.2f}% |")
    return "\n".join(rows)


def gate3_rows() -> list[tuple[str, str, str, float]]:
    """(signal, variant, horizon, top fraction) for every round 1 report that holds a gate 3 row."""
    found = []
    for path in sorted(STUDY_DIR.glob(ROUND_1_FILES)):
        head, fraction = None, None
        for line in path.read_text(encoding="utf-8").splitlines() + ["## Gate report: end / end / end ("]:
            match = HEADER.match(line)
            if match:
                if head and fraction:
                    found.append((*head, fraction))
                head, fraction = match.groups(), None
            elif line.startswith("| 3 |") and (m := FRACTION.search(line)):
                fraction = int(m.group(1)) / 100  # the last gate 3 row is the corrected one
    return found


def turnover(panel: gates.Panel, fraction: float) -> float:
    """Mean share of the top group replaced each period (same top group as `period_returns`)."""
    prev, shares = None, []
    for s, f in zip(panel.score, panel.fwd):
        ok = np.nonzero(~(np.isnan(s) | np.isnan(f)))[0]
        if len(ok) < gates.MIN_MARKET_SYMBOLS:
            continue
        k = max(1, int(round(len(ok) * fraction)))
        top = set(ok[np.argsort(-s[ok], kind="stable")][:k])
        if prev is not None:
            shares.append(len(top - prev) / k)
        prev = top
    return float(np.mean(shares))


def mean_net(panel: gates.Panel, fraction: float, size_hkd: float | None) -> float:
    """Mean per-period return of the top group over the universe, at the cost of `size_hkd`
    (None: no cost). `period_returns` reads `gates.default_cost_pct`, which is swapped here."""
    original = gates.default_cost_pct
    try:
        if size_hkd is None:
            return float(np.nanmean(gates.period_returns(panel, fraction, cost_multiplier=0.0)))
        gates.default_cost_pct = lambda market, side: max(
            fees.trade_cost(b, market, "stock", PRICE[market], size_in(market, size_hkd) / PRICE[market], side).total
            / size_in(market, size_hkd) * 100 for b in fees.BROKERS)
        return float(np.nanmean(gates.period_returns(panel, fraction)))
    finally:
        gates.default_cost_pct = original


def signal_table(table_path: Path, news_db: Path) -> str:
    full = signals.stock_table(pd.read_parquet(table_path), news_db)
    full = full[~full["symbol"].isin(signals.INDEX_SYMBOLS)].reset_index(drop=True)
    rows = ["| Signal / variant / horizon | Top group | Periods | Mean return over the universe, before costs "
            "| Turnover per period | Break-even trade size |", "|---|---|---|---|---|---|"]
    for name, variant, horizon, fraction in gate3_rows():
        scores = signals.get(name).variants[variant](full, horizon)
        insample, _ = gates.split_holdout(full, horizon)
        panel = gates.non_overlapping(gates.make_panel(insample, scores, horizon), horizon)
        gross = mean_net(panel, fraction, None)
        even = next((f"HK${s:,}" for s in SIZES_HKD if mean_net(panel, fraction, s) >= 0),
                    f"none up to HK${SIZES_HKD[-1]:,}")
        periods = int((~np.isnan(gates.period_returns(panel, fraction, cost_multiplier=0.0))).sum())
        rows.append(f"| {name} / {variant} / {horizon} | top {fraction:.0%} | {periods} | "
                    f"{gross * 100:.3f}% | {turnover(panel, fraction):.0%} | {even} |")
    return "\n".join(rows)


def main(argv: list[str] | None = None) -> int:
    default_data = _ROOT.parents[1] / "stock_advisor" / "data"
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--table", type=Path, default=default_data / "bench" / "table_1d.parquet")
    parser.add_argument("--news-db", type=Path, default=default_data / "cache" / "news" / "news.db")
    parser.add_argument("--out", type=Path, default=None, help="also write the output to this file")
    args = parser.parse_args(argv)
    text = "\n".join([
        "# Round-trip cost by trade size (2026-12-07)", "",
        "Round 3, Task 1.3. Facts only: no pass mark, no ledger row, no gate change. The bench's cost "
        "stays at the HK$10,000 trade. Script: `scripts/study_cost_by_size.py`.", "",
        "## Table 1: round-trip cost by trade size", "", cost_table(), "",
        "Each cell is buy plus sell as a percent of the trade; the bench charges the dearer broker. "
        "US trades are the US$ equivalent at HK$1 = US$0.13, as in the bench. A small trade pays a "
        "flat minimum fee, so the percent falls as the size grows.", "",
        "## Table 2: round 1 rows that reached gate 3, against that cost", "",
        signal_table(args.table, args.news_db), "",
        "Mean return and turnover come from `gates.period_returns` on the in-sample table (rows before "
        "`HOLDOUT_START`), as the reports do not hold them; the top fraction is the one gate 3 reported. "
        "Break-even is the smallest listed size where the return after the dearer broker's cost reaches zero. "
        "The table is today's `table_1d.parquet`, rebuilt since round 1, so periods may differ slightly "
        "from the reports.", ""])
    print(text)
    if args.out:
        args.out.write_text(text, encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
