"""Rating event study (round 22 Task 1.2) on synthetic bars and ratings."""

import numpy as np
import pandas as pd
import pytest

from stock_advisor.bench import ledger
from stock_advisor.bench import rating_events as re_

SYMBOLS = ["AAA", "BBB", "CCC", "DDD"]


def _bars(seed: int = 0, start: str = "2015-01-02", end: str = "2025-01-31") -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    days = pd.bdate_range(start, end)
    parts = []
    for s in SYMBOLS:
        px = 100 * np.exp(np.cumsum(rng.normal(0, 0.01, len(days))))
        parts.append(pd.DataFrame({"symbol": s, "date": days, "open": px,
                                   "close": px * (1 + rng.normal(0, 0.002, len(days)))}))
    return pd.concat(parts, ignore_index=True)


def _rating(symbol, stamp, action, has_time=True, firm="F"):
    return {"symbol": symbol, "stamp": stamp, "firm": firm, "from_grade": "Hold",
            "to_grade": "Buy", "action": action, "has_time": has_time,
            "first_read": "2026-12-08", "gone_on": ""}


def _inp(ratings, bars=None):
    return re_.prepare(_bars() if bars is None else bars, pd.DataFrame(ratings), SYMBOLS)


def test_event_enters_at_the_open_after_its_stamp_date():
    # 2020-03-04 is a Wednesday: an after-close stamp and a before-open stamp both enter Thursday.
    inp = _inp([_rating("AAA", "2020-03-04 21:30:00", "up"),
                _rating("BBB", "2020-03-04 12:00:00", "up")])  # 07:00 New York, before the open
    ev = re_.study(inp, "upgrade", "5d")
    assert (ev["outcome"] == re_.TESTED).all()
    assert list(inp.sessions[ev["bar"]]) == [pd.Timestamp("2020-03-05")] * 2


def test_utc_stamp_after_midnight_counts_on_its_new_york_date():
    # 02:00 UTC on Thursday is 21:00 Wednesday in New York: entry Thursday, not Friday.
    inp = _inp([_rating("AAA", "2020-03-05 02:00:00", "up")])
    ev = re_.study(inp, "upgrade", "5d")
    assert inp.sessions[ev["bar"].iloc[0]] == pd.Timestamp("2020-03-05")


def test_date_only_stamp_keeps_its_date():
    inp = _inp([_rating("AAA", "2020-03-04 00:00:00", "up", has_time=False)])
    ev = re_.study(inp, "upgrade", "5d")
    assert inp.sessions[ev["bar"].iloc[0]] == pd.Timestamp("2020-03-05")


def test_event_return_is_against_the_other_stocks():
    bars = _bars()
    inp = _inp([_rating("AAA", "2020-03-04 21:00:00", "up")], bars)
    ev = re_.study(inp, "upgrade", "5d")
    e = ev["bar"].iloc[0]
    op = inp.open_
    own = np.log(op["AAA"].iloc[e + 5] / op["AAA"].iloc[e])
    peers = np.log(op[["BBB", "CCC", "DDD"]].iloc[e + 5] / op[["BBB", "CCC", "DDD"]].iloc[e])
    assert ev["car"].iloc[0] == pytest.approx(own - peers.mean())


def test_two_upgrades_of_one_stock_on_one_date_are_one_event():
    inp = _inp([_rating("AAA", "2020-03-04 13:00:00", "up", firm="F1"),
                _rating("AAA", "2020-03-04 20:00:00", "up", firm="F2")])
    ev = re_.study(inp, "upgrade", "5d")
    assert len(ev) == 1 and ev["outcome"].iloc[0] == re_.TESTED


def test_up_and_down_on_one_date_are_left_out_and_counted():
    inp = _inp([_rating("AAA", "2020-03-04 13:00:00", "up", firm="F1"),
                _rating("AAA", "2020-03-04 20:00:00", "down", firm="F2"),
                _rating("BBB", "2020-03-04 13:00:00", "down")])
    for variant, n in (("upgrade", 1), ("downgrade", 2)):
        c = re_.counts(re_.study(inp, variant, "5d"))
        assert c["events"] == n and c[re_.MIXED] == 1
    assert re_.counts(re_.study(inp, "downgrade", "5d"))[re_.TESTED] == 1


