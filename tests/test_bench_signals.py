"""Round 1 signals (Task 4.1) on synthetic tables. No file outside tmp_path, no network."""

import json
import sqlite3

import numpy as np
import pandas as pd
import pytest

from stock_advisor.bench import signals
from stock_advisor.bench.signals import (
    FILING_COLUMN,
    REGISTRY,
    add_filing_column,
    filing_events,
    synthetic_table,
)

ROUND_1 = ["rule_zscore", "past_year_winners", "reversal", "ma200_rule", "insider_buying",
           "sfc_short_position", "cftc_positioning", "filing_8k"]


@pytest.fixture(scope="module")
def table():
    t = synthetic_table(n_symbols=10, start="2019-01-01", end="2023-12-29", seed=3)
    t.loc[t["symbol"] == "SYN1", "symbol"] = "^GSPC"
    t.loc[t["symbol"] == "SYN3", "symbol"] = "^NDX"
    rng = np.random.default_rng(0)
    us, hk = t["market"] == "US", t["market"] == "HK"
    t["insider_net_90d"] = np.where(us, rng.normal(0, 1e5, len(t)), np.nan)
    t["short_position"] = np.where(hk, rng.integers(1e5, 1e6, len(t)), np.nan)
    t["cot_net_pct_oi"] = np.where(us, rng.normal(0, 10, len(t)), np.nan)
    first = t.groupby("symbol")["date"].transform("min")
    t["filing_8k"] = np.where(us & ((t["date"] - first).dt.days % 30 == 0), "2.02,9.01", "")
    return t


def test_round_1_is_registered_with_reasons_and_few_variants():
    for name in ROUND_1:
        sig = REGISTRY[name]
        assert sig.reason.strip() and sig.family not in ("", "synthetic")
        assert 1 <= len(sig.variants) <= 4, name
    assert REGISTRY["cftc_positioning"].time_series
    assert not REGISTRY["filing_8k"].time_series


@pytest.mark.parametrize("name", ROUND_1)
def test_every_variant_scores_every_row_and_is_causal(table, name):
    """A row's score must not change when later rows are cut off (no look-ahead)."""
    cut_date = pd.Timestamp("2022-06-30")
    early = table[table["date"] <= cut_date]
    for variant, fn in REGISTRY[name].variants.items():
        full = fn(table, "5d")
        assert full.index.equals(table.index), (name, variant)
        assert full.notna().any(), (name, variant)
        part = fn(early, "5d")
        pd.testing.assert_series_equal(full.loc[early.index], part, check_names=False,
                                       obj=f"{name}/{variant}")


def test_momentum_skips_the_last_month():
    close = np.arange(1.0, 301.0)
    t = pd.DataFrame({"date": pd.bdate_range("2020-01-01", periods=300), "symbol": "X",
                      "market": "US", "close": close})
    score = REGISTRY["past_year_winners"].variants["12_1"](t, "5d")
    # row 299: close 21 rows back (279) over close 252 rows back (48)
    assert score.iloc[299] == pytest.approx(279.0 / 48.0 - 1)
    assert score.iloc[:252].isna().all()


def test_rule_and_reversal_buy_the_low_side(table):
    z = REGISTRY["rule_zscore"].variants["z"](table, "5d")
    assert np.allclose(z.dropna(), -table.loc[z.dropna().index, "rule_z"])
    rev = REGISTRY["reversal"].variants["1m"](table, "5d")
    assert np.allclose(rev.dropna(), -table.loc[rev.dropna().index, "ret_21d"])


def test_market_limited_signals_leave_other_rows_empty(table):
    us, hk = table["market"] == "US", table["market"] == "HK"
    assert REGISTRY["insider_buying"].variants["buy_only"](table, "5d")[hk].isna().all()
    assert (REGISTRY["insider_buying"].variants["buy_only"](table, "5d")[us] >= 0).all()
    assert REGISTRY["sfc_short_position"].variants["days_to_cover"](table, "5d")[us].isna().all()
    cftc = REGISTRY["cftc_positioning"].variants["change_4w"](table, "5d")
    assert set(table.loc[cftc.notna(), "symbol"]) == {"^GSPC", "^NDX"}
    filing = REGISTRY["filing_8k"].variants["any"](table, "5d")
    assert filing[hk].isna().all() and set(filing[us].unique()) == {0.0, 1.0}


