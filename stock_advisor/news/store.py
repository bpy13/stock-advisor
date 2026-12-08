"""SQLite store for news items, their scores and the events they form."""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Iterable, List, Optional, Tuple, Union

from stock_advisor.news.models import Event, ItemScore, NewsItem, ensure_utc
from stock_advisor.news.settings import DEFAULT_DB_PATH

# Fixed-width UTC text so that string order equals time order in SQL comparisons.
_TIME_FORMAT = "%Y-%m-%dT%H:%M:%S.%f+00:00"

# Migration note (Task 8.2, 2026-12-05): scores and events had a column `high_impact` (a FinBERT
# tone and source-count rule). Claude labels replace it: an event is severe when a member story
# has a label "relevant" with severity 3 (`SEVERE_EVENT_SQL`). Databases created before keep the
# column; nothing reads or writes it any more, and no column or row is dropped. New inserts leave
# it at its default 0.
RETIRED_COLUMN = "high_impact"  # in scores and events of older databases; unread

# SQLite keeps news.db-wal at its largest size ever unless told otherwise. When a reader holds an
# old snapshot the WAL cannot restart and grows (13 GB on 2026-12-08); with this limit the next
# restart after the reader lets go trims the file back. Set per connection, not stored in the file.
WAL_SIZE_LIMIT = 64 * 1024 * 1024

_SCHEMA = """
CREATE TABLE IF NOT EXISTS items (
    id TEXT PRIMARY KEY,
    source TEXT NOT NULL,
    published_at TEXT NOT NULL,
    title TEXT NOT NULL,
    url TEXT NOT NULL DEFAULT '',
    summary TEXT NOT NULL DEFAULT '',
    symbols TEXT NOT NULL DEFAULT '[]',
    language TEXT NOT NULL DEFAULT 'en',
    body TEXT,
    time_precision TEXT NOT NULL DEFAULT 'exact',
    event_items TEXT NOT NULL DEFAULT '[]'
);
CREATE INDEX IF NOT EXISTS idx_items_time ON items (published_at);
CREATE INDEX IF NOT EXISTS idx_items_source_time ON items (source, published_at);

CREATE TABLE IF NOT EXISTS scores (
    item_id TEXT PRIMARY KEY REFERENCES items (id),
    tone_pos REAL,
    tone_neg REAL,
    tone_neu REAL,
    tone REAL,
    category TEXT,
    embedding BLOB,
    event_id TEXT
);
CREATE INDEX IF NOT EXISTS idx_scores_event ON scores (event_id);

CREATE TABLE IF NOT EXISTS events (
    id TEXT PRIMARY KEY,
    started_at TEXT NOT NULL,
    category TEXT,
    title TEXT NOT NULL DEFAULT '',
    n_items INTEGER NOT NULL DEFAULT 0,
    n_sources INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_events_time ON events (started_at);

-- Calls made to rate-capped APIs, per source and UTC day (see NewsStore.spend_call).
CREATE TABLE IF NOT EXISTS api_calls (
    source TEXT NOT NULL,
    day TEXT NOT NULL,
    calls INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (source, day)
);

-- How far a backfill has got per source. The newest stored item is not enough, because a
-- --recent run stores items from today and would make a backfill skip all of history.
CREATE TABLE IF NOT EXISTS backfill_cursor (
    source TEXT PRIMARY KEY,
    cursor TEXT NOT NULL
);

-- Telegram alerts already handled, so an event is never alerted twice (Task 5.4).
-- kind: 'alert' (message sent) or 'suppressed' (over the hourly limit; not sent).
CREATE TABLE IF NOT EXISTS sent_alerts (
    event_id TEXT PRIMARY KEY,
    sent_at TEXT NOT NULL,
    kind TEXT NOT NULL DEFAULT 'alert'
);

-- Claude labels per story and prompt version (news/label.py). Each row also holds the tokens
-- and US$ cost of the requests behind it (a retry included), so the month's spend is a SUM
-- here; api_calls stays a per-day call counter. status: 'ok', or 'error' when the answer
-- still did not fit the schema after one retry (the label columns are then NULL).
CREATE TABLE IF NOT EXISTS labels (
    item_id TEXT NOT NULL REFERENCES items (id),
    prompt_version TEXT NOT NULL,
    status TEXT NOT NULL,
    relevant INTEGER,
    event_type TEXT,
    novelty TEXT,
    severity INTEGER,
    model TEXT NOT NULL,
    tokens_in INTEGER NOT NULL,
    tokens_out INTEGER NOT NULL,
    cost_usd REAL NOT NULL,
    labelled_at TEXT NOT NULL,
    PRIMARY KEY (item_id, prompt_version)
);
CREATE INDEX IF NOT EXISTS idx_labels_time ON labels (labelled_at);

-- Short-selling files (Task 6.3). `position` is the shares sold short (a reported position
-- or a day's short volume, by source); `value` is its money value where the file gives one;
-- `total_volume` is the day's traded volume where the file gives one.
CREATE TABLE IF NOT EXISTS short_selling (
    symbol TEXT NOT NULL,
    date TEXT NOT NULL,
    source TEXT NOT NULL,
    position REAL NOT NULL,
    value REAL,
    total_volume REAL,
    PRIMARY KEY (symbol, date, source)
);

-- CFTC Commitments of Traders (Task R4): one row per futures market and report date (a Tuesday).
-- `symbol` is the watchlist symbol the market stands for. Non-commercial = speculators.
CREATE TABLE IF NOT EXISTS cot_positions (
    contract_code TEXT NOT NULL,
    date TEXT NOT NULL,
    symbol TEXT NOT NULL,
    open_interest REAL NOT NULL,
    noncomm_long REAL NOT NULL,
    noncomm_short REAL NOT NULL,
    comm_long REAL NOT NULL,
    comm_short REAL NOT NULL,
    PRIMARY KEY (contract_code, date)
);

-- Candidates (Task 3.3, proposal 2026-12-05 section 6.3): live information (a filing, an
-- official feed item, the owner's share) that names a stock, raised before any news confirms it.
-- One row per source evidence and symbol. Times are UTC text. raised_at is this PC's clock when
-- it stored the item; page_time is the source's own time. verify_by_1h is raised_at + 60 min;
-- verify_by_close is the next close, the deadline for both the 1-day and the 5-day horizon.
-- status: unverified, confirmed, rejected, expired. never_alerts = 1 for the owner's shares.
-- move_weight, late, match_only and weighed_at are filled by the check of Task 3.4
-- (news/candidates.py check_candidates); weighed_at is NULL until the bars were read.
CREATE TABLE IF NOT EXISTS candidates (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    raised_at TEXT NOT NULL,
    kind TEXT NOT NULL,
    symbol TEXT NOT NULL,
    market TEXT NOT NULL,
    claim TEXT NOT NULL,
    evidence TEXT NOT NULL,
    item_id TEXT NOT NULL,
    page_time TEXT,
    first_tradable_at TEXT,
    verify_by_1h TEXT NOT NULL,
    verify_by_close TEXT,
    status TEXT NOT NULL DEFAULT 'unverified',
    confirming_item_id TEXT,
    confirmed_at TEXT,
    move_weight INTEGER NOT NULL DEFAULT 0,
    late INTEGER NOT NULL DEFAULT 0,
    never_alerts INTEGER NOT NULL DEFAULT 0,
    match_only INTEGER NOT NULL DEFAULT 0,
    weighed_at TEXT,
    links TEXT,
    UNIQUE (evidence, symbol)
);
CREATE INDEX IF NOT EXISTS idx_candidates_status ON candidates (status, raised_at);

-- Triggered web searches (Task 3.6, news/search.py): one row per paid Claude call, keyed by the
-- story that triggered it and the symbol asked about, so a trigger is searched once. Its tokens,
-- searches and US$ cost are the log the monthly ceiling sums. status: 'claim' (a candidate of
-- kind 'search' was raised, candidate_id), 'nothing' (no datable report found) or 'error'.
-- links holds the cited URLs as JSON.
CREATE TABLE IF NOT EXISTS searches (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    item_id TEXT NOT NULL,
    symbol TEXT NOT NULL,
    trigger TEXT NOT NULL,
    asked_at TEXT NOT NULL,
    model TEXT NOT NULL,
    question TEXT NOT NULL,
    status TEXT NOT NULL,
    claim TEXT,
    links TEXT NOT NULL DEFAULT '[]',
    tokens_in INTEGER NOT NULL,
    tokens_out INTEGER NOT NULL,
    searches INTEGER NOT NULL,
    cost_usd REAL NOT NULL,
    candidate_id INTEGER,
    UNIQUE (item_id, symbol)
);
CREATE INDEX IF NOT EXISTS idx_searches_time ON searches (asked_at);
"""


