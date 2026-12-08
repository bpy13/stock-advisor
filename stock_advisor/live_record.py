"""The live record: what the tool showed for each watchlist symbol, stored once a day.

Each night after the price refresh, one row per symbol goes into ``data/live_record.db``
(table ``live_record``): the label shown (BUY, HOLD, SELL from ``classify_signal``), the news
model's forecast and action (NaN while ``fitted.pkl`` is missing), when it was computed, the
first moment a trade could have happened, and where the 1-day and 5-day horizons end.
No waiting period applies: a signal that passed the five gates is recommended at once
(the owner, 2026-12-08), and each recommendation goes into the ``recommendations`` table below.

It has its own database, not ``news.db``, so it never waits on the watcher's writes.
``raised_at`` and ``confirmed_at`` stay empty until Task 3.4 joins them from the candidate table.

Horizons count from the first tradable session: ``horizon_end_1d`` is that session's close and
``horizon_end_5d`` the close of the fifth session counting it.

A second table, ``recommendations``, keeps every recommendation of a signal in
``proven.PROVEN_SIGNALS``: ``record_recommendation`` writes it (with the time it was made and
the first tradable time) before it is shown or sent, and the nightly run fills in the first
tradable price once that session has opened. ``recommendation_runs`` keeps one row per signal,
market and session scored, so a session is logged once. ``proven_recommendations.recommend``
is the one caller; it makes none while the proven set is empty.

Run: python -m stock_advisor.live_record [--dry-run]
"""

from __future__ import annotations

import argparse
import math
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

from . import calendars, price_store
from .price_analysis import analyze_valuation

DB_PATH = Path(__file__).resolve().parent.parent / "data" / "live_record.db"
NAN = float("nan")

COLUMNS = (
    "date", "symbol", "market", "label", "news_forecast", "news_action",
    "computed_at", "first_tradable_at", "horizon_end_1d", "horizon_end_5d",
    "raised_at", "confirmed_at",
)

_SCHEMA = """
CREATE TABLE IF NOT EXISTS live_record (
    date TEXT NOT NULL,
    symbol TEXT NOT NULL,
    market TEXT NOT NULL,
    label TEXT,
    news_forecast REAL,
    news_action TEXT,
    computed_at TEXT NOT NULL,
    first_tradable_at TEXT,
    horizon_end_1d TEXT,
    horizon_end_5d TEXT,
    raised_at TEXT,
    confirmed_at TEXT,
    PRIMARY KEY (date, symbol)
)
"""


REC_COLUMNS = (
    "signal", "symbol", "market", "action", "computed_at", "first_tradable_at",
    "first_tradable_price",
)

_REC_SCHEMA = """
CREATE TABLE IF NOT EXISTS recommendations (
    signal TEXT NOT NULL,
    symbol TEXT NOT NULL,
    market TEXT NOT NULL,
    action TEXT NOT NULL,
    computed_at TEXT NOT NULL,
    first_tradable_at TEXT,
    first_tradable_price REAL,
    PRIMARY KEY (signal, symbol, computed_at)
)
"""

# One row per signal, market and session scored: a session is logged once however often, or at
# whatever clock time, the nightly step runs (round 21).
_RUN_SCHEMA = """
CREATE TABLE IF NOT EXISTS recommendation_runs (
    signal TEXT NOT NULL,
    market TEXT NOT NULL,
    session TEXT NOT NULL,
    computed_at TEXT NOT NULL,
    PRIMARY KEY (signal, market, session)
)
"""


def _iso(ts) -> str | None:
    return None if ts is None or pd.isna(ts) else pd.Timestamp(ts).tz_convert("UTC").isoformat()


