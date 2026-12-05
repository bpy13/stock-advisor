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


# ---- the check (Task 3.4) -------------------------------------------------------------------

import sqlite3  # noqa: E402

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from stock_advisor.news.label import PROMPT_VERSION  # noqa: E402
from stock_advisor.news.models import ItemScore  # noqa: E402
from stock_advisor.news.store import _to_text  # noqa: E402

CLOSE = datetime(2026, 12, 4, 21, 0, tzinfo=timezone.utc)  # the window's end for a T0 candidate


def _stored(store, item, fetched_at):
    store.add_items([item])
    store._conn.execute("UPDATE items SET fetched_at = ? WHERE id = ?",
                        (_to_text(fetched_at), item.id))
    store._conn.commit()
    return item


def _candidate(store, item=None, tone=None, event_type=None):
    """A candidate raised at T0 from `item` (default: a Federal Reserve feed item naming AAPL)."""
    item = item or _rss("Federal Reserve", ("AAPL",))
    _stored(store, item, T0)
    if tone is not None:
        store.update_scores(ItemScore(item_id=item.id, tone=tone))
    if event_type is not None:
        _label(store, item, event_type=event_type)
    store.add_candidates(C.candidates_for(item, T0, WATCHLIST))
    return item


def _label(store, item, relevant=True, event_type="regulatory", novelty="new"):
    store.add_label(item.id, PROMPT_VERSION, "haiku",
                    {"relevant": relevant, "event_type": event_type, "novelty": novelty,
                     "severity": 2}, 10, 5, 0.0, T0)


def _story(n, source="yahoo", **kw):
    return NewsItem(source=source, published_at=T0, title=f"Apple story {n}",
                    url=f"https://example.org/story{n}", symbols=["AAPL"], **kw)


def _no_bars(symbol, raised):
    return pd.DataFrame(columns=["open", "high", "low", "close", "volume"])


def _check(store, now, read_bars=_no_bars):
    return C.check_candidates(store, now, read_bars)


def _row(store):
    (row,) = store.query_candidates()
    return row


def test_confirmed_by_linked_story_labelled_relevant_same_type_and_new(store):
    _candidate(store, event_type="regulatory")
    other_type = _stored(store, _story(1), T0 + timedelta(minutes=10))
    _label(store, other_type, event_type="results")
    good = _stored(store, _story(2), T0 + timedelta(minutes=20))
    _label(store, good, event_type="regulatory")
    assert _check(store, T0 + timedelta(minutes=30)) == {"confirmed": 1}
    row = _row(store)
    assert (row["status"], row["confirming_item_id"], row["match_only"]) == ("confirmed", good.id, 0)
    assert row["confirmed_at"] == _to_text(T0 + timedelta(minutes=20))


def test_filing_confirmed_at_once_by_matching_edgar_filing(store):
    _candidate(store, _filing())
    later = _filing("https://www.sec.gov/Archives/edgar/data/320193/0000320193-26-000080.txt")
    later.event_items = ["2.02"]
    _stored(store, later, T0 + timedelta(minutes=5))  # unlabelled, still confirms
    _check(store, T0 + timedelta(minutes=6))
    row = _row(store)
    assert (row["status"], row["confirming_item_id"], row["match_only"]) == ("confirmed", later.id, 0)


def test_filing_not_confirmed_by_other_item_number(store):
    _candidate(store, _filing())
    other = _filing("https://www.sec.gov/Archives/edgar/data/320193/0000320193-26-000080.txt")
    other.event_items = ["5.02"]
    _stored(store, other, T0 + timedelta(minutes=5))
    _label(store, other, relevant=False)
    assert _check(store, T0 + timedelta(minutes=6)) == {}
    assert _row(store)["status"] == "unverified"


def test_rejected_when_window_closes_with_only_not_relevant_or_repeat(store):
    _candidate(store)
    _label(store, _stored(store, _story(1), T0 + timedelta(minutes=10)), relevant=False)
    _label(store, _stored(store, _story(2), T0 + timedelta(minutes=20)), novelty="repeat")
    assert _check(store, CLOSE - timedelta(minutes=1)) == {}  # window still open
    _check(store, CLOSE + timedelta(minutes=1))
    assert _row(store)["status"] == "rejected"


def test_expired_with_no_story(store):
    _candidate(store)
    _check(store, CLOSE + timedelta(minutes=1))
    row = _row(store)
    assert row["status"] == "expired" and row["confirmed_at"] is None


