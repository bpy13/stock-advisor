"""Shared-idea pipeline (Task R7): draft, approve, backtest, Telegram; API and Telegram faked."""

import json
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

from stock_advisor import ideas, ideas_cli, rule_backtest

RULE = {"name": "200-day line", "instrument": "^GSPC", "kind": "price_vs_ma", "average": "sma",
        "window": 200, "fast": 0, "slow": 0, "entry": "Buy when the close is above the line.",
        "exit": "Sell when it closes below.", "timeframe": "daily"}


def _line(item_id, title, projects=("stock",), status="done"):
    return {"id": item_id, "title": title, "projects": list(projects), "status": status,
            "summary": ["A synthetic post."], "topics": ["timing"], "received_at": "2026-11-29T00:00:00+00:00"}


class FakeClient:
    """Answers each request with the next canned JSON text and records the requests."""

    def __init__(self, answers):
        self.answers, self.calls = list(answers), []
        self.beta = SimpleNamespace(messages=SimpleNamespace(create=self._create))

    def _create(self, **kwargs):
        self.calls.append(kwargs)
        text = self.answers.pop(0)
        return SimpleNamespace(stop_reason="end_turn",
                               usage=SimpleNamespace(input_tokens=1000, output_tokens=500),
                               content=[SimpleNamespace(type="text", text=text)])


class FakePost:
    def __init__(self):
        self.calls = []

    def __call__(self, url, **kwargs):
        self.calls.append((url.rsplit("/", 1)[-1], kwargs))
        return SimpleNamespace(status_code=200, json=lambda: {"ok": True})


def _close(days=600):
    # Up for a year, down for half a year, up again: the 200-day rule steps out of the fall.
    t = np.arange(days)
    daily = np.where((t >= 300) & (t < 450), 0.998, 1.001)
    return pd.Series(100 * np.cumprod(daily), index=pd.bdate_range("2020-01-01", periods=days))


@pytest.fixture
def inbox(tmp_path):
    path = tmp_path / "items.jsonl"
    lines = [_line(1, "not for stock", projects=("reading",)), _line(20, "Screen-line rule"),
             _line(22, "Review sentiment"), _line(23, "still summarising", status="queued")]
    path.write_text("\n".join(json.dumps(x) for x in lines) + "\n", encoding="utf-8")
    return path


@pytest.fixture
def telegram_on(monkeypatch):
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "fake-token")
    monkeypatch.setenv("TELEGRAM_CHAT_ID", "42")


def test_fake_item_runs_through_draft_approve_and_backtest(tmp_path, inbox, telegram_on):
    folder = tmp_path / "ideas"
    client = FakeClient([
        json.dumps({"testable": True, "reason": "Read as the 200-day average.", "rules": [RULE]}),
        json.dumps({"testable": False, "reason": "Needs review data, not prices.", "rules": []}),
    ])
    post, printed = FakePost(), []

    assert ideas_cli.main(["draft"], client=client, post=post, folder=folder, inbox=inbox,
                          out=printed.append) == 0
    assert len(client.calls) == 2  # items 20 and 22 only: item 1 is not `stock`, 23 not ready
    assert client.calls[0]["model"] == ideas.MODEL
    assert "Screen-line rule" in client.calls[0]["messages"][0]["content"]
    state = ideas.load_state(folder)
    assert state[20].status == "drafted" and state[22].status == "not_testable"
    assert state[20].cost_usd == pytest.approx(1000 * 2 / 1e6 + 500 * 10 / 1e6)
    sent = [kw["json"]["text"] for method, kw in post.calls if method == "sendMessage"]
    assert "approve 20 --rule 1" in sent[0]
    assert sent[1].startswith("Idea 22 (Review sentiment): not testable: Needs review data")

    # A second run drafts nothing and sends nothing.
    assert ideas_cli.main(["draft"], client=client, post=post, folder=folder, inbox=inbox,
                          out=printed.append) == 0
    assert len(client.calls) == 2 and len(post.calls) == 2

    assert ideas_cli.main(["approve", "20", "--rule", "1"], post=post, folder=folder,
                          loader=lambda symbol: _close(), out=printed.append) == 0
    idea = ideas.load_state(folder)[20]
    assert idea.status == "tested" and idea.sent == ["draft", "verdict"]
    assert idea.verdict.startswith("200-day line on ^GSPC: ")
    assert (folder / "idea-20-rule-1.png").stat().st_size > 1000
    method, kw = post.calls[-1]
    assert method == "sendPhoto" and kw["data"]["chat_id"] == "42"
    assert kw["files"]["photo"][1][:4] == b"\x89PNG"


def test_not_testable_idea_cannot_be_approved(tmp_path, inbox):
    folder = tmp_path / "ideas"
    client = FakeClient([json.dumps({"testable": False, "reason": "No rule.", "rules": []})])
    printed = []
    ideas_cli.main(["draft", "--items", "22", "--no-send"], client=client, folder=folder,
                   inbox=inbox, out=printed.append)
    assert ideas_cli.main(["approve", "22", "--no-send"], folder=folder,
                          out=printed.append) == 1
    assert printed[-1] == "idea 22 has no testable draft"


@pytest.mark.parametrize("answer", [
    "not json",
    json.dumps({"testable": True, "reason": "x", "rules": []}),
    json.dumps({"testable": True, "reason": "x", "rules": [dict(RULE, window=1)]}),
    json.dumps({"testable": True, "reason": "x",
                "rules": [dict(RULE, kind="ma_cross", fast=50, slow=20)]}),
])
def test_bad_answers_are_errors_not_guesses(answer):
    assert ideas.parse_draft(answer) is None


def test_crossover_rule_hand_result():
    close = pd.Series([10.0, 11, 12, 10, 8, 9, 12], index=pd.bdate_range("2020-01-01", periods=7))
    # 1-day "average" is the close; 2-day average as in the 200-day test: in on days 1, 2, 5, 6.
    res = rule_backtest.backtest_cross(close, fast=1, slow=2, cost=0.0)
    assert list(res["pos"]) == [1, 1, 0, 0, 1, 1]
    assert res["rule"].iloc[-1] == pytest.approx(12 / 11 * 10 / 12 * 12 / 9)
