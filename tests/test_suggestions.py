"""The owner's stock shares as bench suggestions (Task R22); the Claude API is faked."""

import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from stock_advisor import ideas_cli, suggestions

ANSWER = {"idea": "A trend line on the index beats holding it.", "signal": "Close above its "
          "200-day average", "market": "S&P 500", "horizon": "1 month",
          "data_needed": "Daily index closes", "testable_now": True,
          "testable_note": "Daily index bars are stored."}


class FakeClient:
    def __init__(self, texts):
        self.texts, self.calls = list(texts), []
        self.messages = SimpleNamespace(create=self._create)

    def _create(self, **kwargs):
        self.calls.append(kwargs)
        return SimpleNamespace(stop_reason="end_turn",
                               usage=SimpleNamespace(input_tokens=1000, output_tokens=200),
                               content=[SimpleNamespace(type="text", text=self.texts.pop(0))])


def _write_inbox(path, *ids):
    rows = [{"id": i, "title": f"Post {i}", "projects": ["stock"], "status": "done",
             "summary": ["A synthetic post."], "topics": [],
             "received_at": f"2026-12-0{i}T08:00:00+00:00"} for i in ids]
    rows.append({"id": 99, "title": "Other", "projects": ["reading"], "status": "done",
                 "summary": [], "received_at": "2026-12-01T08:00:00+00:00"})
    path.write_text("\n".join(json.dumps(r) for r in rows), encoding="utf-8")


def _run(tmp_path, client):
    out = []
    code = ideas_cli.main(["suggest"], client=client, inbox=tmp_path / "items.jsonl",
                          suggestions_path=tmp_path / "suggestions.json", out=out.append)
    assert code == 0
    return out


def test_new_share_adds_one_entry_and_repeat_adds_none(tmp_path):
    _write_inbox(tmp_path / "items.jsonl", 1)
    client = FakeClient([json.dumps(ANSWER)])
    _run(tmp_path, client)
    entries = suggestions.load(tmp_path / "suggestions.json")
    assert [(e.share_id, e.shared_on, e.status) for e in entries] == [(1, "2026-12-01", "new")]
    assert entries[0].signal == ANSWER["signal"] and entries[0].testable_now is True
    assert client.calls[0]["model"] == suggestions.MODEL

    out = _run(tmp_path, FakeClient([]))  # same share again: no call, no entry
    assert len(suggestions.load(tmp_path / "suggestions.json")) == 1
    assert out[-1].startswith("added 0, 1 listed, 1 new")

    _write_inbox(tmp_path / "items.jsonl", 1, 2)  # one more share: one more entry
    _run(tmp_path, FakeClient([json.dumps(ANSWER)]))
    assert [e.share_id for e in suggestions.load(tmp_path / "suggestions.json")] == [1, 2]


def test_existing_entries_keep_their_status(tmp_path):
    _write_inbox(tmp_path / "items.jsonl", 1, 2)
    path = tmp_path / "suggestions.json"
    kept = suggestions.Suggestion(1, "2026-12-01", "x", "x", "x", "x", "x", False, "x",
                                  status="tested", status_note="ledger 7")
    suggestions.save([kept], path)
    _run(tmp_path, FakeClient([json.dumps(ANSWER)]))
    entries = suggestions.load(path)
    assert (entries[0].status, entries[0].status_note) == ("tested", "ledger 7")
    assert entries[1].status == "new"


def test_unusable_answer_is_left_for_the_next_run(tmp_path):
    _write_inbox(tmp_path / "items.jsonl", 1)
    out = _run(tmp_path, FakeClient(["not json"]))
    assert not (tmp_path / "suggestions.json").exists()
    assert out[-1].startswith("added 0, 0 listed")


def test_unknown_status_is_refused(tmp_path):
    bad = suggestions.Suggestion(1, "2026-12-01", "x", "x", "x", "x", "x", False, "x",
                                 status="done")
    with pytest.raises(ValueError):
        suggestions.save([bad], tmp_path / "s.json")


def test_tracked_list_is_well_formed():
    """The committed list loads, has one entry per share, and uses known statuses only."""
    path = Path(suggestions.LIST_PATH)
    entries = suggestions.load(path)
    ids = [e.share_id for e in entries]
    assert ids == sorted(set(ids))
    assert all(e.status in suggestions.STATUSES for e in entries)
    assert all("http" not in json.dumps(e.__dict__) for e in entries)
