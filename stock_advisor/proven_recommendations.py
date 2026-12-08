"""Recommendations from the signals that passed the five gates (round 19 Task 1.1, round 21 Task 1.1).

Once a night, at the end of the 22:00 run (`scripts/record_minutes.py`), `nightly_lines` loads
the bench table and `recommend` scores it with the bench's own signal code for each entry of
`proven.PROVEN`. The report and the dashboard only read the log (`section_lines`); they never
load the table.

The rules (round 21's decisions on round 19's review):
- Each market is scored on its own latest session, so a market one session ahead never
  leaves the other market's names without a score.
- A run is keyed by signal, market and the session scored (table `recommendation_runs`): one
  session is logged once however often, or at whatever clock time, it runs. One more key,
  market `ALL` on the newest pooled session, stops a market that catches up later from
  changing the basket twice on one scheduled session (round 21 Task 2.1).
- The basket follows the schedule the bench proved: it changes only on every `horizon`-th
  session counted from the entry's start date (the table's sessions, both markets pooled, as
  gate 3 counts its periods). On other sessions nothing new is logged. Ties go to the higher
  score at the previous change of the basket, then the symbol (as in gate 3).
- Rows logged before an entry's start date are not its holdings.
- A table older than a market's latest stored session is refused with one log line.

The proven set is empty today: the nightly step does one check and the section shows
`NONE_YET`. Nothing here sends a message; wiring Telegram waits for the first signal that passes.
"""

from __future__ import annotations

import sqlite3
from datetime import datetime, timezone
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
LOG_PREFIX = "proven recommendations:"
POOLED = "ALL"  # the market name of a run key on the pooled session (both markets' sessions)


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


def _check_entries() -> None:
    names = [entry.signal for entry in proven.PROVEN]
    if len(names) != len(set(names)):  # the log is keyed by signal, so two entries would mix
        raise ValueError(f"proven entries share a signal: {sorted({n for n in names if names.count(n) > 1})}")


def _logged(entry: proven.ProvenEntry, db_path: Path) -> pd.DataFrame:
    """The entry's logged rows from its start date on; earlier rows belong to an older entry."""
    if not db_path.exists():
        return pd.DataFrame(columns=live_record.REC_COLUMNS)
    with sqlite3.connect(db_path) as conn:
        conn.execute(live_record._REC_SCHEMA)
        return pd.read_sql_query(
            "SELECT * FROM recommendations WHERE signal = ? AND computed_at >= ? ORDER BY computed_at",
            conn, params=(entry.signal, entry.start.isoformat()))


def _held(log: pd.DataFrame) -> set[str]:
    """Names whose latest logged action is BUY or HOLD."""
    latest = log.groupby("symbol")["action"].last()
    return set(latest[latest.isin(["BUY", "HOLD"])].index)


def _as_of(table: pd.DataFrame, scores: pd.Series, when) -> tuple[pd.DataFrame, pd.Series]:
    """(rows, scores by symbol) with each market at its own latest session on or before `when`."""
    col = gates.date_column(table)
    rows = table[table[col] <= when]
    rows = rows[rows[col] == rows.groupby("market")[col].transform("max")]
    return rows, pd.Series(scores.reindex(rows.index).to_numpy(dtype=float),
                           index=rows["symbol"].to_numpy())


def _holdings(entry: proven.ProvenEntry, event: bool, scores: pd.Series, prev: pd.Series,
              held: set[str]) -> set[str]:
    """The names the holding rule keeps after one change's scores (as gate 3 holds them).

    Ties go to the higher score at the previous change, then the symbol. Fewer usable stocks
    than the bench needs keep the holdings as they were."""
    usable = scores.dropna()
    if len(usable) < gates.MIN_MARKET_SYMBOLS:
        return set(held)
    before = prev.reindex(usable.index).fillna(-np.inf)
    order = sorted(usable.index, key=lambda name: (-usable[name], -before[name], name))
    if entry.positions is None:
        s = usable.reindex(order).to_numpy()
        held_idx = frozenset(i for i, name in enumerate(order) if name in held)
        # _groups sorts stably, so the tie order above stands
        _, top, _ = gates._groups(s, np.arange(len(s)), entry.top_fraction, event,
                                  entry.exit_mark, held_idx)
        return {order[i] for i in top}
    # A basket (gates.basket_holdings): keep holdings inside the exit band, fill free slots
    # with the best-scored names.
    if event:
        order = [name for name in order if usable[name] > 0]
    band = entry.positions if entry.exit_mark is None else max(
        entry.positions, int(round(len(usable) * entry.exit_mark)))
    keep = held & set(order[:band])
    fill = [name for name in order if name not in keep][:entry.positions - len(keep)]
    return keep | set(fill)


def _done_sessions(signal: str, db_path: Path) -> set[tuple[str, str]]:
    if not db_path.exists():
        return set()
    with sqlite3.connect(db_path) as conn:
        conn.execute(live_record._RUN_SCHEMA)
        return set(conn.execute("SELECT market, session FROM recommendation_runs WHERE signal = ?",
                                (signal,)).fetchall())


