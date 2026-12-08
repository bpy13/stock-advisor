"""Every recommendation or forecast the tool shows is proven, or says it is unproven.

Round 13, Task 1.2. One test per item of the audit `docs/research/2026-12-07-what-the-tool-shows.md`
that shows a recommendation or forecast ("row N" below is that document's table row). Each test
renders its surface on synthetic data (no network, no real store) and passes when the signal
behind the item is in `stock_advisor.proven.PROVEN_SIGNALS` or the unproven word stands next to
it. Round 14, Task 1.1 made the audit's wording changes (its List 2), so no expected failure is
left; a new gap gets `xfail_row` until its wording is fixed.
"""

from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest
import streamlit as st
from streamlit.testing.v1 import AppTest

import stock_advisor.proven as proven_module
import stock_advisor.report as report_module
from stock_advisor import ideas, news_backtest_cli, review_tone, rule_backtest, signal_vote
from stock_advisor.bench import ledger
from stock_advisor.news import digest, notify
from stock_advisor.news.analysis import EventAnalysis, HorizonForecast, TargetOutlook
from stock_advisor.news.model import EvalResult
from stock_advisor.news_cli import format_outlook
from stock_advisor.proven import NEWS_TEST_NOTE, NOT_FIVE_GATES, PROVEN_SIGNALS, UNPROVEN_WORD

APP = str(Path(__file__).resolve().parent.parent / "app.py")
AUDIT = "docs/research/2026-12-07-what-the-tool-shows.md"

# The signal behind each surface. Ledger names where the ledger tested it; the others have no
# ledger row, so they can enter PROVEN_SIGNALS only after one passes.
PRICE_RULE = "rule_zscore"  # BUY/HOLD/SELL in the report and the dashboard
NEWS_MODEL = "news_model"  # similar events plus ridge forecast: "add" and the predicted moves
DASHBOARD_METHODS = "validation_methods"  # the seven price methods of "Compare methods"
IDEAS = {"price_rule": "ideas_price_rule", "signal_vote": "ideas_signal_vote",
         "review_tone": "ideas_review_tone"}


def _honest(signal: str, text: str) -> bool:
    """Proven, or the unproven word is in the text that shows the item."""
    return signal in PROVEN_SIGNALS or UNPROVEN_WORD in text.lower()


def _claims_proven(text: str) -> bool:
    """True when the text calls something "proven" (the word "unproven" does not count)."""
    return "proven" in text.lower().replace(UNPROVEN_WORD, "")


def xfail_row(row: str, what: str):
    # raises=AssertionError: a setup error or a changed layout must fail loudly, not count as
    # the expected gap.
    return pytest.mark.xfail(strict=True, raises=AssertionError, reason=f"{AUDIT}, {row}: {what}")


def test_proven_set_holds_only_signals_that_passed_the_ledger():
    passed = {r["signal"] for r in ledger.read_rows() if r["status"] == "passed"}
    assert PROVEN_SIGNALS <= passed
    # Round 19: every proven name comes from an entry whose ledger row passed.
    assert PROVEN_SIGNALS == {e.signal for e in proven_module.PROVEN}
    by_id = {r["id"]: r for r in ledger.read_rows()}
    assert all(by_id.get(e.ledger_id, {}).get("status") == "passed" for e in proven_module.PROVEN)


# ---- synthetic data -----------------------------------------------------------------------------


def _closes(length: int = 300) -> pd.DataFrame:
    """AAPL ends cheap (BUY), MSFT ends dear (SELL): the same shape as tests/test_report.py."""
    index = pd.date_range("2023-01-01", periods=length, freq="D")
    rng = np.random.default_rng(seed=7)
    aapl = 150 + rng.normal(0, 1, length).cumsum() * 0.1
    aapl[-1] = aapl[:-1].mean() * 0.5
    msft = 300 + rng.normal(0, 1, length).cumsum() * 0.1
    msft[-1] = msft[:-1].mean() * 2.0
    return pd.DataFrame({"AAPL": aapl, "MSFT": msft}, index=index)


