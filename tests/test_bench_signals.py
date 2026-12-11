"""Round 1 and round 2 signals (Tasks 4.1 and 2.1) on synthetic tables. No file outside tmp_path, no network."""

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
    add_news_columns,
    filing_events,
    news_events,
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


def test_only_filing_and_news_signals_are_events():
    events = {name for name, sig in REGISTRY.items() if sig.event}
    assert events == {"filing_8k", "news_severe", "news_results", "news_deal_rating"}
    assert not REGISTRY["ma200_rule"].event  # scores 0 or 1 on every stock: not an event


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


def _news_store(stories):
    """In-memory store with the columns `news_events` reads. Each story: (id, source, symbols,
    published_at, precision, relevant, novelty, severity, event_type, tone_pos, tone_neg)."""
    conn = sqlite3.connect(":memory:")
    conn.execute("CREATE TABLE items (id TEXT, source TEXT, symbols TEXT, published_at TEXT, "
                 "time_precision TEXT, link_state TEXT)")
    conn.execute("CREATE TABLE labels (item_id TEXT, prompt_version TEXT, status TEXT, "
                 "relevant INTEGER, event_type TEXT, novelty TEXT, severity INTEGER)")
    conn.execute("CREATE TABLE scores (item_id TEXT, tone_pos REAL, tone_neg REAL)")
    for sid, source, syms, at, prec, rel, nov, sev, etype, pos, neg in stories:
        conn.execute("INSERT INTO items VALUES (?, ?, ?, ?, ?, 'linked')",
                     (sid, source, json.dumps(syms), at, prec))
        conn.execute("INSERT INTO labels VALUES (?, 'v1', 'ok', ?, ?, ?, ?)",
                     (sid, rel, etype, nov, sev))
        if pos is not None:
            conn.execute("INSERT INTO scores VALUES (?, ?, ?)", (sid, pos, neg))
    return conn


def test_news_columns_follow_each_market_clock_and_filter_stories():
    us = _bars(["2024-03-07", "2024-03-08", "2024-03-11"], symbol="AAPL")  # Thu, Fri, Mon
    hk = _bars(["2024-03-07", "2024-03-08"], symbol="0700.HK", market="HK")
    us2 = _bars(["2024-03-07", "2024-03-08"], symbol="MSFT")
    t = pd.concat([us, hk, us2], ignore_index=True)
    conn = _news_store([
        # 16:30 New York Thursday: the next US session (Friday).
        ("a", "rss", ["AAPL"], "2024-03-07T21:30:00+00:00", "exact", 1, "new", 2, "earnings", 0.9, 0.1),
        # 12:30 Hong Kong Thursday: that session.
        ("b", "rss", ["0700.HK"], "2024-03-07T04:30:00+00:00", "exact", 1, "new", 3, "deal", 0.2, 0.6),
        # One story linked to two stocks, 10:00 New York Thursday: Thursday for both; no score.
        ("c", "rss", ["AAPL", "MSFT"], "2024-03-07T15:00:00+00:00", "exact", 1, "new", 1, "legal",
         None, None),
        # Each of these adds nothing: a repeat, not relevant, day and batch precision, an 8-K.
        ("d", "rss", ["AAPL"], "2024-03-07T15:00:00+00:00", "exact", 1, "repeat", 3, "deal", 0.9, 0),
        ("e", "rss", ["AAPL"], "2024-03-07T15:00:00+00:00", "exact", 0, "new", None, None, 0.9, 0),
        ("f", "rss", ["AAPL"], "2024-03-07T00:00:00+00:00", "day", 1, "new", 3, "deal", 0.9, 0),
        ("g", "rss", ["AAPL"], "2024-03-07T15:00:00+00:00", "batch", 1, "new", 3, "deal", 0.9, 0),
        ("h", "edgar", ["AAPL"], "2024-03-07T15:00:00+00:00", "exact", 1, "new", 3, "deal", 0.9, 0),
        # 17:00 New York Friday: Monday; a second story on Monday with its own tone.
        ("i", "rss", ["AAPL"], "2024-03-08T22:00:00+00:00", "exact", 1, "new", 1, "rating", 0.5, 0.1),
        ("j", "rss", ["AAPL"], "2024-03-11T14:00:00+00:00", "exact", 1, "new", 2, "deal", 0.1, 0.3),
    ])
    out = add_news_columns(t, news_events(conn)).set_index(["symbol", "date"])
    row = lambda s, d: out.loc[(s, pd.Timestamp(d))]  # noqa: E731
    assert row("AAPL", "2024-03-07")[["news_n", "news_sev", "news_types"]].tolist() == [1, 1, "legal"]
    assert np.isnan(row("AAPL", "2024-03-07")["news_tone"])  # story c has no score
    assert row("AAPL", "2024-03-08")[["news_n", "news_sev", "news_types"]].tolist() == [1, 2, "earnings"]
    assert row("AAPL", "2024-03-08")["news_tone"] == pytest.approx(0.8)
    assert row("AAPL", "2024-03-11")[["news_n", "news_sev", "news_types"]].tolist() == [2, 2, "deal,rating"]
    assert row("AAPL", "2024-03-11")["news_tone"] == pytest.approx((0.4 - 0.2) / 2)
    # The session's last story: its tone is known only from then on.
    assert row("AAPL", "2024-03-11")["news_last"] == pd.Timestamp("2024-03-11T14:00:00Z")
    assert row("AAPL", "2024-03-08")["news_last"] == pd.Timestamp("2024-03-07T21:30:00Z")
    assert pd.isna(row("MSFT", "2024-03-08")["news_last"])
    assert row("0700.HK", "2024-03-07")[["news_n", "news_sev", "news_types"]].tolist() == [1, 3, "deal"]
    assert row("0700.HK", "2024-03-07")["news_tone"] == pytest.approx(-0.4)
    assert row("MSFT", "2024-03-07")["news_n"] == 1
    for quiet in [("0700.HK", "2024-03-08"), ("MSFT", "2024-03-08")]:
        assert row(*quiet)["news_n"] == 0 and np.isnan(row(*quiet)["news_tone"])
        assert row(*quiet)["news_types"] == ""