def recommend(table: pd.DataFrame, now: Optional[datetime] = None,
              db_path: Path = live_record.DB_PATH) -> list[dict]:
    """Run every proven entry once on the bench's daily table (`stock_table` rows).

    Returns one result per entry: signal, session (the newest scored session), status
    ("logged", "already logged", "off schedule" or "not started") and the actions logged
    by this run (recommendations rows plus the entry's variant, horizon and ledger row)."""
    now = now or datetime.now(timezone.utc)
    _check_entries()
    col = gates.date_column(table)
    out = []
    for entry in proven.PROVEN:
        signal = _bench_signal(entry)
        start = pd.Timestamp(entry.start)
        sessions = np.sort(table.loc[table[col] >= start, col].unique())
        newest = table[col].max()
        result = {"signal": entry.signal, "session": pd.Timestamp(newest).date().isoformat(),
                  "actions": []}
        out.append(result)
        if not len(sessions):
            result["status"] = "not started"
            continue
        scores = signal.variants[entry.variant](table, entry.horizon)
        latest, session = _as_of(table, scores, newest)
        markets = latest.groupby("market")[col].max()
        keys = [(m, pd.Timestamp(d).date().isoformat()) for m, d in markets.items()]
        # The schedule counts pooled sessions, so a change is also keyed by the pooled session:
        # a market catching up without a new pooled session must not change the basket again.
        keys.append((POOLED, result["session"]))
        done = _done_sessions(entry.signal, db_path)
        if set(keys) <= done:
            result["status"] = "already logged"
            continue
        step = gates.horizon_steps(entry.horizon)
        i = len(sessions) - 1  # the newest session's place in the schedule
        if (POOLED, result["session"]) in done:
            live_record.record_recommendations(entry.signal, [], now, db_path, sessions=keys)
            result["status"] = "already logged"
            continue
        if i % step:
            live_record.record_recommendations(entry.signal, [], now, db_path, sessions=keys)
            result["status"] = "off schedule"
            continue
        prev = _as_of(table, scores, sessions[i - step])[1] if i >= step else pd.Series(dtype=float)
        log = _logged(entry, db_path)
        held = _held(log)
        new = _holdings(entry, signal.event, session, prev, held)
        actions = ([(s, "BUY") for s in sorted(new - held)] + [(s, "HOLD") for s in sorted(new & held)]
                   + [(s, "SELL") for s in sorted(held - new)])
        market_of = dict(zip(latest["symbol"], latest["market"]))
        items = [(symbol, market_of.get(symbol) or log.loc[log["symbol"] == symbol, "market"].iloc[-1],
                  action) for symbol, action in actions]
        rows = live_record.record_recommendations(entry.signal, items, now, db_path, sessions=keys)
        result["status"] = "logged"
        result["actions"] = [{**row, "variant": entry.variant, "horizon": entry.horizon,
                              "ledger_id": entry.ledger_id} for row in rows]
    return out


def _load_bench_table() -> pd.DataFrame:
    from .news.settings import DEFAULT_DB_PATH

    return signals.stock_table(pd.read_parquet(TABLE_PATH), DEFAULT_DB_PATH)


def _latest_stored(table: pd.DataFrame) -> dict[str, pd.Timestamp]:
    """Each market's latest daily session in the price store, over the table's symbols."""
    from . import price_store

    out: dict[str, pd.Timestamp] = {}
    for market, symbols in table.groupby("market")["symbol"].unique().items():
        ends = [bars.index.max() for bars in (price_store.read_bars(s, "1d") for s in symbols)
                if not bars.empty]
        if ends:
            out[market] = pd.Timestamp(max(ends))
    return out


def nightly_lines(load_table: Callable[[], pd.DataFrame] = _load_bench_table,
                  latest_stored: Callable[[pd.DataFrame], dict] = _latest_stored,
                  now: Optional[datetime] = None, db_path: Path = live_record.DB_PATH) -> list[str]:
    """The nightly step: compute once and log; return the lines for the recorder log.

    Raises on a failure; the caller (`record_minutes.record_proven`) logs it."""
    if not proven.PROVEN:
        return [f"{LOG_PREFIX} the proven set is empty; nothing computed"]
    table = load_table()
    col = gates.date_column(table)
    have = table.groupby("market")[col].max()
    stale = [f"{m} table {pd.Timestamp(have[m]).date()} < store {stored.date()}"
             for m, stored in sorted(latest_stored(table).items())
             if m in have.index and pd.Timestamp(have[m]) < stored]
    if stale:
        return [f"{LOG_PREFIX} SKIPPED, the bench table is older than the price store "
                f"({'; '.join(stale)}); rebuild it with python -m stock_advisor.bench.table --interval 1d"]
    lines = []
    for r in recommend(table, now, db_path):
        counts = {a: sum(x["action"] == a for x in r["actions"]) for a in ("BUY", "HOLD", "SELL")}
        tally = f" ({counts['BUY']} BUY, {counts['HOLD']} HOLD, {counts['SELL']} SELL)" \
            if r["status"] == "logged" else ""
        lines.append(f"{LOG_PREFIX} {r['signal']} session {r['session']}: {r['status']}{tally}")
    return lines


def section_lines(db_path: Optional[Path] = None) -> list[str]:
    """The "Proven signals" section of the report and the dashboard: its title, then
    `NONE_YET` while the proven set is empty, else each entry's latest logged change.

    It reads the log only (`live_record.DB_PATH` by default); the nightly run computes."""
    if not proven.PROVEN:
        return [SECTION_TITLE, NONE_YET]
    _check_entries()
    db_path = db_path or live_record.DB_PATH
    lines = []
    for entry in proven.PROVEN:
        log = _logged(entry, db_path)
        if log.empty:
            lines.append(f"{entry.signal} {entry.variant}: no recommendation logged yet.")
            continue
        last = log[log["computed_at"] == log["computed_at"].iloc[-1]]
        lines += [f"{a['action']} {a['symbol']} ({entry.signal} {entry.variant}, {entry.horizon}, "
                  f"ledger {entry.ledger_id}; computed {a['computed_at']}, "
                  f"first tradable {a['first_tradable_at']})" for a in last.to_dict("records")]
    return [SECTION_TITLE, *lines]
