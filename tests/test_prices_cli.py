import os
import threading
import time

import pandas as pd

from stock_advisor import price_store, prices_cli
from stock_advisor.watchlist import WatchItem


class FakeSource:
    def fetch(self, symbol, interval, start, end):
        if symbol == "BAD":
            raise RuntimeError("boom")
        idx = pd.to_datetime(["2005-03-03", "2005-03-04"])
        raw = pd.DataFrame({"open": 1.0, "high": 1.0, "low": 1.0, "close": 1.0,
                            "volume": 10}, index=idx)
        return raw, raw


def _setup(monkeypatch, tmp_path):
    monkeypatch.setattr(price_store, "STORE_ROOT", tmp_path)
    monkeypatch.setattr(prices_cli, "SOURCES", {"yahoo": FakeSource()})
    monkeypatch.setattr(prices_cli, "PAUSE_SECONDS", 0)
    items = [WatchItem("AAPL", "US", "stock", "Apple"), WatchItem("BAD", "US", "stock", "Bad"),
             WatchItem("0700.HK", "HK", "stock", "Tencent")]
    monkeypatch.setattr(prices_cli, "load_watchlist", lambda: items)


def test_refresh_continues_after_failure_and_counts(monkeypatch, tmp_path):
    _setup(monkeypatch, tmp_path)
    assert prices_cli.refresh("yahoo", ["1d"])[:6] == (2, 1, 0, 4, 0, False)
    assert prices_cli.refresh("yahoo", ["1d"])[:6] == (2, 1, 0, 0, 0, False)  # second run adds nothing


def test_limit(monkeypatch, tmp_path):
    _setup(monkeypatch, tmp_path)
    assert prices_cli.refresh("yahoo", ["1d"], limit=1)[:6] == (1, 0, 0, 2, 0, False)


def test_main_prints_summary_and_status_without_symbols(monkeypatch, tmp_path, capsys):
    _setup(monkeypatch, tmp_path)
    prices_cli.main(["refresh", "--interval", "1d"])
    assert "2 symbols done, 1 failed, 0 cut off, 4 bars added" in capsys.readouterr().out
    prices_cli.main(["status"])
    out = capsys.readouterr().out
    assert "US" in out and "HK" in out and "AAPL" not in out


def test_hourly_refresh_fetches_only_from_a_week_before_the_last_stored_bar(monkeypatch, tmp_path):
    starts = []

    class HourlySource:
        def fetch(self, symbol, interval, start, end):
            starts.append(start)
            idx = pd.DatetimeIndex(["2026-11-10 14:30", "2026-11-10 15:30"], tz="UTC")
            raw = pd.DataFrame({"open": 1.0, "high": 1.0, "low": 1.0, "close": 1.0,
                                "volume": 10}, index=idx)
            return raw, None

    monkeypatch.setattr(price_store, "STORE_ROOT", tmp_path)
    monkeypatch.setattr(prices_cli, "SOURCES", {"yahoo": HourlySource()})
    monkeypatch.setattr(prices_cli, "PAUSE_SECONDS", 0)
    monkeypatch.setattr(prices_cli, "load_watchlist",
                        lambda: [WatchItem("AAPL", "US", "stock", "Apple")])
    prices_cli.refresh("yahoo", ["60m"])
    prices_cli.refresh("yahoo", ["60m"])
    assert starts == [None, pd.Timestamp("2026-11-03 15:30", tz="UTC")]
    assert not list(tmp_path.rglob("*.tmp"))  # writes go through a temp file, then rename


class OneMarketSource:
    """Like Futu: serves HK stocks only; the quota runs out after ``quota`` symbols."""
    MARKET = "HK"
    ELIGIBLE_KINDS = ("stock", "index_fund", "holding")

    def __init__(self, quota=99):
        self.asked, self.quota = [], quota

    def fetch(self, symbol, interval, start, end):
        from stock_advisor.price_sources.futu import QuotaExhausted

        if len(self.asked) >= self.quota:
            raise QuotaExhausted("used up")
        self.asked.append(symbol)
        if symbol == "0002.HK":
            raise RuntimeError(f"${symbol}: boom")  # yfinance errors start with the symbol
        idx = pd.to_datetime(["2005-03-03"])
        raw = pd.DataFrame({"open": 1.0, "high": 1.0, "low": 1.0, "close": 1.0, "volume": 10}, index=idx)
        return raw, raw


def _one_market(monkeypatch, tmp_path, source):
    monkeypatch.setattr(price_store, "STORE_ROOT", tmp_path)
    monkeypatch.setattr(prices_cli, "SOURCES", {"futu": source})
    monkeypatch.setattr(prices_cli, "PAUSE_SECONDS", 0)
    items = [WatchItem("0700.HK", "HK", "stock", "Tencent"), WatchItem("AAPL", "US", "stock", "Apple"),
             WatchItem("^HSI", "HK", "index", "Hang Seng"), WatchItem("2800.HK", "HK", "index_fund", "Tracker"),
             WatchItem("0002.HK", "HK", "holding", "0002.HK")]
    monkeypatch.setattr(prices_cli, "load_watchlist", lambda: items)