def test_reiterated_kept_and_started_ratings_are_no_events():
    inp = _inp([_rating("AAA", "2020-03-04 13:00:00", a) for a in ("reit", "main", "init")]
               + [_rating("BBB", "2020-03-04 13:00:00", "up"),
                  _rating("BBB", "2020-03-04 14:00:00", "reit", firm="G")])
    ev = re_.study(inp, "upgrade", "5d")
    assert list(ev["symbol"]) == ["BBB"] and ev["outcome"].iloc[0] == re_.TESTED


def test_no_bar_or_stamp_from_holdout_start_is_read():
    inp = _inp([_rating("AAA", "2024-12-01 15:00:00", "up"),
                _rating("AAA", "2024-12-02 15:00:00", "down"),
                _rating("BBB", "2024-11-25 15:00:00", "up")])
    assert inp.sessions.max() < pd.Timestamp(re_.HOLDOUT_START)
    assert (inp.ratings["stamp"].str[:10] < re_.HOLDOUT_START).all()
    assert len(re_.events(inp.ratings, last="2099-12-31")) == 1
    # The one event left needs bars past the cut, so it is left out, not tested on hold-out bars.
    ev = re_.study(inp, "upgrade", "20d")
    assert list(ev["outcome"]) == [re_.HOLDOUT]


def test_stamp_before_the_window_is_not_an_event():
    inp = _inp([_rating("AAA", "2015-12-31 15:00:00", "up")])
    assert re_.study(inp, "upgrade", "5d").empty


def test_one_day_move_beyond_40_percent_is_left_out():
    bars = _bars()
    jump = (bars["symbol"] == "AAA") & (pd.to_datetime(bars["date"]) >= "2020-03-09")
    bars.loc[jump, ["open", "close"]] *= 1.5  # inside the 5-session horizon
    inp = _inp([_rating("AAA", "2020-03-04 21:00:00", "up"),
                _rating("BBB", "2020-03-04 21:00:00", "up")], bars)
    ev = re_.study(inp, "upgrade", "5d").set_index("symbol")
    assert ev.loc["AAA", "outcome"] == re_.SPIKE and ev.loc["BBB", "outcome"] == re_.TESTED


def test_short_history_and_missing_bar_are_left_out():
    bars = _bars()
    young = (bars["symbol"] == "AAA") & (pd.to_datetime(bars["date"]) < "2020-01-15")
    gap = (bars["symbol"] == "BBB") & (pd.to_datetime(bars["date"]) == "2020-03-09")
    bars = bars[~young & ~gap]
    inp = _inp([_rating("AAA", "2020-03-04 21:00:00", "up"),
                _rating("BBB", "2020-03-04 21:00:00", "up"),
                _rating("ZZZ", "2020-03-04 21:00:00", "up")], bars)
    ev = re_.study(inp, "upgrade", "5d").set_index("symbol")
    assert ev.loc["AAA", "outcome"] == re_.SHORT
    assert ev.loc["BBB", "outcome"] == re_.MISSING
    assert ev.loc["ZZZ", "outcome"] == re_.NO_BARS


@pytest.fixture
def ledger_path(tmp_path):
    path = tmp_path / "signals.csv"
    path.write_text(",".join(ledger.COLUMNS) + "\n", encoding="utf-8")
    return path


def test_plan_adds_four_planned_rows_once(ledger_path, tmp_path):
    added = re_.plan(ledger_path, transactions_path=tmp_path / "none.csv")
    rows = ledger.read_rows(ledger_path)
    assert len(added) == 4 and len(rows) == 4
    assert {(r["variant"], r["horizon"]) for r in rows} == {
        ("upgrade", "5d"), ("upgrade", "20d"), ("downgrade", "5d"), ("downgrade", "20d")}
    assert all(r["status"] == "planned" and r["asked_by"] == re_.ASKED_BY
               and r["signal"] == "analyst_rating_change" and r["family"] == "analyst"
               for r in rows)
    assert re_.plan(ledger_path, transactions_path=tmp_path / "none.csv") == []


