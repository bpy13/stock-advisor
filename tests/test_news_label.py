"""Tests for the Claude labeller (news/label.py) with a fake client: no network, no key."""

from __future__ import annotations

import json
import logging
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

from stock_advisor.news import label as lab
from stock_advisor.news.models import NewsItem
from stock_advisor.news.store import NewsStore

NOW = datetime(2026, 11, 17, 9, 0, tzinfo=timezone.utc)
GOOD = {"relevant": True, "event_type": "results", "novelty": "new", "severity": 2}
NAMES = {"0700.HK": "Tencent Holdings", "AAPL": "Apple Inc."}


class FakeClient:
    """Stands in for anthropic.Anthropic(): returns queued answers and records each request."""

    def __init__(self, answers, tokens_in=400, tokens_out=30):
        self.answers = list(answers)
        self.requests = []
        self.messages = SimpleNamespace(create=self._create)
        self.tokens = (tokens_in, tokens_out)

    def _create(self, **kwargs):
        self.requests.append(kwargs)
        answer = self.answers.pop(0)
        text = answer if isinstance(answer, str) else json.dumps(answer)
        return SimpleNamespace(
            stop_reason="end_turn",
            content=[SimpleNamespace(type="text", text=text)],
            usage=SimpleNamespace(input_tokens=self.tokens[0], output_tokens=self.tokens[1]),
        )


@pytest.fixture
def store(tmp_path):
    with NewsStore(tmp_path / "news.db") as s:
        yield s


def _item(title="Tencent profit beats forecasts", symbols=("0700.HK",)) -> NewsItem:
    return NewsItem(
        source="yahoo", published_at=NOW, title=title, url=f"https://x/{title}",
        summary="Quarterly profit rose 20%.", symbols=list(symbols),
    )


def _run(store, items, client, **kw):
    return lab.label_items(store, items, NAMES, client=client, now=lambda: NOW, **kw)


def test_one_story_gives_one_label_row_with_tokens_and_cost(store):
    item = _item()
    store.add_items([item])
    run = _run(store, [item], FakeClient([GOOD]))

    row = store.get_label(item.id, lab.PROMPT_VERSION)
    assert row["status"] == "ok"
    assert (row["relevant"], row["event_type"], row["novelty"], row["severity"]) == (
        1, "results", "new", 2
    )
    assert (row["tokens_in"], row["tokens_out"]) == (400, 30)
    # 400 * 0.10 / 1e6 + 30 * 0.50 / 1e6 = 0.000055
    assert row["cost_usd"] == pytest.approx(0.000055)
    assert row["model"] == "claude-haiku-5-5"
    assert run.labelled == 1 and run.cost_usd == pytest.approx(0.000055)


def test_request_uses_structured_output_and_holds_only_the_story(store):
    item = _item()
    client = FakeClient([GOOD])
    _run(store, [item], client)

    request = client.requests[0]
    assert request["model"] == "claude-haiku-5-5"
    assert request["output_config"]["format"]["schema"] == lab.LABEL_SCHEMA
    prompt = request["messages"][0]["content"]
    assert "Tencent profit beats forecasts" in prompt
    assert "Quarterly profit rose 20%." in prompt
    assert "0700.HK: Tencent Holdings" in prompt
    assert "AAPL" not in prompt  # only the linked symbols, not the whole names map


def test_malformed_answer_is_retried_once_then_accepted(store):
    item = _item()
    client = FakeClient(["not json", GOOD])
    run = _run(store, [item], client)

    assert len(client.requests) == 2
    row = store.get_label(item.id, lab.PROMPT_VERSION)
    assert row["status"] == "ok"
    assert row["tokens_in"] == 800  # both requests are paid for and recorded
    assert run.labelled == 1 and run.errors == 0


