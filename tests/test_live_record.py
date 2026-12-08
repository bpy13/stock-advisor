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


# ---- recommendations of proven signals (round 17, Task 1.3) ------------------------------------

def _proven(monkeypatch, name="made_up_signal"):
    from stock_advisor import proven

    monkeypatch.setattr(proven, "PROVEN_SIGNALS", frozenset({name}))
    return name


def test_proven_recommendation_is_stored_with_time_and_first_tradable_time(tmp_path, monkeypatch):
    db = tmp_path / "lr.db"
    signal = _proven(monkeypatch)
    made = datetime(2026, 12, 4, 14, tzinfo=timezone.utc)  # Fri 22:00 HK
    row = live_record.record_recommendation(signal, "0700.HK", "HK", "BUY", made, db)
    with sqlite3.connect(db) as conn:
        conn.row_factory = sqlite3.Row
        stored = dict(conn.execute("select * from recommendations").fetchone())
    assert stored == row
    assert stored["signal"] == signal and stored["action"] == "BUY"
    assert stored["computed_at"] == "2026-12-04T14:00:00+00:00"
    assert stored["first_tradable_at"] == "2026-12-07T01:30:00+00:00"
    assert stored["first_tradable_price"] is None  # known only once that session opens


def test_proven_signal_is_logged_and_shown_as_proven_the_same_day(tmp_path, monkeypatch):
    # Round 17, Task 1.4: no waiting period. A signal in the proven set is logged and named as
    # passed on the day of its first recommendation, with no earlier record of it.
    from stock_advisor import proven

    signal = _proven(monkeypatch)
    now = datetime.now(timezone.utc)
    row = live_record.record_recommendation(signal, "AAPL", "US", "BUY", now, tmp_path / "lr.db")
    assert row["computed_at"] == now.isoformat(timespec="seconds")
    assert signal in proven.methods_sentence()
    assert "No method has passed" not in proven.methods_sentence()


def test_unproven_signal_is_refused(tmp_path):
    import pytest

    with pytest.raises(ValueError):
        live_record.record_recommendation("not_proven", "AAPL", "US", "BUY",
                                          datetime(2026, 12, 4, 14, tzinfo=timezone.utc),
                                          tmp_path / "lr.db")
    assert not (tmp_path / "lr.db").exists()


def _store(monkeypatch, tmp_path, interval, symbol, first, opens, freq):
    """Write bars into a real price store under tmp_path (no mocked read_bars)."""
    monkeypatch.setattr(live_record.price_store, "STORE_ROOT", tmp_path / "store")
    # As in the real store: hourly bars in UTC, daily bars on plain dates.
    idx = pd.date_range(first, periods=len(opens), freq=freq, tz="UTC" if interval == "60m" else None)
    bars = pd.DataFrame({"open": opens, "high": opens, "low": opens, "close": opens,
                         "volume": 1.0}, index=idx)
    source = "futu" if interval == "60m" else "yahoo"
    live_record.price_store.write_bars(source, interval, symbol, bars, bars)


def _due_hk(monkeypatch, tmp_path):
    db = tmp_path / "lr.db"
    live_record.record_recommendation(_proven(monkeypatch), "0700.HK", "HK", "BUY",
                                      datetime(2026, 12, 4, 14, tzinfo=timezone.utc), db)
    return db  # first tradable: Monday 7 Dec 01:30 UTC


def _filled(db):
    with sqlite3.connect(db) as conn:
        return conn.execute("select first_tradable_price from recommendations").fetchone()[0]


def test_fill_first_prices_takes_the_open_of_the_first_tradable_hourly_bar(tmp_path, monkeypatch):
    db = _due_hk(monkeypatch, tmp_path)
    _store(monkeypatch, tmp_path, "60m", "0700.HK", "2026-12-04T05:30", [1.0, 2.0], "h")
    now = datetime(2026, 12, 8, tzinfo=timezone.utc)
    assert live_record.fill_first_prices(db, now=now) == 0  # bars before that time only
    _store(monkeypatch, tmp_path, "60m", "0700.HK", "2026-12-07T01:30", [400.0, 401.0], "h")
    assert live_record.fill_first_prices(db, now=now) == 1
    assert _filled(db) == 400.0


