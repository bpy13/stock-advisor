"""Cost of small trades at Futu and Hang Seng Bank (round 8, Task 1.1).

Table 1: `fees.round_trip_pct` (one buy plus one sell, percent of the trade) for a Hong Kong and a
US stock at four trade sizes, with the number of equal positions a small basket holds at each size.
Table 2: the share of watchlist stocks of which one share costs more than each trade size, from each
symbol's latest in-sample close in the bench table (rows before HOLDOUT_START; no symbol is printed).

Facts only: no ledger row, no gate change. Reads the price table only; no holding, trade file or
balance is read.

Run: python scripts/study_small_trade_cost.py [--table PATH] [--out FILE]
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parent.parent
for path in (_ROOT, _ROOT / "scripts"):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

import pandas as pd  # noqa: E402
from study_cost_by_size import PRICE, size_in  # noqa: E402

from stock_advisor import fees  # noqa: E402
from stock_advisor.bench import signals  # noqa: E402
from stock_advisor.bench.config import HOLDOUT_START  # noqa: E402

BROKER_LABELS = (("futu", "Futu"), ("hang_seng_bank", "Hang Seng Bank"))
SIZES_AND_POSITIONS = ((10_000, 1), (5_000, 2), (3_333, 3), (2_000, 5))  # HK$ per trade, positions


def cost_table() -> str:
    rows = ["| Trade size (HK$, US$ equivalent) | Positions in a small basket | Market | "
            + " | ".join(label for _, label in BROKER_LABELS) + " |",
            "|---|---|---|" + "---|" * len(BROKER_LABELS)]
    for size, positions in SIZES_AND_POSITIONS:
        for market in ("HK", "US"):
            value, price = size_in(market, size), PRICE[market]
            cells = [f"{fees.round_trip_pct(b, market, 'stock', price, value / price):.2f}%"
                     for b, _ in BROKER_LABELS]
            label = f"{size:,} (US${size_in('US', size):,.0f})" if market == "HK" else ""
            rows.append(f"| {label} | {positions if market == 'HK' else ''} | {market} | "
                        + " | ".join(cells) + " |")
    return "\n".join(rows)


def share_table(table_path: Path) -> tuple[str, dict[str, int], str]:
    """(markdown table, symbols per market, latest date used)."""
    table = pd.read_parquet(table_path)
    table = table[table["market"].isin(signals.STOCK_MARKETS) & ~table["symbol"].isin(signals.INDEX_SYMBOLS)]
    table = table[pd.to_datetime(table["date"]) < pd.Timestamp(HOLDOUT_START)]
    table = table.dropna(subset=["close"]).sort_values("date")
    last = table.groupby("symbol").tail(1)
    counts = {m: int((last["market"] == m).sum()) for m in ("HK", "US")}
    rows = ["| Trade size (HK$, US$ equivalent) | Hong Kong stocks dearer than the trade | "
            "US stocks dearer than the trade |", "|---|---|---|"]
    for size, _ in SIZES_AND_POSITIONS:
        cells = []
        for market in ("HK", "US"):
            close = last.loc[last["market"] == market, "close"]
            cells.append(f"{(close > size_in(market, size)).mean() * 100:.1f}%")
        rows.append(f"| {size:,} (US${size_in('US', size):,.0f}) | " + " | ".join(cells) + " |")
    return "\n".join(rows), counts, str(pd.to_datetime(last["date"]).max().date())


def main(argv: list[str] | None = None) -> int:
    default_data = _ROOT.parents[1] / "stock_advisor" / "data"
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--table", type=Path, default=default_data / "bench" / "table_1d.parquet")
    parser.add_argument("--out", type=Path, default=None, help="also write the output to this file")
    args = parser.parse_args(argv)
    shares, counts, latest = share_table(args.table)
    text = "\n".join([
        "# Cost of small trades (2026-12-07)", "",
        "Round 8, Task 1.1. Facts only: no ledger row, no gate change. "
        "Script: `scripts/study_small_trade_cost.py`.", "",
        "## Table 1: round-trip cost by trade size", "", cost_table(), "",
        "Each cell is one buy plus one sell as a percent of the trade, from `fees.py`, at the bench's "
        "trade prices (HK$50, US$100); US trades are the US$ equivalent at HK$1 = US$0.13. "
        "The cost rises as the trade shrinks because the minimum fees weigh more.", "",
        "## Table 2: share of watchlist stocks one share of which costs more than the trade", "", shares, "",
        f"Each cell is the share of the {counts['HK']} Hong Kong and {counts['US']} US watchlist stocks "
        f"(indices left out) whose latest in-sample close (the bench table's rows before {HOLDOUT_START}, "
        f"newest {latest}) is above the trade size, so one share is not affordable at that size.", "",
        "## What is not checked", "",
        "Hong Kong stocks trade in board lots, and lot sizes are not in the store. Table 2 counts one share, "
        "not one lot, so the share of Hong Kong stocks a small trade can buy at all is lower than "
        "Table 2 says.", ""])
    print(text)
    if args.out:
        args.out.write_text(text, encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
