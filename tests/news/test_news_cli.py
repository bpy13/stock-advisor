"""Tests for the news CLI and watcher: fake sources and models, tmp_path store, no network."""

from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from stock_advisor import news_cli
from stock_advisor.news import analysis as A
from stock_advisor.news import categories
from stock_advisor.news.model import FittedFile, load_fitted
from stock_advisor.news.models import NewsItem
from stock_advisor.news.scoring import EMBED_DIM
from stock_advisor.news.store import NewsStore
from stock_advisor.news_backtest_cli import BacktestResults
from tests.news.test_analysis import (
    DIM,
    FakeEmbedder,
    FakeFinBert,
    add_event,
    fit_and_save,
    label_severe,
    past_history,
)

NOW = datetime.now(timezone.utc)  # the CLI uses the real clock; events are placed relative to it
UNPROVEN = "\u26a0 unproven"
EMPTY_FITTED = FittedFile("2026-01-01T00:00:00+00:00", 0, {})  # no models: predictions are n/a


def price_loader(symbol, interval):
    return None


def run_cli(db, argv, reactions, proven=(), **kwargs):
    """Run the CLI on a tmp store. With reactions, fit and load models like the backtest does;
    without, an empty reaction table and an empty fitted file (never the real data files)."""
    lines = []
    results = BacktestResults({"results": [
        {"target": t, "horizon": h, "proven": True} for t, h in proven]})
    if reactions is None:
        reactions, fitted = pd.DataFrame(columns=A.REACTION_COLUMNS), EMPTY_FITTED
    else:
        with NewsStore(db) as store:
            path = fit_and_save(store, reactions, Path(db).with_name("fitted.pkl"))
        fitted = load_fitted(path)
    code = news_cli.main(["--db", str(db), "--targets", "^GSPC", "^HSI", *argv],
                         price_loader=price_loader, results=results, reactions=reactions,
                         fitted=fitted, out=lines.append, **kwargs)
    return code, "\n".join(lines)


def seed_store(path, with_history=True):
    """A store with one fresh war event; optionally 45 past events (see past_history)."""
    with NewsStore(path) as store:
        if with_history:
            vec, reactions = past_history(store)
        else:
            # Full-size vector, orthogonal to the all-ones vector of FakeEmbedder, so fresh
            # headlines start their own event instead of joining this one.
            vec, reactions = np.where(np.arange(EMBED_DIM) % 2, 1.0, -1.0), None
        add_event(store, "now", NOW - timedelta(hours=1), vec, title="Missiles hit port city",
                  source="guardian", summary="HIDDEN-SUMMARY", url="https://guardian.test/a")
    return reactions


def test_report_with_history_shows_everything(tmp_path):
    db = tmp_path / "news.db"
    reactions = seed_store(db)
    code, text = run_cli(db, [], reactions)
    assert code == 0
    assert "war_conflict" in text and "SEVERE" in text
    assert "Missiles hit port city" in text and "https://guardian.test/a" in text
    assert "HIDDEN-SUMMARY" not in text  # Guardian: headline and link only
    assert "sources: guardian" in text
    assert text.count("    20") >= 5  # five similar past events, each starting with its date
    assert "^GSPC: 1m" in text and "1h" in text and "1d" in text and "80% range" in text
    assert "action: hold" in text and UNPROVEN in text
    assert "reduce" not in text and "exit within" not in text  # no sell advice from news
    assert "window:" in text
    assert "fitted target/horizon pairs" in text


def test_proven_target_drops_the_warning_on_the_action_line(tmp_path):
    db = tmp_path / "news.db"
    reactions = seed_store(db)
    proven = [(t, h) for t in ("^GSPC", "^HSI") for h in ("1m", "1h", "1d")]
    _, text = run_cli(db, [], reactions, proven=proven)
    assert "action: hold" in text and "reduce" not in text
    assert UNPROVEN not in text


def test_report_with_no_history_says_so_and_does_not_crash(tmp_path):
    db = tmp_path / "news.db"
    seed_store(db, with_history=False)
    code, text = run_cli(db, [], None)
    assert code == 0
    assert "no fitted model yet" in text
    assert "none yet (not enough history" in text
    assert "1d n/a" in text and "action: hold (no prediction yet)" in text


def test_empty_store_prints_a_hint(tmp_path):
    code, text = run_cli(tmp_path / "news.db", [], None)
    assert code == 0 and "0 found" in text and "--collect" in text


