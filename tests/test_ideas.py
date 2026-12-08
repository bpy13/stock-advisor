"""Shared-idea pipeline (Tasks R7, R7a): draft, approve, test, Telegram; API and Telegram faked."""

import json
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

from stock_advisor import ideas, ideas_cli, review_tone, rule_backtest, signal_vote

BLANK = {"name": "", "claim": "", "data": "", "test": "", "baseline": "", "kind": "price_rule",
         "module": "", "cost_usd": 0, "rule": "none", "instrument": "", "average": "sma",
         "window": 0, "fast": 0, "slow": 0, "entry": "", "exit": "", "instruments": [],
         "brands": []}
PRICE_PLAN = dict(BLANK, name="200-day line", claim="Holding above the line beats holding.",
                  data="Daily S&P 500 closes", test="Backtest, both halves",
                  baseline="Buy-and-hold", module="rule_backtest", rule="price_vs_ma",
                  instrument="^GSPC", window=200, entry="Buy above the line.",
                  exit="Sell below it.")
VOTE_PLAN = dict(BLANK, name="Three layers", kind="signal_vote", module="signal_vote",
                 claim="A layered setup beats one bot.", instruments=["SPY", "QQQ"])
BRANDS = [{"name": f"Brand{k}", "ticker": f"BR{k}", "stores": [f"Brand{k}"],
           "category": "Clothing_Shoes_and_Jewelry"} for k in range(6)]
TONE_PLAN = dict(BLANK, name="Review tone leads sales", kind="review_tone", module="review_tone",
                 claim="Falling review tone comes before falling sales and returns.",
                 data="Amazon Reviews 2023, SEC EDGAR revenue, Yahoo prices",
                 test="Lead-lag rank correlation, both halves",
                 baseline="Last quarter's return", brands=BRANDS)


def _line(item_id, title, projects=("stock",), status="done"):
    return {"id": item_id, "title": title, "projects": list(projects), "status": status,
            "summary": ["A synthetic post."], "topics": ["timing"],
            "received_at": "2026-11-29T00:00:00+00:00"}


def _answer(*plans, reason="Read literally."):
    return json.dumps({"reason": reason, "plans": list(plans)})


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

    def transport(self, method, params):  # the tg_bot transport shape: messages arrive here
        self.calls.append((method, {"json": params}))
        return {"ok": True}


def _close(days=600, seed=None):
    # Up for a year, down for half a year, up again: the 200-day rule steps out of the fall.
    t = np.arange(days)
    daily = np.where((t % 600 >= 300) & (t % 600 < 450), 0.998, 1.001)
    if seed is not None:
        daily = daily * (1 + np.random.default_rng(seed).normal(0, 0.005, days))
    return pd.Series(100 * np.cumprod(daily), index=pd.bdate_range("2010-01-01", periods=days))


def _synthetic_reviews(seed=1):
    """Fake data for six brands, 2014-2022, where a tone change leads next quarter's sales
    growth and return: the shape idea 22 claims, so the test must find it."""
    rng = np.random.default_rng(seed)
    quarters = pd.period_range("2014Q1", "2022Q4", freq="Q")
    tone_rows, revenue, closes = [], {}, {}
    days = pd.bdate_range("2014-01-01", "2023-06-30")
    spy = pd.Series(100 * np.cumprod(1 + rng.normal(0.0003, 0.01, len(days))), index=days)
    for b in BRANDS:
        level = 0.4 + np.cumsum(rng.normal(0, 0.05, len(quarters)))
        change = level - pd.Series(level).shift(1).rolling(4, min_periods=3).mean().to_numpy()
        change = np.nan_to_num(change)
        for q, lv in zip(quarters, level):
            for m in range(3):
                month = (q.asfreq("M", "s") + m).strftime("%Y-%m")
                tone_rows.append({"brand": b["name"], "month": month, "n": 40,
                                  "star_tone": lv, "text_tone": lv})
        growth = 0.05 + np.concatenate([[0], change[:-1]]) * 0.5 + rng.normal(0, 0.005, len(quarters))
        rev = [100.0] * 4
        for g in growth[4:]:
            rev.append(rev[-4] * (1 + g))
        ends = [q.to_timestamp(how="end").normalize() for q in quarters]
        revenue[b["ticker"]] = pd.Series(rev, index=pd.DatetimeIndex(ends))
        q_ret = 0.02 + np.concatenate([[0], change[:-1]]) * 0.5 + rng.normal(0, 0.01, len(quarters))
        day_q = days.to_period("Q")
        per_q = pd.Series(q_ret, index=quarters).reindex(day_q, fill_value=0.0).to_numpy()
        count = pd.Series(1, index=day_q).groupby(level=0).transform("size").to_numpy()
        daily = pd.Series((1 + per_q) ** (1 / count) - 1, index=days)
        closes[b["ticker"]] = spy * (1 + daily).cumprod()
    closes["SPY"] = spy
    tone = pd.DataFrame(tone_rows)
    return {"tone_loader": lambda brands: tone,
            "revenue_loader": lambda ticker: revenue[ticker],
            "price_loader": lambda tickers: pd.DataFrame({t: closes[t] for t in tickers})}