def _bars(dates, symbol="ABC", market="US"):
    return pd.DataFrame({"date": pd.to_datetime(dates), "symbol": symbol, "market": market})


def test_filing_counts_on_the_first_session_whose_close_follows_it():
    t = _bars(["2024-03-07", "2024-03-08", "2024-03-11", "2024-03-12"])  # Thu, Fri, Mon, Tue
    events = pd.DataFrame({"symbol": ["ABC", "ABC", "ABC", "ZZZ"],
                           "public_at": pd.to_datetime([
                               "2024-03-07T20:59:00Z",   # 15:59 New York: that session
                               "2024-03-08T21:01:00Z",   # 16:01 Friday: Monday
                               "2024-03-12T00:00:00Z",   # date only: the next session
                               "2024-03-07T15:00:00Z"]),  # another symbol
                           "items": [("2.02", "9.01"), ("8.01",), (), ("5.02",)]})
    out = add_filing_column(t, events)
    assert out[FILING_COLUMN].tolist() == ["2.02,9.01", "", "8.01", ""]
    # The date-only filing of the 12th has no session after it in this table: dropped.
    late = add_filing_column(t.iloc[:3], events.iloc[[2]])
    assert late[FILING_COLUMN].tolist() == ["", "", ""]


def test_filing_with_no_item_numbers_counts_as_any_but_not_as_results():
    t = _bars(["2024-03-07", "2024-03-08"])
    events = pd.DataFrame({"symbol": ["ABC"], "public_at": pd.to_datetime(["2024-03-07T14:00:00Z"]),
                           "items": [()]})
    out = add_filing_column(t, events)
    assert REGISTRY["filing_8k"].variants["any"](out, "1d").tolist() == [1.0, 0.0]
    assert REGISTRY["filing_8k"].variants["results_202"](out, "1d").tolist() == [0.0, 0.0]


def test_filing_needs_the_column():
    with pytest.raises(KeyError, match="add_filing_column"):
        REGISTRY["filing_8k"].variants["any"](_bars(["2024-03-07"]), "1d")


def test_move_weight_gives_the_filing_the_move_direction():
    n = 40
    ret = np.full(n, 0.01) * np.where(np.arange(n) % 2, 1, -1)
    ret[35], ret[37] = -0.05, 0.015  # 35: big fall; 37: ordinary move
    t = _bars(pd.bdate_range("2024-01-01", periods=n))
    t["ret_1d"] = ret
    t[FILING_COLUMN] = ""
    t.loc[[35, 37], FILING_COLUMN] = "2.02"
    weighted = REGISTRY["filing_8k"].variants["results_202_weighted"](t, "1d")
    assert weighted[35] == -1.0 and weighted[37] == 0.0
    assert REGISTRY["filing_8k"].variants["results_202"](t, "1d")[37] == 1.0


def test_filing_events_reads_items_from_either_place():
    conn = sqlite3.connect(":memory:")
    conn.execute("CREATE TABLE items (source TEXT, symbols TEXT, event_items TEXT, summary TEXT, "
                 "published_at TEXT)")
    conn.executemany("INSERT INTO items VALUES (?, ?, ?, ?, ?)", [
        ("edgar", json.dumps(["BMY"]), json.dumps(["5.02"]), "", "2026-12-04T22:07:47+00:00"),
        ("edgar", json.dumps(["JPM"]), "[]", "Items: 2.02, 9.01", "2015-01-14T12:01:36+00:00"),
        ("edgar", json.dumps(["JPM"]), "[]", "", "1994-01-21T00:00:00+00:00"),
        ("rss", json.dumps(["JPM"]), "[]", "Items: 1.01", "2015-01-14T12:01:36+00:00"),
    ])
    events = filing_events(conn)
    assert events["items"].tolist() == [("5.02",), ("2.02", "9.01"), ()]
    assert str(events["public_at"].dt.tz) == "UTC"


def test_scores_keep_a_shuffled_table_aligned(table):
    shuffled = table.sample(frac=1.0, random_state=1)
    fn = REGISTRY["past_year_winners"].variants["6_1"]
    pd.testing.assert_series_equal(fn(shuffled, "5d").sort_index(), fn(table, "5d"),
                                   check_names=False)


def test_by_symbol_on_an_empty_table():
    empty = pd.DataFrame(columns=["date", "symbol", "close"])
    assert signals._by_symbol(empty, lambda r: r["close"]).empty
