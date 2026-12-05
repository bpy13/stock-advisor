"""Triggered web search (Task 3.6) with a fake client: no network, no key, no paid call."""

from __future__ import annotations

import json
import logging
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

from stock_advisor import search_cli
from stock_advisor.news import candidates as C
from stock_advisor.news import search as S
from stock_advisor.news.label import PROMPT_VERSION
from stock_advisor.news.models import NewsItem
from stock_advisor.news.store import NewsStore

WATCHLIST = {"AAPL": "US", "0700.HK": "HK"}
NAMES = {"AAPL": "Apple Inc.", "0700.HK": "Tencent Holdings"}
CLAIM = "CLAIM: Apple said its CFO will retire, Business Wire 14:02 UTC."


def _response(text=CLAIM, cited=("https://www.businesswire.com/a",), found=("https://x.test/1",),
              tokens_in=40_000, tokens_out=500, searches=2, stop="end_turn"):
    citations = [SimpleNamespace(type="web_search_result_location", url=u) for u in cited]
    return SimpleNamespace(
        stop_reason=stop,
        content=[
            SimpleNamespace(type="server_tool_use", name="web_search", input={"query": "q"}),
            SimpleNamespace(type="web_search_tool_result",
                            content=[SimpleNamespace(type="web_search_result", url=u) for u in found]),
            SimpleNamespace(type="text", text=text, citations=citations),
        ],
        usage=SimpleNamespace(input_tokens=tokens_in, output_tokens=tokens_out,
                              cache_creation_input_tokens=0, cache_read_input_tokens=0,
                              server_tool_use=SimpleNamespace(web_search_requests=searches)),
    )


class FakeClient:
    def __init__(self, *responses):
        self.responses = list(responses)
        self.requests = []
        self.messages = SimpleNamespace(create=self._create)

    def _create(self, **kwargs):
        self.requests.append(kwargs)
        return self.responses.pop(0) if self.responses else _response()


@pytest.fixture
def store(tmp_path):
    with NewsStore(tmp_path / "news.db") as s:
        yield s


def _now():
    return datetime.now(timezone.utc)


def _filing_candidate(store):
    item = NewsItem(source="edgar", published_at=_now(), title="Apple Inc. 8-K",
                    url="https://www.sec.gov/0000320193-26-000079-index.htm", symbols=["AAPL"],
                    event_items=["5.02"])
    store.add_items([item])
    store.add_candidates(C.candidates_for(item, _now(), WATCHLIST))
    return item


def _story(store, n=1, source="yahoo", severity=3, relevant=True, symbols=("AAPL",)):
    item = NewsItem(source=source, published_at=_now(), title=f"Apple story {n}",
                    url=f"https://x.test/story{n}", symbols=list(symbols))
    store.add_items([item])
    store.add_label(item.id, PROMPT_VERSION, "haiku",
                    {"relevant": relevant, "event_type": "management", "novelty": "new",
                     "severity": severity}, 1, 1, 0.0, _now())
    return item


def _search(store, client, **kw):
    kw.setdefault("ceiling_usd", 10.0)
    return S.search_triggers(store, client, NAMES, WATCHLIST, _now() - S.LOOKBACK, **kw)


def test_filing_triggers_one_search_with_hkex_blocked_and_raises_a_search_candidate(store):
    item = _filing_candidate(store)
    client = FakeClient()
    run = _search(store, client)
    assert (run.calls, run.claims) == (1, 1)
    (request,) = client.requests
    assert request["model"] == "claude-haiku-5-5"
    (tool,) = request["tools"]
    assert tool["name"] == "web_search" and tool["max_uses"] <= 3
    assert set(tool["blocked_domains"]) == {"hkexnews.hk", "hkex.com.hk"}
    assert "Apple Inc. (AAPL)" in request["messages"][0]["content"]
    (logged,) = store.query_searches()
    assert logged["trigger"] == "filing" and logged["status"] == "claim"
    cand = [c for c in store.query_candidates() if c["kind"] == "search"][0]
    assert cand["raised_at"] == logged["asked_at"]  # the tool's own clock, not a page time
    assert cand["page_time"] is None and cand["item_id"] == item.id
    assert json.loads(cand["links"]) == ["https://www.businesswire.com/a"]
    assert cand["claim"].startswith("Apple said its CFO will retire")
    assert logged["candidate_id"] == cand["id"] and cand["never_alerts"] == 0