def _to_text(moment: datetime) -> str:
    return ensure_utc(moment).strftime(_TIME_FORMAT)


def _from_text(text: str) -> datetime:
    return datetime.strptime(text, _TIME_FORMAT).replace(tzinfo=timezone.utc)


# True for an event `e` when one of its member stories has a good label under the current prompt
# version that says relevant and severity 3. A story without a label counts as not severe.
SEVERE_EVENT_SQL = (
    "EXISTS (SELECT 1 FROM scores sv JOIN labels lv ON lv.item_id = sv.item_id "
    "JOIN items iv ON iv.id = sv.item_id "
    "WHERE sv.event_id = e.id AND lv.prompt_version = ? AND lv.status = 'ok' "
    "AND lv.relevant = 1 AND lv.severity = 3 AND iv.source <> 'research_inbox')"
)  # the owner's shares (research_inbox) never make an event severe, so they never reach Telegram


def _prompt_version() -> str:
    from stock_advisor.news.label import PROMPT_VERSION  # label.py imports this module

    return PROMPT_VERSION


def _row_to_item(row: sqlite3.Row) -> NewsItem:
    return NewsItem(
        id=row["id"],
        source=row["source"],
        published_at=_from_text(row["published_at"]),
        title=row["title"],
        url=row["url"],
        summary=row["summary"],
        symbols=json.loads(row["symbols"]),
        language=row["language"],
        body=row["body"],
        time_precision=row["time_precision"],
        event_items=json.loads(row["event_items"]),
    )


def _row_to_score(row: sqlite3.Row) -> ItemScore:
    return ItemScore(
        item_id=row["item_id"],
        tone_pos=row["tone_pos"],
        tone_neg=row["tone_neg"],
        tone_neu=row["tone_neu"],
        tone=row["tone"],
        category=row["category"],
        embedding=row["embedding"],
        event_id=row["event_id"],
    )


def _row_to_event(row: sqlite3.Row) -> Event:
    return Event(
        id=row["id"],
        started_at=_from_text(row["started_at"]),
        category=row["category"],
        title=row["title"],
        n_items=row["n_items"],
        n_sources=row["n_sources"],
        severe=bool(row["severe"]),
    )