def _many_ratings(n: int, action: str, offset: int = 0):
    days = pd.bdate_range("2017-01-03", "2023-12-29")
    out = []
    for k in range(n):
        out.append(_rating(SYMBOLS[k % 4], f"{days[(k * 3 + offset) % len(days)]:%Y-%m-%d} 21:00:00", action))
    return out


def test_event_floor_counts_events_tested(ledger_path, tmp_path):
    re_.plan(ledger_path, transactions_path=tmp_path / "none.csv")
    rows = [r for r in re_.ledger_rows(ledger_path) if r["horizon"] == "5d"]
    # 100 upgrades in the window, all tested; a one-session spike in one stock's bars then
    # leaves some out (the 40% rule), so the events tested fall under the floor.
    ratings = _many_ratings(100, "up") + _many_ratings(200, "down", offset=1)
    bars = _bars()
    inp0 = _inp(ratings, bars)
    ev = re_.study(inp0, "upgrade", "5d")
    assert re_.counts(ev)[re_.TESTED] == 100
    first = ev[ev["symbol"] == "AAA"]["date"].iloc[0]
    spike = inp0.sessions[inp0.sessions.searchsorted(first, side="right") + 2]
    at = (bars["symbol"] == "AAA") & (pd.to_datetime(bars["date"]) == spike)
    bars.loc[at, ["open", "close"]] *= 1.6
    table = re_.run(_inp(ratings, bars), rows)
    up = table.set_index("variant").loc["upgrade"]
    assert up["events"] == 100 and up["n"] < re_.MIN_EVENTS
    assert up["status"] == "failed" and up["note"].startswith("too few events")
    down = table.set_index("variant").loc["downgrade"]
    assert down["n"] >= re_.MIN_EVENTS and down["note"] == ""


def test_cleared_row_is_failed_at_gate_3(ledger_path, tmp_path, monkeypatch):
    re_.plan(ledger_path, transactions_path=tmp_path / "none.csv")
    rows = re_.ledger_rows(ledger_path)
    inp = _inp(_many_ratings(120, "up") + _many_ratings(120, "down", offset=1))
    real = re_.score_events

    def planted(inp_, ev, variant, horizon, abnormal=None):
        out = real(inp_, ev, variant, horizon, abnormal)
        if variant == "downgrade" and horizon == "20d":
            out.update(t_kp=-5.0, p=1e-7)  # a strong find in the fixed direction (down)
        return out

    monkeypatch.setattr(re_, "score_events", planted)
    table = re_.run(inp, rows).set_index(["variant", "horizon"])
    hit = table.loc[("downgrade", "20d")]
    assert hit["status"] == "failed" and hit["gate"] == 3 and hit["note"] == re_.CLEARED
    others = table.drop(index=("downgrade", "20d"))
    assert (others["gate"] == 2).all() and (others["status"] == "failed").all()
    path = re_.write_result(table.reset_index(), tmp_path / "out", ["header"])
    assert "Gate" in path.read_text(encoding="utf-8")


def test_one_sided_p_follows_the_fixed_direction():
    inp = _inp(_many_ratings(120, "down", offset=1))
    ev = re_.study(inp, "downgrade", "5d")
    down = re_.score_events(inp, ev, "downgrade", "5d")
    up_view = re_.score_events(inp, ev, "upgrade", "5d")
    assert down["p"] == pytest.approx(1 - up_view["p"])


def test_result_header_names_no_data_path(monkeypatch):
    monkeypatch.setenv("STOCK_DATA_ROOT", "X:/Users/someone/stock_data")
    text = "\n".join(re_._header("2016-01-04", "2024-11-26"))
    assert "someone" not in text and "STOCK_DATA_ROOT" in text
