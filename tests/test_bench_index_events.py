"""Index-change event study (round 12 Task 1.2) on synthetic bars, spells and changes."""

import numpy as np
import pandas as pd
import pytest

from stock_advisor.bench import index_events as ie
from stock_advisor.bench import ledger
from stock_advisor.bench.config import HOLDOUT_START

SESSIONS = pd.bdate_range("2016-01-04", "2025-03-31")
BASE = [f"M{i}" for i in range(12)]  # members throughout


def _bars(rng, n, factor, loading=0.5, scale=0.01):
    """Opens and closes of one stock: log returns = loading * factor + own noise."""
    r = loading * factor + rng.normal(0, scale, n)
    close = 50 * np.exp(np.cumsum(r))
    open_ = close * np.exp(rng.normal(0, 0.002, n))
    return open_, close


def _frame(open_, close, idx):
    return pd.DataFrame({"open": open_, "high": np.maximum(open_, close),
                         "low": np.minimum(open_, close), "close": close,
                         "volume": 1000.0}, index=idx)


def make_world(seed=0, extra=None):
    """Bars for members, additions and removals. ``extra``: symbol -> (frame) overrides.

    Events (effective dates are sessions):
    - ADD1 added 2018-06-01: guarded bars from 30 sessions before, served bars from 2016.
    - ADD2, ADD3 added together 2019-09-23, strongly correlated with each other.
    - DEL1 removed 2020-03-02, keeps trading; DEL2 removed 2021-05-03, no bars after (bought out).
    - LATE added 2024-11-25: its 20-session horizon reaches past the hold-out start.
    - NEWCO joined as OLDCO on 2017-03-01 (renamed later: `earlier_name`).
    """
    rng = np.random.default_rng(seed)
    n = len(SESSIONS)
    mkt = rng.normal(0, 0.01, n)
    pair = rng.normal(0, 0.02, n)
    served = {}
    for s in BASE + ["ADD1", "DEL1", "DEL2", "LATE", "NEWCO"]:
        served[s] = _frame(*_bars(rng, n, mkt), SESSIONS)
    for s in ("ADD2", "ADD3"):
        served[s] = _frame(*_bars(rng, n, mkt + pair, loading=1.0, scale=0.002), SESSIONS)
    served["DEL2"] = served["DEL2"][served["DEL2"].index < "2021-05-03"]
    served.update(extra or {})

    spells = pd.DataFrame([
        *[{"symbol": s, "member_from": "2016-01-04", "member_until": "", "earlier_name": ""}
          for s in BASE],
        {"symbol": "ADD1", "member_from": "2018-06-01", "member_until": "", "earlier_name": ""},
        {"symbol": "ADD2", "member_from": "2019-09-23", "member_until": "", "earlier_name": ""},
        {"symbol": "ADD3", "member_from": "2019-09-23", "member_until": "", "earlier_name": ""},
        {"symbol": "DEL1", "member_from": "2016-01-04", "member_until": "2020-03-02",
         "earlier_name": ""},
        {"symbol": "DEL2", "member_from": "2016-01-04", "member_until": "2021-05-03",
         "earlier_name": ""},
        {"symbol": "LATE", "member_from": "2024-11-25", "member_until": "", "earlier_name": ""},
        {"symbol": "NEWCO", "member_from": "2017-03-01", "member_until": "",
         "earlier_name": "OLDCO"},
    ])
    changes = pd.DataFrame([
        {"effective_date": "2018-06-01", "added": "ADD1", "removed": ""},
        {"effective_date": "2019-09-23", "added": "ADD2", "removed": ""},
        {"effective_date": "2019-09-23", "added": "ADD3", "removed": ""},
        {"effective_date": "2020-03-02", "added": "", "removed": "DEL1"},
        {"effective_date": "2021-05-03", "added": "", "removed": "DEL2"},
        {"effective_date": "2024-11-25", "added": "LATE", "removed": ""},
        {"effective_date": "2017-03-01", "added": "OLDCO", "removed": ""},
        {"effective_date": "2015-06-01", "added": "OUTSIDE", "removed": ""},
    ])
    # The guard's view: bars kept from 30 sessions before each spell.
    long = []
    for r in spells.itertuples(index=False):
        df = served[r.symbol]
        start = SESSIONS[max(SESSIONS.searchsorted(pd.Timestamp(r.member_from)) - 30, 0)]
        df = df[df.index >= start]
        long.append(df.rename_axis("date").reset_index().assign(symbol=r.symbol))
    bars = pd.concat(long, ignore_index=True)
    symbols = pd.DataFrame({"symbol": spells["symbol"], "suspect": False})
    return bars, served, spells, symbols, changes


