"""Ledger of every signal test: a row is written before the run, failures stay.

The file is tracked, so it never names a holding: the "universe" column holds a
group such as "watchlist" or "HSI members".
"""

from __future__ import annotations

import csv
import os
import re
from datetime import date
from pathlib import Path
from typing import Dict, List, Optional, Set

from ..market_data import normalize_symbol
from ..portfolio import DATA_TRANSACTIONS_PATH
from ..transactions import load_transactions, normalize_transaction_ticker
from .config import LEDGER_PATH

COLUMNS = [
    "id", "date", "signal", "family", "variant", "reason", "horizon", "universe",
    "asked_by", "status", "gate_reached", "result", "report_path", "holdout_opened_at",
]
STATUSES = ("planned", "running", "passed", "failed", "skipped")


class LedgerError(ValueError):
    """A ledger row was refused."""


def read_rows(path: Path = LEDGER_PATH) -> List[Dict[str, str]]:
    with Path(path).open("r", encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def _write_rows(rows: List[Dict[str, str]], path: Path) -> None:
    # Write a temporary file, then swap it in: a crash mid-write never truncates the ledger.
    path = Path(path)
    tmp = path.with_name(path.name + ".tmp")
    with tmp.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=COLUMNS)
        writer.writeheader()
        writer.writerows(rows)
    os.replace(tmp, path)


def held_symbols(transactions_path: Path = DATA_TRANSACTIONS_PATH) -> Set[str]:
    """Symbols (and bare codes) in the user's transaction file; empty if absent."""
    if not Path(transactions_path).exists():
        return set()
    held: Set[str] = set()
    for tx in load_transactions(transactions_path):
        held.add(normalize_symbol(normalize_transaction_ticker(tx.ticker, tx.currency)))
        held.add(tx.ticker.strip().upper())
    return held


def _check_universe(universe: str, transactions_path: Path) -> None:
    held = held_symbols(transactions_path)
    for token in re.split(r"[,;\s]+", universe.upper()):
        if token and token in held:
            raise LedgerError("universe names a holding; use a group name such as 'watchlist'")


def append_planned(
    signal: str,
    family: str,
    variant: str,
    horizon: str,
    universe: str,
    reason: str = "",
    asked_by: str = "",
    new_variant: bool = False,
    path: Path = LEDGER_PATH,
    transactions_path: Path = DATA_TRANSACTIONS_PATH,
) -> str:
    """Add a `planned` row before a run and return its id.

    A second planned row for the same signal, variant and horizon is refused
    unless `new_variant` says the variant text was changed on purpose.
    """
    _check_universe(universe, transactions_path)
    rows = read_rows(path)
    if not new_variant and any(
        (r["signal"], r["variant"], r["horizon"]) == (signal, variant, horizon) for r in rows
    ):
        raise LedgerError(f"{signal}/{variant}/{horizon} is already in the ledger")
    row_id = f"L{len(rows) + 1:04d}"
    row = dict.fromkeys(COLUMNS, "")
    row.update(
        id=row_id, date=date.today().isoformat(), signal=signal, family=family,
        variant=variant, reason=reason, horizon=horizon, universe=universe,
        asked_by=asked_by, status="planned",
    )
    with Path(path).open("a", encoding="utf-8", newline="") as handle:
        csv.DictWriter(handle, fieldnames=COLUMNS).writerow(row)
    return row_id


def update_row(row_id: str, path: Path = LEDGER_PATH, **fields: str) -> None:
    """Set fields on one row (status, gate_reached, result, ...); other rows keep their text."""
    if "status" in fields and fields["status"] not in STATUSES:
        raise LedgerError(f"unknown status {fields['status']!r}")
    unknown = set(fields) - set(COLUMNS) - {"id"}
    if unknown or "id" in fields:
        raise LedgerError(f"cannot set {sorted(unknown | ({'id'} & set(fields)))}")
    rows = read_rows(path)
    for row in rows:
        if row["id"] == row_id:
            row.update({k: str(v) for k, v in fields.items()})
            _write_rows(rows, path)
            return
    raise LedgerError(f"no row {row_id}")


def reopen_skipped(row_id: str, note: str, path: Path = LEDGER_PATH) -> None:
    """Set a `skipped` row back to `planned`, keeping its id; a dated note joins its result.

    Only a skipped row (never run) may be reopened: a run's failure stays in the ledger.
    """
    row = next((r for r in read_rows(path) if r["id"] == row_id), None)
    if row is None:
        raise LedgerError(f"no row {row_id}")
    if row["status"] != "skipped":
        raise LedgerError(f"{row_id} is {row['status']}, not skipped")
    dated = f"{date.today().isoformat()}: {note}"
    result = f"skipped before: {row['result']}; {dated}" if row["result"] else dated
    update_row(row_id, path, status="planned", gate_reached="", result=result)


def count_tries(path: Path = LEDGER_PATH) -> int:
    """Tries so far for the deflated Sharpe: distinct (signal, variant) pairs, not counting skipped rows.

    One pair tested at several horizons counts once. The stock lead's working default from
    round 10 (2026-12-07) while the owner's inbox card on the count is open; it was
    `count_families()` before.
    """
    return len({(r["signal"], r["variant"]) for r in read_rows(path) if r["status"] != "skipped"})


def count_families(family: Optional[str] = None, path: Path = LEDGER_PATH) -> int:
    """The count used up to round 9, for the reports that quote it; skipped rows not counted.

    With no argument: distinct signal families tried. With `family`: distinct
    signals tried inside that family.
    """
    rows = [r for r in read_rows(path) if r["status"] != "skipped"]
    if family is None:
        return len({r["family"] for r in rows})
    return len({r["signal"] for r in rows if r["family"] == family})


def count_variants(signal: str, path: Path = LEDGER_PATH) -> int:
    """Distinct variants of one signal (fifty variants of one idea are not fifty tries)."""
    return len({r["variant"] for r in read_rows(path) if r["signal"] == signal})