@pytest.fixture
def inbox(tmp_path):
    path = tmp_path / "items.jsonl"
    lines = [_line(1, "not for stock", projects=("reading",)), _line(20, "Three-layer bot"),
             _line(22, "Review sentiment"), _line(23, "still summarising", status="queued")]
    path.write_text("\n".join(json.dumps(x) for x in lines) + "\n", encoding="utf-8")
    return path


@pytest.fixture
def telegram_on(monkeypatch):
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "fake-token")
    monkeypatch.setenv("TELEGRAM_CHAT_ID", "42")


def test_idea_needing_a_new_data_kind_runs_draft_approve_queue_and_test(tmp_path, inbox,
                                                                         telegram_on):
    folder, post, printed, queued = tmp_path / "ideas", FakePost(), [], []
    client = FakeClient([_answer(VOTE_PLAN), _answer(TONE_PLAN)])

    assert ideas_cli.main(["draft"], client=client, post=post, transport=post.transport, folder=folder, inbox=inbox,
                          out=printed.append) == 0
    assert len(client.calls) == 2  # items 20 and 22 only: item 1 is not `stock`, 23 not ready
    assert client.calls[0]["model"] == ideas.MODEL
    state = ideas.load_state(folder)
    assert state[20].status == state[22].status == "drafted"
    assert state[22].cost_usd == pytest.approx(1000 * 2 / 1e6 + 500 * 10 / 1e6)
    sent = [kw["json"]["text"] for method, kw in post.calls if method == "sendMessage"]
    assert "approve 22 --plan 1" in sent[1] and "Brand0 (BR0)" in sent[1]
    assert "queue job" in sent[1]
    assert f"Test: {ideas.KIND_TESTS['review_tone'][0]}" in sent[1]  # the module's test, not the model's

    def enqueue(script, label):
        queued.append((script, label))
        return "jobq: job 901 queued in lane cpu, 4 threads (x). Check: jobq.ps1 status"

    # Approval queues the heavy test instead of running it; the job script calls `run`.
    assert ideas_cli.main(["approve", "22", "--plan", "1"], post=post, transport=post.transport, folder=folder,
                          enqueue=enqueue, out=printed.append) == 0
    assert ideas.load_state(folder)[22].status == "queued"
    assert ideas.load_state(folder)[22].job == "901"
    assert "ideas_cli run 22 --plan 1" in queued[0][0].read_text(encoding="utf-8")
    assert queued[0][1].startswith("stock idea 22 ")

    # The queue job: loads the three kinds of data (faked), tests, sends picture and verdict.
    assert ideas_cli.main(["run", "22", "--plan", "1"], post=post, transport=post.transport, folder=folder,
                          review_loaders=_synthetic_reviews(), out=printed.append) == 0
    idea = ideas.load_state(folder)[22]
    assert idea.status == "tested" and idea.sent == ["draft", "verdict"]
    assert idea.verdict.startswith("Review tone led sales (2 of 2 halves)")
    assert "data stops 2023-09" in idea.verdict
    assert (folder / "idea-22-plan-1.png").stat().st_size > 1000
    assert [m for m, _ in post.calls[-2:]] == ["sendPhoto", "sendMessage"]


