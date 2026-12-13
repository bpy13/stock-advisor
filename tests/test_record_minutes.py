"""The recorder script refreshes every price source; one failing source must not stop the rest."""
from __future__ import annotations

import importlib.util
import threading
import time
from datetime import date, datetime, timezone
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "record_minutes.py"


@pytest.fixture(autouse=True)
def _finish_left_behind_steps(monkeypatch):
    """Join the step threads a test released before monkeypatch restores the real log path.

    A cut-off step's thread wakes when its test sets the event and writes its line; before this
    fixture that line landed in the real recorder log (2026-12-11 and 2026-12-13). Requesting
    monkeypatch makes this teardown run first. The run watchdog's Timer is left alone."""
    before = set(threading.enumerate())
    yield
    for thread in set(threading.enumerate()) - before:
        if not isinstance(thread, threading.Timer):
            thread.join(10)


def _load():
    spec = importlib.util.spec_from_file_location("record_minutes", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _load_with_log(monkeypatch, tmp_path):
    rm = _load()
    monkeypatch.setattr(rm.market_data, "INTRADAY_CACHE_DIR", tmp_path)
    monkeypatch.setattr(rm, "send_reports", lambda: None)  # never a real Telegram send in tests
    monkeypatch.setattr(rm, "record_analyst_ratings", lambda run_date: None)  # never a real Yahoo read in tests
    monkeypatch.setattr(rm, "record_option_chains", lambda run_date: None)  # nor here
    return rm


def test_one_source_raising_does_not_stop_the_others(monkeypatch, tmp_path):
    rm = _load_with_log(monkeypatch, tmp_path)
    calls = []

    def fake_refresh(source, intervals, limit=None, deadline=None):
        calls.append((source, intervals))
        if source == "futu":
            raise RuntimeError("Futu OpenD is not running")
        return rm.prices_cli.RefreshResult(3, 1, 0, 10, 0)

    monkeypatch.setattr(rm.prices_cli, "refresh", fake_refresh)
    lines = rm.refresh_store()
    assert [c[0] for c in calls] == list(rm.SOURCES)
    assert all(c[1] == ["1d", "60m"] for c in calls)
    assert len(lines) == len(rm.SOURCES)
    assert any("futu: ERROR RuntimeError" in line for line in lines)
    assert any("yahoo: done=3 failed=1 cut_off=0 bars_added=10" in line for line in lines)


def test_a_source_that_never_answers_ends_with_an_error_line_inside_the_limit(monkeypatch, tmp_path):
    rm = _load_with_log(monkeypatch, tmp_path)
    never = threading.Event()  # never set: the fake source blocks for good

    def fake_refresh(source, intervals, limit=None, deadline=None):
        if source == "alpaca":
            never.wait()
        return rm.prices_cli.RefreshResult(1, 0, 0, 2, 0)

    monkeypatch.setattr(rm.prices_cli, "refresh", fake_refresh)
    monkeypatch.setattr(rm, "SOURCE_LIMIT_SECONDS", 0.3)
    monkeypatch.setattr(rm, "BACKSTOP_SECONDS", 0)  # the fake ignores its deadline
    began = time.monotonic()
    lines = rm.refresh_store()
    assert time.monotonic() - began < 0.3 * len(rm.SOURCES) + 2
    assert any(line.startswith("store alpaca: ERROR timeout after 0 s wall=") for line in lines)
    assert sum("done=1" in line for line in lines) == len(rm.SOURCES) - 1
    never.set()  # release the left-behind thread


def test_each_source_line_reaches_the_log_as_it_ends(monkeypatch, tmp_path):
    rm = _load_with_log(monkeypatch, tmp_path)
    log = tmp_path / "recorder_log.txt"
    seen = []

    def fake_refresh(source, intervals, limit=None, deadline=None):
        seen.append(log.read_text(encoding="utf-8").count("\n") if log.exists() else 0)
        return rm.prices_cli.RefreshResult(1, 0, 0, 2, 0)

    monkeypatch.setattr(rm.prices_cli, "refresh", fake_refresh)
    rm.refresh_store()
    assert seen == list(range(len(rm.SOURCES)))  # earlier sources already logged
    assert log.read_text(encoding="utf-8").count("store ") == len(rm.SOURCES)


def test_each_source_is_closed_after_its_refresh(monkeypatch, tmp_path):
    rm = _load_with_log(monkeypatch, tmp_path)
    closed = []
    monkeypatch.setattr(rm.prices_cli, "refresh", lambda source, intervals, limit=None, deadline=None: rm.prices_cli.RefreshResult(0, 0, 0, 0, 0))
    monkeypatch.setattr(rm.SOURCES["futu"], "close", lambda: closed.append("futu"))
    rm.refresh_store()
    assert closed == ["futu"]


def test_the_nightly_run_reads_stock_loan_rates_right_after_the_minute_bars(monkeypatch, tmp_path):
    rm = _load_with_log(monkeypatch, tmp_path)
    order = []
    monkeypatch.setattr(rm, "_start_watchdog", lambda limit: None)
    monkeypatch.setattr(rm, "news_targets", lambda holdings: ["AAPL"])
    monkeypatch.setattr(rm, "_holdings", lambda: [])
    monkeypatch.setattr(rm, "record", lambda symbols: (order.append("record"), ({"AAPL": 1}, []))[1])
    monkeypatch.setattr(rm, "refresh_store", lambda deadline=None: order.append("store") or [])
    monkeypatch.setattr(rm, "record_live", lambda stale=(): order.append("live"))
    monkeypatch.setattr(rm.borrow_rates, "read_today", lambda **kw: order.append("rates") or "read 0 rates")
    monkeypatch.setattr(rm, "record_proven", lambda: order.append("proven"))
    assert rm.main() == 0
    assert order == ["record", "rates", "store", "live", "proven"]
    assert "stock-loan rates: read 0 rates" in (tmp_path / "recorder_log.txt").read_text(encoding="utf-8")


def test_a_failing_rate_read_never_fails_the_nightly_run(monkeypatch, tmp_path):
    rm = _load_with_log(monkeypatch, tmp_path)
    monkeypatch.setattr(rm, "_start_watchdog", lambda limit: None)
    monkeypatch.setattr(rm, "news_targets", lambda holdings: ["AAPL"])
    monkeypatch.setattr(rm, "_holdings", lambda: [])
    monkeypatch.setattr(rm, "record", lambda symbols: ({"AAPL": 1}, []))
    monkeypatch.setattr(rm, "refresh_store", lambda deadline=None: [])
    monkeypatch.setattr(rm, "record_live", lambda stale=(): None)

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
    monkeypatch.setattr(rm, "refresh_store", lambda deadline=None: order.append("store") or [])
    monkeypatch.setattr(rm, "record_live", lambda stale=(): order.append("live"))
    monkeypatch.setattr(rm, "record_borrow_rates", lambda run_date: order.append("rates"))

    def boom():
        raise RuntimeError("table unreadable")

    monkeypatch.setattr(proven_recommendations, "nightly_lines", boom)
    assert rm.main() == 0
    assert order == ["record", "rates", "store", "live"]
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
    monkeypatch.setattr(rm, "refresh_store", lambda deadline=None: [])
    monkeypatch.setattr(rm, "record_live", lambda stale=(): None)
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


# Round 23 Task 1.2: the short steps run first or after the price steps, and cannot be starved.


class _FakeClock:
    """A monotonic clock that only moves when a fake step says so."""

    def __init__(self):
        self.now = 0.0

    def __call__(self):
        return self.now


def _fake_night(monkeypatch, rm, clock, price_step, events, minute_seconds=60 * 60):
    """Wire main() to fake steps that advance the fake clock instead of doing work."""
    monkeypatch.setattr(rm, "_clock", clock)
    monkeypatch.setattr(rm, "_start_watchdog", lambda limit: None)
    monkeypatch.setattr(rm, "news_targets", lambda holdings: ["AAPL"])
    monkeypatch.setattr(rm, "_holdings", lambda: [])

    def record(symbols):
        clock.now += minute_seconds
        events.append(("record", clock.now))
        return {"AAPL": 1}, []

    def rates(run_date):
        clock.now += rm.RATES_LIMIT_SECONDS
        events.append(("rates", clock.now))

    def live(stale_sources=()):
        clock.now += 10 * 60
        events.append(("live", clock.now, tuple(stale_sources)))

    def proven():
        clock.now += 10 * 60
        events.append(("proven", clock.now))

    monkeypatch.setattr(rm, "record", record)
    monkeypatch.setattr(rm, "record_borrow_rates", rates)
    monkeypatch.setattr(rm, "record_live", live)
    monkeypatch.setattr(rm, "record_proven", proven)
    monkeypatch.setattr(rm, "_refresh_with_limit", price_step)


def test_price_steps_that_use_their_full_limit_still_leave_the_short_steps_inside_the_run_limit(
    monkeypatch, tmp_path
):
    rm = _load_with_log(monkeypatch, tmp_path)
    clock, events = _FakeClock(), []

    def full_limit(source, limit_seconds):
        clock.now += limit_seconds
        events.append(("store", source, limit_seconds))
        return f"store {source}: ERROR timeout after {limit_seconds:.0f} s"

    _fake_night(monkeypatch, rm, clock, full_limit, events)
    assert rm.main() == 0
    names = [e[0] for e in events]
    assert names[:2] == ["record", "rates"]  # the stock-loan read comes before any price step
    assert names[-2:] == ["live", "proven"]
    assert events[-1][1] <= rm.RUN_LIMIT_SECONDS  # the proven step ends before the watchdog
    log = (tmp_path / "recorder_log.txt").read_text(encoding="utf-8")
    # 1 h minute bars + 10 min rates leave 1 h 20 min of price budget: one full step, one cut
    # short, one skipped.
    assert [e[1] for e in events if e[0] == "store"] == list(rm.SOURCES)[:2]
    skipped = list(rm.SOURCES)[2]
    assert f"store {skipped}: skipped: the run's time budget is used up" in log
    assert events[-2][2] == tuple(rm.SOURCES)  # the labels step is told no source refreshed


def test_the_stock_loan_read_happens_before_any_price_step(monkeypatch, tmp_path):
    rm = _load_with_log(monkeypatch, tmp_path)
    clock, events = _FakeClock(), []

    def quick(source, limit_seconds):
        events.append(("store", source))
        return f"store {source}: done=1 failed=0 bars_added=2"

    _fake_night(monkeypatch, rm, clock, quick, events, minute_seconds=60)
    assert rm.main() == 0
    assert [e[0] for e in events] == ["record", "rates", "store", "store", "store", "live", "proven"]
    assert events[5][2] == ()  # every source refreshed tonight


def test_a_price_step_that_raises_does_not_stop_the_next_or_the_labels(monkeypatch, tmp_path):
    rm = _load_with_log(monkeypatch, tmp_path)
    clock, events = _FakeClock(), []
    first = list(rm.SOURCES)[0]

    def step(source, limit_seconds):
        events.append(("store", source))
        if source == first:
            raise RuntimeError("thread could not start")
        return f"store {source}: done=1 failed=0 bars_added=2"

    _fake_night(monkeypatch, rm, clock, step, events, minute_seconds=60)
    assert rm.main() == 0
    assert [e[1] for e in events if e[0] == "store"] == list(rm.SOURCES)
    assert events[-2][0] == "live" and events[-2][2] == (first,)
    log = (tmp_path / "recorder_log.txt").read_text(encoding="utf-8")
    assert f"store {first}: ERROR RuntimeError: thread could not start" in log


def test_the_labels_line_names_the_sources_not_refreshed_tonight(monkeypatch, tmp_path):
    from stock_advisor import live_record

    rm = _load_with_log(monkeypatch, tmp_path)
    monkeypatch.setattr(live_record, "record", lambda: 3)
    monkeypatch.setattr(live_record, "fill_line", lambda: "recommendations: nothing to fill")
    rm.record_live(["yahoo", "alpaca"])
    rm.record_live([])
    lines = (tmp_path / "recorder_log.txt").read_text(encoding="utf-8").splitlines()
    assert lines[0].endswith(
        "live record: 3 rows (from prices not refreshed tonight: yahoo, alpaca)"
    )
    assert lines[2].endswith("live record: 3 rows")


# Round 23 Task 1.3: the walk itself stops at the step's limit, and its line keeps the counts.


def test_a_step_stopped_at_its_limit_logs_its_counts_and_counts_as_not_refreshed(monkeypatch, tmp_path):
    rm = _load_with_log(monkeypatch, tmp_path)
    deadlines = []

    def fake_refresh(source, intervals, limit=None, deadline=None):
        deadlines.append(deadline - rm.prices_cli._clock())
        if source == "yahoo":
            return rm.prices_cli.RefreshResult(150, 3, 2, 900, 271)
        return rm.prices_cli.RefreshResult(1, 0, 0, 2, 0)

    monkeypatch.setattr(rm.prices_cli, "refresh", fake_refresh)
    lines = rm.refresh_store()
    # The tolerance absorbs float rounding of (clock + limit) - clock (3600.0000000000036 seen).
    assert all(0 < d <= rm.SOURCE_LIMIT_SECONDS + 1e-6 for d in deadlines)  # the walk gets the step's limit
    yahoo = next(line for line in lines if line.startswith("store yahoo:"))
    assert "done=150 failed=3 cut_off=2 bars_added=900" in yahoo
    assert "stopped at the time limit; 271 fetches left for the next night" in yahoo
    assert " wall=" in yahoo and " cpu=" in yahoo  # CPU seconds tell throttling from a slow server
    assert rm._not_refreshed(lines) == ["yahoo"]
    assert "cut_off=2" in (tmp_path / "recorder_log.txt").read_text(encoding="utf-8")


# Round 27 Task 1.1: the minute-bar and labels steps have their own limits; a source stopped
# after repeated cut-offs, or with nothing done, counts as not refreshed.


def test_a_minute_bar_step_that_never_returns_is_cut_off_and_every_later_step_runs(monkeypatch, tmp_path):
    rm = _load_with_log(monkeypatch, tmp_path)
    clock, events = _FakeClock(), []
    never = threading.Event()

    def quick(source, limit_seconds):
        events.append(("store", source))
        return f"store {source}: done=1 failed=0 bars_added=2"

    _fake_night(monkeypatch, rm, clock, quick, events)
    monkeypatch.setattr(rm, "record", lambda symbols: never.wait())
    monkeypatch.setattr(rm, "MINUTE_LIMIT_SECONDS", 0.3)
    began = time.monotonic()
    rm.main()
    assert time.monotonic() - began < 3
    assert [e[0] for e in events] == ["rates", "store", "store", "store", "live", "proven"]
    log = (tmp_path / "recorder_log.txt").read_text(encoding="utf-8")
    assert "minute bars: stopped at the time limit" in log
    never.set()


def test_a_labels_step_that_never_returns_is_cut_off_and_the_proven_step_runs(monkeypatch, tmp_path):
    rm = _load_with_log(monkeypatch, tmp_path)
    clock, events = _FakeClock(), []
    never = threading.Event()

    def quick(source, limit_seconds):
        return f"store {source}: done=1 failed=0 bars_added=2"

    _fake_night(monkeypatch, rm, clock, quick, events, minute_seconds=60)
    monkeypatch.setattr(rm, "record_live", lambda stale_sources=(): never.wait())
    monkeypatch.setattr(rm, "LABELS_LIMIT_SECONDS", 0.3)
    began = time.monotonic()
    assert rm.main() == 0
    assert time.monotonic() - began < 3
    assert [e[0] for e in events] == ["record", "rates", "proven"]
    log = (tmp_path / "recorder_log.txt").read_text(encoding="utf-8")
    assert "live record: stopped at the time limit" in log
    never.set()


def test_a_source_stopped_after_5_cut_offs_logs_its_counts_and_the_next_source_runs(monkeypatch, tmp_path):
    rm = _load_with_log(monkeypatch, tmp_path)
    first, *rest = list(rm.SOURCES)
    calls = []

    def fake_refresh(source, intervals, limit=None, deadline=None):
        calls.append(source)
        if source == first:
            return rm.prices_cli.RefreshResult(40, 1, 5, 120, 380, True)
        return rm.prices_cli.RefreshResult(1, 0, 0, 2, 0)

    monkeypatch.setattr(rm.prices_cli, "refresh", fake_refresh)
    lines = rm.refresh_store()
    assert calls == list(rm.SOURCES)
    line = lines[0]
    assert "done=40 failed=1 cut_off=5 bars_added=120" in line
    assert "stopped: 5 fetches in a row were cut off; 380 fetches left for the next night" in line
    assert rm._not_refreshed(lines) == [first]


def test_a_source_with_nothing_done_is_named_in_the_labels_line(monkeypatch, tmp_path):
    rm = _load_with_log(monkeypatch, tmp_path)
    clock, events = _FakeClock(), []
    last = list(rm.SOURCES)[-1]

    def step(source, limit_seconds):
        if source == last:  # every fetch failed: the night's normal Futu line before round 23
            return f"store {source}: done=0 failed=178 cut_off=0 bars_added=0 wall=450s cpu=3s"
        return f"store {source}: done=10 failed=0 cut_off=0 bars_added=20 wall=60s cpu=9s"

    _fake_night(monkeypatch, rm, clock, step, events, minute_seconds=60)
    assert rm.main() == 0
    assert events[-2][0] == "live" and events[-2][2] == (last,)


# Round 28 Task 1.1: 336 failures a night were unreadable from the log; the line names the first.


def test_a_step_with_failures_names_its_first_error_once(monkeypatch, tmp_path):
    rm = _load_with_log(monkeypatch, tmp_path)

    def fake_refresh(source, intervals, limit=None, deadline=None):
        if source == "yahoo":
            return rm.prices_cli.RefreshResult(7, 336, 0, 28, 0, False, "Timeout: took 10 s")
        return rm.prices_cli.RefreshResult(1, 0, 0, 2, 0)

    monkeypatch.setattr(rm.prices_cli, "refresh", fake_refresh)
    lines = rm.refresh_store()
    yahoo = next(line for line in lines if line.startswith("store yahoo:"))
    assert "failed=336 (first error: Timeout: took 10 s) cut_off=0" in yahoo
    assert "first error" not in next(line for line in lines if line.startswith("store alpaca:"))


def _ratings_module(monkeypatch, tmp_path):
    """The recorder with its log and rating store in tmp_path (no stub of the ratings step)."""
    rm = _load()
    monkeypatch.setattr(rm.market_data, "INTRADAY_CACHE_DIR", tmp_path)
    monkeypatch.setattr(rm, "RATINGS_DIR", tmp_path / "ratings")
    monkeypatch.setattr(rm.analyst_ratings, "watchlist_symbols", lambda: ["AAA", "BBB", "CCC"])
    return rm


def _log(tmp_path):
    return (tmp_path / "recorder_log.txt").read_text(encoding="utf-8")


def test_the_ratings_step_logs_counts_without_symbols(monkeypatch, tmp_path):
    import pandas as pd

    rm = _ratings_module(monkeypatch, tmp_path)
    fake = rm.analyst_ratings.LoadResult(store=pd.DataFrame(), loaded=["AAA", "BBB"], no_answer=["CCC"],
                                         added=12, marked_gone=1)
    seen = {}

    def load(symbols, out_dir, today, **kw):
        seen["args"] = (list(symbols), out_dir, today)
        return fake

    monkeypatch.setattr(rm.analyst_ratings, "load", load)
    # The day is the run's start date, not the clock's: a catch-up run may reach this step
    # after midnight (round 30 review).
    rm.record_analyst_ratings(date(2026, 12, 13))
    line = _log(tmp_path).strip()
    assert "analyst ratings: asked=3 answered=2 no_answer=1 rows_added=12 marked_gone=1 wall=" in line
    assert "AAA" not in line
    assert seen["args"] == (["AAA", "BBB", "CCC"], tmp_path / "ratings", "2026-12-13")


def test_a_ratings_exception_gives_one_error_line(monkeypatch, tmp_path):
    rm = _ratings_module(monkeypatch, tmp_path)

    def boom(*a, **kw):
        raise RuntimeError("store unreadable")

    monkeypatch.setattr(rm.analyst_ratings, "load", boom)
    rm.record_analyst_ratings(date(2026, 12, 13))
    assert _log(tmp_path).strip().endswith(" analyst ratings: ERROR RuntimeError: store unreadable")


def test_a_ratings_step_over_its_limit_lets_the_run_go_on(monkeypatch, tmp_path):
    rm = _ratings_module(monkeypatch, tmp_path)
    never = threading.Event()
    monkeypatch.setattr(rm.analyst_ratings, "load", lambda *a, **kw: never.wait())
    assert rm._run_with_limit("analyst ratings", lambda: rm.record_analyst_ratings(date(2026, 12, 13)),
                              0.2) is False
    assert "analyst ratings: stopped at the time limit" in _log(tmp_path)
    never.set()


def test_a_load_cut_off_mid_way_leaves_a_readable_store_and_a_rerun_resumes(monkeypatch, tmp_path):
    import pandas as pd

    rm = _ratings_module(monkeypatch, tmp_path)
    ar = rm.analyst_ratings
    answer = pd.DataFrame({"Firm": ["F"], "ToGrade": ["Buy"], "FromGrade": ["Hold"], "Action": ["up"],
                           "priceTargetAction": ["Raises"]},
                          index=pd.DatetimeIndex(["2020-03-02 11:15:00"], name="GradeDate"))
    calls = []

    def fetch(symbol):
        calls.append(symbol)
        if symbol == "BBB":
            raise KeyboardInterrupt  # the process dies while reading the second stock
        return answer

    try:
        ar.load(["AAA", "BBB", "CCC"], tmp_path / "ratings", "2026-12-14", fetch_one=fetch, sleep=lambda _: None)
    except KeyboardInterrupt:
        pass
    assert len(pd.read_parquet(tmp_path / "ratings" / ar.STORE_NAME)) == 1  # AAA saved, file readable
    calls.clear()
    res = ar.load(["AAA", "BBB", "CCC"], tmp_path / "ratings", "2026-12-14",
                  fetch_one=lambda s: calls.append(s) or answer, sleep=lambda _: None)
    assert calls == ["BBB", "CCC"] and res.skipped_done == 1


# Round 30 Task 1.2: the option-chain step logs counts only and never fails the night.


def _options_module(monkeypatch, tmp_path):
    rm = _load()
    monkeypatch.setattr(rm.market_data, "INTRADAY_CACHE_DIR", tmp_path)
    monkeypatch.setattr(rm, "OPTIONS_DIR", tmp_path / "options")
    monkeypatch.setattr(rm.analyst_ratings, "watchlist_symbols", lambda: ["AAA", "BBB", "CCC"])
    return rm


def test_the_option_step_logs_counts_without_symbols(monkeypatch, tmp_path):
    import pandas as pd

    rm = _options_module(monkeypatch, tmp_path)
    seen = {}

    def load(symbols, out_dir, run_date, **kw):
        seen["args"] = (list(symbols), out_dir, run_date)
        return rm.option_chains.LoadResult(store=pd.DataFrame(), loaded=["AAA", "BBB"], no_answer=["CCC"], added=4)

    monkeypatch.setattr(rm.option_chains, "load", load)
    rm.record_option_chains(date(2026, 12, 14))
    line = _log(tmp_path).strip()
    assert "option chains: asked=3 answered=2 no_answer=1 rows_added=4 wall=" in line
    assert "AAA" not in line
    assert seen["args"] == (["AAA", "BBB", "CCC"], tmp_path / "options", "2026-12-14")


def test_an_option_step_exception_gives_one_error_line(monkeypatch, tmp_path):
    rm = _options_module(monkeypatch, tmp_path)

    def boom(*a, **kw):
        raise RuntimeError("store unreadable")

    monkeypatch.setattr(rm.option_chains, "load", boom)
    rm.record_option_chains(date(2026, 12, 14))
    assert _log(tmp_path).strip().endswith(" option chains: ERROR RuntimeError: store unreadable")


def test_an_option_step_over_its_limit_lets_the_run_go_on(monkeypatch, tmp_path):
    rm = _options_module(monkeypatch, tmp_path)
    never = threading.Event()
    monkeypatch.setattr(rm.option_chains, "load", lambda *a, **kw: never.wait())
    assert rm._run_with_limit("option chains", lambda: rm.record_option_chains(date(2026, 12, 14)), 0.2) is False
    assert "option chains: stopped at the time limit" in _log(tmp_path)
    never.set()
    assert rm.OPTIONS_LIMIT_SECONDS == 30 * 60


def test_the_minute_bars_line_names_no_symbols(monkeypatch, tmp_path, capsys):
    rm = _load_with_log(monkeypatch, tmp_path)
    monkeypatch.setattr(rm, "_start_watchdog", lambda limit: None)
    monkeypatch.setattr(rm, "news_targets", lambda holdings: ["AAPL", "SECRETHOLD"])
    monkeypatch.setattr(rm, "_holdings", lambda: [])
    monkeypatch.setattr(rm, "record", lambda symbols: ({"AAPL": 1}, ["SECRETHOLD"]))
    monkeypatch.setattr(rm, "refresh_store", lambda deadline=None: [])
    monkeypatch.setattr(rm, "record_live", lambda stale=(): None)
    monkeypatch.setattr(rm.borrow_rates, "read_today", lambda **kw: "read 0 rates")
    monkeypatch.setattr(rm, "record_proven", lambda: None)
    assert rm.main() == 0
    log = (tmp_path / "recorder_log.txt").read_text(encoding="utf-8")
    assert "symbols_failed=1" in log
    assert "SECRETHOLD" not in log and "SECRETHOLD" not in capsys.readouterr().out