def test_limit_hides_extra_events(tmp_path):
    db = tmp_path / "news.db"
    with NewsStore(db) as store:
        for k in range(3):
            add_event(store, f"e{k}", NOW - timedelta(hours=k + 1),
                      np.roll(np.arange(1, DIM + 1), k))
    _, text = run_cli(db, ["--limit", "1"], None)
    assert "3 found, showing 1" in text and "2 more events not shown" in text


# ---- collect and watch ---------------------------------------------------------------------------


class FakeSource:
    def __init__(self, name, items=()):
        self.name = name
        self.items = list(items)
        self.calls = 0

    def fetch_recent(self):
        self.calls += 1
        return list(self.items)


@pytest.fixture()
def war_centroids(monkeypatch):
    """Make every fake headline (all-ones vector) closest to war_conflict, a macro category."""
    names = categories._centroid_names
    rng = np.random.default_rng(2)
    matrix = rng.normal(size=(len(names), EMBED_DIM)).astype(np.float32)
    matrix[names.index("war_conflict")] = 1.0
    matrix /= np.linalg.norm(matrix, axis=1, keepdims=True)
    monkeypatch.setattr(categories, "_centroids", matrix)


def fresh_item(n):
    return NewsItem("fake", datetime.now(timezone.utc) - timedelta(minutes=n),
                    f"Border clash escalates {n}", url=f"https://news.test/{n}")


def test_collect_scores_and_shows_new_event(tmp_path, war_centroids):
    db = tmp_path / "news.db"
    sources = A.WatchSources(fast=[FakeSource("fake", [fresh_item(1), fresh_item(2)])])
    code, text = run_cli(db, ["--collect"], None, sources=sources, finbert=FakeFinBert(),
                         embedder=FakeEmbedder())
    assert code == 0
    assert "Collected 2 new headlines" in text
    assert "Scored 2 items, categorized 2, placed 2 in events." in text
    assert "Border clash escalates" in text and "war_conflict" in text


def test_watch_prints_only_new_severe_events_and_calls_the_hook(tmp_path, war_centroids):
    db = tmp_path / "news.db"
    seed_store(db, with_history=False)  # one severe event already known
    source = FakeSource("fake")
    sources = A.WatchSources(fast=[source], slow=[FakeSource("slow")])
    sleeps, hooked = [], []

    def sleeper(seconds):
        sleeps.append(seconds)
        if len(sleeps) == 1:  # between cycles 1 and 2 a story breaks
            source.items = [fresh_item(1), fresh_item(2), fresh_item(3)]
            with NewsStore(db) as store:  # ... and one of its stories is labelled severity 3
                label_severe(store, source.items[0].id)

    code, text = run_cli(db, ["--watch"], None, sources=sources, finbert=FakeFinBert(),
                         embedder=FakeEmbedder(), sleep=sleeper, max_cycles=3, background_slow=False,
                         on_new_events=lambda analyses: hooked.append(list(analyses)))
    assert code == 0
    assert "1 severe events already known" in text
    assert text.count("Border clash escalates") >= 1
    assert text.count("SEVERE") == 1  # the event known before the watch is not printed
    assert "  Missiles hit port city\n" not in text
    assert len(hooked) == 1 and len(hooked[0]) == 1  # one call, one new event, cycle 3 repeats nothing
    assert hooked[0][0].severe
    assert sleeps and all(s >= 1 for s in sleeps)


def test_isolated_watch_analyzes_new_severe_events_in_the_child_only(tmp_path, war_centroids,
                                                                     monkeypatch):
    """Task R29: with `isolate`, the watcher never builds the model in its own process."""
    db = tmp_path / "news.db"
    seed_store(db, with_history=False)
    source = FakeSource("fake")
    sources = A.WatchSources(fast=[source], slow=[FakeSource("slow")])
    handed, in_child = [], [False]
    real_refresh = A.NewsAnalyzer.refresh

    def fake_child(self, events):  # stands in for the child process
        handed.append([e.id for e in events])
        in_child[0] = True
        try:
            return self.analyze_events(events)
        finally:
            in_child[0] = False

    def checked_refresh(self):
        assert in_child[0], "the watcher built the model in its own process"
        real_refresh(self)

    def sleeper(seconds):
        source.items = [fresh_item(1)]
        with NewsStore(db) as store:
            label_severe(store, source.items[0].id)

    monkeypatch.setattr(A.NewsAnalyzer, "analyze_in_child", fake_child)
    monkeypatch.setattr(A.NewsAnalyzer, "refresh", checked_refresh)
    hooked = []
    code, text = run_cli(db, ["--watch"], None, sources=sources, finbert=FakeFinBert(),
                         embedder=FakeEmbedder(), sleep=sleeper, max_cycles=2,
                         background_slow=False, isolate=True,
                         on_new_events=lambda analyses: hooked.append(list(analyses)))
    assert code == 0
    assert len(handed) == 1 and len(handed[0]) == 1
    assert len(hooked) == 1 and hooked[0][0].event_id == handed[0][0]


