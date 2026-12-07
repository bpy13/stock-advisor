"""Every recommendation or forecast the tool shows is proven, or says it is unproven.

Round 13, Task 1.2. One test per item of the audit `docs/research/2026-12-07-what-the-tool-shows.md`
that shows a recommendation or forecast ("row N" below is that document's table row). Each test
renders its surface on synthetic data (no network, no real store) and passes when the signal
behind the item is in `stock_advisor.proven.PROVEN_SIGNALS` or the unproven word stands next to
it. Items the audit found to sound proven while they are not are strict expected failures: a
wording fix turns them green, and pytest then asks for the mark to be removed.
"""

from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest
import streamlit as st
from streamlit.testing.v1 import AppTest

import stock_advisor.report as report_module
from stock_advisor import ideas, review_tone, rule_backtest, signal_vote
from stock_advisor.bench import ledger
from stock_advisor.news import digest, notify
from stock_advisor.news.analysis import EventAnalysis, HorizonForecast, TargetOutlook
from stock_advisor.news_cli import format_outlook
from stock_advisor.proven import PROVEN_SIGNALS, UNPROVEN_WORD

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


def _event(*targets: str) -> EventAnalysis:
    return EventAnalysis(
        event_id="e1", started_at=datetime(2026, 12, 7, 2, 0, tzinfo=timezone.utc),
        category="war_conflict", title="Synthetic headline", link="https://x/1", severe=True,
        n_items=3, n_sources=2, sources=["guardian", "yahoo"],
        outlooks={t: _outlook(t) for t in targets})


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


@xfail_row("row 1", "BUY/HOLD/SELL come from rule_zscore (failed gate 2) with no unproven mark")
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


@xfail_row("row 6", "'(proven: add)' and 'News: proven add prediction' rest on the news model's "
                    "|t| >= 2 test, not the five gates (dormant: results.json has no proven row)")
def test_report_news_step_never_says_proven(report_data):
    result = report_module.generate_report(
        ["AAPL", "MSFT"], news_analyzer=_FakeNewsAnalyzer({"MSFT": _outlook("MSFT", 0.03, proven=True)}))
    assert result.loc["MSFT", "recommendation"] == "HOLD"  # stepped up from SELL by the news step
    text = report_module.format_report(result)
    assert NEWS_MODEL in PROVEN_SIGNALS or not _claims_proven(text)


@xfail_row("section 'A statement the milestone requires'",
           "the report never says the watchlist holds today's index members only")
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

    def __init__(self, store, targets, price_loader=None):
        pass

    def refresh(self):
        pass

    def analyze_recent(self, hours, limit=10):
        return [_event("^HSI", "AAPL")]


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


@pytest.fixture(scope="module")
def dashboard():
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
        mp.setattr("stock_advisor.news.analysis.NewsAnalyzer", _FakeDashboardAnalyzer)
        mp.setattr("stock_advisor.news_backtest_cli.load_results", lambda *a, **k: SimpleNamespace(data={}))
        st.cache_data.clear()
        at = AppTest.from_file(APP, default_timeout=120)
        at.run()
        assert not at.exception
        yield at
        st.cache_data.clear()


def _tab(at, label):
    return next(t for t in at.tabs if t.label == label)


@xfail_row("row 7", "the Report table's raw_signal and recommendation columns carry no unproven mark")
def test_dashboard_report_table_is_marked_unproven(dashboard):
    tab = _tab(dashboard, "Report")
    table = tab.dataframe[0].value
    assert {"raw_signal", "recommendation"} <= set(table.columns)
    shown = _section(tab, "Report", "Price trend") + " ".join(table.columns)
    assert _honest(PRICE_RULE, shown)


@xfail_row("row 8", "the 'Recommendation' card shows BUY/HOLD/SELL in large type with no unproven mark")
def test_dashboard_recommendation_card_is_marked_unproven(dashboard):
    card = next(m for m in _tab(dashboard, "Report").metric if m.value in ("BUY", "HOLD", "SELL"))
    assert _honest(PRICE_RULE, f"{card.label} {card.proto.help}")


@xfail_row("row 10", "'Current signal per symbol, per method' shows BUY/SELL/HOLD per method, "
                     "none passed the five gates, with no unproven mark")
def test_dashboard_signal_per_method_is_marked_unproven(dashboard):
    tab = _tab(dashboard, "Report")
    table = tab.dataframe[1].value
    assert table.isin(["BUY", "SELL", "HOLD"]).any().any()
    shown = _section(tab, "Compare methods", "Backtested historical edge")
    assert _honest(DASHBOARD_METHODS, shown)


@xfail_row("row 11", "good_indicator True reads as an edge; its bar is |t| >= 2 on overlapping "
                     "windows, not the five gates")
def test_dashboard_good_indicator_is_marked_unproven(dashboard):
    tab = _tab(dashboard, "Report")
    assert "good_indicator" in tab.dataframe[2].value.columns
    assert _honest(DASHBOARD_METHODS, _section(tab, "Backtested historical edge", None))


@xfail_row("section 'A statement the milestone requires'",
           "the dashboard never says the watchlist holds today's index members only")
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


@xfail_row("row 23", "'beats buy-and-hold' rests on one backtest of one instrument, never in the ledger")
def test_ideas_price_rule_verdict_is_marked_unproven():
    plan = ideas.Plan(name="200-day rule", claim="", data="", test="", baseline="", kind="price_rule",
                      module="rule_backtest", cost_usd=0, rule="price_vs_ma", instrument="SPY",
                      average="sma", window=200, fast=0, slow=0, entry="", exit="",
                      instruments=[], brands=[])
    text = ideas.verdict_text(plan, rule_backtest.backtest(_cycles(), window=200, kind="sma"))
    assert text.startswith("200-day rule on SPY: beats buy-and-hold (2 of 2 halves)")
    assert _honest(IDEAS["price_rule"], text)


@xfail_row("row 24", "'beats the single trend rule' rests on one backtest per instrument, never in the ledger")
def test_ideas_layered_vote_verdict_is_marked_unproven():
    text, _ = signal_vote.run(["SPY", "QQQ"], lambda s: _v_dips(seed=len(s)))
    assert "beats the single trend rule in both halves on 2 of 2 instruments" in text
    assert _honest(IDEAS["signal_vote"], text)


@xfail_row("row 25", "'leads sales' rests on one sample's rank correlations, never in the ledger")
def test_ideas_review_tone_verdict_is_marked_unproven():
    rng = np.random.default_rng(3)
    brands = [review_tone.Brand(f"Brand{k}", f"BR{k}", [f"Brand{k}"], "Clothing") for k in range(4)]
    periods = np.repeat(np.arange(2015, 2023), len(brands))
    panel = pd.DataFrame(rng.normal(size=(len(periods), 4)), index=periods,
                         columns=["tone_change", "growth_change_next", "excess_next", "excess_now"])
    panel["growth_change_next"] = panel["tone_change"] + rng.normal(0, 0.3, len(periods))
    text = review_tone.verdict(panel, brands)
    assert text.startswith("Review tone leads sales (2 of 2 halves)")
    assert _honest(IDEAS["review_tone"], text)