def _forecasts(move: float, proven: bool = False) -> dict:
    return {h: HorizonForecast(h, move, move - 0.016, move + 0.016, proven=proven)
            for h in ("1h", "1d", "5d")}


def _outlook(target: str, move: float = 0.018, proven: bool = False) -> TargetOutlook:
    return TargetOutlook(target, _forecasts(move, proven), action="add", action_proven=proven,
                         has_prediction=True, window_text="exit within 1-3 days")


def _event(*targets: str, proven: bool = False) -> EventAnalysis:
    return EventAnalysis(
        event_id="e1", started_at=datetime(2026, 12, 7, 2, 0, tzinfo=timezone.utc),
        category="war_conflict", title="Synthetic headline", link="https://x/1", severe=True,
        n_items=3, n_sources=2, sources=["guardian", "yahoo"],
        outlooks={t: _outlook(t, proven=proven) for t in targets})


class _FakeNewsAnalyzer:
    """Stands in for the news model in the report: one event with the given outlooks."""

    def __init__(self, outlooks):
        self.outlooks = outlooks

    def analyze_recent(self, hours=24):
        return [SimpleNamespace(category="war_conflict", outlooks=self.outlooks)]


@pytest.fixture
def report_data(monkeypatch):
    monkeypatch.setattr(report_module, "fetch_close_prices", lambda symbols, period, interval: _closes())
    monkeypatch.setattr(report_module, "resolve_portfolio_path", lambda explicit_path: None)


# ---- command-line report (stock_advisor.cli -> report.format_report) ----------------------------


def test_report_labels_are_marked_unproven(report_data):
    text = report_module.format_report(report_module.generate_report(["AAPL", "MSFT"], include_news=False))
    assert "BUY" in text and "SELL" in text
    assert _honest(PRICE_RULE, text)


def test_report_unproven_news_cell_says_so(report_data):
    # row 5: the news column of an unproven forecast
    result = report_module.generate_report(
        ["AAPL", "MSFT"], news_analyzer=_FakeNewsAnalyzer({"AAPL": _outlook("AAPL", -0.021)}))
    cell = result.loc["AAPL", "news"]
    assert "-2.1%" in cell.replace("−", "-")
    assert _honest(NEWS_MODEL, cell)


def test_report_news_step_never_says_proven(report_data):
    result = report_module.generate_report(
        ["AAPL", "MSFT"], news_analyzer=_FakeNewsAnalyzer({"MSFT": _outlook("MSFT", 0.03, proven=True)}))
    assert result.loc["MSFT", "recommendation"] == "HOLD"  # stepped up from SELL by the news step
    text = report_module.format_report(result)
    assert NEWS_MODEL in PROVEN_SIGNALS or not _claims_proven(text)
    assert NOT_FIVE_GATES in result.loc["MSFT", "news"] and NOT_FIVE_GATES in result.loc["MSFT", "rationale"]


# Values the report showed before round 14's wording change, on the input of the test above.
REPORT_VALUES = [
    {"symbol": "AAPL", "current_price": 73.78, "ma_20": 142.25, "ma_50": 144.37, "ma_200": 146.56,
     "pct_from_ma_200": -49.66, "zscore": -15.5, "percentile_rank": 0.4, "raw_signal": "BUY",
     "recommendation": "BUY", "shares_held": 0.0, "portfolio_weight": 0.0},
    {"symbol": "MSFT", "current_price": 597.01, "ma_20": 310.87, "ma_50": 301.83, "ma_200": 299.19,
     "pct_from_ma_200": 99.54, "zscore": 15.78, "percentile_rank": 100.0, "raw_signal": "SELL",
     "recommendation": "HOLD", "shares_held": 0.0, "portfolio_weight": 0.0},
]