def test_every_call_logs_tokens_searches_and_cost(store):
    _filing_candidate(store)
    run = _search(store, FakeClient(_response(tokens_in=40_000, tokens_out=500, searches=2)))
    (logged,) = store.query_searches()
    expected = 40_000 * 0.10 / 1e6 + 500 * 0.50 / 1e6 + 2 * 0.01
    assert (logged["tokens_in"], logged["tokens_out"], logged["searches"]) == (40_000, 500, 2)
    assert logged["cost_usd"] == pytest.approx(expected) == pytest.approx(run.cost_usd)
    month = S.month_of(_now())
    assert store.search_month(month) == (pytest.approx(expected), 1, 2)


def test_long_prompt_is_priced_at_the_long_rate():
    assert S.cost_usd(200_000, 1000, 0) == pytest.approx(0.2 * 0.50 + 0.001 * 2.50)


def test_a_trigger_is_searched_once(store):
    _filing_candidate(store)
    client = FakeClient()
    _search(store, client)
    assert _search(store, client).calls == 0 and len(client.requests) == 1


def test_nothing_found_logs_the_cost_and_raises_no_candidate(store):
    _filing_candidate(store)
    _search(store, FakeClient(_response(text="NOTHING", cited=())))
    (logged,) = store.query_searches()
    assert logged["status"] == "nothing" and logged["cost_usd"] > 0
    assert all(c["kind"] != "search" for c in store.query_candidates())


def test_severity_3_story_triggers_but_severity_2_and_unlabelled_stories_do_not(store):
    severe = _story(store, 1, severity=3)
    _story(store, 2, severity=2)
    _story(store, 3, severity=3, relevant=False)
    store.add_items([NewsItem(source="yahoo", published_at=_now(), title="Apple unlabelled",
                              url="https://x.test/u", symbols=["AAPL"])])
    client = FakeClient()
    assert _search(store, client).calls == 1
    (logged,) = store.query_searches()
    assert (logged["trigger"], logged["item_id"]) == ("severe_story", severe.id)


def test_a_backfilled_old_severe_story_is_not_live_and_does_not_trigger(store):
    old = NewsItem(source="guardian", published_at=_now() - timedelta(days=30),
                   title="Apple old story", url="https://x.test/old", symbols=["AAPL"])
    store.add_items([old])  # stored now, published a month ago
    store.add_label(old.id, PROMPT_VERSION, "haiku", {"relevant": True, "event_type": "legal",
                    "novelty": "new", "severity": 3}, 1, 1, 0.0, _now())
    assert _search(store, FakeClient()).calls == 0


def test_a_share_triggers_through_its_candidate_but_never_as_a_severe_story(store):
    share = NewsItem(source="research_inbox", published_at=_now(), title="Nvidia supplier note",
                     url="https://share.test/1", symbols=["NVDA"])
    store.add_items([share])
    store.add_candidates(C.candidates_for(share, _now(), WATCHLIST))
    store.add_label(share.id, PROMPT_VERSION, "haiku", {"relevant": True, "event_type": "product",
                    "novelty": "new", "severity": 3}, 1, 1, 0.0, _now())
    _search(store, FakeClient())
    (logged,) = store.query_searches()
    assert logged["trigger"] == "share" and logged["symbol"] == "NVDA"  # any stock for a share
    cand = [c for c in store.query_candidates() if c["kind"] == "search"][0]
    assert cand["never_alerts"] == 1


def test_no_live_information_means_no_call(store):
    """Stored prices, plain stories and search candidates never trigger: no sweep, no move."""
    store.add_items([NewsItem(source="yahoo", published_at=_now(), title="Apple shares jump 6%",
                              url="https://x.test/move", symbols=["AAPL"])])
    store.add_candidates([{**C.candidates_for(_filing_like(), _now(), WATCHLIST)[0],
                           "kind": "search", "evidence": "search:99"}])
    client = FakeClient()
    assert _search(store, client).calls == 0 and client.requests == []


def _filing_like():
    return NewsItem(source="edgar", published_at=_now(), title="8-K", url="https://sec.test/x",
                    symbols=["AAPL"], event_items=["8.01"])