def test_fill_first_prices_falls_back_to_that_sessions_daily_open(tmp_path, monkeypatch):
    db = _due_hk(monkeypatch, tmp_path)
    _store(monkeypatch, tmp_path, "60m", "0700.HK", "2026-12-08T01:30", [9.0], "h")  # next day
    _store(monkeypatch, tmp_path, "1d", "0700.HK", "2026-12-07", [300.0, 310.0], "D")
    assert live_record.fill_first_prices(db, now=datetime(2026, 12, 9, tzinfo=timezone.utc)) == 1
    assert _filled(db) == 300.0  # not the later session's hourly open


def test_fill_first_prices_never_takes_a_later_session(tmp_path, monkeypatch):
    db = _due_hk(monkeypatch, tmp_path)
    _store(monkeypatch, tmp_path, "60m", "0700.HK", "2026-12-08T01:30", [9.0], "h")
    _store(monkeypatch, tmp_path, "1d", "0700.HK", "2026-12-08", [8.0], "D")
    assert live_record.fill_first_prices(db, now=datetime(2026, 12, 9, tzinfo=timezone.utc)) == 0
    assert _filled(db) is None  # retried next night


def test_recommendation_time_is_stored_in_utc_and_must_have_a_zone(tmp_path, monkeypatch):
    from datetime import timedelta

    db = tmp_path / "lr.db"
    hk = timezone(timedelta(hours=8))
    row = live_record.record_recommendation(_proven(monkeypatch), "AAPL", "US", "BUY",
                                            datetime(2026, 12, 5, 6, tzinfo=hk), db)
    assert row["computed_at"] == "2026-12-04T22:00:00+00:00"
    try:
        live_record.record_recommendation(_proven(monkeypatch), "AAPL", "US", "BUY",
                                          datetime(2026, 12, 4, 22), db)
    except ValueError as exc:
        assert "time zone" in str(exc)
    else:
        raise AssertionError("a time without a zone was stored")


def test_fill_first_prices_waits_until_the_time_has_passed(tmp_path, monkeypatch):
    db = tmp_path / "lr.db"
    live_record.record_recommendation(_proven(monkeypatch), "0700.HK", "HK", "BUY",
                                      datetime(2026, 12, 4, 14, tzinfo=timezone.utc), db)
    monkeypatch.setattr(live_record.price_store, "read_bars",
                        lambda *a, **k: (_ for _ in ()).throw(AssertionError("not read")))
    assert live_record.fill_first_prices(db, now=datetime(2026, 12, 6, tzinfo=timezone.utc)) == 0


def test_new_table_leaves_an_existing_live_record_untouched(tmp_path, monkeypatch):
    db = tmp_path / "lr.db"
    assert live_record.append([_row("A")], db) == 1  # a database shaped like the live one
    with sqlite3.connect(db) as conn:
        before = conn.execute("select * from live_record").fetchall()
        schema = conn.execute("select sql from sqlite_master where name='live_record'").fetchone()
    live_record.record_recommendation(_proven(monkeypatch), "AAPL", "US", "SELL",
                                      datetime(2026, 12, 4, 22, tzinfo=timezone.utc), db)
    live_record.record_recommendation(_proven(monkeypatch), "MSFT", "US", "BUY",
                                      datetime(2026, 12, 4, 22, tzinfo=timezone.utc), db)
    with sqlite3.connect(db) as conn:
        assert conn.execute("select * from live_record").fetchall() == before
        assert conn.execute("select sql from sqlite_master where name='live_record'").fetchone() == schema
        assert conn.execute("select count(*) from recommendations").fetchone() == (2,)


def test_fill_line_reports_a_failed_fill_instead_of_raising(tmp_path, monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("store unreadable")

    monkeypatch.setattr(live_record, "fill_first_prices", boom)
    assert live_record.fill_line(tmp_path / "lr.db") == (
        "recommendations: fill ERROR RuntimeError: store unreadable")