def test_news_before_the_first_session_is_dropped_and_no_store_means_no_news(tmp_path):
    t = _bars(["2024-03-07", "2024-03-08"], symbol="AAPL")
    conn = _news_store([
        ("a", "rss", ["AAPL"], "2020-01-02T15:00:00+00:00", "exact", 1, "new", 3, "deal", 0.9, 0)])
    assert add_news_columns(t, news_events(conn))["news_n"].tolist() == [0, 0]
    out = signals.stock_table(t, tmp_path / "missing.db")
    assert out["news_n"].tolist() == [0, 0] and out["news_tone"].isna().all()


# --- Round 2 (plan 2026-12-07, Task 2.1) ------------------------------------------------------

ROUND_2_VARIANTS = {
    "past_year_winners": {"12_1", "6_1", "3_0"},
    "overnight": {"overnight_20d", "spread_20d"},
    "news_severe": {"tone", "move"},
    "news_results": {"tone", "move"},
    "news_deal_rating": {"tone", "move"},
    "index_trend": {"ma200", "ma100", "ma50"},
}


@pytest.fixture(scope="module")
def table2(table):
    """Round 1's table with ^HSI and random per-stock news columns."""
    t = table.copy()
    t.loc[t["symbol"] == "SYN5", "symbol"] = "^HSI"
    rng = np.random.default_rng(1)
    t["news_n"] = rng.choice([0, 0, 0, 1, 2], len(t))
    has = t["news_n"] > 0
    t["news_sev"] = np.where(has, rng.integers(1, 4, len(t)), 0)
    types = np.array(["results", "guidance,legal", "deal", "rating,product", "legal", "macro"])
    t["news_types"] = np.where(has, rng.choice(types, len(t)), "")
    t["news_tone"] = np.where(has, rng.uniform(-1, 1, len(t)), np.nan)
    return t


def test_round_2_variants_are_the_plans():
    for name, variants in ROUND_2_VARIANTS.items():
        sig = REGISTRY[name]
        assert set(sig.variants) == variants, name
        assert sig.reason.strip() and 1 <= len(sig.variants) <= 4
    assert REGISTRY["index_trend"].time_series
    assert not any(REGISTRY[n].time_series for n in ("overnight", "news_severe", "news_results"))
    assert "Lou, Polk, Skouras 2019" in REGISTRY["overnight"].reason