def test_two_malformed_answers_store_an_error_never_a_guess(store):
    item = _item()
    bad_type = dict(GOOD, event_type="earnings")  # outside the fixed list
    client = FakeClient(["{oops", bad_type])
    run = _run(store, [item], client)

    assert len(client.requests) == 2
    row = store.get_label(item.id, lab.PROMPT_VERSION)
    assert row["status"] == "error"
    assert row["relevant"] is None and row["event_type"] is None and row["severity"] is None
    assert row["cost_usd"] > 0
    assert run.errors == 1 and run.labelled == 0


@pytest.mark.parametrize("answer", [
    dict(GOOD, severity=4),
    dict(GOOD, severity=True),
    dict(GOOD, relevant="yes"),
    dict(GOOD, novelty="old"),
    dict(GOOD, extra=1),
    {k: v for k, v in GOOD.items() if k != "novelty"},
    "[1, 2]",
])
def test_parse_label_rejects_anything_outside_the_schema(answer):
    text = answer if isinstance(answer, str) else json.dumps(answer)
    assert lab.parse_label(text) is None


def test_cut_off_or_refused_answer_counts_as_malformed(store):
    item = _item()
    client = FakeClient([GOOD, GOOD])
    original = client._create

    def refuse_first(**kwargs):
        response = original(**kwargs)
        if len(client.requests) == 1:
            response.stop_reason = "max_tokens"
        return response

    client.messages.create = refuse_first
    run = _run(store, [item], client)
    assert len(client.requests) == 2 and run.labelled == 1


def test_ceiling_stops_every_paid_call_and_logs(store, caplog):
    first, second = _item("A"), _item("B")
    # Spend already at the ceiling this month (an earlier story).
    store.add_label("earlier", lab.PROMPT_VERSION, lab.MODEL, GOOD, 0, 0, 10.0, NOW)
    client = FakeClient([GOOD, GOOD])
    with caplog.at_level(logging.WARNING):
        run = _run(store, [first, second], client, ceiling_usd=10.0)

    assert client.requests == []
    assert run.stopped_at_ceiling and run.labelled == 0
    assert store.get_label(first.id, lab.PROMPT_VERSION) is None
    assert "ceiling" in caplog.text


def test_ceiling_counts_only_the_current_month(store):
    last_month = datetime(2026, 10, 31, 23, 0, tzinfo=timezone.utc)
    store.add_label("old", lab.PROMPT_VERSION, lab.MODEL, GOOD, 0, 0, 10.0, last_month)
    client = FakeClient([GOOD])
    run = _run(store, [_item()], client, ceiling_usd=10.0)
    assert run.labelled == 1


def test_ceiling_reached_mid_run_stops_the_rest(store):
    items = [_item(t) for t in ("A", "B", "C")]
    # Each story costs 1000 * 0.10/1e6 + 0 = US$0.0001; a ceiling of 0.00015 allows two.
    client = FakeClient([GOOD] * 3, tokens_in=1000, tokens_out=0)
    run = _run(store, items, client, ceiling_usd=0.00015)
    assert run.labelled == 2 and run.stopped_at_ceiling
    assert len(client.requests) == 2


def test_ceiling_setting_defaults_to_ten(monkeypatch):
    monkeypatch.setattr(lab, "get_setting", lambda name: "")
    assert lab.monthly_ceiling_usd() == 10.0
    monkeypatch.setattr(lab, "get_setting", lambda name: "2.5")
    assert lab.monthly_ceiling_usd() == 2.5
    monkeypatch.setattr(lab, "get_setting", lambda name: "lots")
    assert lab.monthly_ceiling_usd() == 10.0


def test_story_already_labelled_with_same_version_is_not_sent_again(store):
    item = _item()
    _run(store, [item], FakeClient([GOOD]))
    client = FakeClient([GOOD])
    run = _run(store, [item], client)
    assert client.requests == [] and run.skipped == 1


def test_new_prompt_version_labels_again(store, monkeypatch):
    item = _item()
    _run(store, [item], FakeClient([GOOD]))
    monkeypatch.setattr(lab, "PROMPT_VERSION", "v2")
    client = FakeClient([GOOD])
    run = _run(store, [item], client)
    assert len(client.requests) == 1 and run.labelled == 1