def test_layered_setup_runs_at_once_with_the_llm_note(tmp_path, inbox):
    folder, printed = tmp_path / "ideas", []
    client = FakeClient([_answer(VOTE_PLAN)])
    ideas_cli.main(["draft", "--items", "20", "--no-send"], client=client, folder=folder,
                   inbox=inbox, out=printed.append)
    assert ideas_cli.main(["approve", "20", "--no-send"], folder=folder,
                          loader=lambda s: _close(3000, seed=len(s)), out=printed.append) == 0
    idea = ideas.load_state(folder)[20]
    assert idea.status == "tested" and idea.verdict.startswith("Layered setup")
    assert "proxy without the LLM" in idea.verdict and "A real-LLM test needs" in idea.verdict
    assert (folder / "idea-20-plan-1.png").exists()


def test_price_rule_still_runs(tmp_path, inbox):
    folder, printed = tmp_path / "ideas", []
    ideas_cli.main(["draft", "--items", "20", "--no-send"], client=FakeClient([_answer(PRICE_PLAN)]),
                   folder=folder, inbox=inbox, out=printed.append)
    assert ideas_cli.main(["approve", "20", "--rule", "1", "--no-send"], folder=folder,
                          loader=lambda s: _close(), out=printed.append) == 0
    assert ideas.load_state(folder)[20].verdict.startswith("200-day line on ^GSPC: ")


def test_paid_idea_goes_to_the_inbox_and_cannot_run(tmp_path, inbox):
    folder, printed = tmp_path / "ideas", []
    doc = tmp_path / "inbox.md"
    doc.write_text("# Inbox\n\n## Open\n\n## Answered\n\nold answer\n", encoding="utf-8")
    # The model priced a runnable test above the US$5 ceiling: it becomes a question for the owner.
    answer = _answer(dict(VOTE_PLAN, cost_usd=40.0, data="An LLM call per day"))
    ideas_cli.main(["draft", "--items", "20", "--no-send"], client=FakeClient([answer]),
                   folder=folder, inbox=inbox, out=printed.append, inbox_doc=doc)
    assert ideas.load_state(folder)[20].status == "needs_paid"
    text = doc.read_text(encoding="utf-8")
    assert text.index("**May the idea tester spend about US$40.00") < text.index("## Answered")
    assert "**Default:**" in text and text.endswith("old answer\n")
    assert ideas_cli.main(["approve", "20", "--no-send"], folder=folder, out=printed.append) == 1
    assert printed[-1] == "idea 20 has no runnable test plan"


def test_needs_module_says_what_to_build(tmp_path, inbox):
    folder, printed = tmp_path / "ideas", []
    plan = dict(BLANK, name="Options flow", kind="needs_module", module="a loader for X")
    ideas_cli.main(["draft", "--items", "20", "--no-send"], client=FakeClient([_answer(plan)]),
                   folder=folder, inbox=inbox, out=printed.append)
    idea = ideas.load_state(folder)[20]
    assert idea.status == "needs_module"
    assert "Not built yet: a loader for X" in ideas.draft_message(idea)


def test_redo_replaces_an_old_not_testable_draft(tmp_path, inbox):
    folder = tmp_path / "ideas"
    folder.mkdir()
    old = {"22": {"item_id": 22, "title": "Review sentiment", "status": "not_testable",
                  "reason": "needs reviews", "rules": [], "tokens_in": 1, "tokens_out": 1,
                  "cost_usd": 0.003, "drafted_at": "", "approved_rule": None, "verdict": "",
                  "picture": "", "sent": ["draft"]}}
    (folder / "ideas.json").write_text(json.dumps(old), encoding="utf-8")
    printed, client = [], FakeClient([_answer(TONE_PLAN)])
    assert ideas_cli.main(["draft", "--no-send"], client=client, folder=folder, inbox=inbox,
                          out=printed.append) == 0
    assert len(client.calls) == 1  # only item 20 is new; 22 stays without --redo
    client = FakeClient([_answer(TONE_PLAN)])
    ideas_cli.main(["draft", "--items", "22", "--redo", "--no-send"], client=client,
                   folder=folder, inbox=inbox, out=printed.append)
    idea = ideas.load_state(folder)[22]
    assert idea.status == "drafted" and idea.cost_usd == pytest.approx(0.003 + 0.007)


def test_the_prompt_and_schema_leave_no_not_testable_outcome():
    assert "testable" not in ideas.DRAFT_SCHEMA["properties"]
    assert "there is no 'not testable' answer" in ideas.SYSTEM_PROMPT
    assert set(ideas.PLAN_SCHEMA["properties"]["kind"]["enum"]) == set(ideas.KINDS)


