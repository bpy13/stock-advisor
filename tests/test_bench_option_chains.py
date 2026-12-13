"""The nightly option-chain store (round 30 Task 1.2): summaries, add-only merge, no-answer stocks."""
from __future__ import annotations

import math
from collections import namedtuple

import pandas as pd
import pytest

from stock_advisor.bench import option_chains as oc

Chain = namedtuple("Chain", ["calls", "puts", "underlying"])
STRIKES = [88.0, 91.0, 99.0, 101.0, 109.0, 112.0]


def _side(kind: str) -> pd.DataFrame:
    """A small chain with known numbers; one contract with no trade (volume empty)."""
    n = len(STRIKES)
    base = 0.30 if kind == "C" else 0.40
    return pd.DataFrame({
        "strike": STRIKES,
        "volume": [10.0, float("nan"), 30.0, 40.0, 50.0, 60.0] if kind == "C" else [1.0, 2.0, 3.0, 4.0, 5.0, 6.0],
        "openInterest": [100.0, 0.0, float("nan"), 400.0, 500.0, 600.0],
        "impliedVolatility": [base + i / 100 for i in range(n)],
        "bid": [float(i) for i in range(n)],
        "ask": [float(i) + 0.5 for i in range(n)],
        "lastTradeDate": pd.to_datetime([f"2026-12-11 20:0{i}:00" for i in range(n)], utc=True),
    })


class FakeTicker:
    def __init__(self, expiries=("2026-12-16", "2026-12-24", "2027-01-08", "2027-02-19")):
        self.options = expiries
        self.asked = []

    def option_chain(self, expiry):
        self.asked.append(expiry)
        return Chain(_side("C"), _side("P"), {"regularMarketPrice": 100.0, "marketState": "PRE"})


def test_picks_the_nearest_expiries_at_least_7_and_20_days_away():
    assert oc.pick_expiries(["2026-12-16", "2026-12-24", "2027-01-08", "2027-02-19"], "2026-12-14") == \
        ["2026-12-24", "2027-01-08"]  # 10 and 25 days; 2 days is too near
    assert oc.pick_expiries(["2027-01-08", "2027-02-19"], "2026-12-14") == ["2027-01-08"]  # one serves both
    assert oc.pick_expiries(["2026-12-16"], "2026-12-14") == []


def test_summary_figures_from_a_known_chain():
    t = FakeTicker()
    rows = oc.fetch("AAA", "2026-12-14", ticker=lambda s: t, now=lambda: "2026-12-14 14:05:00")
    assert t.asked == ["2026-12-24", "2027-01-08"] and len(rows) == 2
    r = rows[0]
    assert (r["symbol"], r["run_date"], r["expiry"], r["read_at"]) == ("AAA", "2026-12-14", "2026-12-24",
                                                                      "2026-12-14 14:05:00")
    assert r["spot"] == 100.0 and r["spot_source"] == "regularMarketPrice (PRE)"
    assert r["call_volume"] == pytest.approx(190.0)  # the empty volume counts as no trade
    assert r["put_volume"] == pytest.approx(21.0)
    assert r["call_open_interest"] == pytest.approx(1600.0) and r["put_open_interest"] == pytest.approx(1600.0)
    assert r["contracts"] == 8  # 4 strikes a side with open interest above zero
    # At the money: 99 and 101 tie at distance 1, the lower strike wins (index 2).
    assert r["atm_call_strike"] == 99.0 and r["atm_iv_call"] == pytest.approx(0.32)
    assert r["atm_iv_put"] == pytest.approx(0.42)
    assert r["put_90_strike"] == 91.0 and r["iv_put_90"] == pytest.approx(0.41)  # 91 nearer 90 than 88
    assert r["call_110_strike"] == 109.0 and r["iv_call_110"] == pytest.approx(0.34)
    assert (r["put_90_bid"], r["put_90_ask"], r["put_90_last_trade"]) == (1.0, 1.5, "2026-12-11 20:01:00")


def test_missing_values_stay_empty_never_zero():
    calls = _side("C").assign(volume=float("nan"))
    r = oc.summarize("AAA", "2026-12-14", "t", "2026-12-24", calls, _side("P"), {})
    assert math.isnan(r["call_volume"]) and math.isnan(r["spot"]) and r["spot_source"] == ""
    assert math.isnan(r["atm_iv_call"]) and r["atm_call_last_trade"] == ""


