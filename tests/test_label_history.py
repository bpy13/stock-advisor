"""Tests for scripts/label_history.py with a fake batch client: no network, no key."""

import importlib.util
import json
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest

from stock_advisor.news import label as L
from stock_advisor.news.models import NewsItem
from stock_advisor.news.store import NewsStore

_SCRIPTS = Path(__file__).resolve().parent.parent / "scripts"
_SPEC = importlib.util.spec_from_file_location("label_history", _SCRIPTS / "label_history.py")
lh = importlib.util.module_from_spec(_SPEC)
import sys  # noqa: E402

sys.path.insert(0, str(_SCRIPTS))
_SPEC.loader.exec_module(lh)

GOOD = {"relevant": True, "event_type": "results", "novelty": "new", "severity": 2}


class FakeBatches:
    """Stands in for client.messages.batches: answers every request with GOOD, tokens 800/30."""

    def __init__(self, bad=(), status="ended"):
        self.created, self.status, self.bad = [], status, set(bad)

    def create(self, requests):
        self.created.append(requests)
        return SimpleNamespace(id=f"b{len(self.created)}")

    def retrieve(self, batch_id):
        return SimpleNamespace(processing_status=self.status)

    def results(self, batch_id):
        for r in self.created[int(batch_id[1:]) - 1]:
            if r["custom_id"] in self.bad:
                yield SimpleNamespace(custom_id=r["custom_id"],
                                      result=SimpleNamespace(type="errored"))
                continue
            msg = SimpleNamespace(
                stop_reason="end_turn", content=[SimpleNamespace(type="text", text=json.dumps(GOOD))],
                usage=SimpleNamespace(input_tokens=800, output_tokens=30))
            yield SimpleNamespace(custom_id=r["custom_id"],
                                  result=SimpleNamespace(type="succeeded", message=msg))


def _client(**kw):
    return SimpleNamespace(messages=SimpleNamespace(batches=FakeBatches(**kw)))


@pytest.fixture
def store(tmp_path):
    with NewsStore(tmp_path / "news.db") as s:
        s.add_items([NewsItem(id=f"id{n:03d}", source="rss", title=f"Story {n}", url=f"http://x/{n}",
                              published_at=datetime(2026, 11, 1, tzinfo=timezone.utc),
                              symbols=["AAPL"]) for n in range(5)])
        s.set_links([(f"id{n:03d}", ["AAPL"], []) for n in range(5)])
        yield s


def _run(store, client, tmp_path, **kw):
    return lh.run(store, client, state_path=tmp_path / "state.json", poll_s=0, sleep=lambda s: None,
                  **kw)


def test_labels_every_linked_story_at_half_price_and_a_rerun_sends_nothing(store, tmp_path):
    client = _client()
    state = _run(store, client, tmp_path)
    assert state["labelled"] == 5 and state["errors"] == 0
    assert store.get_label("id000", L.PROMPT_VERSION)["status"] == "ok"
    assert state["spent_usd"] == pytest.approx(5 * L.cost_usd(800, 30) * 0.5)
    again = _run(store, client, tmp_path)
    assert len(client.messages.batches.created) == 1 and again["labelled"] == 5


def test_chunks_and_limit_trim_what_is_sent(store, tmp_path):
    client = _client()
    _run(store, client, tmp_path, chunk=2)
    assert [len(c) for c in client.messages.batches.created] == [2, 2, 1]


def test_limit_trims_a_fresh_run(store, tmp_path):
    client = _client()
    state = _run(store, client, tmp_path, limit=lh._est_cost() * 2.5)
    assert state["labelled"] == 2


def test_running_batch_is_waited_on_then_not_resent(store, tmp_path):
    client = _client(status="in_progress")
    _run(store, client, tmp_path, max_wait_s=0)
    assert store.has_label("id000", L.PROMPT_VERSION) is False
    client.messages.batches.status = "ended"
    state = _run(store, client, tmp_path)
    assert len(client.messages.batches.created) == 1 and state["labelled"] == 5


def test_failed_request_is_not_stored_and_is_sent_again_on_rerun(store, tmp_path):
    bad = lh._custom_id("id002")
    client = _client(bad=[bad])
    state = _run(store, client, tmp_path)
    assert state["labelled"] == 4 and state["errors"] == 1
    assert not store.has_label("id002", L.PROMPT_VERSION)
    client.messages.batches.bad = set()
    state = _run(store, client, tmp_path)
    assert len(client.messages.batches.created) == 2
    assert [r["custom_id"] for r in client.messages.batches.created[1]] == [bad]
    assert state["labelled"] == 5
