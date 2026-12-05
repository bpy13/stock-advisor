"""Signal test bench: python -m stock_advisor.bench_cli plan|run ...

`plan` writes the ledger row a run needs (gate 1). `run` takes one signal variant through the
five gates (`bench/gates.py`) and writes `docs/study-results/<date>-<signal>.md`. With
`--dry-run` it uses a synthetic table and a throw-away ledger, so nothing tracked changes.
"""

from __future__ import annotations

import argparse
import logging
import sys
import tempfile
from pathlib import Path

import pandas as pd

from .bench import ledger
from .bench.config import DATA_DIR, LEDGER_PATH
from .bench.gates import GateError, run_gates
from .bench.signals import REGISTRY, get, stock_table, synthetic_table
from .news.settings import DEFAULT_DB_PATH

STUDY_DIR = Path(__file__).resolve().parent.parent / "docs" / "study-results"


def _release(ledger_path: Path, signal: str, variant: str, horizon: str) -> None:
    """Set a row the failed run left `running` back to `planned`, so it can run again."""
    for row in ledger.read_rows(ledger_path):
        if (row["signal"], row["variant"], row["horizon"], row["status"]) == (signal, variant, horizon, "running"):
            ledger.update_row(row["id"], ledger_path, status="planned")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="bench_cli", description=__doc__.split("\n\n")[1])
    sub = parser.add_subparsers(dest="command", required=True)

    plan = sub.add_parser("plan", help="add the ledger row a run needs")
    plan.add_argument("--signal", required=True, choices=sorted(REGISTRY))
    plan.add_argument("--variant", required=True)
    plan.add_argument("--horizon", default="5d", help="1d, 5d or 1b (default 5d)")
    plan.add_argument("--reason", required=True, help="why this signal could work, in a sentence")
    plan.add_argument("--universe", default="watchlist")
    plan.add_argument("--asked-by", default="")
    plan.add_argument("--new-variant", action="store_true", help="the variant text was changed on purpose")
    plan.add_argument("--ledger", type=Path, default=LEDGER_PATH)

    run = sub.add_parser("run", help="take one signal variant through the five gates")
    run.add_argument("--signal", required=True, choices=sorted(REGISTRY))
    run.add_argument("--variant", default=None, help="default: the signal's first variant")
    run.add_argument("--horizon", default="5d")
    run.add_argument("--universe", default="watchlist")
    run.add_argument("--table", type=Path, default=DATA_DIR / "table_1d.parquet")
    run.add_argument("--ledger", type=Path, default=LEDGER_PATH)
    run.add_argument("--out", type=Path, default=STUDY_DIR)
    run.add_argument("--news-db", type=Path, default=DEFAULT_DB_PATH, help="for filing_8k (read-only)")
    run.add_argument("--dry-run", action="store_true", help="synthetic table, throw-away ledger")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")

    if args.command == "plan":
        signal = get(args.signal)
        if args.variant not in signal.variants:
            parser.error(f"{args.signal} has no variant {args.variant!r}; known: {sorted(signal.variants)}")
        try:
            row_id = ledger.append_planned(signal.name, signal.family, args.variant, args.horizon,
                                           args.universe, args.reason, args.asked_by,
                                           args.new_variant, path=args.ledger)
        except ledger.LedgerError as exc:
            print(f"refused: {exc}", file=sys.stderr)
            return 2
        print(f"ledger {row_id}: {signal.name}/{args.variant}/{args.horizon} planned")
        return 0

    signal = get(args.signal)
    variant = args.variant or next(iter(signal.variants))
    if args.dry_run:
        table = synthetic_table()
        tmp = Path(tempfile.mkdtemp(prefix="bench-dry-run-"))
        ledger_path = tmp / "signals.csv"
        ledger_path.write_text(",".join(ledger.COLUMNS) + "\n", encoding="utf-8")
        ledger.append_planned(signal.name, signal.family, variant, args.horizon, args.universe,
                              signal.reason or "dry run", "bench_cli --dry-run", path=ledger_path)
        print(f"dry run: synthetic table of {table['symbol'].nunique()} symbols, ledger {ledger_path}")
    else:
        if not args.table.exists():
            print(f"no table at {args.table}; build it with python -m stock_advisor.bench.table", file=sys.stderr)
            return 2
        table = stock_table(pd.read_parquet(args.table), args.news_db)
        ledger_path = args.ledger
    try:
        result = run_gates(signal, variant, args.horizon, table, ledger_path, args.out, args.universe,
                           dry_run=args.dry_run)
    except GateError as exc:
        _release(ledger_path, signal.name, variant, args.horizon)
        print(f"cannot run: {exc}", file=sys.stderr)
        return 2
    for row in result.rows:
        verdict = "pass" if row.passed else "FAIL" if row.passed is False else "info"
        print(f"gate {row.gate} {verdict:4} {row.check}: {row.value} [{row.mark}]")
    print(f"stopped at gate {result.stopped_at}" if result.stopped_at else "all five gates passed")
    print(f"report: {result.report_path}")
    return 1 if result.stopped_at else 0


if __name__ == "__main__":
    sys.exit(main())
