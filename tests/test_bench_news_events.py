"""Market-level news event study (Task 4.3a) on synthetic events and index bars."""

import sqlite3

import numpy as np
import pandas as pd
import pytest

from stock_advisor.bench import ledger
from stock_advisor.bench import news_events as ne

N_BARS = 1500
JUMP = 0.02


def _bars(opens_hour: float, seed: int, jump_bars=()) -> pd.DataFrame:
    """Daily index bars: open = previous close; a planted jump on the given bars' open-to-close."""
    rng = np.random.default_rng(seed)
    dates = pd.bdate_range("2010-01-04", periods=N_BARS)
    r = rng.normal(0, 0.01, N_BARS)
    r[list(jump_bars)] += JUMP
    open_ = 100 * np.exp(np.concatenate([[0.0], np.cumsum(r)[:-1]]))
    close = open_ * np.exp(r)
    opens_at = (dates + pd.Timedelta(hours=opens_hour)).tz_localize("UTC")
    return pd.DataFrame({"open": open_, "close": close, "opens_at": opens_at}, index=dates)


@pytest.fixture()
def world():
    rng = np.random.default_rng(7)
    dates = pd.bdate_range("2010-01-04", periods=N_BARS)
    war_days = np.sort(rng.choice(np.arange(300, N_BARS - 10), 60, replace=False))
    other_days = rng.choice(np.setdiff1d(np.arange(300, N_BARS - 10), war_days), 150)
    # Published at 07:00 UTC, after the Hong Kong open (01:30 UTC) and before the US open
    # (14:30 UTC): Hong Kong trades it at the next session, the US the same day.
    rows = [(dates[d] + pd.Timedelta(hours=7), "war_conflict", 3, 0.0, True) for d in war_days]
    rows += [(dates[d] + pd.Timedelta(hours=7), "other", int(rng.integers(1, 8)),
              float(rng.normal()), True) for d in other_days]
    events = pd.DataFrame(rows, columns=["time", "category", "n_sources", "tone", "timed"])
    events["time"] = events["time"].dt.tz_localize("UTC")
    bars = {("^HSI", "1d"): _bars(1.5, 1, war_days + 1),  # next session's open
            ("^GSPC", "1d"): _bars(14.5, 2, war_days)}  # same day's open
    return events.sort_values("time", ignore_index=True), bars, war_days


@pytest.fixture()
def ledger_path(tmp_path):
    path = tmp_path / "signals.csv"
    path.write_text(",".join(ledger.COLUMNS) + "\n", encoding="utf-8")
    return path


def _planned(ledger_path, tmp_path):
    ne.plan_rows(ledger_path, transactions_path=tmp_path / "none.csv")
    return ledger.read_rows(ledger_path)


def test_kind_masks_split_each_dimension():
    ev = pd.DataFrame({"category": ["war_conflict", "other", "other"],
                       "tone": [0.4, -0.2, 0.0], "n_sources": [1, 3, 9]})
    assert ne.kind_mask(ev, "category=war_conflict").tolist() == [True, False, False]
    assert ne.kind_mask(ev, "tone=positive").tolist() == [True, False, False]
    assert ne.kind_mask(ev, "tone=negative").tolist() == [False, True, False]
    assert ne.kind_mask(ev, "sources=1").tolist() == [True, False, False]
    assert ne.kind_mask(ev, "sources=2-4").tolist() == [False, True, False]
    assert ne.kind_mask(ev, "sources=5+").tolist() == [False, False, True]


def test_plan_rows_one_per_kind_index_and_horizon_once(ledger_path, tmp_path):
    rows = _planned(ledger_path, tmp_path)
    assert len(rows) == len(ne.KINDS) * 2 * 3
    assert {r["status"] for r in rows} == {"planned"}
    assert {r["horizon"] for r in rows} == {"1h", "1d", "5d"}
    assert {r["universe"] for r in rows} == {"Hang Seng Index", "S&P 500 index"}
    assert all("exploratory" in r["reason"] for r in rows if r["horizon"] == "1h")
    assert not any("exploratory" in r["reason"] for r in rows if r["horizon"] != "1h")
    assert ne.plan_rows(ledger_path, transactions_path=tmp_path / "none.csv") == []


def test_event_starts_at_first_open_after_it(world):
    events, bars, war_days = world
    war = events[events["category"] == "war_conflict"]
    hk_bars, us_bars = bars[("^HSI", "1d")], bars[("^GSPC", "1d")]
    hk = ne.study(ne.start_bars(war, hk_bars), hk_bars, "1d", "^HSI")
    us = ne.study(ne.start_bars(war, us_bars), us_bars, "1d", "^GSPC")
    assert sorted(hk.events["bar"]) == sorted(war_days + 1)
    assert sorted(us.events["bar"]) == sorted(war_days)
    early = war.assign(time=war["time"] - pd.Timedelta(days=3650))  # before the first bar
    assert (ne.start_bars(early, hk_bars) == -1).all()