def tradable_times(market: str, computed_at: datetime) -> tuple[str | None, str | None, str | None]:
    """(first tradable open, end of 1 day, end of 5 days) in UTC; None for an unknown market."""
    if market not in ("HK", "US"):
        return None, None, None
    now = pd.Timestamp(computed_at)
    days = calendars.sessions(market, now.normalize() - pd.Timedelta(days=1),
                              now.normalize() + pd.Timedelta(days=20))
    cal = calendars._calendar(market)
    opens = [(d, calendars.hourly_bar_starts(market, d)[0]) for d in days]
    later = [(d, o) for d, o in opens if o > now]
    if len(later) < 5:
        return None, None, None
    close = lambda d: cal.session_close(d).tz_convert("UTC")  # noqa: E731
    return _iso(later[0][1]), _iso(close(later[0][0])), _iso(close(later[4][0]))


def _label(symbol: str) -> str | None:
    """The label the report shows for one symbol, from the stored daily bars; None if no data."""
    bars = price_store.read_bars(symbol, "1d")
    if bars.empty:
        return None
    try:
        return analyze_valuation(symbol, bars["close"]).signal
    except ValueError:
        return None


def _news(symbols: list[str]) -> dict[str, tuple[float, str]]:
    """{symbol: (1-day forecast, action)} from the news model; {} while fitted.pkl is missing."""
    from .news.analysis import FITTED_PATH

    if not Path(FITTED_PATH).exists():
        return {}
    from .report import news_outlooks

    return {s: (o.predicted_action_move, o.action) for s, (_, o) in news_outlooks(symbols).items()}


def build_rows(symbols: list[tuple[str, str]], computed_at: datetime) -> list[dict]:
    """One row per (symbol, market)."""
    news = _news([s for s, _ in symbols])
    rows = []
    for symbol, market in symbols:
        first, end1, end5 = tradable_times(market, computed_at)
        forecast, action = news.get(symbol, (NAN, None))
        rows.append({
            "date": computed_at.date().isoformat(), "symbol": symbol, "market": market,
            "label": _label(symbol), "news_forecast": forecast, "news_action": action,
            "computed_at": computed_at.isoformat(timespec="seconds"),
            "first_tradable_at": first, "horizon_end_1d": end1, "horizon_end_5d": end5,
            "raised_at": None, "confirmed_at": None,
        })
    return rows


def append(rows: list[dict], db_path: Path = DB_PATH) -> int:
    """Insert rows whose (date, symbol) is new; return how many were added."""
    db_path.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(db_path) as conn:
        conn.execute(_SCHEMA)
        before = conn.total_changes
        conn.executemany(
            f"INSERT OR IGNORE INTO live_record ({','.join(COLUMNS)}) "
            f"VALUES ({','.join('?' * len(COLUMNS))})",
            [tuple(None if isinstance(r[c], float) and math.isnan(r[c]) else r[c] for c in COLUMNS)
             for r in rows],
        )
        return conn.total_changes - before


def record_recommendation(signal: str, symbol: str, market: str, action: str,
                          computed_at: datetime, db_path: Path = DB_PATH) -> dict:
    """Store one recommendation of a proven signal and return the stored row.

    Call it before the recommendation is shown or sent. A signal outside ``PROVEN_SIGNALS``
    raises ValueError and stores nothing.
    """
    return record_recommendations(signal, [(symbol, market, action)], computed_at, db_path)[0]