@pytest.mark.parametrize("name", sorted(ROUND_2_VARIANTS))
def test_round_2_variants_are_causal(table2, name):
    cut_date = pd.Timestamp("2022-06-30")
    early = table2[table2["date"] <= cut_date]
    for variant, fn in REGISTRY[name].variants.items():
        full = fn(table2, "20d")
        assert full.index.equals(table2.index) and full.notna().any(), (name, variant)
        pd.testing.assert_series_equal(full.loc[early.index], fn(early, "20d"),
                                       check_names=False, obj=f"{name}/{variant}")


def test_momentum_3_0_is_the_last_63_sessions():
    t = pd.DataFrame({"date": pd.bdate_range("2020-01-01", periods=300), "symbol": "X",
                      "market": "US", "close": np.arange(1.0, 301.0)})
    score = REGISTRY["past_year_winners"].variants["3_0"](t, "20d")
    assert score.iloc[299] == pytest.approx(300.0 / 237.0 - 1)
    assert score.iloc[:63].isna().all() and score.iloc[63:].notna().all()


def test_overnight_scores_its_columns(table2):
    v = REGISTRY["overnight"].variants
    assert np.allclose(v["overnight_20d"](table2, "5d"), table2["overnight_20d"], equal_nan=True)
    spread = table2["overnight_20d"] - table2["intraday_20d"]
    assert np.allclose(v["spread_20d"](table2, "5d"), spread, equal_nan=True)


def test_news_signals_score_only_their_sessions():
    t = pd.DataFrame({
        "date": pd.bdate_range("2024-03-04", periods=6), "symbol": "AAPL", "market": "US",
        "ret_1d": [0.01, -0.02, 0.03, -0.04, 0.05, 0.06],
        "news_n": [1, 2, 1, 1, 0, 1],
        "news_sev": [3, 2, 1, 3, 0, 2],
        "news_types": ["results", "guidance,legal", "deal", "rating,legal", "", "macro"],
        "news_tone": [0.5, -0.3, 0.2, -0.6, np.nan, 0.1],
    })
    expect = {  # signal: (rows scored, by position)
        "news_severe": [0, 3],
        "news_results": [0, 1],
        "news_deal_rating": [2, 3],
    }
    for name, rows in expect.items():
        other = [i for i in range(len(t)) if i not in rows]
        tone = REGISTRY[name].variants["tone"](t, "1d")
        move = REGISTRY[name].variants["move"](t, "1d")
        assert tone.iloc[rows].tolist() == t["news_tone"].iloc[rows].tolist(), name
        assert move.iloc[rows].tolist() == t["ret_1d"].iloc[rows].tolist(), name
        assert tone.iloc[other].isna().all() and move.iloc[other].isna().all(), name


def test_index_trend_scores_index_rows_only():
    dates = pd.bdate_range("2020-01-01", periods=260)
    close = np.arange(1.0, 261.0)
    t = pd.concat([pd.DataFrame({"date": dates, "symbol": s, "market": m, "close": close})
                   for s, m in [("^GSPC", "OTHER"), ("^HSI", "OTHER"), ("AAPL", "US")]],
                  ignore_index=True)
    for variant, days in [("ma200", 200), ("ma100", 100), ("ma50", 50)]:
        score = REGISTRY["index_trend"].variants[variant](t, "20d")
        assert score[t["symbol"] == "AAPL"].isna().all()
        last = t.index[(t["symbol"] == "^HSI")][-1]
        assert score[last] == pytest.approx(260.0 / close[-days:].mean() - 1)
        assert score[t["symbol"] == "^GSPC"].iloc[: days - 1].isna().all()


# --- Round 3: peer_lag (plan 2026-12-07 round 3, Task 1.2) -----------------------------------