def test_date_only_event_starts_after_its_date(world):
    # A date-only story (stamped 00:00 UTC) may come after that day's Hong Kong open
    # (01:30 UTC), so it starts at the next session, not the same morning (Task 5.1 review).
    _, bars, _ = world
    hk_bars = bars[("^HSI", "1d")]
    day = hk_bars.index[400]
    ev = pd.DataFrame({"time": [pd.Timestamp(day, tz="UTC")] * 2, "timed": [False, True]})
    assert ne.start_bars(ev, hk_bars).tolist() == [401, 400]


def test_planted_kind_passes_and_null_kinds_fail(world, ledger_path, tmp_path):
    events, bars, _ = world
    table = ne.run(events, bars, _planned(ledger_path, tmp_path)).set_index(
        ["index", "horizon", "kind"])
    for index in ("^HSI", "^GSPC"):
        hit = table.loc[(index, "1d", "category=war_conflict")]
        assert hit["status"] == "passed" and hit["t_kp"] > 3 and hit["by_pass"]
        assert table.loc[(index, "1d", "category=other"), "status"] == "failed"
        assert table.loc[(index, "1d", "category=terrorism"), "status"].startswith("skipped")
        # no 60m bars given: the exploratory hourly rows are skipped, never passed
        assert table.loc[(index, "1h", "category=war_conflict"), "status"] == "skipped"
    assert not ((table["status"] == "passed") & table["exploratory"]).any()


def test_hourly_rows_are_exploratory_and_skip_untimed_events(world, ledger_path, tmp_path):
    events, bars, war_days = world
    events = events.copy()
    events.loc[events["category"] == "war_conflict", "timed"] = False
    hourly = bars[("^GSPC", "1d")]  # any bar series stands in for 60m bars
    table = ne.run(events, {**bars, ("^GSPC", "60m"): hourly},
                   _planned(ledger_path, tmp_path)).set_index(["index", "horizon", "kind"])
    assert table.loc[("^GSPC", "1h", "category=other"), "status"] == "exploratory"
    assert table.loc[("^GSPC", "1h", "category=war_conflict"), "status"].startswith("skipped")
    assert not table.loc[("^GSPC", "1h", "category=other"), "by_pass"]


def test_kind_without_planned_row_is_skipped(world, ledger_path, tmp_path):
    events, bars, _ = world
    rows = [r for r in _planned(ledger_path, tmp_path)
            if r["variant"] != "category=war_conflict on ^HSI"]
    table = ne.run(events, bars, rows).set_index(["index", "horizon", "kind"])
    row = table.loc[("^HSI", "1d", "category=war_conflict")]
    assert row["status"] == "skipped" and row["note"] == "no planned ledger row"


def test_rerun_retests_rows_that_hold_a_result(world, ledger_path, tmp_path):
    # Task 5.2: the bug-fix rerun found every row already failed or passed, so all were skipped
    events, bars, _ = world
    rows = [{**r, "status": "failed"} for r in _planned(ledger_path, tmp_path)]
    assert set(ne.run(events, bars, rows)["status"]) == {"skipped"}
    table = ne.run(events, bars, rows, rerun=True).set_index(["index", "horizon", "kind"])
    assert table.loc[("^HSI", "1d", "category=war_conflict"), "status"] == "passed"


def test_load_events_reads_tone_sources_and_timing():
    conn = sqlite3.connect(":memory:")
    conn.executescript("""
        CREATE TABLE items (id TEXT, time_precision TEXT);
        CREATE TABLE scores (item_id TEXT, tone REAL, event_id TEXT);
        CREATE TABLE events (id TEXT, started_at TEXT, category TEXT, n_sources INTEGER);
        CREATE INDEX idx_events_time ON events (started_at);
        INSERT INTO items VALUES ('a','exact'),('b','day'),('c','day');
        INSERT INTO scores VALUES ('a',0.6,'e1'),('b',-0.2,'e1'),('c',-0.5,'e2');
        INSERT INTO events VALUES ('e1','2024-10-02T03:00:00.000000+00:00','war_conflict',2),
                                  ('e2','2024-11-05T00:00:00.000000+00:00','other',NULL);
    """)
    ev = ne.load_events(conn).set_index("category")
    assert ev.loc["war_conflict", "tone"] == pytest.approx(0.2)
    assert bool(ev.loc["war_conflict", "timed"]) and not bool(ev.loc["other", "timed"])
    assert ev.loc["other", "n_sources"] == 1
    assert ev.loc["war_conflict", "time"] == pd.Timestamp("2024-10-02 03:00", tz="UTC")
    assert len(ne.load_events(conn, "2024-10-01", "2024-11-01")) == 1


def test_write_result_writes_markdown_and_csv(world, ledger_path, tmp_path):
    events, bars, _ = world
    table = ne.run(events, bars, _planned(ledger_path, tmp_path))
    path = ne.write_result(table, tmp_path / "out", ["synthetic"])
    text = path.read_text(encoding="utf-8")
    assert "| ^HSI | 1d | category=war_conflict |" in text and "passed" in text
    assert len(pd.read_csv(tmp_path / "out" / "results.csv")) == len(table)