def record_recommendations(signal: str, items: list[tuple[str, str, str]], computed_at: datetime,
                           db_path: Path = DB_PATH,
                           sessions: tuple[tuple[str, str], ...] | list = ()) -> list[dict]:
    """Store one run's (symbol, market, action) recommendations of a proven signal in one
    transaction and return the stored rows: a failure part-way stores none of them, so a rerun
    never finds the run half-logged. `sessions` lists the (market, session) pairs the run
    scored; they go into `recommendation_runs` in the same transaction. Same checks as
    `record_recommendation`."""
    from . import proven

    if signal not in proven.PROVEN_SIGNALS:
        raise ValueError(f"{signal!r} is not a proven signal")
    if computed_at.tzinfo is None:  # stored in UTC, so one moment has one key
        raise ValueError("computed_at needs a time zone")
    rows = [{
        "signal": signal, "symbol": symbol, "market": market, "action": action,
        "computed_at": _iso(computed_at.replace(microsecond=0)),
        "first_tradable_at": tradable_times(market, computed_at)[0],
        "first_tradable_price": None,
    } for symbol, market, action in items]
    if not rows and not sessions:
        return rows
    db_path.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(db_path) as conn:  # commits all rows, or rolls all back on an error
        conn.execute(_REC_SCHEMA)
        conn.execute(_RUN_SCHEMA)
        conn.executemany(f"INSERT INTO recommendations ({','.join(REC_COLUMNS)}) "
                         f"VALUES ({','.join('?' * len(REC_COLUMNS))})",
                         [tuple(row[c] for c in REC_COLUMNS) for row in rows])
        conn.executemany("INSERT OR IGNORE INTO recommendation_runs VALUES (?, ?, ?, ?)",
                         [(signal, market, session, _iso(computed_at.replace(microsecond=0)))
                          for market, session in sessions])
    return rows


def _first_open(symbol: str, at: str) -> float | None:
    """Open of the stored hourly bar that starts at ``at``; else that session's daily open.

    A later session's bar never stands in: with neither bar stored, the price stays empty."""
    at_ts = pd.Timestamp(at).tz_convert("UTC")
    hourly = price_store.read_bars(symbol, "60m", start=at_ts, end=at_ts)
    hourly = hourly[hourly.index == at_ts]
    if not hourly.empty:
        return float(hourly["open"].iloc[0])
    day = at_ts.tz_localize(None).normalize()
    daily = price_store.read_bars(symbol, "1d", start=day, end=day)
    return None if daily.empty else float(daily["open"].iloc[0])


def fill_first_prices(db_path: Path = DB_PATH, now: datetime | None = None) -> int:
    """Fill the first tradable price of recommendations whose first tradable time has passed."""
    if not db_path.exists():
        return 0
    now_iso = _iso(pd.Timestamp(now or datetime.now(timezone.utc)))
    with sqlite3.connect(db_path) as conn:
        conn.execute(_REC_SCHEMA)
        due = conn.execute(
            "SELECT rowid, symbol, first_tradable_at FROM recommendations "
            "WHERE first_tradable_price IS NULL AND first_tradable_at <= ?", (now_iso,)).fetchall()
        filled = 0
        for rowid, symbol, at in due:
            price = _first_open(symbol, at)
            if price is not None:
                conn.execute("UPDATE recommendations SET first_tradable_price = ? WHERE rowid = ?",
                             (price, rowid))
                filled += 1
        return filled


def record(db_path: Path = DB_PATH, now: datetime | None = None) -> int:
    """Compute today's rows for the whole watchlist and append them; return rows added."""
    from .watchlist import load_watchlist

    items = load_watchlist()
    rows = build_rows([(i.symbol, i.market) for i in items], now or datetime.now(timezone.utc))
    return append(rows, db_path)


def fill_line(db_path: Path = DB_PATH, now: datetime | None = None) -> str:
    """Fill the due first prices; return one log line. A failure is reported, never raised:
    the fill is retried next night."""
    try:
        return f"recommendations: {fill_first_prices(db_path, now)} first prices filled"
    except Exception as exc:
        return f"recommendations: fill ERROR {type(exc).__name__}: {exc}"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Store today's shown labels for the watchlist.")
    parser.add_argument("--dry-run", action="store_true", help="print the rows, store nothing")
    args = parser.parse_args(argv)
    if args.dry_run:
        from .watchlist import load_watchlist

        items = load_watchlist()
        rows = build_rows([(i.symbol, i.market) for i in items], datetime.now(timezone.utc))
        print(pd.DataFrame(rows, columns=COLUMNS).to_string(index=False))
        print(f"{len(rows)} rows (dry run, nothing stored)")
    else:
        print(f"live record: {record()} rows")
        print(fill_line())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