def test_unserved_symbols_skipped_holdings_first_and_holding_names_not_logged(monkeypatch, tmp_path, caplog):
    source = OneMarketSource()
    _one_market(monkeypatch, tmp_path, source)
    result = prices_cli.refresh("futu", ["1d"])
    assert result[:6] == (2, 1, 0, 2, 0, False)  # AAPL and the index are skipped, not failed
    assert source.asked == ["0002.HK", "2800.HK", "0700.HK"]
    assert "0002.HK" not in caplog.text and "a holding 1d failed" in caplog.text
    # Round 28 review: the error text itself names the symbol; neither the log nor the
    # nightly first-error line may carry a holding's symbol.
    assert result.first_error == "RuntimeError: $a holding: boom"


def test_quota_exhausted_stops_the_walk(monkeypatch, tmp_path, caplog):
    source = OneMarketSource(quota=1)
    _one_market(monkeypatch, tmp_path, source)
    assert prices_cli.refresh("futu", ["1d", "60m"])[:6] == (0, 6, 0, 0, 0, False)  # 1 failed + 5 waiting
    assert len(source.asked) == 1 and "5 symbol fetches wait" in caplog.text


# Round 23 Task 1.3: a walk cut off by its deadline keeps its work and resumes with the rest
# first; one fetch that never answers is cut off by its own limit and the walk goes on.


class _ClockSource:
    """Each fetch takes one second on a fake clock; records the order of the symbols asked."""

    def __init__(self, clock, hang=()):
        self.clock, self.hang, self.asked = clock, set(hang), []
        self.release = threading.Event()

    def fetch(self, symbol, interval, start, end):
        self.asked.append(symbol)
        if symbol in self.hang:
            self.release.wait()  # never answers until the test releases it
        self.clock[0] += 1
        idx = pd.to_datetime(["2005-03-03", "2005-03-04"])
        raw = pd.DataFrame({"open": 1.0, "high": 1.0, "low": 1.0, "close": 1.0, "volume": 10}, index=idx)
        return raw, raw


def _clocked(monkeypatch, tmp_path, hang=()):
    clock = [0.0]
    source = _ClockSource(clock, hang)
    monkeypatch.setattr(price_store, "STORE_ROOT", tmp_path)
    monkeypatch.setattr(prices_cli, "SOURCES", {"yahoo": source})
    monkeypatch.setattr(prices_cli, "PAUSE_SECONDS", 0)
    monkeypatch.setattr(prices_cli, "_clock", lambda: clock[0])
    items = [WatchItem(s, "US", "stock", s) for s in ("A", "B", "C", "D")]
    monkeypatch.setattr(prices_cli, "load_watchlist", lambda: items)
    return source


def test_a_walk_cut_off_by_its_deadline_keeps_its_work_and_resumes_with_the_rest_first(monkeypatch, tmp_path):
    source = _clocked(monkeypatch, tmp_path)
    assert prices_cli.refresh("yahoo", ["1d"])[:6] == (4, 0, 0, 8, 0, False)
    for n, symbol in enumerate("ABCD"):  # an earlier night wrote them in watchlist order
        os.utime(price_store._path("yahoo", "1d", "raw", symbol), (1000 + n, 1000 + n))
    source.asked.clear()
    deadline = prices_cli._clock() + 2
    result = prices_cli.refresh("yahoo", ["1d"], deadline=deadline)
    assert result[:6] == (2, 0, 0, 0, 2, False) and result.left == 2  # two fetched, two not reached
    assert source.asked == ["A", "B"]
    assert all(price_store._path("yahoo", "1d", "raw", s).stat().st_mtime > 2000 for s in "AB")
    source.asked.clear()
    prices_cli.refresh("yahoo", ["1d"])  # the next night
    assert source.asked == ["C", "D", "A", "B"]  # the unfinished ones first


def test_holdings_stay_first_whatever_their_age(monkeypatch, tmp_path):
    source = _clocked(monkeypatch, tmp_path)
    items = [WatchItem("A", "US", "stock", "A"), WatchItem("H", "US", "holding", "H")]
    monkeypatch.setattr(prices_cli, "load_watchlist", lambda: items)
    prices_cli.refresh("yahoo", ["1d"])
    os.utime(price_store._path("yahoo", "1d", "raw", "A"), (1000, 1000))
    source.asked.clear()
    prices_cli.refresh("yahoo", ["1d"])
    assert source.asked == ["H", "A"]