def _peer_world(n_stocks=8, start="2021-01-01", end="2022-12-30", seed=7):
    """US stocks of independent noise, except LEAD and LAG, which share a common factor, and
    ^GSPC (an index row in market US), which copies LEAD exactly."""
    rng = np.random.default_rng(seed)
    dates = pd.bdate_range(start, end)
    common = rng.normal(0, 0.02, len(dates))
    rets = {f"S{i}": rng.normal(0, 0.02, len(dates)) for i in range(n_stocks)}
    rets["LEAD"] = common + rng.normal(0, 0.002, len(dates))
    rets["LAG"] = common + rng.normal(0, 0.002, len(dates))
    rets["^GSPC"] = rets["LEAD"].copy()
    frames = []
    for symbol, r in rets.items():
        close = 100 * np.cumprod(1 + r)
        frames.append(pd.DataFrame({"date": dates, "symbol": symbol, "market": "US",
                                    "close": close, "ret_1d": r,
                                    "ret_5d": pd.Series(close).pct_change(5).to_numpy()}))
    return pd.concat(frames, ignore_index=True)


def test_peer_lag_is_registered_as_a_pairs_signal():
    sig = REGISTRY["peer_lag"]
    assert sig.family == "links" and sig.pairs and not sig.time_series
    assert set(sig.variants) == {"top5", "top10"}


def test_peer_lag_scores_the_laggard_positive_and_never_uses_index_peers():
    t = _peer_world()
    peers = signals.peer_table(t, 1)
    assert not peers["symbol"].isin(signals.INDEX_SYMBOLS).any()
    assert not any("^GSPC" in p for p in peers["peers"])
    assert set(peers.loc[peers["symbol"] == "LAG", "peers"]) == {("LEAD",)}
    # Plant a lag: on one session LEAD rose 10% over the week while LAG stayed flat.
    day = pd.Timestamp("2022-06-15")
    at = t["date"] == day
    t.loc[at & (t["symbol"] == "LEAD"), "ret_5d"] = 0.10
    t.loc[at & (t["symbol"] == "LAG"), "ret_5d"] = 0.0
    score = signals._peer_lag(1)(t, "5d")
    assert score[at & (t["symbol"] == "LAG")].item() == pytest.approx(0.10)
    assert score[at & (t["symbol"] == "LEAD")].item() == pytest.approx(-0.10)
    assert score[t["symbol"] == "^GSPC"].isna().all()
    top5 = REGISTRY["peer_lag"].variants["top5"](t, "5d")
    assert top5[at & (t["symbol"] == "LAG")].item() > 0


def test_peers_come_only_from_sessions_before_the_month():
    t = _peer_world()
    june = (t["date"] >= "2022-06-01") & (t["date"] < "2022-07-01")
    later = t["date"] >= "2022-06-01"
    # Scramble everything from June on: June's peers must not change, May's scores neither.
    scrambled = t.copy()
    rng = np.random.default_rng(99)
    scrambled.loc[later, "ret_1d"] = rng.normal(0, 0.02, int(later.sum()))
    key = ["symbol", "peers"]
    a = signals.peer_table(t, 3)
    b = signals.peer_table(scrambled, 3)
    june_start = pd.Timestamp("2022-06-01")
    pd.testing.assert_frame_equal(a.loc[a["month"] == june_start, key].reset_index(drop=True),
                                  b.loc[b["month"] == june_start, key].reset_index(drop=True))
    fn = REGISTRY["peer_lag"].variants["top5"]
    cut = t[t["date"] < "2022-06-01"]
    pd.testing.assert_series_equal(fn(t, "5d").loc[cut.index], fn(cut, "5d"), check_names=False)
    assert fn(t, "5d")[june & (t["symbol"] == "LAG")].notna().all()


def test_a_stock_with_under_200_shared_sessions_scores_nan():
    t = _peer_world()
    # NEW starts trading 150 sessions before June 2022: under 200 shared sessions in May's window.
    dates = pd.bdate_range("2021-11-01", "2022-12-30")
    r = np.random.default_rng(5).normal(0, 0.02, len(dates))
    close = 100 * np.cumprod(1 + r)
    new = pd.DataFrame({"date": dates, "symbol": "NEW", "market": "US", "close": close,
                        "ret_1d": r, "ret_5d": pd.Series(close).pct_change(5).to_numpy()})
    t = pd.concat([t, new], ignore_index=True)
    score = REGISTRY["peer_lag"].variants["top5"](t, "5d")
    june = (t["date"] >= "2022-06-01") & (t["date"] < "2022-07-01")
    assert score[june & (t["symbol"] == "NEW")].isna().all()
    assert score[june & (t["symbol"] == "S0")].notna().all()
    peers = signals.peer_table(t, 5)
    assert not any("NEW" in p for p in peers.loc[peers["month"] == "2022-06-01", "peers"])
    # By December NEW has over 200 sessions and is scored.
    dec = t["date"] >= "2022-12-01"
    assert score[dec & (t["symbol"] == "NEW")].notna().any()


