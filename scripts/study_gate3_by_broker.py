"""Gate 3 under each broker's cost (round 3, Task 2.2).

For every row that cleared gate 2 in rounds 1 to 3 (round 1's eight gate 3 rows, read from the
per-signal files as `study_cost_by_size.py` does, and `peer_lag` top5 and top10 at 5 days), gate 3
is worked out again under three cost settings: the bench's rule (the dearer broker at HK$10,000,
`gates.default_cost_pct` unchanged), Futu at HK$10,000, and Futu at HK$50,000. Each cell gives
the Sharpe a year after costs on the purged out-of-sample periods (`gates.purged_portfolio`),
the deflated Sharpe with the ledger's count of tries (`gates.deflated_sharpe`) and whether it
would clear 0.95. Pairs signals get a long-short line too (stock loan at the bench's assumed rate).

The cost is swapped by patching `gates.default_cost_pct` inside this script; `gates.py` keeps its
default. The table is cut before HOLDOUT_START before anything is computed, so the hold-out is
never read; `gates.split_holdout` then keeps the rows whose forward window ends before it.

Facts only: no ledger row, no pass mark, no bench change; gates 4 and 5 are not run.

Run: python scripts/study_gate3_by_broker.py [--table PATH] [--news-db PATH] [--out FILE]
"""

from __future__ import annotations

import argparse
import math
import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parent.parent
for path in (_ROOT, _ROOT / "scripts"):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from study_cost_by_size import PRICE, gate3_rows, size_in  # noqa: E402

from stock_advisor import fees  # noqa: E402
from stock_advisor.bench import gates, ledger, signals  # noqa: E402
from stock_advisor.bench.config import HOLDOUT_START  # noqa: E402

ROUND_3_ROWS = [("peer_lag", "top5", "5d"), ("peer_lag", "top10", "5d")]
# (label, brokers, trade size in HK$); None keeps the bench's own rule.
SETTINGS = [("Bench rule, HK$10,000", None, None),
            ("Futu, HK$10,000", ("futu",), 10_000),
            ("Futu, HK$50,000", ("futu",), 50_000)]


def cost_fn(brokers: tuple[str, ...], size_hkd: float):
    """One-way cost in percent of trade value, the dearest of `brokers` at `size_hkd`."""
    def cost(market: str, side: str) -> float:
        value = size_in(market, size_hkd)
        return max(fees.trade_cost(b, market, "stock", PRICE[market], value / PRICE[market], side).total
                   / value * 100 for b in brokers)
    return cost


def gate3(panel: gates.Panel, horizon: str, n_tries: int, long_short: bool) -> tuple[float, float]:
    """(Sharpe a year, deflated Sharpe) of gate 3 at whatever cost `gates.default_cost_pct` gives."""
    borrow = None
    if long_short:
        borrow = np.array([gates.borrow_pct(m, gates.holding_days(horizon)) for m in panel.markets])
    fit = gates.purged_portfolio(panel, long_short=long_short, borrow=borrow)
    dsr, sr, _ = gates.deflated_sharpe(fit.oos, n_tries)
    return sr * math.sqrt(gates.periods_per_year(horizon)), dsr


def round_trips() -> str:
    """The round trip each setting charges, for the note under the table."""
    parts = []
    for label, brokers, size in SETTINGS:
        cost = gates.default_cost_pct if brokers is None else cost_fn(brokers, size)
        parts.append(f"{label}: " + ", ".join(f"{m} {cost(m, 'buy') + cost(m, 'sell'):.2f}%" for m in ("HK", "US")))
    return "; ".join(parts)