def test_wording_change_keeps_every_report_value(report_data):
    # Round 14 changed words only: the same synthetic input gives the same symbols,
    # recommendations, raw signals and numbers as before (captured from the old code).
    result = report_module.generate_report(
        ["AAPL", "MSFT"], news_analyzer=_FakeNewsAnalyzer({"MSFT": _outlook("MSFT", 0.03, proven=True)}))
    assert result[list(REPORT_VALUES[0])[1:]].reset_index().to_dict("records") == REPORT_VALUES
    text = report_module.format_report(result)
    table = text.split("\n\n")[0]
    assert "BUY" in table and "HOLD" in table and "73.78" in table and "597.01" in table


def test_report_states_the_watchlist_flatters_the_past(report_data):
    text = report_module.format_report(report_module.generate_report(["AAPL", "MSFT"], include_news=False))
    assert "index members" in text.lower()


# ---- dashboard (app.py), rendered once with Streamlit's AppTest -------------------------------


class _FakeStore:
    def labelled_stories(self, since, version):
        return []

    def items_for_event(self, event_id):
        return []

    def close(self):
        pass


class _FakeDashboardAnalyzer:
    history_events = 5
    proven = False  # True: the news model's own test passed (its flag set on every forecast)

    def __init__(self, store, targets, price_loader=None):
        pass

    def refresh(self):
        pass

    def analyze_recent(self, hours, limit=10):
        return [_event("^HSI", "AAPL", proven=self.proven)]


class _PassedDashboardAnalyzer(_FakeDashboardAnalyzer):
    proven = True


def _texts(node):
    """(element type, text) for every element under `node`, in screen order."""
    for child in getattr(node, "children", {}).values():
        if hasattr(child, "children"):
            yield from _texts(child)
        else:
            text = getattr(child, "value", None)
            yield child.type, text if isinstance(text, str) else ""


def _section(node, start: str, end: str | None) -> str:
    """The text of every element from the one containing `start` to the one before `end`."""
    out, on = [], False
    for _, text in _texts(node):
        if start in text:
            on = True
        elif end and end in text:
            on = False
        if on:
            out.append(text)
    return "\n".join(out)


# One news backtest row that passes the news model's own test (|t| of 2 or more).
PASSED_BACKTEST = {"generated_at": "2026-12-08T00:00:00", "n_events": 400,
                   "first_event": "2018-01-02", "last_event": "2026-12-01",
                   "results": [{"target": "^GSPC", "horizon": "1d", "n": 400, "hit_rate": 0.6,
                                "mean_signed_return": 0.004, "t_stat": 3.1, "proven": True}]}


def _run_dashboard(analyzer, backtest=None):
    """The dashboard rendered once on synthetic data, with `analyzer` as the news model and
    `backtest` as the saved news backtest results (none when not given)."""
    import stock_advisor.news.settings as news_settings

    with pytest.MonkeyPatch.context() as mp:
        closes = _closes()
        mp.setattr(news_settings, "DEFAULT_DB_PATH", Path("does-not-exist") / "news.db")
        mp.setattr("stock_advisor.news.analysis.BACKFILL_STATUS_PATH",
                   Path("does-not-exist") / "backfill_status.json")
        mp.setattr(report_module, "fetch_close_prices", lambda symbols, period, interval: closes)
        mp.setattr(report_module, "resolve_portfolio_path", lambda explicit_path: None)
        mp.setattr("stock_advisor.market_data.fetch_close_prices",
                   lambda symbols, period: closes[list(symbols)])
        mp.setattr("stock_advisor.market_data.fetch_price_history",
                   lambda symbols, period: {s: pd.DataFrame({"Close": closes[s]}) for s in symbols})

        def boom(*a, **k):
            raise RuntimeError("offline")

        mp.setattr("stock_advisor.analyzer.build_portfolio_report", boom)
        mp.setattr("stock_advisor.news.collect.holdings_symbols", lambda *a, **k: ["AAPL"])
        mp.setattr("stock_advisor.news.analysis.alert_targets", lambda holdings: ["^HSI", *holdings])
        mp.setattr("stock_advisor.news.analysis.open_store", lambda path=None: _FakeStore())
        mp.setattr("stock_advisor.news.analysis.NewsAnalyzer", analyzer)
        mp.setattr("stock_advisor.news_backtest_cli.load_results",
                   lambda *a, **k: SimpleNamespace(data=backtest or {}))
        st.cache_data.clear()
        at = AppTest.from_file(APP, default_timeout=120)
        at.run()
        assert not at.exception
        yield at
        st.cache_data.clear()


