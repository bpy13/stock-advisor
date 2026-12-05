"""Candidates raised from live information (Task 3.3). Synthetic stories only."""

from datetime import datetime, timedelta, timezone

import pytest

from stock_advisor.news import candidates as C
from stock_advisor.news.models import NewsItem
from stock_advisor.news.store import NewsStore

WATCHLIST = {"AAPL": "US", "0700.HK": "HK"}
T0 = datetime(2026, 12, 4, 15, 0, tzinfo=timezone.utc)  # Friday, 10:00 New York


def _filing(url="https://www.sec.gov/Archives/edgar/data/320193/000032019326000079/"
                "0000320193-26-000079-index.htm"):
    return NewsItem(source="edgar", published_at=T0, title="Apple Inc. 8-K: Results",
                    url=url, symbols=["AAPL"], event_items=["2.02", "9.01"])


def _rss(feed="SFC Press Releases", symbols=("0700.HK",)):
    return NewsItem(source="rss", published_at=T0, title="SFC reprimands Tencent unit",
                    url=f"https://example.org/{feed}", summary=f"[{feed} | policy] text",
                    symbols=list(symbols))


def _share(symbols=("NVDA",)):
    return NewsItem(source="research_inbox", published_at=T0, title="Nvidia supplier note",
                    url="https://example.org/share", symbols=list(symbols))


@pytest.fixture
def store(tmp_path):
    with NewsStore(tmp_path / "news.db") as s:
        yield s


def _raise(store, items):
    since = datetime.now(timezone.utc) - timedelta(seconds=1)
    store.add_items(items)
    return C.raise_candidates(store, since, WATCHLIST)


def test_edgar_8k_on_watchlist_symbol_raises_one_with_item_numbers(store):
    assert _raise(store, [_filing()]) == 1
    (row,) = store.query_candidates()
    assert (row["kind"], row["symbol"], row["claim"]) == ("filing", "AAPL", "8-K items 2.02, 9.01")
    assert row["status"] == "unverified" and row["never_alerts"] == 0
    assert row["evidence"] == "edgar:0000320193-26-000079"


@pytest.mark.parametrize("feed", ["HKMA Press Releases", "SFC Circulars", "news.gov.hk Finance",
                                  "RTHK Finance", "Federal Reserve"])
def test_official_feed_naming_watchlist_stock_raises_one(store, feed):
    assert _raise(store, [_rss(feed)]) == 1
    (row,) = store.query_candidates()
    assert (row["kind"], row["symbol"], row["market"]) == ("official_feed", "0700.HK", "HK")


def test_non_official_feed_or_off_watchlist_raises_none(store):
    assert _raise(store, [_rss("BBC Business"), _rss("HKMA Press Releases", ("MSFT",))]) == 0


def test_share_naming_any_stock_raises_one_that_never_alerts(store):
    assert _raise(store, [_share()]) == 1
    (row,) = store.query_candidates()
    assert (row["kind"], row["symbol"], row["never_alerts"]) == ("share", "NVDA", 1)


def test_price_or_volume_move_alone_raises_none(store):
    # A move reaches the store only as a story from a news source (here a Yahoo headline about
    # the drop); no bar is read here, and a news story is not live information.
    move = NewsItem(source="yahoo", published_at=T0, title="Apple shares drop 5% on heavy volume",
                    url="https://example.org/move", symbols=["AAPL"])
    assert _raise(store, [move]) == 0
    assert store.query_candidates() == []


def test_same_filing_seen_twice_raises_one(store):
    feed = _filing()
    index = _filing("https://www.sec.gov/Archives/edgar/data/320193/0000320193-26-000079.txt")
    assert _raise(store, [feed]) == 1
    assert _raise(store, [feed, index]) == 0  # same id ignored; index copy shares the accession
    assert len(store.query_candidates()) == 1


def test_only_stories_stored_since_count(store):
    store.add_items([_filing()])
    assert C.raise_candidates(store, datetime.now(timezone.utc) + timedelta(seconds=1), WATCHLIST) == 0


def _times(raised_at, market="US"):
    (row,) = C.candidates_for(_filing() if market == "US" else _rss(), raised_at, WATCHLIST)
    return row


def test_first_tradable_in_session_is_raised_time():
    row = _times(T0)
    assert row["first_tradable_at"] == T0


def test_first_tradable_after_hours_is_next_open():
    friday_evening = datetime(2026, 12, 4, 22, 0, tzinfo=timezone.utc)  # 17:00 New York
    row = _times(friday_evening)
    assert row["first_tradable_at"] == datetime(2026, 12, 7, 14, 30, tzinfo=timezone.utc)
    assert row["verify_by_close"] == datetime(2026, 12, 7, 21, 0, tzinfo=timezone.utc)


def test_first_tradable_in_hong_kong_lunch_is_afternoon_open():
    lunch = datetime(2026, 12, 4, 4, 30, tzinfo=timezone.utc)  # 12:30 Hong Kong
    row = _times(lunch, "HK")
    assert row["first_tradable_at"] == datetime(2026, 12, 4, 5, 0, tzinfo=timezone.utc)
    assert row["verify_by_close"] == datetime(2026, 12, 4, 8, 0, tzinfo=timezone.utc)


def test_verify_by_is_60_minutes_and_next_close():
    row = _times(T0)
    assert row["verify_by_1h"] == T0 + timedelta(minutes=60)
    assert row["verify_by_close"] == datetime(2026, 12, 4, 21, 0, tzinfo=timezone.utc)


def test_stored_times_are_utc_text(store):
    _raise(store, [_filing()])
    (row,) = store.query_candidates()
    raised = datetime.fromisoformat(row["raised_at"])
    assert datetime.fromisoformat(row["verify_by_1h"]) - raised == timedelta(minutes=60)
    assert row["page_time"].startswith("2026-12-04T15:00:00")


def test_watcher_cycle_hook_logs_raised_and_survives_failure(store, monkeypatch, caplog):
    from stock_advisor import news_cli

    monkeypatch.setattr(C, "_default_watchlist", lambda: WATCHLIST)
    since = datetime.now(timezone.utc) - timedelta(seconds=1)
    store.add_items([_filing()])
    with caplog.at_level("INFO", logger=news_cli.logger.name):
        news_cli._raise_candidates(store, since)
        news_cli._raise_candidates(object(), since)  # a broken store must not stop the cycle
    assert "candidates: 1 raised" in caplog.text
    assert "candidates failed" in caplog.text