def study(table_path: Path, news_db: Path, ledger_path: Path) -> tuple[str, str, int]:
    """(markdown table, one-line summary, tries)."""
    table = pd.read_parquet(table_path)
    table = table[table["market"].isin(signals.STOCK_MARKETS)]
    table = table[pd.to_datetime(table["date"]) < pd.Timestamp(HOLDOUT_START)]  # the hold-out is never read
    full = signals.stock_table(table, news_db)
    full = full[~full["symbol"].isin(signals.INDEX_SYMBOLS)].reset_index(drop=True)
    n_tries = max(1, ledger.count_families(path=ledger_path))  # the count its report quotes
    rows = [(n, v, h) for n, v, h, _ in gate3_rows()] + ROUND_3_ROWS

    head = "| Signal / variant / horizon | Version | Periods | " + " | ".join(
        f"{label}: Sharpe/yr, deflated, clears 0.95" for label, _, _ in SETTINGS) + " |"
    lines = [head, "|---|---|---|" + "---|" * len(SETTINGS)]
    clears = {label: 0 for label, _, _ in SETTINGS}
    original = gates.default_cost_pct
    for name, variant, horizon in rows:
        signal = signals.get(name)
        scores = signal.variants[variant](full, horizon)
        insample, _ = gates.split_holdout(full, horizon)
        panel = gates.non_overlapping(gates.make_panel(insample, scores, horizon), horizon)
        for long_short in ((False, True) if signal.pairs else (False,)):
            cells = []
            for label, brokers, size in SETTINGS:
                gates.default_cost_pct = original if brokers is None else cost_fn(brokers, size)
                try:
                    sr_year, dsr = gate3(panel, horizon, n_tries, long_short)
                finally:
                    gates.default_cost_pct = original
                ok = dsr >= gates.GATE_DEFLATED_SHARPE
                clears[label] += ok
                cells.append(f"{sr_year:.2f}, {gates._fmt(dsr)}, {'yes' if ok else 'no'}")
            version = "long-short" if long_short else "buy-only"
            lines.append(f"| {name} / {variant} / {horizon} | {version} | {len(panel.dates)} | "
                         + " | ".join(cells) + " |")
            print(lines[-1], file=sys.stderr, flush=True)  # progress: each row takes a while
    n_lines = len(lines) - 2
    summary = "Rows that would clear gate 3: " + "; ".join(
        f"{label} {clears[label]} of {n_lines}" for label, _, _ in SETTINGS) + "."
    return "\n".join(lines), summary, n_tries


def main(argv: list[str] | None = None) -> int:
    default_data = _ROOT.parents[1] / "stock_advisor" / "data"
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--table", type=Path, default=default_data / "bench" / "table_1d.parquet")
    parser.add_argument("--news-db", type=Path, default=default_data / "cache" / "news" / "news.db")
    parser.add_argument("--ledger", type=Path, default=ledger.LEDGER_PATH)
    parser.add_argument("--out", type=Path, default=None, help="also write the output to this file")
    args = parser.parse_args(argv)
    table, summary, n_tries = study(args.table, args.news_db, args.ledger)
    text = "\n".join([
        "# Gate 3 under each broker's cost (2026-12-07)", "",
        "Round 3, Task 2.2. Facts only: no ledger row, no pass mark, no bench change; gates 4 and 5 "
        "not run. Script: `scripts/study_gate3_by_broker.py`.", "",
        table, "",
        summary, "",
        f"Each cell: the Sharpe a year after costs on the purged out-of-sample periods, the deflated "
        f"Sharpe with the ledger's {n_tries} tries, and whether it reaches {gates.GATE_DEFLATED_SHARPE}. "
        f"Round trips charged: {round_trips()}. Long-short adds moomoo's stock loan at "
        f"{fees.MOOMOO_STOCK_LOAN_RATE:.0%} a year (assumed, as in the bench). In-sample rows only "
        f"(forward window ends before {HOLDOUT_START}); the table is cut at that date first, so the "
        "hold-out is never read. Rows: round 1's gate 3 rows from "
        "`2026-12-07-cost-by-trade-size.md` and `peer_lag` at 5 days (round 3, job 1060); the table is "
        "today's `table_1d.parquet`.", ""])
    print(text)
    if args.out:
        args.out.write_text(text, encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
