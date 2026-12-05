"""Live record: rows per symbol, idempotent append, tradable times (synthetic data only)."""
import sqlite3
from datetime import datetime, timezone

import pandas as pd

from stock_advisor import live_record


def _row(symbol="0700.HK", date="2026-12-04"):
    return {c: None for c in live_record.COLUMNS} | {
        "date": date, "symbol": symbol, "market": "HK", "label": "HOLD",
        "news_forecast": float("nan"), "computed_at": "2026-12-04T14:00:00+00:00"}


def test_append_is_idempotent_and_nan_becomes_null(tmp_path):
    db = tmp_path / "lr.db"
    assert live_record.append([_row("A"), _row("B")], db) == 2
    assert live_record.append([_row("A"), _row("B")], db) == 0
    assert live_record.append([_row("A", "2026-12-05")], db) == 1
    with sqlite3.connect(db) as conn:
        assert conn.execute("select news_forecast from live_record limit 1").fetchone() == (None,)


def test_tradable_times_hk_friday_evening():
    # Fri 2026-12-04 14:00 UTC (22:00 HK): next open is Mon 12-07 09:30 HK = 01:30 UTC.
    first, end1, end5 = live_record.tradable_times("HK", datetime(2026, 12, 4, 14, tzinfo=timezone.utc))
    assert first == "2026-12-07T01:30:00+00:00"
    assert pd.Timestamp(end1).date().isoformat() == "2026-12-07"
    assert pd.Timestamp(end5) > pd.Timestamp(end1) + pd.Timedelta(days=3)


def test_tradable_times_unknown_market():
    assert live_record.tradable_times("OTHER", datetime.now(timezone.utc)) == (None, None, None)


def test_build_rows_one_per_symbol(monkeypatch):
    monkeypatch.setattr(live_record, "_news", lambda s: {"AAPL": (0.02, "add")})
    monkeypatch.setattr(live_record, "_label", lambda s: "BUY")
    rows = live_record.build_rows([("AAPL", "US"), ("^VIX", "OTHER")],
                                  datetime(2026, 12, 4, 14, tzinfo=timezone.utc))
    assert [r["symbol"] for r in rows] == ["AAPL", "^VIX"]
    assert rows[0]["news_action"] == "add" and rows[0]["first_tradable_at"]
    assert rows[1]["first_tradable_at"] is None