def test_watch_cycle_with_a_research_inbox_item_sends_no_telegram(tmp_path, war_centroids):
    # The owner's shares are not market news: never scored, never an event, never an alert.
    from stock_advisor.news import notify

    class Api:
        calls = 0

        def __call__(self, url, **kwargs):
            Api.calls += 1
            raise AssertionError("no Telegram call expected")

    db = tmp_path / "news.db"
    seed_store(db, with_history=False)
    shared = [NewsItem("research_inbox", datetime.now(timezone.utc) - timedelta(minutes=n),
                       f"Border clash escalates {n}", url=f"https://share.test/{n}")
              for n in (1, 2, 3)]
    sources = A.WatchSources(fast=[FakeSource("research_inbox", shared)])
    with NewsStore(db) as store:
        notifier = notify.TelegramNotifier(store, notify.TelegramClient("1:T", post=Api(),
                                                                       get=Api()), "42", 10)
    code, _ = run_cli(db, ["--watch"], None, sources=sources, finbert=FakeFinBert(),
                      embedder=FakeEmbedder(), sleep=lambda s: None, max_cycles=2,
                      background_slow=False, on_new_events=notifier)
    assert code == 0 and Api.calls == 0
    with NewsStore(db) as store:
        assert all(store.get_score(i.id) is None for i in shared)


def test_watch_slow_group_runs_on_its_own_schedule(tmp_path):
    db = tmp_path / "news.db"
    fast, slow = FakeSource("fast"), FakeSource("slow")
    ticks = iter(range(0, 10_000, 60))  # a fake clock that moves 60 s per call
    news_cli.main(["--db", str(db), "--watch", "--targets", "^GSPC"],
                  sources=A.WatchSources([fast], [slow]), price_loader=price_loader,
                  results=BacktestResults({}),
                  reactions=pd.DataFrame(columns=A.REACTION_COLUMNS), fitted=EMPTY_FITTED,
                  finbert=FakeFinBert(),
                  embedder=FakeEmbedder(), out=lambda *_: None, sleep=lambda s: None,
                  clock=lambda: float(next(ticks)), max_cycles=10, slow_interval=300,
                  background_slow=False)
    assert fast.calls == 10
    assert 2 <= slow.calls < 10  # first cycle, then roughly every fifth


def test_watch_logs_one_line_per_poll_with_stories_fetched_per_source(tmp_path, war_centroids,
                                                                     caplog):
    # The wrapper reads silence in the log as "stuck", so every poll must write a line,
    # and the line must say what each source returned (2026-11-17: six silent days).
    db = tmp_path / "news.db"
    sources = A.WatchSources(fast=[FakeSource("rss", [fresh_item(1), fresh_item(2)]),
                                   FakeSource("yahoo")],
                             slow=[FakeSource("guardian", [fresh_item(3)])])
    with caplog.at_level(logging.INFO):
        run_cli(db, ["--watch"], None, sources=sources, finbert=FakeFinBert(),
                embedder=FakeEmbedder(), sleep=lambda s: None, max_cycles=2,
                background_slow=False)
    polls = [r.getMessage() for r in caplog.records if r.getMessage().startswith("cycle:")]
    assert len(polls) == 2
    assert "fetched rss 2, yahoo 0" in polls[0]
    assert "fetched rss 2, yahoo 0" in polls[1]  # fetched counts repeats, not only new ones
    assert any("slow poll" in r.getMessage() and "fetched guardian 1" in r.getMessage()
               for r in caplog.records)


def test_memory_trend_formats_the_size_and_its_change():
    readings = iter([1500 * 2**20, 1503.4 * 2**20, 1490 * 2**20, None])
    trend = news_cli.MemoryTrend(reader=lambda: next(readings))
    assert trend.note() == "memory 1500 MB (+0)"
    assert trend.note() == "memory 1503 MB (+3)"
    assert trend.note() == "memory 1490 MB (-13)"
    assert trend.note() == "memory n/a"  # an unreadable size (not Windows) never fails the cycle