def test_peers_stay_in_their_own_market():
    us = _peer_world()
    hk = _peer_world(seed=8)
    hk["symbol"] = hk["symbol"].str.replace("^", "", regex=False) + ".HK"
    hk["market"] = "HK"
    t = pd.concat([us, hk], ignore_index=True)
    peers = signals.peer_table(t, 5)
    market = t.drop_duplicates("symbol").set_index("symbol")["market"]
    for row in peers.itertuples():
        assert all(market[p] == row.market for p in row.peers)


def test_round_6_banded_signals_reuse_the_base_scores():
    t = synthetic_table(n_symbols=6, start="2019-01-01", end="2020-06-30", seed=5)
    for name, family, base, base_variant in (("reversal_band", "reversal", "reversal", "1w"),
                                             ("peer_lag_band", "links", "peer_lag", "top10")):
        signal = REGISTRY[name]
        assert signal.family == family and not signal.pairs and signal.reason
        new_50k = ("exit50_futu50k", "exit50_hsb50k", "top5_futu50k", "top5_hsb50k")
        assert signal.exits == {"exit30": 0.3, "exit50": 0.5, "exit50_futu": 0.5, "top1_futu": 0.5,
                                "top3_futu": 0.5, "top5_futu": 0.5, **dict.fromkeys(new_50k, 0.5)}
        # Round 8 Task 1.2: Futu's fees at each row's trade size; baskets of 1, 3 and 5.
        # Round 16 Task 1.1: each broker at HK$50,000; the top group and a basket of 5.
        assert signal.costs == {"exit50_futu": ("futu", 10_000), "top1_futu": ("futu", 10_000),
                                "top3_futu": ("futu", 3_333), "top5_futu": ("futu", 2_000),
                                "exit50_futu50k": ("futu", 50_000),
                                "exit50_hsb50k": ("hang_seng_bank", 50_000),
                                "top5_futu50k": ("futu", 50_000),
                                "top5_hsb50k": ("hang_seng_bank", 50_000)}
        assert signal.positions == {"top1_futu": 1, "top3_futu": 3, "top5_futu": 5,
                                    "top5_futu50k": 5, "top5_hsb50k": 5}
        expected = REGISTRY[base].variants[base_variant](t, "5d")
        for fn in signal.variants.values():
            assert np.allclose(fn(t, "5d"), expected, equal_nan=True)


def test_round_16_rows_charge_the_brokers_round_trip_at_hk_50000():
    from stock_advisor import fees
    from stock_advisor.bench import gates
    # The plan's stated round trips (%), per broker and market, rounded to 0.01.
    stated = {("futu", "HK"): 0.28, ("futu", "US"): 0.06,
              ("hang_seng_bank", "HK"): 0.72, ("hang_seng_bank", "US"): 0.46}
    for name in ("reversal_band", "peer_lag_band"):
        signal = REGISTRY[name]
        for variant in signals.ROWS_50K:
            broker, size = signal.costs[variant]
            assert size == 50_000
            for market in ("HK", "US"):
                price = gates.DEFAULT_TRADE[market][0]
                value = size if market == "HK" else size * gates.US_PER_HKD
                charged = gates.cost_pct(market, "buy", (broker, size)) + gates.cost_pct(
                    market, "sell", (broker, size))
                assert charged == pytest.approx(
                    fees.round_trip_pct(broker, market, "stock", price, value / price), abs=1e-12)
                assert charged == pytest.approx(stated[broker, market], abs=0.005)