@pytest.fixture(scope="module")
def dashboard():
    yield from _run_dashboard(_FakeDashboardAnalyzer)


@pytest.fixture(scope="module")
def dashboard_news_passed():
    yield from _run_dashboard(_PassedDashboardAnalyzer, PASSED_BACKTEST)


def _tab(at, label):
    return next(t for t in at.tabs if t.label == label)


def test_dashboard_report_table_is_marked_unproven(dashboard):
    # row 7: the caption under the Report heading says where BUY/HOLD/SELL come from
    shown = _section(_tab(dashboard, "Report"), "Report", "Price trend")
    assert "z-score price rule" in shown and "failed its test" in shown
    assert _honest(PRICE_RULE, shown)


def test_dashboard_recommendation_card_is_marked_unproven(dashboard):
    card = next(m for m in _tab(dashboard, "Report").metric if m.value in ("BUY", "HOLD", "SELL"))
    assert _honest(PRICE_RULE, f"{card.label} {card.proto.help}")


def test_dashboard_signal_per_method_is_marked_unproven(dashboard):
    tab = _tab(dashboard, "Report")
    table = tab.dataframe[1].value
    assert table.isin(["BUY", "SELL", "HOLD"]).any().any()
    shown = _section(tab, "Compare methods", "Backtested historical edge")
    assert _honest(DASHBOARD_METHODS, shown)


def test_dashboard_good_indicator_is_marked_unproven(dashboard):
    tab = _tab(dashboard, "Report")
    assert "good_indicator" in tab.dataframe[2].value.columns
    assert _honest(DASHBOARD_METHODS, _section(tab, "Backtested historical edge", None))


def test_dashboard_proven_section_reads_none_yet(dashboard):
    # Round 19: the Report tab opens with the "Proven signals" section, above the labels.
    from stock_advisor.proven_recommendations import NONE_YET, SECTION_TITLE

    texts = [text for _, text in _texts(_tab(dashboard, "Report"))]
    assert texts[:2] == [SECTION_TITLE, NONE_YET]


def test_cli_prints_the_proven_section_above_the_report(report_data, capsys, monkeypatch):
    from stock_advisor import cli
    from stock_advisor.proven_recommendations import NONE_YET, SECTION_TITLE

    monkeypatch.setattr("sys.argv", ["cli", "AAPL", "MSFT", "--no-news"])
    cli.main()
    out = capsys.readouterr().out
    assert out.startswith(f"{SECTION_TITLE}\n{NONE_YET}\n\n")
    report = report_module.format_report(report_module.generate_report(["AAPL", "MSFT"], include_news=False))
    assert out.endswith(report + "\n")


def test_cli_prints_the_report_when_the_proven_section_fails_to_import(report_data, capsys, monkeypatch):
    # Round 21 (g): one error line, then the report's table as usual.
    import sys

    from stock_advisor import cli

    monkeypatch.setitem(sys.modules, "stock_advisor.proven_recommendations", None)
    monkeypatch.setattr("sys.argv", ["cli", "AAPL", "MSFT", "--no-news"])
    cli.main()
    out = capsys.readouterr().out
    first, rest = out.split("\n", 1)
    assert first.startswith("Proven signals: error ModuleNotFoundError")
    report = report_module.format_report(report_module.generate_report(["AAPL", "MSFT"], include_news=False))
    assert rest == "\n" + report + "\n"