def test_old_triggers_outside_the_lookback_are_not_searched(store):
    item = NewsItem(source="edgar", published_at=_now(), title="Apple Inc. 8-K",
                    url="https://sec.test/old", symbols=["AAPL"], event_items=["5.02"])
    store.add_items([item])
    store.add_candidates(C.candidates_for(item, _now() - timedelta(hours=3), WATCHLIST))
    assert _search(store, FakeClient()).calls == 0


def test_the_ceiling_refuses_once_the_month_cost_reaches_it(store):
    _filing_candidate(store)
    store.add_search({"item_id": "earlier", "symbol": "AAPL", "trigger": "filing",
                      "asked_at": _now(), "model": S.MODEL, "question": "q", "status": "nothing",
                      "links": "[]", "tokens_in": 0, "tokens_out": 0, "searches": 0,
                      "cost_usd": 10.0})
    client = FakeClient()
    run = _search(store, client, ceiling_usd=10.0)
    assert run.stopped_at_ceiling and run.calls == 0 and client.requests == []


def test_last_months_cost_does_not_count_toward_the_ceiling(store):
    _filing_candidate(store)
    store.add_search({"item_id": "old", "symbol": "AAPL", "trigger": "filing",
                      "asked_at": _now() - timedelta(days=40), "model": S.MODEL, "question": "q",
                      "status": "nothing", "links": "[]", "tokens_in": 0, "tokens_out": 0,
                      "searches": 0, "cost_usd": 10.0})
    assert _search(store, FakeClient(), ceiling_usd=10.0).calls == 1


def test_ceiling_comes_from_config_and_zero_turns_search_off(monkeypatch, store, caplog):
    monkeypatch.setenv("SEARCH_MONTHLY_CEILING_USD", "0")
    assert S.monthly_ceiling_usd() == 0
    _filing_candidate(store)
    client = FakeClient()
    live = S.LiveSearcher(client, NAMES, WATCHLIST)
    with caplog.at_level(logging.WARNING, logger=S.log.name):
        live.run(store)
        live.run(store)
    assert client.requests == []
    assert sum("web search stopped" in r.message for r in caplog.records) == 1
    monkeypatch.setenv("SEARCH_MONTHLY_CEILING_USD", "")
    assert S.monthly_ceiling_usd() == 10.0


def test_live_searcher_without_a_client_turns_itself_off(store, caplog):
    _filing_candidate(store)
    live = S.LiveSearcher(names=NAMES, watchlist=WATCHLIST)  # conftest: make_client raises
    with caplog.at_level(logging.WARNING, logger=S.log.name):
        live.run(store)
    assert live.disabled and "web search is off" in caplog.text
    assert store.query_searches() == []


def test_a_cut_off_answer_is_an_error_with_its_cost_logged(store):
    _filing_candidate(store)
    run = _search(store, FakeClient(_response(stop="pause_turn")))
    (logged,) = store.query_searches()
    assert logged["status"] == "error" and logged["cost_usd"] > 0 and run.errors == 1


def test_status_command_prints_the_month_cost_against_the_ceiling(store, tmp_path, monkeypatch):
    monkeypatch.setenv("SEARCH_MONTHLY_CEILING_USD", "10")
    store.add_search({"item_id": "a", "symbol": "AAPL", "trigger": "filing", "asked_at": _now(),
                      "model": S.MODEL, "question": "q", "status": "nothing", "links": "[]",
                      "tokens_in": 1, "tokens_out": 1, "searches": 1, "cost_usd": 0.0321})
    lines = []
    assert search_cli.main(["status", "--db", str(tmp_path / "news.db")], out=lines.append) == 0
    assert f"web search {S.month_of(_now())}: US$0.0321 of the US$10.00 ceiling" in lines[-1]
    assert "(1 calls, 1 searches)" in lines[-1]


def test_slow_poll_runs_the_searcher_after_collecting(tmp_path):
    from stock_advisor.news_cli import SlowPoller

    ran = []
    searcher = SimpleNamespace(run=lambda store: ran.append(store.path))
    SlowPoller(tmp_path / "news.db", background=False, searcher=searcher).start(
        [SimpleNamespace(name="fake", fetch=lambda *a, **k: [])])
    assert ran == [tmp_path / "news.db"]