def test_confirmation_after_window_is_logged_late_and_never_acts(store, caplog):
    _candidate(store)
    _check(store, CLOSE + timedelta(minutes=1))
    late = _stored(store, _story(1), CLOSE + timedelta(hours=2))
    _label(store, late)
    with caplog.at_level("INFO", logger=C.logger.name):
        assert _check(store, CLOSE + timedelta(hours=3)) == {"late confirmation": 1}
    row = _row(store)
    assert row["status"] == "expired"  # never acts
    assert (row["confirming_item_id"], row["confirmed_at"]) == (late.id, _to_text(late_time := CLOSE + timedelta(hours=2)))
    assert late_time > datetime.fromisoformat(row["verify_by_close"])
    assert "confirmed late" in caplog.text


def test_unlabelled_story_confirms_by_symbol_match_only_once_window_closes(store):
    _candidate(store)
    story = _stored(store, _story(1), T0 + timedelta(minutes=10))
    assert _check(store, T0 + timedelta(minutes=30)) == {}  # waits for a label
    _check(store, CLOSE + timedelta(minutes=1))
    row = _row(store)
    assert (row["status"], row["confirming_item_id"], row["match_only"]) == ("confirmed", story.id, 1)


def test_share_from_brian_confirms(store):
    _candidate(store)
    share = _stored(store, _share(("AAPL",)), T0 + timedelta(minutes=5))
    _check(store, T0 + timedelta(minutes=6))
    assert _row(store)["confirming_item_id"] == share.id


# Bars: 30 days of quiet hourly bars (0.2% moves, volume 1000), then the window under test.

def _bars(window_moves=(), window_volume=1000, before_hour_move=0.0):
    hours = pd.date_range(T0 - timedelta(days=30), T0 - timedelta(hours=1), freq="h", tz="UTC")
    steps = np.random.default_rng(0).normal(0, 0.002, len(hours))
    steps[-1] = before_hour_move or steps[-1]
    close = 100 * np.cumprod(1 + steps)
    volume = np.full(len(hours), 1000.0)
    after = pd.date_range(T0, CLOSE - timedelta(hours=1), freq="h", tz="UTC")
    moves = list(window_moves) + [0.0] * (len(after) - len(window_moves))
    after_close = close[-1] * np.cumprod(1 + np.array(moves))
    index = hours.append(after)
    frame = pd.DataFrame({"close": np.concatenate([close, after_close]),
                          "volume": np.concatenate([volume, np.full(len(after), window_volume)])},
                         index=index)
    frame["open"] = frame["high"] = frame["low"] = frame["close"]
    return lambda symbol, raised: frame


def _weighed(store, tone, **bars):
    _candidate(store, tone=tone)
    _check(store, CLOSE + timedelta(minutes=1), _bars(**bars))
    return _row(store)


def test_weight_added_on_move_in_claims_direction(store):
    row = _weighed(store, tone=-0.8, window_moves=(-0.04,))
    assert (row["status"], row["move_weight"], row["late"]) == ("expired", 1, 0)
    assert row["weighed_at"] is not None


def test_weight_added_on_volume_well_above_usual(store):
    row = _weighed(store, tone=None, window_volume=5000)
    assert row["move_weight"] == 1


def test_no_weight_on_move_against_the_claim(store):
    row = _weighed(store, tone=0.8, window_moves=(-0.04,))
    assert (row["move_weight"], row["late"]) == (0, 0)


def test_no_weight_on_small_move(store):
    row = _weighed(store, tone=-0.8, window_moves=(-0.001,))
    assert row["move_weight"] == 0


def test_late_when_same_move_came_in_hour_before_raise(store):
    row = _weighed(store, tone=-0.8, before_hour_move=-0.04)
    assert row["late"] == 1


def test_weighing_waits_for_bars_to_reach_window_end(store):
    _candidate(store, tone=-0.8)
    short = _bars(window_moves=(-0.04,))("AAPL", T0)
    _check(store, CLOSE + timedelta(minutes=1), lambda s, r: short[short.index < T0 + timedelta(hours=2)])
    row = _row(store)
    assert (row["status"], row["weighed_at"]) == ("expired", None)
    _check(store, CLOSE + timedelta(hours=2), lambda s, r: short)
    assert _row(store)["move_weight"] == 1


def test_old_candidates_table_gets_check_columns(tmp_path):
    path = tmp_path / "old.db"
    with NewsStore(path) as s:
        s._conn.execute("ALTER TABLE candidates DROP COLUMN match_only")
        s._conn.execute("ALTER TABLE candidates DROP COLUMN weighed_at")
        s._conn.commit()
    with NewsStore(path) as s:
        cols = {r["name"] for r in s._conn.execute("PRAGMA table_info(candidates)")}
    assert {"match_only", "weighed_at"} <= cols
    assert sqlite3.connect(path).execute(
        "SELECT name FROM sqlite_master WHERE name = 'idx_items_fetched'").fetchone()