def test_memory_trend_warns_after_ten_cycles_of_growth_over_20_mb(caplog):
    sizes = [1000 + 21 * n for n in range(11)]  # 10 rises of 21 MB after the first reading
    sizes += [sizes[-1] + 21, sizes[-1] + 21 + 5]  # a small rise breaks the run
    readings = iter(s * 2**20 for s in sizes)
    trend = news_cli.MemoryTrend(reader=lambda: next(readings))
    with caplog.at_level(logging.WARNING):
        for _ in range(10):
            trend.note()
        assert not caplog.records  # 9 rises so far
        trend.note()  # the 10th rise
        warnings = [r.getMessage() for r in caplog.records]
        assert len(warnings) == 1
        assert "memory grew 10 cycles in a row" in warnings[0] and "1000 to 1210 MB" in warnings[0]
        trend.note()  # an 11th rise starts a new count: no second warning yet
        trend.note()  # +5 MB ends the run
        assert len(caplog.records) == 1


def test_every_cycle_line_carries_the_memory(tmp_path, war_centroids, caplog, monkeypatch):
    readings = iter([700, 712, 709])
    monkeypatch.setattr(news_cli.memory_guard, "private_bytes",
                        lambda: next(readings) * 2**20)
    sources = A.WatchSources(fast=[FakeSource("rss", [fresh_item(1)])])
    with caplog.at_level(logging.INFO):
        run_cli(tmp_path / "news.db", ["--watch"], None, sources=sources, finbert=FakeFinBert(),
                embedder=FakeEmbedder(), sleep=lambda s: None, max_cycles=3,
                background_slow=False, memory_trend=news_cli.MemoryTrend(
                    reader=news_cli.memory_guard.private_bytes))
    polls = [r.getMessage() for r in caplog.records if r.getMessage().startswith("cycle:")]
    assert [p.split("; ")[-1] for p in polls] == [
        "memory 700 MB (+0)", "memory 712 MB (+12)", "memory 709 MB (-3)"]


class OneEventPerHeadline:
    """Each "... <n>" headline gets its own direction (so its own event), still nearest the
    war_conflict centroid (all ones) of the `war_centroids` fixture."""

    def encode(self, texts, **kwargs):
        rows = np.zeros((len(texts), EMBED_DIM), dtype=np.float32)
        for row, text in zip(rows, texts):
            row[:] = 0.5 / np.sqrt(EMBED_DIM)
            row[int(text.rsplit(" ", 1)[-1]) % EMBED_DIM] += 0.866
        return rows


def test_watcher_memory_stays_flat_over_many_cycles_of_new_severe_events(
        tmp_path, war_centroids, monkeypatch, caplog):
    """Round 26 Task 1.2: the input that grew the watcher was a new severe event, which built the
    event model in the watcher and kept it (Task R29). With `isolate`, each batch goes to a child
    (here a throwaway analyzer, as the child is a throwaway process): the watcher's own analyzer
    never holds a model, and Python memory stops growing after a warm-up. tracemalloc counts only
    Python allocations, so the test is stable; native buffers are covered by the live memory line."""
    import gc
    import tracemalloc

    cycles, warm_up = 30, 8
    db = tmp_path / "news.db"
    seed_store(db, with_history=False)
    source = FakeSource("fake")
    sources = A.WatchSources(fast=[source])
    analyzers, sizes, analyzed = [], [], []

    def child(self, events):  # a fresh analyzer per batch, dropped afterwards, as the child process
        throwaway = A.NewsAnalyzer(self.store, self.targets, results=self.results,
                                   reactions=self._fixed_reactions, fitted=self._fixed_fitted,
                                   price_loader=self.price_loader)
        return throwaway.analyze_events(events)

    real_init = A.NewsAnalyzer.__init__

    def recording_init(self, *a, **k):
        real_init(self, *a, **k)
        if not analyzers:  # the watcher's own analyzer only; keeping the throwaways would grow
            analyzers.append(self)

    def sleeper(seconds):  # after each cycle: measure, then a new severe story for the next one
        gc.collect()
        sizes.append(tracemalloc.get_traced_memory()[0])
        n = len(sizes)
        source.items = [fresh_item(n)]
        with NewsStore(db) as store:
            label_severe(store, source.items[0].id)

    monkeypatch.setattr(A.NewsAnalyzer, "analyze_in_child", child)
    monkeypatch.setattr(A.NewsAnalyzer, "__init__", recording_init)
    tracemalloc.start()
    try:
        code, _ = run_cli(db, ["--watch"], None, sources=sources, finbert=FakeFinBert(),
                          embedder=OneEventPerHeadline(), sleep=sleeper, max_cycles=cycles + 1,
                          background_slow=False, isolate=True,
                          on_new_events=lambda analyses: analyzed.extend(a.event_id for a in analyses))
    finally:
        tracemalloc.stop()
    assert code == 0
    assert not [r for r in caplog.records if "failed" in r.getMessage()]
    assert len(analyzed) == cycles  # the input really was a new severe event, every cycle
    assert analyzers[0].model is None  # the watcher's own analyzer never built the model
    growth_kb = (sizes[-1] - sizes[warm_up]) / 1024
    # Measured -14 KB over the 22 cycles after the warm-up. Keeping each batch's analyzer alive
    # measured 3.4 MB here, so the 1 MB bound catches a model kept per cycle; a model kept once
    # in the watcher is caught by the `model is None` check above.
    assert growth_kb < 1024, f"Python memory grew {growth_kb:.0f} KB after the warm-up"