def test_index_funds_stay_ahead_of_other_stocks_whatever_their_age(monkeypatch, tmp_path):
    source = _clocked(monkeypatch, tmp_path)
    items = [WatchItem("F", "US", "index_fund", "F"), WatchItem("A", "US", "stock", "A")]
    monkeypatch.setattr(prices_cli, "load_watchlist", lambda: items)
    prices_cli.refresh("yahoo", ["1d"])
    os.utime(price_store._path("yahoo", "1d", "raw", "A"), (1000, 1000))  # the stock is older
    source.asked.clear()
    prices_cli.refresh("yahoo", ["1d"])
    assert source.asked == ["F", "A"]


def test_a_fetch_that_never_answers_is_cut_off_and_counted_and_the_walk_goes_on(monkeypatch, tmp_path, caplog):
    source = _clocked(monkeypatch, tmp_path, hang=("B",))
    monkeypatch.setattr(prices_cli, "FETCH_LIMIT_SECONDS", 0.3)
    began = time.monotonic()
    result = prices_cli.refresh("yahoo", ["1d"])
    assert time.monotonic() - began < 5
    assert result[:6] == (3, 0, 1, 6, 0, False) and result.cut_off == 1
    assert source.asked == ["A", "B", "C", "D"]
    assert "B 1d cut off after 0 s" in caplog.text
    assert not price_store._path("yahoo", "1d", "raw", "B").exists()
    source.release.set()  # release the left-behind thread


def test_a_quota_stop_inside_the_limited_fetch_still_stops_the_walk(monkeypatch, tmp_path):
    source = OneMarketSource(quota=0)
    _one_market(monkeypatch, tmp_path, source)
    assert prices_cli.refresh("futu", ["1d"])[:6] == (0, 3, 0, 0, 0, False)


# Round 27 Task 1.1: cut-off fetches leave threads behind, so a source is stopped for the night
# after CUT_OFFS_IN_A_ROW of them.


def test_a_source_with_5_cut_offs_in_a_row_is_stopped_and_resumes_the_next_night(monkeypatch, tmp_path):
    source = _clocked(monkeypatch, tmp_path, hang=("B", "C", "D", "E", "F"))
    items = [WatchItem(s, "US", "stock", s) for s in "ABCDEFG"]
    monkeypatch.setattr(prices_cli, "load_watchlist", lambda: items)
    monkeypatch.setattr(prices_cli, "FETCH_LIMIT_SECONDS", 0.05)
    result = prices_cli.refresh("yahoo", ["1d"])
    assert result[:6] == (1, 0, 5, 2, 1, True) and result.stopped
    assert source.asked == ["A", "B", "C", "D", "E", "F"]  # G is not reached
    source.release.set()  # release the left-behind threads; the next night they answer
    source.asked.clear()
    prices_cli.refresh("yahoo", ["1d"])
    assert source.asked[0] != "A" and source.asked[-1] == "A"  # the unfinished ones first


def test_a_fetch_that_answers_resets_the_run_of_cut_offs(monkeypatch, tmp_path):
    _clocked(monkeypatch, tmp_path, hang=("B", "C", "D", "E", "G", "H"))
    items = [WatchItem(s, "US", "stock", s) for s in "ABCDEFGH"]
    monkeypatch.setattr(prices_cli, "load_watchlist", lambda: items)
    monkeypatch.setattr(prices_cli, "FETCH_LIMIT_SECONDS", 0.05)
    result = prices_cli.refresh("yahoo", ["1d"])
    assert result.cut_off == 6 and not result.stopped


# Round 28 Task 1.1: curl_cffi gives each thread its own connection, and a new connection to
# Yahoo took 12-14 s on the owner's PC; a fresh thread per fetch paid that on every fetch.


def test_fetches_share_one_thread_until_one_is_cut_off(monkeypatch, tmp_path):
    source = _clocked(monkeypatch, tmp_path, hang=("B",))
    threads = {}
    inner = source.fetch

    def fetch(symbol, interval, start, end):
        threads[symbol] = threading.current_thread()
        return inner(symbol, interval, start, end)

    source.fetch = fetch
    items = [WatchItem(s, "US", "stock", s) for s in "ABCD"]
    monkeypatch.setattr(prices_cli, "load_watchlist", lambda: items)
    monkeypatch.setattr(prices_cli, "FETCH_LIMIT_SECONDS", 0.3)
    prices_cli.refresh("yahoo", ["1d"])
    source.release.set()
    assert threads["A"] is threads["B"]  # one connection serves the walk
    assert threads["C"] is threads["D"] and threads["C"] is not threads["B"]  # B's thread is left behind


def test_the_first_error_is_kept_for_the_log_line(monkeypatch, tmp_path):
    _setup(monkeypatch, tmp_path)
    assert prices_cli.refresh("yahoo", ["1d"]).first_error == "RuntimeError: boom"
