"""Hourly news event study (round 6, Task 1.3): synthetic bars and stories only."""

import numpy as np
import pandas as pd

from stock_advisor.bench import ledger
from stock_advisor.bench import news_hourly as nh
from stock_advisor.bench.news_events import MIN_EVENTS


def _grid(start: str, end: str, hours=range(9, 16), tz="America/New_York") -> pd.DatetimeIndex:
    """Bars on the hour (local), weekdays only, as UTC bar starts."""
    days = pd.bdate_range(start, end)
    local = [pd.Timestamp(d) + pd.Timedelta(hours=h) for d in days for h in hours]
    return pd.DatetimeIndex(local).tz_localize(tz).tz_convert("UTC")


def _panel(index, symbols, seed=0, sd=0.003) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    steps = rng.normal(0, sd, (len(index), len(symbols)))
    return pd.DataFrame(100 * np.exp(np.cumsum(steps, axis=0)), index=index, columns=symbols)


def _ny(text: str) -> pd.Timestamp:
    return pd.Timestamp(text, tz="America/New_York").tz_convert("UTC")


def test_story_at_10_50_enters_at_12_not_11():
    opens = _panel(_grid("2023-03-06", "2023-03-10"), ["AAA"])
    row = nh.entry_rows(opens, ["AAA"], [_ny("2023-03-07 10:50")])[0]
    assert opens.index[row] == _ny("2023-03-07 12:00")


def test_story_after_close_enters_next_session_at_least_15_minutes_later():
    opens = _panel(_grid("2023-03-06", "2023-03-10"), ["AAA"])
    rows = nh.entry_rows(opens, ["AAA", "AAA"],
                         [_ny("2023-03-07 16:30"), _ny("2023-03-07 08:50")])
    assert opens.index[rows[0]] == _ny("2023-03-08 09:00")
    assert opens.index[rows[1]] == _ny("2023-03-07 10:00")  # 09:00 is only 10 minutes after


def test_story_before_first_bar_or_after_a_long_gap_has_no_entry():
    opens = _panel(_grid("2023-03-06", "2023-03-31"), ["AAA"])
    opens.loc[_ny("2023-03-13 00:00"):_ny("2023-03-27 00:00"), "AAA"] = np.nan
    rows = nh.entry_rows(opens, ["AAA", "AAA", "ZZZ"],
                         [_ny("2023-03-01 10:00"), _ny("2023-03-13 10:00"), _ny("2023-03-07 10:00")])
    assert list(rows) == [-1, -1, -1]


def test_exit_rows_next_bar_and_same_time_next_session():
    opens = _panel(_grid("2023-03-06", "2023-03-10"), ["AAA"])
    entry = np.array([opens.index.get_loc(_ny("2023-03-07 12:00")),
                      opens.index.get_loc(_ny("2023-03-10 12:00")), -1])
    one_h = nh.exit_rows(opens.index, "America/New_York", entry, "1h")
    one_d = nh.exit_rows(opens.index, "America/New_York", entry, "1d")
    assert opens.index[one_h[0]] == _ny("2023-03-07 13:00")
    assert opens.index[one_d[0]] == _ny("2023-03-08 12:00")
    assert one_d[1] == -1 and one_h[2] == -1 and one_d[2] == -1  # no next session; no entry


def _stories(times, symbol="AAA", tone=0.5, timed=True, severity=3, event_type="results"):
    return pd.DataFrame({"item_id": range(len(times)), "symbol": symbol, "market": "US",
                         "time": pd.DatetimeIndex(times), "timed": timed, "source": "x",
                         "severity": severity, "event_type": event_type, "tone": tone})


def test_story_with_no_time_of_day_is_left_out():
    opens = _panel(_grid("2023-03-06", "2023-03-10"), ["AAA"])
    st = pd.concat([_stories([_ny("2023-03-07 10:50")]),
                    _stories([_ny("2023-03-08 00:00")], timed=False)], ignore_index=True)
    ev = nh.market_events(st, opens)
    assert len(ev) == 1 and opens.index[ev["entry"].iloc[0]] == _ny("2023-03-07 12:00")


def test_story_stamped_exactly_on_the_hour_has_no_time_of_day():
    # Round 6 amended rule: 00:00:00 or 05:00:00 UTC is a date stamp, not a publication time.
    times = pd.Series(pd.to_datetime(["2023-03-07T05:00:00Z", "2023-03-07T05:00:01Z",
                                      "2023-03-07T14:37:00Z", "2023-03-07T15:00:00Z",
                                      "2023-03-07T09:12:00Z"], utc=True))
    precision = pd.Series(["second", "second", "minute", "minute", "day"])
    assert list(nh.has_time_of_day(precision, times)) == [False, True, True, False, False]


def test_event_is_in_session_when_its_first_story_is():
    opens = _panel(_grid("2023-03-06", "2023-03-10"), ["AAA"])
    # 08:30 (before the 09:30 open) enters at 09:00, 10:50 (inside) at 12:00; 16:30 and 08:00
    # next day (both outside) share the 09:00 bar; 09:40 (inside) enters at 10:00.
    st = _stories([_ny("2023-03-07 08:30"), _ny("2023-03-07 10:50"),
                   _ny("2023-03-08 16:30"), _ny("2023-03-09 08:00"), _ny("2023-03-09 09:40")])
    ev = nh.market_events(st, opens).sort_values("entry")
    assert list(ev["inside"]) == [False, True, False, True]


def test_run_splits_events_tested_inside_and_outside_the_session():
    st, panels = _planted(150, "2022-06-01", 0.01)
    st.loc[st.index[:40], "time"] = st["time"].iloc[:40] - pd.Timedelta(hours=3)  # 07:50
    out = nh.run(_rows("1h"), st, panels)
    assert out["n_in"].iloc[0] + out["n_out"].iloc[0] == out["n"].iloc[0]
    assert out["n_out"].iloc[0] == 40