def test_methods_sentence_follows_the_proven_set(dashboard, monkeypatch):
    # Round 15: the "Compare methods" sentence is written from the proven set, so it cannot
    # go stale when a signal passes the five gates.
    today = proven_module.methods_sentence()
    assert today == "No method has passed the five-gate test."
    assert today in _section(_tab(dashboard, "Report"), "Compare methods", "Backtested historical edge")
    monkeypatch.setattr(proven_module, "PROVEN_SIGNALS", frozenset({"made_up_signal"}))
    changed = proven_module.methods_sentence()
    assert changed != today
    assert "made_up_signal" in changed and UNPROVEN_WORD in changed
    for at in _run_dashboard(_FakeDashboardAnalyzer):  # the dashboard shows the changed sentence
        shown = _section(_tab(at, "Report"), "Compare methods", "Backtested historical edge")
        assert changed in shown and today not in shown


def _no_proven_cell(table: pd.DataFrame) -> bool:
    names = [str(c) for c in table.columns] + [str(v) for v in table.to_numpy().ravel()]
    return not any(_claims_proven(name) for name in names)


def test_backtest_command_table_never_says_proven(capsys):
    # Round 15: a row that passes the news model's |t| test is shown as "passed news backtest",
    # with a line saying that is not the five gates.
    row = EvalResult("^GSPC", "1d", n=400, hit_rate=0.6, mean_signed_return=0.004, t_stat=3.1,
                     proven=True, years=[2018, 2019], n_days=300)
    run = SimpleNamespace(results=[row], events=[], skipped=[], min_events=30, min_days=250,
                          categories=pd.DataFrame(columns=["category", "target", "horizon", "mean_return",
                                                           "moves", "n", "n_days"]))
    table = news_backtest_cli.results_table(run)
    assert table.loc[0, "passed news backtest"] == "yes"
    assert _no_proven_cell(table)
    news_backtest_cli.print_report(run, "1d", None)
    out = capsys.readouterr().out
    assert NEWS_TEST_NOTE in out
    assert NEWS_MODEL in PROVEN_SIGNALS or not _claims_proven(out)


def test_dashboard_backtest_table_never_says_proven(dashboard_news_passed):
    tab = _tab(dashboard_news_passed, "News")
    table = next(d.value for d in tab.dataframe if "t_stat" in d.value.columns)
    assert list(table["passed news backtest"]) == ["yes"]
    assert _no_proven_cell(table)
    shown = _section(tab, "Backtest results", "Backfill progress")
    assert NEWS_TEST_NOTE in shown
    assert NEWS_MODEL in PROVEN_SIGNALS or not _claims_proven(shown)


def test_dashboard_states_the_watchlist_flatters_the_past(dashboard):
    assert "index members" in _section(_tab(dashboard, "Report"), "Report", None).lower()


def test_dashboard_predicted_moves_are_marked_unproven(dashboard):
    # row 14: News tab, "Predicted moves", every row and the caption under the table
    tab = _tab(dashboard, "News")
    moves = next(d.value for d in tab.dataframe if "Predicted" in d.value.columns)
    assert len(moves) == 6
    for _, row in moves.iterrows():
        assert _honest(NEWS_MODEL, row["Status"])
    assert _honest(NEWS_MODEL, _section(tab, "Predicted moves", None))
    assert NEWS_MODEL in PROVEN_SIGNALS or not _claims_proven(_section(tab, "Recent news events", None))


def test_dashboard_predicted_moves_never_say_proven_when_news_test_passed(dashboard_news_passed):
    # row 14 with the news model's |t| >= 2 flag set: the screen says the news backtest passed,
    # not the five gates, and never "proven"
    tab = _tab(dashboard_news_passed, "News")
    moves = next(d.value for d in tab.dataframe if "Predicted" in d.value.columns)
    assert len(moves) == 6
    assert all(NOT_FIVE_GATES in status for status in moves["Status"])
    shown = _section(tab, "Predicted moves", None)
    assert NOT_FIVE_GATES in shown
    assert NEWS_MODEL in PROVEN_SIGNALS or not _claims_proven(
        _section(tab, "Recent news events", None) + " ".join(moves["Status"]))


