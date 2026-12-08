"""The recorder script refreshes every price source; one failing source must not stop the rest."""
from __future__ import annotations

import importlib.util
import threading
import time
from datetime import date, datetime, timezone
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "record_minutes.py"


def _load():
    spec = importlib.util.spec_from_file_location("record_minutes", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _load_with_log(monkeypatch, tmp_path):
    rm = _load()
    monkeypatch.setattr(rm.market_data, "INTRADAY_CACHE_DIR", tmp_path)
    return rm


def test_one_source_raising_does_not_stop_the_others(monkeypatch, tmp_path):
    rm = _load_with_log(monkeypatch, tmp_path)
    calls = []

    def fake_refresh(source, intervals, limit=None):
        calls.append((source, intervals))
        if source == "futu":
            raise RuntimeError("Futu OpenD is not running")
        return 3, 1, 10

    monkeypatch.setattr(rm.prices_cli, "refresh", fake_refresh)
    lines = rm.refresh_store()
    assert [c[0] for c in calls] == list(rm.SOURCES)
    assert all(c[1] == ["1d", "60m"] for c in calls)
    assert len(lines) == len(rm.SOURCES)
    assert any("futu: ERROR RuntimeError" in line for line in lines)
    assert any("yahoo: done=3 failed=1 bars_added=10" in line for line in lines)


def test_a_source_that_never_answers_ends_with_an_error_line_inside_the_limit(monkeypatch, tmp_path):
    rm = _load_with_log(monkeypatch, tmp_path)
    never = threading.Event()  # never set: the fake source blocks for good

    def fake_refresh(source, intervals, limit=None):
        if source == "alpaca":
            never.wait()
        return 1, 0, 2

    monkeypatch.setattr(rm.prices_cli, "refresh", fake_refresh)
    monkeypatch.setattr(rm, "SOURCE_LIMIT_SECONDS", 0.3)
    began = time.monotonic()
    lines = rm.refresh_store()
    assert time.monotonic() - began < 0.3 * len(rm.SOURCES) + 2
    assert "store alpaca: ERROR timeout after 0 s" in lines
    assert sum("done=1" in line for line in lines) == len(rm.SOURCES) - 1
    never.set()  # release the left-behind thread


def test_each_source_line_reaches_the_log_as_it_ends(monkeypatch, tmp_path):
    rm = _load_with_log(monkeypatch, tmp_path)
    log = tmp_path / "recorder_log.txt"
    seen = []

    def fake_refresh(source, intervals, limit=None):
        seen.append(log.read_text(encoding="utf-8").count("\n") if log.exists() else 0)
        return 1, 0, 2

    monkeypatch.setattr(rm.prices_cli, "refresh", fake_refresh)
    rm.refresh_store()
    assert seen == list(range(len(rm.SOURCES)))  # earlier sources already logged
    assert log.read_text(encoding="utf-8").count("store ") == len(rm.SOURCES)


def test_each_source_is_closed_after_its_refresh(monkeypatch, tmp_path):
    rm = _load_with_log(monkeypatch, tmp_path)
    closed = []
    monkeypatch.setattr(rm.prices_cli, "refresh", lambda source, intervals, limit=None: (0, 0, 0))
    monkeypatch.setattr(rm.SOURCES["futu"], "close", lambda: closed.append("futu"))
    rm.refresh_store()
    assert closed == ["futu"]


def test_the_nightly_run_reads_stock_loan_rates_after_its_own_work(monkeypatch, tmp_path):
    rm = _load_with_log(monkeypatch, tmp_path)
    order = []
    monkeypatch.setattr(rm, "_start_watchdog", lambda limit: None)
    monkeypatch.setattr(rm, "news_targets", lambda holdings: ["AAPL"])
    monkeypatch.setattr(rm, "_holdings", lambda: [])
    monkeypatch.setattr(rm, "record", lambda symbols: (order.append("record"), ({"AAPL": 1}, []))[1])
    monkeypatch.setattr(rm, "refresh_store", lambda: order.append("store"))
    monkeypatch.setattr(rm, "record_live", lambda: order.append("live"))
    monkeypatch.setattr(rm.borrow_rates, "read_today", lambda **kw: order.append("rates") or "read 0 rates")
    monkeypatch.setattr(rm, "record_proven", lambda: order.append("proven"))
    assert rm.main() == 0
    assert order == ["record", "store", "live", "rates", "proven"]
    assert "stock-loan rates: read 0 rates" in (tmp_path / "recorder_log.txt").read_text(encoding="utf-8")


def test_a_failing_rate_read_never_fails_the_nightly_run(monkeypatch, tmp_path):
    rm = _load_with_log(monkeypatch, tmp_path)
    monkeypatch.setattr(rm, "_start_watchdog", lambda limit: None)
    monkeypatch.setattr(rm, "news_targets", lambda holdings: ["AAPL"])
    monkeypatch.setattr(rm, "_holdings", lambda: [])
    monkeypatch.setattr(rm, "record", lambda symbols: ({"AAPL": 1}, []))
    monkeypatch.setattr(rm, "refresh_store", lambda: [])
    monkeypatch.setattr(rm, "record_live", lambda: None)

    def boom(**kw):
        raise RuntimeError("SDK exploded")

    monkeypatch.setattr(rm.borrow_rates, "read_today", boom)
    assert rm.main() == 0
    assert "stock-loan rates: ERROR RuntimeError: SDK exploded" in (tmp_path / "recorder_log.txt").read_text(encoding="utf-8")


def test_a_rate_read_that_hangs_ends_with_an_error_line_inside_its_limit(monkeypatch, tmp_path):
    rm = _load_with_log(monkeypatch, tmp_path)
    never = threading.Event()
    monkeypatch.setattr(rm.borrow_rates, "read_today", lambda **kw: never.wait() and "")
    monkeypatch.setattr(rm, "RATES_LIMIT_SECONDS", 0.3)
    began = time.monotonic()
    rm.record_borrow_rates(date(2026, 12, 8))
    assert time.monotonic() - began < 2
    assert "stock-loan rates: ERROR timeout" in (tmp_path / "recorder_log.txt").read_text(encoding="utf-8")
    never.set()


def test_the_first_price_fill_line_reaches_the_recorder_log(monkeypatch, tmp_path):
    from stock_advisor import live_record

    rm = _load_with_log(monkeypatch, tmp_path)
    monkeypatch.setattr(live_record, "record", lambda: 3)
    monkeypatch.setattr(live_record, "fill_first_prices",
                        lambda *a, **k: (_ for _ in ()).throw(KeyError("HK")))
    rm.record_live()
    log = (tmp_path / "recorder_log.txt").read_text(encoding="utf-8")
    assert "live record: 3 rows" in log
    assert "recommendations: fill ERROR KeyError" in log


def test_the_proven_step_logs_one_line_with_the_empty_set(monkeypatch, tmp_path):
    rm = _load_with_log(monkeypatch, tmp_path)
    rm.record_proven()
    log = (tmp_path / "recorder_log.txt").read_text(encoding="utf-8").splitlines()
    assert len(log) == 1
    assert log[0].endswith(" proven recommendations: the proven set is empty; nothing computed")


def test_an_error_in_the_proven_step_leaves_the_nightly_run_done(monkeypatch, tmp_path):
    # (c) The step runs last; its error is one log line and the run still returns 0.
    from stock_advisor import proven_recommendations

    rm = _load_with_log(monkeypatch, tmp_path)
    order = []
    monkeypatch.setattr(rm, "_start_watchdog", lambda limit: None)
    monkeypatch.setattr(rm, "news_targets", lambda holdings: ["AAPL"])
    monkeypatch.setattr(rm, "_holdings", lambda: [])
    monkeypatch.setattr(rm, "record", lambda symbols: (order.append("record"), ({"AAPL": 1}, []))[1])
    monkeypatch.setattr(rm, "refresh_store", lambda: order.append("store"))
    monkeypatch.setattr(rm, "record_live", lambda: order.append("live"))
    monkeypatch.setattr(rm, "record_borrow_rates", lambda run_date: order.append("rates"))

    def boom():
        raise RuntimeError("table unreadable")

    monkeypatch.setattr(proven_recommendations, "nightly_lines", boom)
    assert rm.main() == 0
    assert order == ["record", "store", "live", "rates"]
    log = (tmp_path / "recorder_log.txt").read_text(encoding="utf-8")
    assert "proven recommendations: ERROR RuntimeError: table unreadable" in log


class _OneAnswerContext:
    """A fake Futu trade connection: get_margin_ratio and close only."""

    def __init__(self, market=None):
        pass

    def get_margin_ratio(self, codes):
        import pandas as pd

        return 0, pd.DataFrame([{"code": c, "is_short_permit": True, "short_pool_remain": 900.0,
                                 "short_fee_rate": 1.2} for c in codes])

    def close(self):
        pass


def test_a_rate_read_after_midnight_is_dated_the_day_the_2200_run_began(monkeypatch, tmp_path):
    rm = _load_with_log(monkeypatch, tmp_path)
    br = rm.borrow_rates
    monkeypatch.setattr(rm, "_start_watchdog", lambda limit: None)
    monkeypatch.setattr(rm, "news_targets", lambda holdings: ["AAPL"])
    monkeypatch.setattr(rm, "_holdings", lambda: [])
    monkeypatch.setattr(rm, "record", lambda symbols: ({"AAPL": 1}, []))
    monkeypatch.setattr(rm, "refresh_store", lambda: [])
    monkeypatch.setattr(rm, "record_live", lambda: None)
    monkeypatch.setattr(rm, "_now", lambda: datetime(2026, 12, 8, 22, 0))  # the run begins
    monkeypatch.setattr(br, "_now", lambda: datetime(2026, 12, 8, 16, 15, tzinfo=timezone.utc))  # the rate read begins: 00:15 in Hong Kong
    monkeypatch.setattr(br, "enabled", lambda: True)
    monkeypatch.setattr(br, "_port_open", lambda: True)
    monkeypatch.setattr(br, "_trade_context", _OneAnswerContext)
    monkeypatch.setattr(br, "watchlist_symbols", lambda: ["AAPL"])
    assert rm.main() == 0
    row = br.read_store().iloc[0]  # the test's own store (conftest)
    assert row["read_on"] == date(2026, 12, 8) and str(row["read_at"]) == "2026-12-08 16:15:00+00:00"
    assert "stock-loan rates: read 1 rates for 1 stocks" in (tmp_path / "recorder_log.txt").read_text(encoding="utf-8")