def test_stories_on_one_entry_bar_are_one_event_directed_by_mean_tone():
    opens = _panel(_grid("2023-03-06", "2023-03-10"), ["AAA"])
    st = _stories([_ny("2023-03-07 10:50"), _ny("2023-03-07 10:55"), _ny("2023-03-07 13:30")])
    st["tone"] = [0.6, -0.2, 0.0]
    ev = nh.market_events(st, opens)
    assert list(ev["direction"]) == [1.0]  # the 13:30 story has tone 0: no event


def test_no_event_uses_a_bar_from_the_holdout_start(monkeypatch):
    index = _grid("2024-10-01", "2024-12-06")
    full = _panel(index, ["AAA", "BBB", "CCC"])

    def reader(sym, interval, source=None):
        return pd.DataFrame({"open": full[sym]})

    opens = nh.build_panel(["AAA", "BBB", "CCC"], "US", reader=reader)
    assert opens.index.max() < pd.Timestamp("2024-12-01", tz="UTC")
    # Friday 29 Nov: the 1d exit would be on Monday 2 Dec, in the hold-out.
    st = _stories([_ny("2024-11-29 10:30"), _ny("2024-12-02 10:30")])
    ev = nh.market_events(st, opens)
    assert len(ev) == 1
    assert nh.exit_rows(opens.index, "America/New_York", ev["entry"].to_numpy(), "1d")[0] == -1
    assert nh.exit_rows(opens.index, "America/New_York", ev["entry"].to_numpy(), "1h")[0] >= 0


def _rows(*horizons):
    return [{"id": f"L{i}", "signal": "news_results", "variant": nh.VARIANT, "horizon": h,
             "status": "planned"} for i, h in enumerate(horizons)]


def _planted(n_events: int, first_day: str, jump: float, seed=1):
    """A US panel of 8 stocks; positive stories on stock S0..S7 at 10:50 on successive days,
    each followed by ``jump`` from the 12:00 to the 13:00 open."""
    index = _grid("2022-01-03", "2023-12-29")
    syms = [f"S{i}" for i in range(8)]
    opens = _panel(index, syms, seed=seed)
    days = pd.bdate_range(first_day, periods=n_events)
    times = []
    for k, d in enumerate(days):
        sym = syms[k % len(syms)]
        t = pd.Timestamp(d).tz_localize("America/New_York") + pd.Timedelta(hours=10, minutes=50)
        after = opens.index >= pd.Timestamp(d).tz_localize("America/New_York") \
            + pd.Timedelta(hours=13)
        opens.loc[after, sym] *= np.exp(jump)
        times.append((sym, t.tz_convert("UTC")))
    st = pd.DataFrame({"item_id": range(len(times)), "symbol": [s for s, _ in times],
                       "market": "US", "time": pd.DatetimeIndex([t for _, t in times]),
                       "timed": True, "source": "x", "severity": 2, "event_type": "results",
                       "tone": 0.5})
    return st, {"US": (opens, None)}


def test_planted_hourly_jump_clears_gate_2():
    st, panels = _planted(300, "2022-06-01", 0.01)
    out = nh.run(_rows("1h"), st, panels)
    assert out["n"].iloc[0] >= MIN_EVENTS
    assert out["status"].iloc[0] == "cleared gate 2" and out["note"].iloc[0] == nh.CLEARED


def test_no_effect_fails():
    st, panels = _planted(300, "2022-06-01", 0.0, seed=3)
    out = nh.run(_rows("1h", "1d"), st, panels)
    assert set(out["status"]) == {"failed"}


def test_event_floor_counts_events_tested_not_located():
    # 150 events located; the first 120 come before 60 bars of history, so 30 are tested.
    st, panels = _planted(30, "2022-06-01", 0.01)
    early = [(f"S{k}", _ny(f"2022-01-{d:02d} {h}:30")) for d in (3, 4, 5, 6, 7)
             for h in range(9, 15) for k in range(8)][:120]
    st = pd.concat([_stories([t for _, t in early], symbol=[s for s, _ in early]), st],
                   ignore_index=True)
    out = nh.run(_rows("1h"), st, panels)
    assert out["events"].iloc[0] == 150
    assert out["n"].iloc[0] < MIN_EVENTS
    assert out["status"].iloc[0] == "failed" and "too few events" in out["note"].iloc[0]


def test_index_used_only_when_it_covers_the_panel():
    opens = _panel(_grid("2023-03-06", "2023-03-10"), ["AAA"])
    full = pd.DataFrame({"open": 100.0}, index=opens.index)
    assert nh.index_opens("US", opens, reader=lambda *a, **k: full) is not None
    assert nh.index_opens("US", opens, reader=lambda *a, **k: full.iloc[:5]) is None


def test_plan_rows_adds_six_planned_rows(tmp_path):
    path = tmp_path / "signals.csv"
    holdings = tmp_path / "transaction.csv"
    holdings.write_text("symbol\n", encoding="utf-8")
    path.write_text(",".join(ledger.COLUMNS) + "\n", encoding="utf-8")
    ids = nh.plan_rows(path=path, transactions_path=holdings)
    rows = ledger.read_rows(path)
    assert len(ids) == 6 and {r["status"] for r in rows} == {"planned"}
    assert {r["asked_by"] for r in rows} == {nh.ASKED_BY}
    assert {(r["signal"], r["horizon"]) for r in rows} == {
        (k, h) for k in ("news_severe", "news_results", "news_deal_rating") for h in ("1h", "1d")}
    assert nh.plan_rows(path=path, transactions_path=holdings) == []