def _fetch_known(symbol, run_date, wait):
    return oc.fetch(symbol, run_date, wait, ticker=lambda s: FakeTicker(), now=lambda: "2026-12-14 14:05:00")


def test_a_second_run_the_same_night_adds_no_row(tmp_path):
    first = oc.load(["AAA", "BBB"], tmp_path, "2026-12-14", fetch_one=_fetch_known, sleep=lambda _: None)
    assert first.added == 4 and first.loaded == ["AAA", "BBB"]
    asked = []
    second = oc.load(["AAA", "BBB"], tmp_path, "2026-12-14",
                     fetch_one=lambda *a: asked.append(a[0]) or _fetch_known(*a), sleep=lambda _: None)
    assert second.added == 0 and second.skipped_done == 2 and asked == []
    stored = pd.read_parquet(tmp_path / oc.STORE_NAME)
    assert len(stored) == 4 and list(stored.columns) == oc.COLUMNS
    nxt = oc.load(["AAA"], tmp_path, "2026-12-15", fetch_one=_fetch_known, sleep=lambda _: None)
    assert nxt.added == 2 and len(pd.read_parquet(tmp_path / oc.STORE_NAME)) == 6  # a new night adds


class NoOptions:
    options = ()


class Refused:
    @property
    def options(self):
        raise ConnectionError("refused")


def test_a_stock_with_no_options_is_no_answer_and_stops_nothing(tmp_path):
    tickers = {"AAA": NoOptions(), "BBB": Refused(), "CCC": FakeTicker()}
    res = oc.load(["AAA", "BBB", "CCC"], tmp_path, "2026-12-14",
                  fetch_one=lambda s, d, w: oc.fetch(s, d, w, ticker=tickers.get),
                  sleep=lambda _: None)
    assert res.no_answer == ["AAA", "BBB"] and res.loaded == ["CCC"] and res.added == 2


def test_requests_are_half_a_second_apart(tmp_path):
    pauses = []
    oc.load(["AAA", "BBB"], tmp_path, "2026-12-14", fetch_one=_fetch_known, sleep=pauses.append)
    assert pauses == [0.5] * 5  # six requests (a list and two chains a stock), a pause before each but the first


def test_a_zero_implied_volatility_without_a_quote_is_stored_empty():
    calls = _side("C")
    calls.loc[2, ["impliedVolatility", "bid", "ask"]] = [0.0, float("nan"), float("nan")]  # the 99 call
    calls.loc[4, "impliedVolatility"] = 0.00001  # the 109 call: Yahoo's other placeholder
    r = oc.summarize("AAA", "2026-12-14", "t", "2026-12-24", calls, _side("P"), {"regularMarketPrice": 100.0})
    assert math.isnan(r["atm_iv_call"]) and math.isnan(r["atm_call_bid"]) and r["atm_call_strike"] == 99.0
    assert math.isnan(r["iv_call_110"]) and r["atm_iv_put"] == pytest.approx(0.42)


def test_no_open_interest_gives_empty_contracts_and_a_zero_quote_is_empty():
    calls = _side("C").assign(openInterest=float("nan"))
    puts = _side("P")
    puts["bid"] = 0.0  # Yahoo's "no quote"
    puts["ask"] = 0.0
    puts["volume"] = 0.0  # a real volume of 0 stays 0
    r = oc.summarize("AAA", "2026-12-14", "t", "2026-12-24", calls, puts, {"regularMarketPrice": 100.0})
    assert math.isnan(r["call_open_interest"]) and r["put_open_interest"] == pytest.approx(1600.0)
    assert r["contracts"] == 4  # puts only
    both = oc.summarize("AAA", "2026-12-14", "t", "2026-12-24", calls, puts.assign(openInterest=float("nan")),
                        {"regularMarketPrice": 100.0})
    assert math.isnan(both["contracts"]) and math.isnan(both["put_open_interest"])
    assert math.isnan(r["atm_put_bid"]) and math.isnan(r["atm_put_ask"])
    assert r["put_volume"] == 0.0