# ---- live labelling in the watcher (Task 7.1) -------------------------------------------------


class _Linker:
    def link(self, title, summary, body):
        found = ["0700.HK"] if "Tencent" in title else []
        return SimpleNamespace(symbols=found, drivers=[])


def _live(store, titles):
    store.add_items([_item(title=t, symbols=()) for t in titles], _Linker())


def test_live_labeller_labels_new_linked_story_and_never_sends_dropped(store):
    _live(store, ["Tencent profit beats", "Local bake sale"])
    client = FakeClient([GOOD])
    run = lab.LiveLabeller(client, NAMES, now=lambda: NOW).run(store)
    assert run.labelled == 1 and len(client.requests) == 1
    assert "Tencent" in client.requests[0]["messages"][0]["content"]
    # a second cycle sends nothing: the story is labelled, the other was dropped
    lab.LiveLabeller(client, NAMES, now=lambda: NOW).run(store)
    assert len(client.requests) == 1


def test_live_labeller_logs_the_ceiling_once_and_stops_sending(store, caplog, monkeypatch):
    monkeypatch.setenv("LABEL_MONTHLY_CEILING_USD", "0.00001")
    _live(store, ["Tencent one", "Tencent two"])
    client = FakeClient([GOOD, GOOD])
    live = lab.LiveLabeller(client, NAMES, now=lambda: NOW)
    with caplog.at_level(logging.INFO):
        live.run(store)  # labels the first story, spends over the ceiling, stops
        live.run(store)
        live.run(store)
    assert len(client.requests) == 1
    assert sum("labelling stopped" in r.message for r in caplog.records) == 1


def test_slow_poll_runs_the_labeller_after_collecting(tmp_path):
    from stock_advisor.news import analysis as A
    from stock_advisor.news_cli import SlowPoller

    path = tmp_path / "news.db"
    with NewsStore(path) as s:
        _live(s, ["Tencent profit beats"])
    client = FakeClient([GOOD])
    labeller = lab.LiveLabeller(client, NAMES, now=lambda: NOW)
    SlowPoller(path, background=False, labeller=labeller).start([SimpleNamespace(name='fake', fetch=lambda *a, **k: [])])
    with A.open_store(path) as s:
        item_id = s._conn.execute("SELECT id FROM items").fetchone()[0]
        assert s.has_label(item_id, lab.PROMPT_VERSION)


def test_live_labeller_selects_by_the_time_a_story_was_stored_not_published(store):
    """A story published long ago but stored now (a backfill, a watcher outage) is labelled."""
    old = NewsItem(source="yahoo", published_at=NOW - timedelta(days=10),
                   title="Tencent profit beats", url="https://x/old", symbols=[])
    store.add_items([old], _Linker())
    client = FakeClient([GOOD])
    run = lab.LiveLabeller(client, NAMES, now=lambda: NOW).run(store)
    assert run.labelled == 1 and len(client.requests) == 1


class _FailingThenGoodClient(FakeClient):
    """Raises on the first story's request, answers the rest."""

    def _create(self, **kwargs):
        if not self.requests:
            self.requests.append(kwargs)
            raise RuntimeError("HTTP 400: bad request")
        return super()._create(**kwargs)


def test_an_api_error_on_one_story_skips_it_and_labels_the_rest(store, caplog):
    first, second = _item(title="Tencent story one"), _item(title="Tencent story two")
    store.add_items([first, second])
    with caplog.at_level(logging.WARNING, logger="stock_advisor.news.label"):
        run = _run(store, [first, second], _FailingThenGoodClient([GOOD]))
    assert (run.errors, run.labelled) == (1, 1)
    assert store.get_label(first.id, lab.PROMPT_VERSION) is None  # tried again next run
    assert store.get_label(second.id, lab.PROMPT_VERSION)["status"] == "ok"
    assert "skipped this run" in caplog.text
