"""Dashboard News tab: labelled stories per holding and driver (AppTest, synthetic store)."""
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
import streamlit as st
from streamlit.testing.v1 import AppTest

from stock_advisor.news import analysis, label
from stock_advisor.news.models import NewsItem
from stock_advisor.news.store import NewsStore

APP = str(Path(__file__).resolve().parent.parent / "app.py")


def _story(store, title, minutes_ago, symbols, drivers, **lab):
    item = NewsItem(source="yahoo", published_at=datetime.now(timezone.utc) - timedelta(minutes=minutes_ago),
                    title=title, url=f"https://x/{title.replace(' ', '-')}", summary="", symbols=symbols)
    store.add_items([item])
    store.set_links([(item.id, symbols, drivers)])
    full = {"relevant": True, "event_type": "results", "novelty": "new", "severity": 2, **lab}
    store.add_label(item.id, label.PROMPT_VERSION, label.MODEL, full, 1, 1, 0.0, datetime.now(timezone.utc))


@pytest.fixture
def at(tmp_path, monkeypatch):
    store = NewsStore(tmp_path / "news.db")
    _story(store, "Older results", 90, ["AAA"], [])
    _story(store, "Newer deal", 30, ["AAA"], ["oil"], event_type="deal", novelty="repeat", severity=3)
    _story(store, "Passing mention", 20, ["BBB"], [], relevant=False)
    store.close()

    def boom(*a, **k):
        raise RuntimeError("offline")
    monkeypatch.setattr("stock_advisor.report.generate_report", boom)
    monkeypatch.setattr("stock_advisor.news.collect.holdings_symbols", lambda *a, **k: [])
    monkeypatch.setattr("stock_advisor.news.analysis.alert_targets", lambda *a, **k: [])
    monkeypatch.setattr(analysis, "open_store", lambda path=None: NewsStore(tmp_path / "news.db"))
    st.cache_data.clear()
    app = AppTest.from_file(APP, default_timeout=60)
    app.run()
    return app


def _tables(app):
    return [m.value for m in app.markdown if m.value.startswith("| Time (UTC)")]


def test_stories_grouped_newest_first_with_labels_and_not_relevant_hidden(at):
    assert [e.label for e in at.expander] == ["AAA (2)", "oil (1)"]
    first = _tables(at)[0].splitlines()
    assert "Newer deal" in first[2] and "deal | repeat | 3" in first[2]
    assert "Older results" in first[3] and "results | new | 2" in first[3]
    assert not any("Passing mention" in t for t in _tables(at))


def test_filters_and_no_old_flag_control(at):
    at.checkbox[0].check().run()  # show not relevant
    assert any(e.label == "BBB (1)" for e in at.expander)
    at.multiselect[0].set_value([3]).run()  # severity 3 only (the severity filter)
    assert [e.label for e in at.expander] == ["AAA (1)", "oil (1)"]
    assert [c.label for c in at.checkbox] == ["Show not relevant"]  # the old flag's box is gone