# ---- Telegram alert, news command line and the 11:00 digest -------------------------------------


def test_alert_forecasts_and_action_are_marked_unproven():
    # row 19: the first line warns, and the action line says "(unproven)"
    text = notify.format_alert(_event("^HSI", "AAPL"), targets=["^HSI", "AAPL"])
    lines = text.splitlines()
    assert _honest(NEWS_MODEL, lines[0])
    actions = [line for line in lines if "action:" in line]
    assert len(actions) == 2
    assert all(_honest(NEWS_MODEL, line) for line in actions)
    assert NEWS_MODEL in PROVEN_SIGNALS or not _claims_proven(text)


def test_alert_never_says_proven_when_news_test_passed():
    # row 19 with the news model's flag set: no "⚠ unproven" applies, so the first line and
    # each action say the news backtest passed, not the five gates
    text = notify.format_alert(_event("^HSI", "AAPL", proven=True), targets=["^HSI", "AAPL"])
    lines = text.splitlines()
    assert NOT_FIVE_GATES in lines[0]
    actions = [line for line in lines if "action:" in line]
    assert len(actions) == 2 and all(NOT_FIVE_GATES in line for line in actions)
    assert NEWS_MODEL in PROVEN_SIGNALS or not _claims_proven(text)


def test_news_cli_never_says_proven_when_news_test_passed():
    # row 21 with the news model's flag set: every forecast cell and the action line
    lines = format_outlook(_outlook("AAPL", proven=True))
    cells = lines[0].split("|")
    assert len(cells) == 3 and all(NOT_FIVE_GATES in cell for cell in cells)
    assert NOT_FIVE_GATES in lines[1]
    assert NEWS_MODEL in PROVEN_SIGNALS or not _claims_proven(" ".join(lines))


def test_news_cli_forecasts_and_action_are_marked_unproven():
    # row 21: every forecast cell and the action line
    lines = format_outlook(_outlook("AAPL"))
    cells = lines[0].split("|")
    assert len(cells) == 3
    assert all(_honest(NEWS_MODEL, cell) for cell in cells)
    assert _honest(NEWS_MODEL, lines[1])


class _DigestStore:
    def query_items(self, since, until):
        return [SimpleNamespace(source="yahoo", symbols=["AAPL"], title="Apple results beat",
                                url="https://x/a", published_at=until)]

    def query_events(self, since, until, severe_only=False):
        return [SimpleNamespace(id="e1", title="Oil jumps on supply fears", n_sources=4, n_items=6)]

    def items_for_event(self, event_id):
        return [SimpleNamespace(source="guardian", url="https://x/oil")]


def test_digest_shows_headlines_only():
    # row 22: a fact surface; it must carry no forecast or advice at all
    until = datetime(2026, 12, 7, 3, 0, tzinfo=timezone.utc)
    text = digest.build_digest(_DigestStore(), until.replace(hour=0), until, ["AAPL"])
    assert "AAPL: Apple results beat" in text and "Market: Oil jumps on supply fears" in text
    words = set(text.lower().replace(":", " ").split())
    assert not words & {"buy", "sell", "hold", "add", "action", "predicted"}
    assert "%" not in text


# ---- ideas command verdicts (printed and sent by Telegram) --------------------------------------


def _cycles(days: int = 1200) -> pd.Series:
    """Rises for 220 days, falls for 80, repeated: the 200-day rule dodges the falls."""
    t = np.arange(days)
    drift = np.where(t % 300 < 220, 0.0015, -0.004)
    noise = np.random.default_rng(0).normal(0, 0.005, days)
    return pd.Series(100 * np.cumprod(1 + drift + noise), index=pd.bdate_range("2015-01-01", periods=days))


