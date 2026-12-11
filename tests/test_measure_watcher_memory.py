"""scripts/measure_watcher_memory.py: replays recorded stories, polls no live source, cleans up."""

import importlib.util
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from stock_advisor import news_cli
from stock_advisor.news import analysis as A
from stock_advisor.news.models import NewsItem
from stock_advisor.news.store import NewsStore

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "measure_watcher_memory.py"
spec = importlib.util.spec_from_file_location("measure_watcher_memory", SCRIPT)
mwm = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mwm)

NOW = datetime(2026, 12, 1, 12, 0, tzinfo=timezone.utc)


@pytest.fixture(autouse=True)
def _undo_script_wrapping(monkeypatch):
    """The script wraps watcher functions in place for its one run; restore them after each test."""
    for owner, name in ((A, "collect_group"), (news_cli, "process"), (news_cli, "_cycle"),
                        (A.NewsAnalyzer, "analyze_in_child")):
        monkeypatch.setattr(owner, name, getattr(owner, name))


def _store_with_stories(path: Path, n: int) -> None:
    with NewsStore(path) as store:
        store.add_items([NewsItem("yahoo", NOW - timedelta(minutes=i), f"story {i}",
                                  url=f"https://example.test/{i}", symbols=["AAPL"])
                         for i in range(n)])


def test_replay_source_feeds_recorded_stories_as_new_ones():
    recorded = [NewsItem("yahoo", NOW - timedelta(hours=2), f"s{i}", url=f"https://e.test/{i}")
                for i in range(5)]
    source = mwm.ReplaySource("yahoo", recorded, per_cycle=2, clock=lambda: NOW)
    first, second, third, fourth = (source.fetch_recent() for _ in range(4))
    assert [len(b) for b in (first, second, third)] == [2, 2, 1]
    assert fourth == []  # the recording is used up, then it answers empty
    assert {i.id for i in first}.isdisjoint(i.id for i in recorded)  # new ids, so stored as new
    assert all(i.published_at == NOW and i.title == r.title for i, r in zip(first, recorded))


def test_main_polls_no_live_source_and_writes_only_the_copy(tmp_path, monkeypatch):
    db = tmp_path / "copy.db"
    _store_with_stories(db, 6)

    def no_live_sources(*a, **k):
        raise AssertionError("live sources built")

    seen = {}

    def fake_main(argv, **kwargs):
        seen["argv"], seen["sources"] = argv, kwargs.get("sources")
        return 0

    monkeypatch.setattr(A, "build_watch_sources", no_live_sources)
    monkeypatch.setattr(news_cli, "main", fake_main)
    out = tmp_path / "mem.jsonl"
    assert mwm.main(["--db", str(db), "--cycles", "1", "--out", str(out), "--replay-hours", "100000"]) == 0
    assert seen["sources"] is not None, "the script left the watcher on its live sources"
    names = [s.name for s in seen["sources"].fast + seen["sources"].slow]
    assert names and all(isinstance(s, mwm.ReplaySource) for s in seen["sources"].fast + seen["sources"].slow)
    assert sum(len(s._items) for s in seen["sources"].fast) == 6
    assert seen["argv"][seen["argv"].index("--db") + 1] == str(db)


def test_main_deletes_the_temp_copy_it_made(tmp_path, monkeypatch):
    made = tmp_path / "watcher_memory_x"
    made.mkdir()

    def fake_copy(dest_dir):
        _store_with_stories(dest_dir / "news.db", 2)
        return dest_dir / "news.db"

    monkeypatch.setattr(mwm.tempfile, "mkdtemp", lambda prefix="": str(made))
    monkeypatch.setattr(mwm, "copy_live_store", fake_copy)
    monkeypatch.setattr(news_cli, "main", lambda argv, **k: 0)
    mwm.main(["--cycles", "1", "--out", str(tmp_path / "mem.jsonl")])
    assert not made.exists()