def test_round_16_baskets_never_hold_more_than_five():
    from stock_advisor.bench import gates
    # The basket depends only on the variant's positions and exit mark, so random scores serve.
    rng = np.random.default_rng(16)
    n, periods = 20, 80
    panel = gates.Panel(np.arange(periods), np.array([f"s{i:02d}" for i in range(n)]),
                        np.array(["HK"] * 10 + ["US"] * 10), rng.standard_normal((periods, n)),
                        rng.normal(0, 0.03, (periods, n)))
    for name in ("reversal_band", "peer_lag_band"):
        signal = REGISTRY[name]
        for variant in ("top5_futu50k", "top5_hsb50k"):
            assert signal.positions[variant] == 5 and signal.exits[variant] == 0.5
            held = gates.basket_holdings(panel, signal.positions[variant], signal.exits[variant])
            assert all(h is not None and len(h) == 5 for h in held)


def test_round_5_slow_signals_score_stocks_only():
    from stock_advisor.bench import table as tb
    t = tb.add_beta(synthetic_table(n_symbols=6, start="2019-01-01", end="2020-06-30", seed=5)
                    .replace({"symbol": {"SYN1": "^GSPC", "0000.HK": "^HSI"}}))
    is_index = t["symbol"].isin(signals.INDEX_SYMBOLS)
    for name, variants in (("low_risk", ("vol_250d", "beta_250d")), ("near_high", ("high_250d",))):
        signal = REGISTRY[name]
        assert set(signal.variants) == set(variants)
        for variant, fn in signal.variants.items():
            score = fn(t, "60d")
            assert score.index.equals(t.index)
            assert score[is_index].isna().all()
            assert score[~is_index].notna().any()
            sign = -1.0 if name == "low_risk" else 1.0
            expected = sign * t.loc[~is_index, variant]
            assert np.allclose(score[~is_index], expected, equal_nan=True)


def test_results_surprise_scores_its_table_columns():
    t = synthetic_table(n_symbols=6, start="2020-01-01", end="2020-06-30", seed=5)
    t = t.assign(eps_sue=np.arange(len(t), dtype=float), revenue_sue=-np.arange(len(t), dtype=float))
    signal = REGISTRY["results_surprise"]
    assert signal.family == "results" and set(signal.variants) == {"eps_sue", "revenue_sue"}
    for variant, fn in signal.variants.items():
        assert np.allclose(fn(t, "20d"), t[variant])


def test_inst_holdings_change_scores_its_table_columns():
    t = synthetic_table(n_symbols=6, start="2020-01-01", end="2020-06-30", seed=5)
    t = t.assign(inst_funds_chg=np.arange(len(t), dtype=float), inst_shares_chg=-np.arange(len(t), dtype=float))
    signal = REGISTRY["inst_holdings_change"]
    assert signal.family == "institutional" and set(signal.variants) == {"manager_count", "share_change"}
    assert np.allclose(signal.variants["manager_count"](t, "5d"), t["inst_funds_chg"])
    assert np.allclose(signal.variants["share_change"](t, "20d"), t["inst_shares_chg"])
    # The round's money gate: Futu's fees at a HK$50,000 trade, both variants.
    assert signal.costs == {v: ("futu", 50_000) for v in signal.variants}


def test_value_scores_divide_the_per_share_figure_by_the_close():
    t = pd.DataFrame({
        "symbol": ["AAA", "BBB", "CCC", "DDD", "^GSPC"],
        "close": [50.0, 20.0, 10.0, 40.0, 5000.0],
        "eps_ttm": [5.0, -2.0, np.nan, 2.0, 1.0],
        "book_ps": [25.0, 10.0, -3.0, 0.0, 1.0],
    })
    signal = REGISTRY["value"]
    assert signal.family == "value" and set(signal.variants) == {"earnings_yield", "book_to_price"}
    # Earnings yield: a loss scores negative; no four filed quarters (NaN) and the index score nothing.
    assert np.allclose(signal.variants["earnings_yield"](t, "20d"), [0.1, -0.1, np.nan, 0.05, np.nan],
                       equal_nan=True)
    # Book to price: negative or zero book scores nothing.
    assert np.allclose(signal.variants["book_to_price"](t, "20d"), [0.5, 0.5, np.nan, np.nan, np.nan],
                       equal_nan=True)