def _v_dips(days: int = 1600, seed: int = 0) -> pd.Series:
    """A steady rise with a sharp 10-day V every 120 days: the lone trend rule sells the dip
    and pays to buy back, the 2-of-3 vote holds through it."""
    phase = np.arange(days) % 120
    drift = np.select([phase < 110, phase < 115], [0.001, -0.035], 0.035)
    noise = np.random.default_rng(seed).normal(0, 0.004, days)
    return pd.Series(100 * np.cumprod(1 + drift + noise), index=pd.bdate_range("2015-01-01", periods=days))


def test_ideas_price_rule_verdict_is_marked_unproven():
    plan = ideas.Plan(name="200-day rule", claim="", data="", test="", baseline="", kind="price_rule",
                      module="rule_backtest", cost_usd=0, rule="price_vs_ma", instrument="SPY",
                      average="sma", window=200, fast=0, slow=0, entry="", exit="",
                      instruments=[], brands=[])
    text = ideas.verdict_text(plan, rule_backtest.backtest(_cycles(), window=200, kind="sma"))
    assert text.startswith("200-day rule on SPY: beat buy-and-hold in this one backtest (2 of 2 halves)")
    assert _honest(IDEAS["price_rule"], text)


def test_ideas_layered_vote_verdict_is_marked_unproven():
    text, _ = signal_vote.run(["SPY", "QQQ"], lambda s: _v_dips(seed=len(s)))
    assert "beat the single trend rule in this backtest in both halves on 2 of 2 instruments" in text
    assert _honest(IDEAS["signal_vote"], text)


def test_ideas_review_tone_verdict_is_marked_unproven():
    rng = np.random.default_rng(3)
    brands = [review_tone.Brand(f"Brand{k}", f"BR{k}", [f"Brand{k}"], "Clothing") for k in range(4)]
    periods = np.repeat(np.arange(2015, 2023), len(brands))
    panel = pd.DataFrame(rng.normal(size=(len(periods), 4)), index=periods,
                         columns=["tone_change", "growth_change_next", "excess_next", "excess_now"])
    panel["growth_change_next"] = panel["tone_change"] + rng.normal(0, 0.3, len(periods))
    text = review_tone.verdict(panel, brands)
    assert text.startswith("Review tone led sales (2 of 2 halves)")
    assert _honest(IDEAS["review_tone"], text)


def test_ideas_photo_caption_is_marked_unproven(tmp_path):
    # Round 14 review: the Telegram photo caption shows only the verdict's first line, which
    # has no unproven mark; the caption must still carry it.
    sent = []
    client = SimpleNamespace(
        send_photo=lambda chat, path, caption: sent.append(caption) or True,
        send_message=lambda chat, text: sent.append(text) or True)
    verdict = "Rule on SPY: beat buy-and-hold in this one backtest.\nCosts 0.1% a trade."
    verdict += "\n" + ideas.BENCH_UNTESTED
    idea = ideas.Idea(item_id=1, title="Synthetic idea", status="tested", verdict=verdict,
                      picture=str(tmp_path / "p.png"))
    assert ideas.send(idea, "verdict", client, "chat")
    assert all(_honest(IDEAS["price_rule"], text) for text in sent)


def test_alert_without_forecasts_never_says_the_news_test_passed():
    # Round 14 review: with no available forecast, nothing passed, so the first line must not
    # say "news backtest passed".
    blank = {h: HorizonForecast(h, float("nan"), float("nan"), float("nan"), proven=False)
             for h in ("1h", "1d", "5d")}
    event = _event("AAPL")
    event.outlooks["AAPL"] = TargetOutlook("AAPL", blank, action="hold", action_proven=False,
                                           has_prediction=False, window_text="")
    text = notify.format_alert(event, targets=["AAPL"])
    assert NOT_FIVE_GATES not in text.splitlines()[0]