@pytest.mark.parametrize("answer", [
    "not json",
    _answer(),
    _answer(dict(PRICE_PLAN, window=1)),
    _answer(dict(PRICE_PLAN, rule="ma_cross", fast=50, slow=20)),
    _answer(dict(VOTE_PLAN, instruments=[])),
    _answer(dict(TONE_PLAN, brands=[dict(BRANDS[0], category="../x")])),
])
def test_bad_answers_are_errors_not_guesses(answer):
    assert ideas.parse_draft(answer) is None


def test_crossover_rule_hand_result():
    close = pd.Series([10.0, 11, 12, 10, 8, 9, 12], index=pd.bdate_range("2020-01-01", periods=7))
    # 1-day "average" is the close; 2-day average as in the 200-day test: in on days 1, 2, 5, 6.
    res = rule_backtest.backtest_cross(close, fast=1, slow=2, cost=0.0)
    assert list(res["pos"]) == [1, 1, 0, 0, 1, 1]
    assert res["rule"].iloc[-1] == pytest.approx(12 / 11 * 10 / 12 * 12 / 9)


# ---- review_tone pieces ------------------------------------------------------------------------


def test_products_and_reviews_are_filtered_by_store_and_sampled():
    brand = review_tone.Brand("Nike", "NKE", ["NIKE", "Nike Kids"], "Clothing_Shoes_and_Jewelry")
    meta = [json.dumps({"title": "Shoe", "store": "Nike", "parent_asin": "A1"}),
            json.dumps({"title": "Kid shoe", "store": "nike kids", "parent_asin": "A2"}),
            json.dumps({"title": "Other", "store": "Nikee", "parent_asin": "B1"})]
    products = review_tone.map_products(meta, [brand])
    assert products == {"A1": "Nike", "A2": "Nike"}
    ms = int(pd.Timestamp("2021-03-05").value // 1_000_000)
    reviews = [json.dumps({"rating": 5.0 if k % 2 else 1.0, "title": "t", "text": "x",
                           "parent_asin": "A1" if k < 150 else "B1", "timestamp": ms})
               for k in range(200)]
    cells = review_tone.aggregate_reviews(reviews, products)
    cell = cells[("Nike", "2021-03")]
    assert cell["n"] == 150 and cell["stars_sum"] == 75 * 5 + 75 * 1
    assert len(cell["texts"]) == review_tone.SAMPLE_PER_MONTH
    tone = review_tone.monthly_tone(cells, lambda texts: [0.5] * len(texts))
    assert tone.loc[0, "star_tone"] == pytest.approx(0.0) and tone.loc[0, "text_tone"] == 0.5


def test_quarterly_revenue_derives_the_fourth_quarter_from_the_year():
    def fact(start, end, val):
        return {"start": start, "end": end, "val": val, "form": "10-Q"}
    facts = {"facts": {"us-gaap": {"Revenues": {"units": {"USD": [
        fact("2022-01-01", "2022-03-31", 10), fact("2022-04-01", "2022-06-30", 20),
        fact("2022-07-01", "2022-09-30", 30), fact("2022-01-01", "2022-12-31", 100),
    ]}}}}}
    q = review_tone.quarterly_revenue(facts)
    assert list(q) == [10, 20, 30, 40]
    assert q.index[-1] == pd.Timestamp("2022-12-31")


def test_no_signal_in_the_data_means_no_lead():
    loaders = _synthetic_reviews(seed=3)
    tone = loaders["tone_loader"](None)
    rng = np.random.default_rng(9)
    shuffled = tone.assign(text_tone=rng.permutation(tone["text_tone"].to_numpy()))
    brands = [review_tone.Brand(**b) for b in BRANDS]
    panel = review_tone.quarterly_panel(shuffled, {b.ticker: loaders["revenue_loader"](b.ticker)
                                                   for b in brands},
                                        loaders["price_loader"]([b.ticker for b in brands] + ["SPY"]),
                                        brands)
    assert review_tone.verdict(panel, brands).startswith("Review tone did not reliably lead sales")


def test_signal_vote_needs_two_of_three():
    close = _close(800, seed=4)
    votes = signal_vote.analysts(close).iloc[200:]
    bt = signal_vote.backtest(close)
    assert list(bt["layered_pos"]) == list((votes.sum(axis=1) >= 2).astype(int))
    assert list(bt["single_pos"]) == list(votes["trend"].astype(int))