@pytest.fixture(scope="module")
def world():
    return make_world()


@pytest.fixture(scope="module")
def inp(world):
    return ie.prepare(*world)


def _row(ev, ticker):
    return ev.set_index("ticker").loc[ticker]


def test_no_bar_from_holdout_start_is_read(world, inp):
    assert inp.sessions.max() < pd.Timestamp(HOLDOUT_START)
    assert (inp.served_open.index < pd.Timestamp(HOLDOUT_START)).all()
    # Wild values after the cut change nothing.
    bars, served, *rest = world
    late = pd.to_datetime(bars["date"]) >= HOLDOUT_START
    bars2 = bars.copy()
    bars2.loc[late, ["open", "close"]] = 1e6
    served2 = {s: df.assign(open=np.where(df.index >= HOLDOUT_START, 1e6, df["open"]))
               for s, df in served.items()}
    a = ie.study(inp, "add_post", "5d")
    b = ie.study(ie.prepare(bars2, served2, *rest), "add_post", "5d")
    pd.testing.assert_frame_equal(a, b)
    assert _row(ie.study(inp, "add_post", "20d"), "LATE")["outcome"] == ie.HOLDOUT


def test_event_enters_at_the_open_after_its_effective_date(inp):
    ev = ie.study(inp, "add_post", "5d")
    r = _row(ev, "ADD1")
    assert r["outcome"] == ie.TESTED
    day = pd.Timestamp("2018-06-01")
    assert inp.sessions[r["bar"] - 1] == day and inp.sessions[r["bar"]] > day
    e, o = r["bar"], inp.open_
    peers = [s for s in o.columns if inp.member.iloc[e - 1][s] and s != "ADD1"]
    expect = np.log(o["ADD1"].iloc[e + 5] / o["ADD1"].iloc[e]) - np.mean(
        [np.log(o[s].iloc[e + 5] / o[s].iloc[e]) for s in peers])
    assert r["car"] == pytest.approx(expect)


def test_addition_window_reads_served_bars(world):
    # The guard keeps only 30 sessions before the spell; the served bars supply the window.
    bars, served, *rest = world
    assert _row(ie.study(ie.prepare(*world), "add_post", "5d"), "ADD1")["outcome"] == ie.TESTED
    no_history = dict(served, ADD1=served["ADD1"][served["ADD1"].index >= "2018-04-15"])
    out = ie.study(ie.prepare(bars, no_history, *rest), "add_post", "5d")
    assert _row(out, "ADD1")["outcome"] == ie.SHORT


def test_renamed_company_maps_through_earlier_name(inp):
    r = _row(ie.study(inp, "add_post", "5d"), "OLDCO")
    assert r["symbol"] == "NEWCO" and r["outcome"] == ie.TESTED


def test_events_outside_the_window_are_not_counted(inp):
    ev = ie.study(inp, "add_post", "5d")
    assert "OUTSIDE" not in set(ev["ticker"])


def test_two_events_on_one_date_are_corrected(inp):
    ev = ie.study(inp, "add_post", "5d")
    pair = ev[ev["ticker"].isin(["ADD2", "ADD3"])]
    assert (pair["outcome"] == ie.TESTED).all() and pair["bar"].nunique() == 1
    res = ie.score_events(inp, pair, "5d")
    assert res["r"] > 0.5
    assert abs(res["t_kp"]) < abs(res["t_bmp"])
    # Apart in time, the same two events are not corrected.
    apart = pair.assign(bar=[pair["bar"].iloc[0], pair["bar"].iloc[0] + 100])
    assert ie.score_events(inp, apart, "5d")["r"] == pytest.approx(0.0)


def test_removal_without_bars_after_is_left_out_and_counted(inp):
    ev = ie.study(inp, "del_post", "5d")
    assert _row(ev, "DEL2")["outcome"] == ie.NO_BARS_AFTER
    assert _row(ev, "DEL1")["outcome"] == ie.TESTED
    c = ie.counts(ev)
    assert c["events"] == 2 and c[ie.TESTED] == 1 and c[ie.NO_BARS_AFTER] == 1


def test_one_day_move_beyond_40_percent_is_left_out(world):
    bars, served, spells, symbols, changes = world
    df = served["ADD1"].copy()
    jump = df.index >= "2018-03-01"  # a spin-off-like fall inside the estimation window
    df.loc[jump, ["open", "high", "low", "close"]] *= 0.4
    out = ie.study(ie.prepare(bars, dict(served, ADD1=df), spells, symbols, changes),
                   "add_post", "5d")
    assert _row(out, "ADD1")["outcome"] == ie.SPIKE


