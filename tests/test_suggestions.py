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


# ---- share intake (requests Task R31) ----------------------------------------------------------

SHARE = {"id": 40, "project": "stock", "event": "research-inbox share 40 for stock: A trend post",
         "title": "A trend post", "summary": "Someone says buying above the 200-day line works.",
         "kind": "idea", "items": [], "tags": ["stock"], "received": "2026-12-10T03:30:00+08:00",
         "url": "https://example.com/post/abc", "creator": "Some Creator"}


def _git(*args, cwd):
    import subprocess
    r = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    return r.stdout


def _origin_and_clone(tmp_path):
    """A bare origin with docs/suggestions.json on main, and a clone of it (the project folder)."""
    seed, origin, clone = tmp_path / "seed", tmp_path / "origin.git", tmp_path / "clone"
    (seed / "docs").mkdir(parents=True)
    suggestions.save([], seed / "docs" / "suggestions.json")
    _git("init", "-q", "-b", "main", str(seed), cwd=tmp_path)
    for args in (("config", "user.name", "t"), ("config", "user.email", "t@t"),
                 ("add", "."), ("commit", "-q", "-m", "seed")):
        _git(*args, cwd=seed)
    _git("clone", "-q", "--bare", str(seed), str(origin), cwd=tmp_path)
    _git("clone", "-q", str(origin), str(clone), cwd=tmp_path)
    for args in (("config", "user.name", "t"), ("config", "user.email", "t@t"),
                 ("config", "core.hooksPath", str(tmp_path / "no-hooks"))):
        _git(*args, cwd=clone)
    return origin, clone


def _intake(tmp_path, clone, client):
    share = tmp_path / "40-stock.json"
    share.write_text(json.dumps(SHARE), encoding="utf-8")
    out = []
    code = ideas_cli.main(["intake", "--share-file", str(share)], client=client, out=out.append,
                          repo=clone)
    return code, out


def test_intake_pushes_one_entry_in_our_own_wording_and_skips_a_repeat(tmp_path):
    origin, clone = _origin_and_clone(tmp_path)
    client = FakeClient([json.dumps(ANSWER)])
    code, out = _intake(tmp_path, clone, client)
    assert code == 0, out
    text = _git("show", "main:docs/suggestions.json", cwd=origin)
    entries = json.loads(text)
    assert [(e["share_id"], e["shared_on"], e["status"]) for e in entries] == [
        (40, "2026-12-10", "new")]
    assert entries[0]["idea"] == ANSWER["idea"]
    for leak in ("example.com", "http", "Some Creator", SHARE["summary"]):
        assert leak not in text
    prompt = client.calls[0]["messages"][0]["content"]
    assert "example.com" not in prompt and "Some Creator" not in prompt
    assert _git("status", "--porcelain", cwd=clone) == ""  # the project folder is not touched
    assert "stock-share-intake" not in _git("worktree", "list", cwd=clone)

    code, out = _intake(tmp_path, clone, FakeClient([]))  # same share again: no call, no commit
    assert code == 0 and out[-1] == "share 40 already in suggestions.json"
    assert _git("rev-list", "--count", "main", cwd=origin).strip() == "2"


def test_intake_unusable_answer_fails_and_pushes_nothing(tmp_path):
    origin, clone = _origin_and_clone(tmp_path)
    code, _ = _intake(tmp_path, clone, FakeClient(["not json"]))
    assert code == 1
    assert _git("rev-list", "--count", "main", cwd=origin).strip() == "1"


def test_intake_refuses_another_projects_share(tmp_path):
    share = tmp_path / "40-reading.json"
    share.write_text(json.dumps({**SHARE, "project": "reading-companion"}), encoding="utf-8")
    code = ideas_cli.main(["intake", "--share-file", str(share)], client=FakeClient([]),
                          out=lambda _: None, repo=tmp_path)
    assert code == 2