def test_watch_survives_a_failing_cycle_and_a_failing_hook(tmp_path, war_centroids, caplog):
    db = tmp_path / "news.db"
    seed_store(db, with_history=False)
    source = FakeSource("fake", [fresh_item(1), fresh_item(2), fresh_item(3)])
    with NewsStore(db) as store:  # one story of the new event is labelled severity 3
        label_severe(store, source.items[0].id)
    sources = A.WatchSources(fast=[source])
    calls = {"n": 0}

    def hook(analyses):
        calls["n"] += 1
        raise RuntimeError("telegram down")

    with caplog.at_level(logging.WARNING):
        code, text = run_cli(db, ["--watch"], None, sources=sources, finbert=FakeFinBert(),
                             embedder=FakeEmbedder(), sleep=lambda s: None, max_cycles=2, background_slow=False,
                             on_new_events=hook)
    assert code == 0 and calls["n"] == 1
    assert "on_new_events failed" in caplog.text


def test_watch_warns_when_the_wal_keeps_growing(tmp_path, monkeypatch, caplog):
    # A WAL that never restarts means some connection holds a read; the log line dates it.
    db = tmp_path / "news.db"
    run_kw = dict(sources=A.WatchSources(fast=[FakeSource("rss", [fresh_item(1)])]),
                  finbert=FakeFinBert(), embedder=FakeEmbedder(), sleep=lambda s: None,
                  max_cycles=1, background_slow=False)
    with caplog.at_level(logging.WARNING):
        run_cli(db, ["--watch"], None, **run_kw)
    assert "news.db-wal" not in caplog.text  # a small WAL is normal
    monkeypatch.setattr(news_cli, "WAL_WARN_FRAMES", 0)
    with caplog.at_level(logging.WARNING):
        run_cli(db, ["--watch"], None, **run_kw)
    assert "news.db-wal" in caplog.text


def test_failed_wal_checkpoint_is_logged_and_never_raises(caplog):
    # The watcher calls this every cycle; a locked or broken store must not end the watcher.
    class BrokenStore:
        def checkpoint(self):
            raise RuntimeError("database is locked")

    with caplog.at_level(logging.WARNING):
        news_cli._check_wal(BrokenStore())
    assert "WAL checkpoint failed (RuntimeError: database is locked)" in caplog.text


def test_watch_stops_cleanly_on_ctrl_c(tmp_path):
    db = tmp_path / "news.db"

    def interrupt(seconds):
        raise KeyboardInterrupt

    code, text = run_cli(db, ["--watch"], None,
                         sources=A.WatchSources(fast=[FakeSource("fast")]),
                         finbert=FakeFinBert(), embedder=FakeEmbedder(), sleep=interrupt)
    assert code == 0 and "Stopped." in text


def test_gdelt_is_skipped_while_the_backfill_runs_it(tmp_path, monkeypatch):
    monkeypatch.setattr(A, "gdelt_busy", lambda *a, **k: True)
    gdelt, other = FakeSource("gdelt"), FakeSource("other")
    with NewsStore(tmp_path / "n.db") as store:
        A.collect_group(store, [gdelt, other], skip_gdelt=A.gdelt_busy())
    assert gdelt.calls == 0 and other.calls == 1


def test_watch_calls_the_daily_job_every_cycle_and_survives_its_failure(tmp_path, caplog):
    calls = []

    def daily():
        calls.append(1)
        raise RuntimeError("boom")

    with caplog.at_level(logging.WARNING):
        code, _ = run_cli(tmp_path / "news.db", ["--watch"], None,
                          sources=A.WatchSources(fast=[FakeSource("fast")]),
                          finbert=FakeFinBert(), embedder=FakeEmbedder(), sleep=lambda s: None,
                          max_cycles=2, background_slow=False, daily_job=daily)
    assert code == 0 and len(calls) == 2
    assert "daily job failed" in caplog.text