def test_gap_in_the_window_is_left_out(world):
    bars, served, spells, symbols, changes = world
    df = served["ADD1"]
    holed = df[(df.index < "2017-10-02") | (df.index >= "2017-11-01")]  # 21 sessions missing
    out = ie.study(ie.prepare(bars, dict(served, ADD1=holed), spells, symbols, changes),
                   "add_post", "5d")
    assert _row(out, "ADD1")["outcome"] == ie.WINDOW_GAP


def test_suspect_symbol_is_left_out(world):
    bars, served, spells, symbols, changes = world
    sus = symbols.assign(suspect=symbols["symbol"] == "ADD1")
    out = ie.study(ie.prepare(bars, served, spells, sus, changes), "add_post", "5d")
    assert _row(out, "ADD1")["outcome"] == ie.SUSPECT


@pytest.fixture()
def ledger_path(tmp_path):
    path = tmp_path / "signals.csv"
    path.write_text(",".join(ledger.COLUMNS) + "\n", encoding="utf-8")
    return path


def test_plan_adds_four_planned_rows_once(ledger_path, tmp_path):
    added = ie.plan(ledger_path, transactions_path=tmp_path / "none.csv")
    rows = ledger.read_rows(ledger_path)
    assert len(added) == 4 and len(rows) == 4
    assert {(r["variant"], r["horizon"]) for r in rows} == {
        ("add_post", "5d"), ("add_post", "20d"), ("del_post", "5d"), ("del_post", "20d")}
    assert all(r["status"] == "planned" and r["asked_by"] == ie.ASKED_BY
               and r["family"] == "index_change" for r in rows)
    assert ie.plan(ledger_path, transactions_path=tmp_path / "none.csv") == []


def test_event_floor_counts_events_tested(inp, ledger_path, tmp_path, monkeypatch):
    ie.plan(ledger_path, transactions_path=tmp_path / "none.csv")
    rows = [r for r in ie.ledger_rows(ledger_path) if r["horizon"] == "5d"]
    # add_post 5d: 5 events in the window, 4 tested (LATE reaches the hold-out);
    # del_post 5d: 2 events, 1 tested (DEL2 has no bars after removal).
    monkeypatch.setattr(ie, "MIN_EVENTS", 2)
    table = ie.run(inp, rows).set_index("variant")
    assert table.loc["del_post", "events"] == 2 and table.loc["del_post", "n"] == 1
    assert table.loc["del_post", "status"] == "failed"
    assert "too few events" in table.loc["del_post", "note"]
    assert table.loc["add_post", "n"] >= 2 and "too few" not in table.loc["add_post", "note"]
    assert table.loc["add_post", "status"] in ("failed", "cleared gate 2")


def test_write_result(inp, ledger_path, tmp_path, monkeypatch):
    ie.plan(ledger_path, transactions_path=tmp_path / "none.csv")
    monkeypatch.setattr(ie, "MIN_EVENTS", 2)
    table = ie.run(inp, ie.ledger_rows(ledger_path))
    path = ie.write_result(table, tmp_path / "out", ["header"])
    text = path.read_text(encoding="utf-8")
    assert "| add_post | 20d |" in text and ie.NO_BARS_AFTER in text
    assert (tmp_path / "out" / "results.csv").exists()


def test_removal_whose_ticker_returns_later_counts_as_no_bars_after(world):
    """A bought-out name whose ticker trades again later is not a missing-bar case."""
    bars, served, spells, symbols, changes = world
    df = served["DEL1"]
    reused = df[(df.index < "2020-03-02") | (df.index >= "2020-04-15")]  # back after 30 sessions
    gone = (bars["symbol"] == "DEL1") & (bars["date"] >= "2020-03-02") & (bars["date"] < "2020-04-15")
    out = ie.study(ie.prepare(bars[~gone], dict(served, DEL1=reused), spells, symbols, changes),
                   "del_post", "5d")
    assert _row(out, "DEL1")["outcome"] == ie.NO_BARS_AFTER


def test_false_find_cap_counts_rows_under_the_event_floor(inp, ledger_path, tmp_path,
                                                         monkeypatch):
    ie.plan(ledger_path, transactions_path=tmp_path / "none.csv")
    seen = []

    def record(p, q):
        seen.append(len(p))
        return np.zeros(len(p), dtype=bool)

    monkeypatch.setattr(ie, "benjamini_yekutieli", record)
    monkeypatch.setattr(ie, "MIN_EVENTS", 1000)  # every row falls under the event floor
    table = ie.run(inp, ie.ledger_rows(ledger_path))
    # Rows under the floor still enter the cap; before the fix it never ran here.
    assert seen == [int(table["p"].notna().sum())] and seen[0] >= 2
    assert (table["status"] == "failed").all()