class NewsStore:
    """Thin wrapper over one SQLite file. The path is overridable (tests use tmp_path)."""

    def __init__(self, path: Union[str, Path, None] = None) -> None:
        self.path = Path(path) if path is not None else DEFAULT_DB_PATH
        self.path.parent.mkdir(parents=True, exist_ok=True)
        # Wait up to 30 s for another writer (the backfill, the watcher) instead of failing
        # after sqlite's default 5 s.
        self._conn = sqlite3.connect(str(self.path), timeout=30)
        self._conn.row_factory = sqlite3.Row
        # WAL lets readers run while the backfill writes. The mode is stored in the file, so
        # this only does work on the first connect. It also creates -wal and -shm side files.
        self._conn.execute("PRAGMA journal_mode=WAL")
        self._conn.execute(f"PRAGMA journal_size_limit = {int(WAL_SIZE_LIMIT)}")
        self._conn.executescript(_SCHEMA)
        self._migrate()

    def _migrate(self) -> None:
        """Bring a database created by an older version up to the current schema."""
        columns = {r["name"] for r in self._conn.execute("PRAGMA table_info(items)")}
        if "event_items" not in columns:
            with self._conn:
                self._conn.execute(
                    "ALTER TABLE items ADD COLUMN event_items TEXT NOT NULL DEFAULT '[]'"
                )
        if "time_precision" not in columns:
            with self._conn:
                self._conn.execute(
                    "ALTER TABLE items ADD COLUMN time_precision TEXT NOT NULL DEFAULT 'exact'"
                )
                # Rows stored before the column existed: Wikipedia is always day-only, and
                # an item stamped exactly 00:00:00 UTC from EDGAR had no acceptance time.
                self._conn.execute(
                    "UPDATE items SET time_precision = 'day' WHERE source = 'wikipedia_events' "
                    "OR (source = 'edgar' AND published_at LIKE '%T00:00:00.000000+00:00')"
                )
        # Links (Task 5.2): drivers (JSON), link_state 'linked' / 'dropped' (NULL = not linked
        # yet), linked_at. Adding a column is instant, even on the 6 GB table.
        for name, ddl in (("drivers", "TEXT NOT NULL DEFAULT '[]'"), ("link_state", "TEXT"),
                          ("linked_at", "TEXT"),
                          # When this PC stored the story (UTC); NULL on older rows.
                          ("fetched_at", "TEXT")):
            if name not in columns:
                with self._conn:
                    self._conn.execute(f"ALTER TABLE items ADD COLUMN {name} {ddl}")
        # The candidate checks select stories by fetched_at every cycle. Only rows stored since
        # the column exists have a value, so a partial index stays small; building it reads the
        # table once.
        with self._conn:
            self._conn.execute("CREATE INDEX IF NOT EXISTS idx_items_fetched ON items (fetched_at) "
                               "WHERE fetched_at IS NOT NULL")
        # Candidate columns of Task 3.4 on a database whose table came from Task 3.3.
        cand_cols = {r["name"] for r in self._conn.execute("PRAGMA table_info(candidates)")}
        for name, ddl in (("match_only", "INTEGER NOT NULL DEFAULT 0"), ("weighed_at", "TEXT"),
                          ("links", "TEXT")):  # links: Task 3.6, cited URLs of a search
            if name not in cand_cols:
                with self._conn:
                    self._conn.execute(f"ALTER TABLE candidates ADD COLUMN {name} {ddl}")
        # GDELT stamps seendate per crawl batch, so its times are not story times. Cheap and
        # idempotent: once no 'exact' GDELT rows remain the UPDATE matches nothing.
        with self._conn:
            self._conn.execute(
                "UPDATE items SET time_precision = 'batch' "
                "WHERE source = 'gdelt' AND time_precision = 'exact'"
            )

    # ---- sent alerts (the table is created by _SCHEMA, so an older database gets it on open) --

    def alert_handled(self, event_id: str) -> bool:
        """True when an alert (sent or suppressed) was already recorded for this event."""
        return self._conn.execute(
            "SELECT 1 FROM sent_alerts WHERE event_id = ?", (event_id,)
        ).fetchone() is not None

    def record_alert(self, event_id: str, when: datetime, kind: str = "alert") -> None:
        with self._conn:
            self._conn.execute(
                "INSERT OR IGNORE INTO sent_alerts (event_id, sent_at, kind) VALUES (?, ?, ?)",
                (event_id, _to_text(when), kind),
            )

    def last_digest_at(self) -> Optional[datetime]:
        """When the latest morning digest was recorded (Task R8), or None."""
        row = self._conn.execute(
            "SELECT MAX(sent_at) FROM sent_alerts WHERE kind = 'digest'").fetchone()
        return _from_text(row[0]) if row[0] else None

    def record_digest_symbols(self, day, symbols: Iterable[str], when: datetime) -> None:
        """Remember which symbols the digest of `day` sent, so the next ones can rotate (R11)."""
        for sym in symbols:
            self.record_alert(f"digestsym-{day.isoformat()}-{sym}", when, kind="digest_symbol")

    def recent_digest_symbols(self, today, n: int) -> set[str]:
        """Symbols sent in the last `n` digests before `today` (a date)."""
        rows = self._conn.execute(
            "SELECT event_id FROM sent_alerts WHERE kind = 'digest_symbol'").fetchall()
        parsed = [(r[0][10:20], r[0][21:]) for r in rows]
        days = sorted({d for d, _ in parsed if d < today.isoformat()}, reverse=True)[:n]
        return {sym for d, sym in parsed if d in days}

    def alerts_sent_since(self, since: datetime) -> int:
        """Number of messages actually sent (kind 'alert') at or after `since`."""
        return self._conn.execute(
            "SELECT COUNT(*) FROM sent_alerts WHERE kind = 'alert' AND sent_at >= ?",
            (_to_text(since),),
        ).fetchone()[0]

    def spend_call(self, source: str, cap: int, day: Optional[str] = None) -> bool:
        """Count one API call for `source` today (UTC) unless `cap` calls are already used.
        Returns True when the call may go ahead."""
        day = day or datetime.now(timezone.utc).strftime("%Y-%m-%d")
        with self._conn:
            self._conn.execute(
                "INSERT OR IGNORE INTO api_calls (source, day, calls) VALUES (?, ?, 0)",
                (source, day),
            )
            used = self._conn.execute(
                "UPDATE api_calls SET calls = calls + 1 WHERE source = ? AND day = ? AND calls < ?",
                (source, day, cap),
            ).rowcount
        return used == 1

    def get_backfill_cursor(self, source: str) -> Optional[datetime]:
        row = self._conn.execute(
            "SELECT cursor FROM backfill_cursor WHERE source = ?", (source,)
        ).fetchone()
        return _from_text(row[0]) if row else None

    def advance_backfill_cursor(self, source: str, moment: datetime) -> None:
        """Move the cursor forward; it never moves back."""
        current = self.get_backfill_cursor(source)
        if current is not None and current >= ensure_utc(moment):
            return
        with self._conn:
            self._conn.execute(
                "INSERT OR REPLACE INTO backfill_cursor (source, cursor) VALUES (?, ?)",
                (source, _to_text(moment)),
            )

    def calls_today(self, source: str, day: Optional[str] = None) -> int:
        day = day or datetime.now(timezone.utc).strftime("%Y-%m-%d")
        row = self._conn.execute(
            "SELECT calls FROM api_calls WHERE source = ? AND day = ?", (source, day)
        ).fetchone()
        return row[0] if row else 0

    # ---- Claude labels (news/label.py) -----------------------------------------------------

    def has_label(self, item_id: str, prompt_version: str) -> bool:
        """True when the item has a row (label or error) under this prompt version."""
        return self._conn.execute(
            "SELECT 1 FROM labels WHERE item_id = ? AND prompt_version = ?",
            (item_id, prompt_version),
        ).fetchone() is not None

    def add_label(
        self,
        item_id: str,
        prompt_version: str,
        model: str,
        label: Optional[dict],
        tokens_in: int,
        tokens_out: int,
        cost_usd: float,
        when: datetime,
    ) -> None:
        """Store one label; `label` None stores an 'error' row that still records the cost."""
        label = label or {}
        relevant = label.get("relevant")
        with self._conn:
            self._conn.execute(
                "INSERT OR REPLACE INTO labels (item_id, prompt_version, status, relevant, "
                "event_type, novelty, severity, model, tokens_in, tokens_out, cost_usd, "
                "labelled_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    item_id, prompt_version, "ok" if label else "error",
                    None if relevant is None else int(relevant),
                    label.get("event_type"), label.get("novelty"), label.get("severity"),
                    model, tokens_in, tokens_out, cost_usd, _to_text(when),
                ),
            )

    def get_label(self, item_id: str, prompt_version: str) -> Optional[dict]:
        row = self._conn.execute(
            "SELECT * FROM labels WHERE item_id = ? AND prompt_version = ?",
            (item_id, prompt_version),
        ).fetchone()
        return dict(row) if row else None

    def linked_unlabelled(self, since: datetime, prompt_version: str, limit: int = 200):
        """(story, linked symbols and drivers) for stories linked (stored) since `since` that
        have no row under this prompt version, oldest first. Selecting by `linked_at`, not
        `published_at`, keeps a story stored late (a backfill, a watcher outage) labelled."""
        rows = self._conn.execute(
            "SELECT i.* FROM items i WHERE i.link_state = 'linked' "
            "AND COALESCE(i.linked_at, i.published_at) >= ? "
            "AND NOT EXISTS (SELECT 1 FROM labels l WHERE l.item_id = i.id "
            "AND l.prompt_version = ?) ORDER BY i.published_at, i.id LIMIT ?",
            (_to_text(since), prompt_version, limit),
        ).fetchall()
        return [(_row_to_item(r), json.loads(r["symbols"] or "[]") + json.loads(r["drivers"] or "[]"))
                for r in rows]

    def labelled_stories(self, since: datetime, prompt_version: str, limit: int = 2000) -> List[dict]:
        """Linked stories published since `since` with a good label under this prompt version,
        newest first. Each dict: title, url, source, published_at (text), targets (linked
        symbols and drivers), relevant, event_type, novelty, severity."""
        rows = self._conn.execute(
            "SELECT i.title, i.url, i.source, i.published_at, i.symbols, i.drivers, "
            "l.relevant, l.event_type, l.novelty, l.severity FROM items i "
            "JOIN labels l ON l.item_id = i.id AND l.prompt_version = ? AND l.status = 'ok' "
            "WHERE i.link_state = 'linked' AND i.published_at >= ? "
            "ORDER BY i.published_at DESC, i.id LIMIT ?",
            (prompt_version, _to_text(since), limit),
        ).fetchall()
        return [{
            "title": r["title"], "url": r["url"], "source": r["source"],
            "published_at": r["published_at"],
            "targets": json.loads(r["symbols"] or "[]") + json.loads(r["drivers"] or "[]"),
            "relevant": bool(r["relevant"]), "event_type": r["event_type"],
            "novelty": r["novelty"], "severity": r["severity"],
        } for r in rows]

    def label_cost_in_month(self, month: str) -> float:
        """US$ spent on labels in one UTC month, given as 'YYYY-MM'."""
        return self._conn.execute(
            "SELECT COALESCE(SUM(cost_usd), 0) FROM labels WHERE labelled_at LIKE ?",
            (month + "-%",),
        ).fetchone()[0]

    # ---- short selling ---------------------------------------------------------------------

    def add_short_selling(self, rows: Iterable[Tuple]) -> int:
        """Insert (symbol, date 'YYYY-MM-DD', source, position, value, total_volume) rows,
        skipping keys already stored. Returns how many were new."""
        before = self._conn.total_changes
        with self._conn:
            self._conn.executemany(
                "INSERT OR IGNORE INTO short_selling "
                "(symbol, date, source, position, value, total_volume) VALUES (?, ?, ?, ?, ?, ?)",
                list(rows),
            )
        return self._conn.total_changes - before

    def short_selling_dates(self, source: str) -> set:
        return {
            r[0]
            for r in self._conn.execute(
                "SELECT DISTINCT date FROM short_selling WHERE source = ?", (source,)
            )
        }

    def query_short_selling(self, symbol: str, source: Optional[str] = None) -> List[sqlite3.Row]:
        sql, args = "SELECT * FROM short_selling WHERE symbol = ?", [symbol]
        if source:
            sql += " AND source = ?"
            args.append(source)
        return self._conn.execute(sql + " ORDER BY date", args).fetchall()

    # ---- CFTC Commitments of Traders ---------------------------------------------------------

    def add_cot(self, rows: Iterable[Tuple]) -> int:
        """Insert (contract_code, date, symbol, open_interest, noncomm_long, noncomm_short,
        comm_long, comm_short) rows, skipping keys already stored. Returns how many were new."""
        before = self._conn.total_changes
        with self._conn:
            self._conn.executemany(
                "INSERT OR IGNORE INTO cot_positions VALUES (?, ?, ?, ?, ?, ?, ?, ?)", list(rows)
            )
        return self._conn.total_changes - before

    def cot_latest_date(self) -> Optional[str]:
        return self._conn.execute("SELECT MAX(date) FROM cot_positions").fetchone()[0]

    def query_cot(self, symbol: str) -> List[sqlite3.Row]:
        """Weekly rows for a watchlist symbol, oldest first, with net_noncomm (long - short)."""
        return self._conn.execute(
            "SELECT *, noncomm_long - noncomm_short AS net_noncomm FROM cot_positions "
            "WHERE symbol = ? ORDER BY date",
            (symbol,),
        ).fetchall()

    def checkpoint(self) -> Tuple[int, int]:
        """Copy what it can from the WAL into news.db without waiting on or blocking anyone.

        Returns (frames in the WAL, frames copied). Frames in the WAL keep rising, cycle after
        cycle, only while some connection holds a read open, so the WAL cannot restart."""
        _, frames, copied = self._conn.execute("PRAGMA wal_checkpoint(PASSIVE)").fetchone()
        return frames, copied

    def close(self) -> None:
        self._conn.close()

    def __enter__(self) -> "NewsStore":
        return self

    def __exit__(self, *exc_info) -> None:
        self.close()

    # ---- candidates (news/candidates.py) ------------------------------------------------

    def items_fetched_since(
        self, since: datetime, sources: Iterable[str]
    ) -> List[Tuple[NewsItem, datetime]]:
        """(story, fetched_at) for stories of these sources stored at or after `since`."""
        names = list(sources)
        rows = self._conn.execute(
            f"SELECT * FROM items WHERE fetched_at >= ? AND source IN ({','.join('?' * len(names))}) "
            "ORDER BY fetched_at, id",
            (_to_text(since), *names),
        )
        return [(_row_to_item(r), _from_text(r["fetched_at"])) for r in rows]

    _CANDIDATE_COLUMNS = (
        "raised_at", "kind", "symbol", "market", "claim", "evidence", "item_id", "page_time",
        "first_tradable_at", "verify_by_1h", "verify_by_close", "never_alerts", "links",
    )

    def add_candidates(self, rows: Iterable[dict]) -> int:
        """Insert candidates (dicts keyed by `_CANDIDATE_COLUMNS`, datetimes or None; `links`
        may be left out), skipping an (evidence, symbol) pair already stored. Returns how many
        were new."""
        cols = self._CANDIDATE_COLUMNS
        values = [
            tuple(_to_text(r.get(c)) if isinstance(r.get(c), datetime) else r.get(c) for c in cols)
            for r in rows
        ]
        before = self._conn.total_changes
        with self._conn:
            self._conn.executemany(
                f"INSERT OR IGNORE INTO candidates ({','.join(cols)}) "
                f"VALUES ({','.join('?' * len(cols))})",
                values,
            )
        return self._conn.total_changes - before

    def query_candidates(self, status: Optional[str] = None) -> List[sqlite3.Row]:
        """Candidates in raised order, optionally of one status."""
        sql, args = "SELECT * FROM candidates", ()
        if status is not None:
            sql, args = sql + " WHERE status = ?", (status,)
        return self._conn.execute(sql + " ORDER BY raised_at, id", args).fetchall()

    def candidates_to_check(self, now: datetime, late_for: timedelta) -> List[sqlite3.Row]:
        """Candidates the check still has work on: open ones; closed ones with no confirming
        story whose window ended less than `late_for` ago (a late story is still logged); and
        closed ones whose bars were not read yet, for the same span."""
        cutoff = _to_text(now - late_for)
        return self._conn.execute(
            "SELECT * FROM candidates WHERE status = 'unverified' "
            "OR (COALESCE(verify_by_close, verify_by_1h) >= ? "
            "AND (confirmed_at IS NULL OR weighed_at IS NULL)) ORDER BY raised_at, id",
            (cutoff,),
        ).fetchall()

    def stories_on_symbol(
        self, symbol: str, after: datetime, prompt_version: str, published_from: datetime
    ) -> List[dict]:
        """Linked stories naming `symbol` stored after `after`, oldest stored first, each with
        its label under `prompt_version` (label_status NULL when unlabelled) and FinBERT tone.
        `published_from` bounds the story time too, so the time index narrows the scan."""
        rows = self._conn.execute(
            "SELECT i.id, i.source, i.url, i.event_items, i.fetched_at, l.status AS label_status, "
            "l.relevant, l.event_type, l.novelty FROM items i "
            "LEFT JOIN labels l ON l.item_id = i.id AND l.prompt_version = ? "
            "WHERE i.fetched_at > ? AND i.published_at >= ? "
            "AND EXISTS (SELECT 1 FROM json_each(i.symbols) WHERE value = ?) "
            "ORDER BY i.fetched_at, i.id",
            (prompt_version, _to_text(after), _to_text(published_from), symbol),
        ).fetchall()
        out = []
        for r in rows:
            d = dict(r)
            d["fetched_at"] = _from_text(r["fetched_at"])
            d["event_items"] = json.loads(r["event_items"] or "[]")
            out.append(d)
        return out

    def story_tone_and_label(self, item_id: str, prompt_version: str) -> Tuple[Optional[float], Optional[str]]:
        """(FinBERT tone, Haiku event type) of one story; None where not computed."""
        row = self._conn.execute(
            "SELECT s.tone, l.event_type FROM items i LEFT JOIN scores s ON s.item_id = i.id "
            "LEFT JOIN labels l ON l.item_id = i.id AND l.prompt_version = ? AND l.status = 'ok' "
            "WHERE i.id = ?",
            (prompt_version, item_id),
        ).fetchone()
        return (row["tone"], row["event_type"]) if row else (None, None)

    _CANDIDATE_UPDATES = ("status", "confirming_item_id", "confirmed_at", "match_only",
                          "move_weight", "late", "weighed_at")

    def update_candidate(self, candidate_id: int, **fields) -> None:
        """Set check results on one candidate (keys from `_CANDIDATE_UPDATES`)."""
        bad = set(fields) - set(self._CANDIDATE_UPDATES)
        if bad:
            raise ValueError(f"not a check column: {sorted(bad)}")
        values = [_to_text(v) if isinstance(v, datetime) else v for v in fields.values()]
        with self._conn:
            self._conn.execute(
                f"UPDATE candidates SET {', '.join(f'{k} = ?' for k in fields)} WHERE id = ?",
                (*values, candidate_id),
            )

    # ---- triggered web searches (news/search.py) -----------------------------------------

    def search_triggers(self, since: datetime, kinds: Iterable[str], prompt_version: str,
                        published_from: datetime) -> List[dict]:
        """Live information since `since` that no search has answered yet, newest first:
        candidates of `kinds` (raised at or after `since`), and stories stored at or after
        `since` and published at or after `published_from` (a backfilled old story is not live)
        whose good label says relevant and severity 3 (the owner's shares excluded, as in
        SEVERE_EVENT_SQL). Each dict: trigger, item_id, symbols (JSON text), claim, at."""
        names = list(kinds)
        since_text = _to_text(since)
        rows = self._conn.execute(
            "SELECT c.kind AS trigger, c.item_id, json_array(c.symbol) AS symbols, c.claim, "
            "c.raised_at AS at FROM candidates c "
            f"WHERE c.raised_at >= ? AND c.kind IN ({','.join('?' * len(names))}) "
            "AND NOT EXISTS (SELECT 1 FROM searches s WHERE s.item_id = c.item_id "
            "AND s.symbol = c.symbol) "
            "UNION ALL "
            "SELECT 'severe_story', i.id, i.symbols, i.title, i.fetched_at FROM items i "
            "JOIN labels l ON l.item_id = i.id AND l.prompt_version = ? AND l.status = 'ok' "
            "WHERE i.fetched_at >= ? AND i.published_at >= ? AND l.relevant = 1 "
            "AND l.severity = 3 AND i.source <> 'research_inbox' "
            "ORDER BY at DESC",
            (since_text, *names, prompt_version, since_text, _to_text(published_from)),
        ).fetchall()
        return [dict(r) for r in rows]

    def searched(self, item_id: str, symbol: str) -> bool:
        return self._conn.execute("SELECT 1 FROM searches WHERE item_id = ? AND symbol = ?",
                                  (item_id, symbol)).fetchone() is not None

    _SEARCH_COLUMNS = ("item_id", "symbol", "trigger", "asked_at", "model", "question", "status",
                       "claim", "links", "tokens_in", "tokens_out", "searches", "cost_usd",
                       "candidate_id")

    def add_search(self, row: dict) -> int:
        """Log one paid search call (keys from `_SEARCH_COLUMNS`); returns its id."""
        cols = self._SEARCH_COLUMNS
        values = [_to_text(row.get(c)) if isinstance(row.get(c), datetime) else row.get(c)
                  for c in cols]
        with self._conn:
            cur = self._conn.execute(
                f"INSERT INTO searches ({','.join(cols)}) VALUES ({','.join('?' * len(cols))})",
                values,
            )
        return cur.lastrowid

    def set_search_candidate(self, search_id: int, candidate_id: Optional[int]) -> None:
        with self._conn:
            self._conn.execute("UPDATE searches SET candidate_id = ? WHERE id = ?",
                               (candidate_id, search_id))

    def candidate_id(self, evidence: str, symbol: str) -> Optional[int]:
        row = self._conn.execute("SELECT id FROM candidates WHERE evidence = ? AND symbol = ?",
                                 (evidence, symbol)).fetchone()
        return row[0] if row else None

    def search_month(self, month: str) -> Tuple[float, int, int]:
        """(US$ cost, calls, web searches) logged in one UTC month 'YYYY-MM'."""
        row = self._conn.execute(
            "SELECT COALESCE(SUM(cost_usd), 0), COUNT(*), COALESCE(SUM(searches), 0) "
            "FROM searches WHERE asked_at LIKE ?", (month + "-%",),
        ).fetchone()
        return row[0], row[1], row[2]

    def query_searches(self) -> List[sqlite3.Row]:
        return self._conn.execute("SELECT * FROM searches ORDER BY asked_at, id").fetchall()

    # ---- items -------------------------------------------------------------------------

    def add_items(self, items: Iterable[NewsItem], linker=None) -> int:
        """Insert items, skipping ids already stored. Returns how many were new.

        With a `linker` (news.link.Linker) each new story is linked on insert: the symbols it
        arrived with (Yahoo, EDGAR) and the ones the linker finds are merged, the drivers are
        stored, and link_state is 'linked' or 'dropped'. A dropped story stays in the table."""
        now = _to_text(datetime.now(timezone.utc))
        rows = []
        for i in items:
            symbols, drivers, state, linked_at = list(i.symbols), [], None, None
            if linker is not None:
                found = linker.link(i.title, i.summary, i.body)
                symbols = list(dict.fromkeys([*symbols, *found.symbols]))
                drivers = list(found.drivers)
                state = "linked" if symbols or drivers else "dropped"
                linked_at = now
            rows.append((
                i.id, i.source, _to_text(i.published_at), i.title, i.url, i.summary,
                json.dumps(symbols), i.language, i.body, i.time_precision,
                json.dumps(list(i.event_items)), json.dumps(drivers), state, linked_at, now,
            ))
        before = self._conn.total_changes
        with self._conn:
            self._conn.executemany(
                "INSERT OR IGNORE INTO items "
                "(id, source, published_at, title, url, summary, symbols, language, body, "
                "time_precision, event_items, drivers, link_state, linked_at, fetched_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                rows,
            )
        return self._conn.total_changes - before

    def items_to_link(self, after_id: str = "", limit: int = 2000) -> List[NewsItem]:
        """Stories with no link_state yet, in id order after `after_id` (keyset paging, so a
        history run can resume from the last id it finished)."""
        rows = self._conn.execute(
            "SELECT * FROM items WHERE link_state IS NULL AND id > ? ORDER BY id LIMIT ?",
            (after_id, limit),
        )
        return [_row_to_item(r) for r in rows]

    def set_links(self, links: Iterable[Tuple[str, List[str], List[str]]]) -> None:
        """Store (item id, merged symbols, drivers) for stories linked after the fact. The
        state is 'linked' when either list is not empty, else 'dropped'."""
        now = _to_text(datetime.now(timezone.utc))
        with self._conn:
            self._conn.executemany(
                "UPDATE items SET symbols = ?, drivers = ?, link_state = ?, linked_at = ? "
                "WHERE id = ?",
                [
                    (json.dumps(syms), json.dumps(drv), "linked" if syms or drv else "dropped",
                     now, item_id)
                    for item_id, syms, drv in links
                ],
            )

    def link_counts(self) -> dict:
        """Stories per link_state ('linked', 'dropped', None = not linked yet)."""
        rows = self._conn.execute("SELECT link_state, COUNT(*) FROM items GROUP BY link_state")
        return {r[0]: r[1] for r in rows}

    def linked_per_symbol(self, top: int = 20) -> List[Tuple[str, int]]:
        """The `top` symbols with the most linked stories, as (symbol, stories)."""
        rows = self._conn.execute(
            "SELECT j.value, COUNT(*) AS n FROM items, json_each(items.symbols) j "
            "WHERE items.link_state = 'linked' GROUP BY j.value ORDER BY n DESC, j.value LIMIT ?",
            (top,),
        )
        return [(r[0], r[1]) for r in rows]

    def sample_by_state(self, state: str, count: int) -> List[Tuple[str, str, str]]:
        """`count` random (source, published_at, title) rows with this link_state."""
        rows = self._conn.execute(
            "SELECT source, published_at, title FROM items WHERE link_state = ? "
            "ORDER BY random() LIMIT ?",
            (state, count),
        )
        return [(r[0], r[1], r[2]) for r in rows]

    def get_item(self, item_id: str) -> Optional[NewsItem]:
        row = self._conn.execute("SELECT * FROM items WHERE id = ?", (item_id,)).fetchone()
        return _row_to_item(row) if row else None

    def query_items(
        self,
        start: Optional[datetime] = None,
        end: Optional[datetime] = None,
        source: Optional[str] = None,
        limit: Optional[int] = None,
    ) -> List[NewsItem]:
        """Items with start <= published_at < end, oldest first, optionally for one source."""
        clauses, params = [], []
        if start is not None:
            clauses.append("published_at >= ?")
            params.append(_to_text(start))
        if end is not None:
            clauses.append("published_at < ?")
            params.append(_to_text(end))
        if source is not None:
            clauses.append("source = ?")
            params.append(source)
        sql = "SELECT * FROM items"
        if clauses:
            sql += " WHERE " + " AND ".join(clauses)
        sql += " ORDER BY published_at, id"
        if limit is not None:
            sql += " LIMIT ?"
            params.append(limit)
        return [_row_to_item(r) for r in self._conn.execute(sql, params)]

    def count_items(self, source: Optional[str] = None) -> int:
        if source is None:
            return self._conn.execute("SELECT COUNT(*) FROM items").fetchone()[0]
        return self._conn.execute(
            "SELECT COUNT(*) FROM items WHERE source = ?", (source,)
        ).fetchone()[0]

    def latest_published(self, source: str) -> Optional[datetime]:
        """Newest stored publish time for a source (used to resume a backfill)."""
        row = self._conn.execute(
            "SELECT MAX(published_at) FROM items WHERE source = ?", (source,)
        ).fetchone()
        return _from_text(row[0]) if row[0] else None

    def earliest_published(self, source: str) -> Optional[datetime]:
        row = self._conn.execute(
            "SELECT MIN(published_at) FROM items WHERE source = ?", (source,)
        ).fetchone()
        return _from_text(row[0]) if row[0] else None

    def counts_by_source(self) -> dict:
        rows = self._conn.execute("SELECT source, COUNT(*) FROM items GROUP BY source")
        return {r[0]: r[1] for r in rows}

    def set_body(self, item_id: str, body: str) -> None:
        with self._conn:
            self._conn.execute("UPDATE items SET body = ? WHERE id = ?", (body, item_id))

    # ---- scores ------------------------------------------------------------------------

    def update_scores(self, score: ItemScore) -> None:
        """Create or update an item's score row. Only fields that are not None change."""
        values = {
            "tone_pos": score.tone_pos,
            "tone_neg": score.tone_neg,
            "tone_neu": score.tone_neu,
            "tone": score.tone,
            "category": score.category,
            "embedding": score.embedding,
            "event_id": score.event_id,
        }
        with self._conn:
            self._conn.execute(
                "INSERT OR IGNORE INTO scores (item_id) VALUES (?)", (score.item_id,)
            )
            for column, value in values.items():
                if value is not None:
                    self._conn.execute(
                        f"UPDATE scores SET {column} = ? WHERE item_id = ?",
                        (value, score.item_id),
                    )

    def get_score(self, item_id: str) -> Optional[ItemScore]:
        row = self._conn.execute(
            "SELECT * FROM scores WHERE item_id = ?", (item_id,)
        ).fetchone()
        return _row_to_score(row) if row else None

    def unscored_items(self, limit: Optional[int] = None) -> List[NewsItem]:
        """Items with no tone yet (no score row, or a row whose tone is still NULL). The owner's
        shares (research_inbox) are never scored or clustered (Task 9.2)."""
        sql = (
            "SELECT i.* FROM items i LEFT JOIN scores s ON s.item_id = i.id "
            "WHERE (s.item_id IS NULL OR s.tone IS NULL) AND i.source <> 'research_inbox' "
            "ORDER BY i.published_at, i.id"
        )
        params: list = []
        if limit is not None:
            sql += " LIMIT ?"
            params.append(limit)
        return [_row_to_item(r) for r in self._conn.execute(sql, params)]

    def items_awaiting_category(
        self, limit: Optional[int] = None, since: Optional[datetime] = None
    ) -> List[Tuple[NewsItem, bytes]]:
        """(item, embedding bytes) for items that have an embedding but no category yet,
        optionally only those published at or after `since`."""
        params: list = []
        recent = ""
        if since is not None:
            recent = " AND i.published_at >= ?"
            params.append(_to_text(since))
        sql = (
            "SELECT i.*, s.embedding AS score_embedding FROM items i "
            "JOIN scores s ON s.item_id = i.id "
            f"WHERE s.category IS NULL AND s.embedding IS NOT NULL{recent} "
            "ORDER BY i.published_at, i.id"
        )
        if limit is not None:
            sql += " LIMIT ?"
            params.append(limit)
        return [(_row_to_item(r), r["score_embedding"]) for r in self._conn.execute(sql, params)]

    def categorized_chunk(
        self, after_id: str = "", limit: int = 20000
    ) -> List[Tuple[str, str, bytes, str, Optional[str]]]:
        """One page of (item_id, title, embedding bytes, category, event_id) for rows that have
        a category and an embedding, in item-id order, starting after `after_id`.

        Keyset paging (pass the last id of the previous page) keeps memory flat on a big store,
        and stays correct while the caller updates categories between pages.
        """
        rows = self._conn.execute(
            "SELECT i.id, i.title, s.embedding, s.category, s.event_id FROM items i "
            "JOIN scores s ON s.item_id = i.id "
            "WHERE s.category IS NOT NULL AND s.embedding IS NOT NULL AND i.id > ? "
            "ORDER BY i.id LIMIT ?",
            (after_id, limit),
        )
        return [tuple(r) for r in rows]

    def set_categories(self, pairs: Iterable[Tuple[str, str]]) -> None:
        """Set the category of many score rows in one transaction."""
        with self._conn:
            self._conn.executemany(
                "UPDATE scores SET category = ? WHERE item_id = ?",
                [(category, item_id) for item_id, category in pairs],
            )

    def set_category(self, item_id: str, category: str) -> None:
        """Set only the category of an existing score row."""
        with self._conn:
            self._conn.execute(
                "UPDATE scores SET category = ? WHERE item_id = ?", (category, item_id)
            )

    def items_for_event(self, event_id: str) -> List[NewsItem]:
        rows = self._conn.execute(
            "SELECT i.* FROM items i JOIN scores s ON s.item_id = i.id "
            "WHERE s.event_id = ? ORDER BY i.published_at, i.id",
            (event_id,),
        )
        return [_row_to_item(r) for r in rows]

    # ---- events ------------------------------------------------------------------------

    def upsert_event(self, event: Event) -> None:
        with self._conn:
            self._conn.execute(
                "INSERT OR REPLACE INTO events "
                "(id, started_at, category, title, n_items, n_sources) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (
                    event.id,
                    _to_text(event.started_at),
                    event.category,
                    event.title,
                    event.n_items,
                    event.n_sources,
                ),
            )

    def get_event(self, event_id: str) -> Optional[Event]:
        row = self._conn.execute(
            f"SELECT e.*, {SEVERE_EVENT_SQL} AS severe FROM events e WHERE e.id = ?",
            (_prompt_version(), event_id),
        ).fetchone()
        return _row_to_event(row) if row else None

    def severe_event_ids(self) -> set:
        """Ids of every severe event (see `SEVERE_EVENT_SQL`), in one pass over the labels."""
        rows = self._conn.execute(
            "SELECT DISTINCT s.event_id FROM labels l JOIN scores s ON s.item_id = l.item_id "
            "JOIN items i ON i.id = l.item_id "
            "WHERE l.prompt_version = ? AND l.status = 'ok' AND l.relevant = 1 "
            "AND l.severity = 3 AND s.event_id IS NOT NULL AND i.source <> 'research_inbox'",
            (_prompt_version(),),
        )
        return {r[0] for r in rows}

    def query_events(
        self,
        start: Optional[datetime] = None,
        end: Optional[datetime] = None,
        severe_only: bool = False,
    ) -> List[Event]:
        """Events with start <= started_at < end, oldest first; `severe_only` keeps severe ones."""
        clauses, params = [], [_prompt_version()]
        if start is not None:
            clauses.append("e.started_at >= ?")
            params.append(_to_text(start))
        if end is not None:
            clauses.append("e.started_at < ?")
            params.append(_to_text(end))
        sql = f"SELECT * FROM (SELECT e.*, {SEVERE_EVENT_SQL} AS severe FROM events e"
        if clauses:
            sql += " WHERE " + " AND ".join(clauses)
        sql += ")"
        if severe_only:
            sql += " WHERE severe"
        sql += " ORDER BY started_at, id"
        return [_row_to_event(r) for r in self._conn.execute(sql, params)]
