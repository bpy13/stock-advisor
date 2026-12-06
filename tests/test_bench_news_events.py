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


# --- Round 2 (plan 2026-12-07, Task 3.2a) ----------------------------------------------------

STOCK_BARS = 1200


def _stock_world(seed: int, drift: float, n_events: int = 400):
    """Hong Kong and US stocks around their own index; `n_events` stock-sessions get a severe
    results story with a random tone sign, and the stock's open moves by `drift` times that
    sign from the second open after the session onwards (the first tradable open is untouched)."""
    rng = np.random.default_rng(seed)
    dates = pd.bdate_range("2012-01-02", periods=STOCK_BARS)
    index_bars, rows = {}, []
    for market, index, hour in (("HK", "^HSI", 1.5), ("US", "^GSPC", 14.5)):
        m = rng.normal(0, 0.01, STOCK_BARS)
        index_open = 100 * np.exp(np.cumsum(m))
        index_bars[index] = pd.DataFrame(
            {"open": index_open, "close": index_open,
             "opens_at": (dates + pd.Timedelta(hours=hour)).tz_localize("UTC")},
            index=dates.as_unit("ms"))  # the price store's unit; the table's dates are ns
        for k in range(10):
            symbol = f"{market}{k}"
            step = np.zeros(STOCK_BARS)
            sev = np.zeros(STOCK_BARS, int)
            tone = np.full(STOCK_BARS, np.nan)
            for s in rng.choice(np.arange(300, STOCK_BARS - 30), n_events // 20, replace=False):
                sign = rng.choice([-1.0, 1.0])
                sev[s], tone[s] = 3, sign * rng.uniform(0.2, 0.9)
                step[s + 2] += drift * sign
            r = 1.1 * m + rng.normal(0, 0.01, STOCK_BARS) + step
            open_ = 50 * np.exp(np.cumsum(r))
            rows.append(pd.DataFrame({
                "symbol": symbol, "market": market, "date": dates, "open": open_,
                "ret_1d": pd.Series(open_).pct_change().to_numpy(), "news_n": (sev > 0) * 1,
                "news_sev": sev, "news_types": np.where(sev > 0, "results", ""),
                "news_tone": tone}))
    return pd.concat(rows, ignore_index=True), index_bars


def _stock_t(table, index_bars, horizon):
    ev = ne.stock_events(table, "news_severe", "tone", horizon)
    return ne.stock_study(ev, ne.stock_panels(table, index_bars), ne.SESSIONS[horizon])


def test_stock_events_take_set_nonzero_scores_with_their_sign():
    table = pd.DataFrame({"symbol": ["A"] * 4, "market": "US",
                          "date": pd.bdate_range("2020-01-01", periods=4),
                          "news_sev": [3, 3, 0, 3], "news_types": "",
                          "news_tone": [0.5, 0.0, np.nan, -0.2], "ret_1d": 0.0})
    ev = ne.stock_events(table, "news_severe", "tone", "1d")
    assert ev["direction"].tolist() == [1.0, -1.0]  # a score of 0 is no event


def test_planted_drift_in_score_direction_gives_t_above_3():
    table, index_bars = _stock_world(3, 0.01)
    for horizon in ("1d", "5d"):
        res = _stock_t(table, index_bars, horizon)
        assert res["n"] > 300 and res["t_kp"] > 3 and res["mean_car"] > 0.005


def test_twenty_session_horizon_runs():
    table, index_bars = _stock_world(4, 0.03)
    res = _stock_t(table, index_bars, "20d")
    assert res["n"] > 300 and np.isfinite(res["t_kp"]) and res["t_kp"] > 3


def test_no_drift_rarely_reaches_3():
    big = sum(abs(_stock_t(*_stock_world(seed, 0.0, 200), "5d")["t_kp"]) >= 3
              for seed in range(100))
    assert big <= 5


def test_holdout_sessions_never_read(monkeypatch):
    # The study only sees the bars it is given: a stock table cut at the hold-out start leaves
    # events too close to it without a full window, so they drop out instead of reading on.
    table, index_bars = _stock_world(5, 0.01)
    cut = table["date"].sort_values().unique()[-10]
    short = table[table["date"] < cut]
    bars = {k: v[v.index < cut] for k, v in index_bars.items()}
    ev = ne.stock_events(short, "news_severe", "tone", "20d")
    res = ne.stock_study(ev, ne.stock_panels(short, bars), 20)
    late = (ev["date"] >= short["date"].sort_values().unique()[-21]).sum()
    assert res["n"] <= len(ev) - late


def test_tone_rows_start_at_the_first_open_after_the_last_story():
    # New York sessions open 14:30 UTC (09:30). Each row is the session its stories count on.
    dates = pd.bdate_range("2024-03-04", periods=5).as_unit("ms")  # Mon..Fri
    opens_at = (dates + pd.Timedelta(hours=14.5)).tz_localize("UTC")
    utc = lambda s: pd.Timestamp(s, tz="UTC")  # noqa: E731
    table = pd.DataFrame({
        "symbol": "A", "market": "US", "date": dates[1:4].as_unit("ns"),
        "news_sev": 3, "news_types": "", "news_tone": [0.5, -0.5, 0.5], "ret_1d": [0.01, -0.02, 0.03],
        "news_last": [utc("2024-03-04 21:30"),  # 16:30 Monday: counts on Tuesday, tradable Tuesday
                      utc("2024-03-06 13:00"),  # 08:00 Wednesday: tradable at Wednesday's open
                      utc("2024-03-07 17:30")],  # 08:00 and 12:30 Thursday: tradable Friday
    })
    tone = ne.stock_events(table, "news_severe", "tone", "1d")
    assert ne.event_bars(tone, dates, opens_at).tolist() == [1, 2, 4]
    # A move row is known only at its session's close: it starts at the next open.
    move = ne.stock_events(table, "news_severe", "move", "1d")
    assert ne.event_bars(move, dates, opens_at).tolist() == [2, 3, 4]


def test_minimum_counts_events_tested_not_events_found(ledger_path, tmp_path, monkeypatch):
    ledger.append_planned("news_severe", "news", "tone", "1d", "watchlist", path=ledger_path,
                          transactions_path=tmp_path / "none.csv")
    table, index_bars = _stock_world(3, 0.01)
    found = len(ne.stock_events(table, "news_severe", "tone", "1d"))
    # Every event is found; ten lack a full window, so fewer are tested than the minimum.
    monkeypatch.setattr(ne, "MIN_EVENTS", found)
    real = ne.stock_study
    monkeypatch.setattr(ne, "stock_study", lambda ev, *a: real(ev.iloc[10:], *a))
    out = ne.run_round2(ne.round2_rows(ledger.read_rows(ledger_path)), pd.DataFrame(),
                        index_bars, table).iloc[0]
    assert out["events"] == found and out["n"] < found
    assert out["status"] == "skipped" and out["note"] == f"too few events tested ({out['n']} of {found})"


def _rare_world(seed: int = 11):
    rng = np.random.default_rng(seed)
    dates = pd.bdate_range("2010-01-04", periods=N_BARS)
    days = np.sort(rng.choice(np.arange(300, N_BARS - 10), 240, replace=False))
    kinds = [("macro", 0.5), ("macro", -0.5), ("regulation", 0.5), ("regulation", -0.5)]
    rows = []
    for i, d in enumerate(days):
        etype, tone = kinds[i % 4]
        rows.append((dates[d] + pd.Timedelta(hours=7), etype, tone))
    events = pd.DataFrame(rows, columns=["time", "event_type", "tone"])
    events["time"] = events["time"].dt.tz_localize("UTC")
    events["timed"] = True
    # Positive macro moves both indices up from the first tradable open to the next one.
    pos_macro = days[0::4]
    bars = {"^HSI": _bars(1.5, 1, pos_macro + 1), "^GSPC": _bars(14.5, 2, pos_macro)}
    return events, bars


def test_rare_kind_mask_splits_type_and_tone():
    ev = pd.DataFrame({"event_type": ["macro", "macro", "regulation", "macro"],
                       "tone": [0.3, -0.3, 0.3, 0.0]})
    assert ne.rare_kind_mask(ev, "severe macro, positive tone").tolist() == [1, 0, 0, 0]
    assert ne.rare_kind_mask(ev, "severe macro, negative tone").tolist() == [0, 1, 0, 0]
    assert ne.rare_kind_mask(ev, "severe regulation, positive tone").tolist() == [0, 0, 1, 0]


def test_plan_round2_writes_16_rows_and_skips_rare_kinds(ledger_path, tmp_path):
    events, bars = _rare_world()
    added = ne.plan_round2({}, bars, events, path=ledger_path,
                           transactions_path=tmp_path / "none.csv")
    rows = ledger.read_rows(ledger_path)
    assert len(added) == 16 and {r["asked_by"] for r in rows} == {ne.ROUND2_RARE_ASKED_BY}
    assert {r["horizon"] for r in rows} == {"1d", "5d"} and {r["family"] for r in rows} == {"news"}
    # 60 event days per kind, under the 100 needed: every row is skipped, with the count
    assert {r["status"] for r in rows} == {"skipped"}
    assert rows[0]["result"] == "skipped: too few events (60)"
    assert ne.plan_round2({}, bars, events, path=ledger_path,
                          transactions_path=tmp_path / "none.csv") == []


def test_plan_round2_skips_stock_rows_with_few_events(ledger_path, tmp_path):
    ledger.append_planned("news_severe", "news", "tone", "1d", "watchlist", path=ledger_path,
                          transactions_path=tmp_path / "none.csv")
    events, bars = _rare_world()
    ne.plan_round2({"L0001": 42}, bars, events, path=ledger_path,
                   transactions_path=tmp_path / "none.csv")
    row = ledger.read_rows(ledger_path)[0]
    assert row["status"] == "skipped" and row["result"] == "skipped: too few events (42)"


def test_run_round2_clears_planted_rare_kind_only(ledger_path, tmp_path, monkeypatch):
    monkeypatch.setattr(ne, "MIN_EVENTS", 50)
    events, bars = _rare_world()
    ne.plan_round2({}, bars, events, path=ledger_path, transactions_path=tmp_path / "none.csv")
    rows = ne.round2_rows(ledger.read_rows(ledger_path))
    assert len(rows) == 16
    table = ne.run_round2(rows, events, bars, None).set_index(["variant", "horizon"])
    for index in ("^HSI", "^GSPC"):
        hit = table.loc[(f"severe macro, positive tone on {index}", "1d")]
        assert hit["status"] == "cleared gate 2" and hit["t_kp"] > 3 and hit["events"] == 60
        assert table.loc[(f"severe macro, negative tone on {index}", "1d"), "status"] == "failed"
    path = ne.write_round2(table.reset_index(), tmp_path / "out", ["synthetic"])
    text = path.read_text(encoding="utf-8")
    assert "## Per-stock news" in text and "one-sided" in text and "cleared gate 2" in text


def test_wrong_sign_is_not_a_find(ledger_path, tmp_path, monkeypatch):
    # A negative-tone kind followed by a rise: large |t| but the wrong sign, so it fails.
    monkeypatch.setattr(ne, "MIN_EVENTS", 50)
    events, bars = _rare_world()
    events.loc[events["tone"] > 0, "tone"] *= -1  # positive macro days are now negative tone
    ne.plan_round2({}, bars, events, path=ledger_path, transactions_path=tmp_path / "none.csv")
    table = ne.run_round2(ne.round2_rows(ledger.read_rows(ledger_path)), events, bars, None)
    row = table.set_index(["variant", "horizon"]).loc[("severe macro, negative tone on ^GSPC", "1d")]
    assert row["t_kp"] < -3 and row["status"] == "failed"


def test_load_rare_events_reads_severe_new_exact_macro_and_regulation():
    conn = sqlite3.connect(":memory:")
    conn.executescript("""
        CREATE TABLE items (id TEXT, published_at TEXT, time_precision TEXT);
        CREATE TABLE labels (item_id TEXT, prompt_version TEXT, status TEXT, relevant INTEGER,
                             event_type TEXT, novelty TEXT, severity INTEGER);
        CREATE TABLE scores (item_id TEXT, tone_pos REAL, tone_neg REAL);
        INSERT INTO items VALUES ('a','2020-03-02T03:00:00+00:00','exact'),
            ('b','2020-03-02T03:00:00+00:00','day'), ('c','2020-03-03T03:00:00+00:00','exact'),
            ('d','2025-01-02T03:00:00+00:00','exact'), ('e','2020-03-04T03:00:00+00:00','exact');
        INSERT INTO labels VALUES ('a','v1','ok',1,'macro','new',3),
            ('b','v1','ok',1,'macro','new',3), ('c','v1','ok',1,'regulation','new',2),
            ('d','v1','ok',1,'macro','new',3), ('e','v1','ok',1,'regulation','repeat',3);
        INSERT INTO scores VALUES ('a',0.1,0.7);
    """)
    ev = ne.load_rare_events(conn)
    assert len(ev) == 1 and ev["tone"].iloc[0] == pytest.approx(-0.6)
    assert ev["time"].iloc[0] == pd.Timestamp("2020-03-02 03:00", tz="UTC")
