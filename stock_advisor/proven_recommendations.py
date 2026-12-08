"""Today's recommendations from the signals that passed the five gates (round 19, Task 1.1).

For each entry of `proven.PROVEN`, `recommend` scores the bench table's latest session with the
bench's own signal code, applies the holding rule gate 3 judged to the holdings the
recommendation log shows, and returns BUY (a name entering), HOLD (a name kept) and SELL (a
name leaving). Each entry's actions go into the log in one transaction
(`live_record.record_recommendations`) before they are returned. A second run on the same day
writes nothing and returns what the first run logged.

The proven set is empty today, so the report and the dashboard show `NONE_YET`. Nothing here
sends a message; wiring Telegram waits for the first signal that passes.
"""

from __future__ import annotations

import sqlite3
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Callable, Optional

import numpy as np
import pandas as pd

from . import live_record, proven
from .bench import gates, signals
from .bench.config import DATA_DIR

SECTION_TITLE = "Proven signals"
NONE_YET = ("No signal has passed the five gates yet; the labels below come from "
            "unproven rules.")
TABLE_PATH = DATA_DIR / "table_1d.parquet"


def _bench_signal(entry: proven.ProvenEntry) -> signals.Signal:
    try:
        signal = signals.get(entry.signal)
    except KeyError:
        raise ValueError(f"proven entry {entry.signal!r}: the bench has no such signal") from None
    if entry.variant not in signal.variants:
        raise ValueError(f"proven entry {entry.signal!r}: the bench has no variant {entry.variant!r}")
    if (entry.top_fraction is None) == (entry.positions is None):
        raise ValueError(f"proven entry {entry.signal!r}: give a top fraction or positions, not both")
    return signal


def _logged(entry: proven.ProvenEntry, db_path: Path) -> pd.DataFrame:
    if not db_path.exists():
        return pd.DataFrame(columns=live_record.REC_COLUMNS)
    with sqlite3.connect(db_path) as conn:
        conn.execute(live_record._REC_SCHEMA)
        return pd.read_sql_query("SELECT * FROM recommendations WHERE signal = ? ORDER BY computed_at",
                                 conn, params=(entry.signal,))


def _held(log: pd.DataFrame, today: date) -> set[str]:
    """Names whose latest action before `today` (UTC date) is BUY or HOLD."""
    before = log[log["computed_at"] < today.isoformat()]
    latest = before.groupby("symbol")["action"].last()
    return set(latest[latest.isin(["BUY", "HOLD"])].index)


def _holdings(entry: proven.ProvenEntry, event: bool, scores: pd.Series, held: set[str]) -> set[str]:
    """The names the holding rule keeps after one session's scores (as gate 3 holds them).

    Fewer usable stocks than the bench needs keep the holdings as they were."""
    usable = scores.dropna()
    if len(usable) < gates.MIN_MARKET_SYMBOLS:
        return set(held)
    symbols, s = usable.index.to_numpy(), usable.to_numpy(dtype=float)
    if entry.positions is None:
        held_idx = frozenset(i for i, name in enumerate(symbols) if name in held)
        _, top, _ = gates._groups(s, np.arange(len(s)), entry.top_fraction, event,
                                  entry.exit_mark, held_idx)
        return {symbols[i] for i in top}
    # A basket (gates.basket_holdings): keep holdings inside the exit band, fill free slots
    # with the best-scored names; ties go to the symbol.
    order = [name for _, name in sorted(zip(-s, symbols))]
    if event:
        order = [name for name in order if usable[name] > 0]
    band = entry.positions if entry.exit_mark is None else max(
        entry.positions, int(round(len(usable) * entry.exit_mark)))
    keep = held & set(order[:band])
    fill = [name for name in order if name not in keep][:entry.positions - len(keep)]
    return keep | set(fill)


def _action(entry: proven.ProvenEntry, row: dict) -> dict:
    return {**row, "variant": entry.variant, "horizon": entry.horizon, "ledger_id": entry.ledger_id}


def recommend(today: date, table: pd.DataFrame, now: Optional[datetime] = None,
              db_path: Path = live_record.DB_PATH) -> list[dict]:
    """Today's actions of every proven entry, each logged before it is returned.

    `today` is the UTC date of the run; `table` the bench's daily table (`stock_table` rows).
    An action is a recommendations row plus the entry's variant, horizon and ledger row."""
    now = now or datetime.now(timezone.utc)
    names = [entry.signal for entry in proven.PROVEN]
    if len(names) != len(set(names)):  # the log is keyed by signal, so two entries would mix
        raise ValueError(f"proven entries share a signal: {sorted({n for n in names if names.count(n) > 1})}")
    out = []
    for entry in proven.PROVEN:
        signal = _bench_signal(entry)
        log = _logged(entry, db_path)
        done = log[log["computed_at"].str.startswith(today.isoformat())]
        if not done.empty:  # this day already ran: return what it logged
            out += [_action(entry, row) for row in done.to_dict("records")]
            continue
        scores = signal.variants[entry.variant](table, entry.horizon)
        col = gates.date_column(table)
        latest = table[table[col] == table[col].max()]
        session = pd.Series(scores.reindex(latest.index).to_numpy(dtype=float),
                            index=latest["symbol"].to_numpy())
        market_of = dict(zip(latest["symbol"], latest["market"]))
        held = _held(log, today)
        new = _holdings(entry, signal.event, session, held)
        actions = ([(s, "BUY") for s in sorted(new - held)] + [(s, "HOLD") for s in sorted(new & held)]
                   + [(s, "SELL") for s in sorted(held - new)])
        items = [(symbol, market_of.get(symbol) or log.loc[log["symbol"] == symbol, "market"].iloc[-1],
                  action) for symbol, action in actions]
        rows = live_record.record_recommendations(entry.signal, items, now, db_path)
        out += [_action(entry, row) for row in rows]
    return out


def _load_bench_table() -> pd.DataFrame:
    from .news.settings import DEFAULT_DB_PATH

    return signals.stock_table(pd.read_parquet(TABLE_PATH), DEFAULT_DB_PATH)


def section_lines(load_table: Callable[[], pd.DataFrame] = _load_bench_table,
                  now: Optional[datetime] = None, db_path: Path = live_record.DB_PATH) -> list[str]:
    """The "Proven signals" section of the report and the dashboard: its title, then
    `NONE_YET` while the proven set is empty, else one line per action of today."""
    if not proven.PROVEN:
        return [SECTION_TITLE, NONE_YET]
    now = now or datetime.now(timezone.utc)
    actions = recommend(now.astimezone(timezone.utc).date(), load_table(), now, db_path)
    lines = [f"{a['action']} {a['symbol']} ({a['signal']} {a['variant']}, {a['horizon']}, ledger "
             f"{a['ledger_id']}; computed {a['computed_at']}, first tradable {a['first_tradable_at']})"
             for a in actions]
    return [SECTION_TITLE, *(lines or ["No action today."])]
