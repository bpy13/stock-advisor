"""Signal table: synthetic bars and tables only."""
import sqlite3

import numpy as np
import pandas as pd

from stock_advisor.bench import table as t
from stock_advisor.price_analysis import analyze_valuation


def _bars(n=300, seed=1):
    rng = np.random.default_rng(seed)
    idx = pd.bdate_range("2024-01-01", periods=n)
    close = pd.Series(100 + rng.normal(0, 1, n).cumsum(), index=idx)
    return pd.DataFrame({"open": close.shift(1).fillna(close.iloc[0]) + 0.1, "high": close + 1,
                         "low": close - 1, "close": close, "volume": 1000.0,
                         "no_trade": False}, index=idx)


def test_rule_stats_match_price_analysis():
    close = _bars()["close"]
    z, pct = t.rule_stats(close)
    assert z.iloc[:251].isna().all()
    m = analyze_valuation("X", close.iloc[:280])
    assert np.isclose(z.iloc[279], m.zscore) and np.isclose(pct.iloc[279], m.percentile_rank)


def test_forward_returns_start_at_next_open():
    b = _bars()
    out = t.price_columns(b)
    o = b["open"].to_numpy()
    assert np.isclose(out["fwd_1d"].iloc[10], o[12] / o[11] - 1)
    assert np.isclose(out["fwd_5d"].iloc[10], o[16] / o[11] - 1)
    assert out["fwd_1d"].iloc[-2:].isna().all()
    assert np.isclose(out["ret_5d"].iloc[10], b["close"].iloc[10] / b["close"].iloc[5] - 1)
    assert np.isclose(out["dist_ma200"].iloc[250], b["close"].iloc[250] / b["close"].iloc[51:251].mean() - 1)


def test_zero_open_gives_no_forward_return():
    # The store holds opens of 0 for 2800.HK in 2009 (Task R26): they gave fwd = inf or -100%,
    # and an inf in one period made gate 3's Sharpe n/a.
    b = _bars()
    b.iloc[12, b.columns.get_loc("open")] = 0.0
    out = t.price_columns(b)
    fwd = out[["fwd_1d", "fwd_5d"]].to_numpy()
    assert not np.isinf(fwd).any() and not (fwd <= -1).any()
    assert np.isnan(out["fwd_1d"].iloc[[10, 11]]).all()  # exit at, then entry at, the bad open
    assert np.isnan(out["fwd_5d"].iloc[11])
    assert np.isfinite(out["fwd_1d"].iloc[12])


def test_insider_net_uses_filing_date_and_window():
    s = pd.bdate_range("2024-01-01", periods=200)
    trades = pd.DataFrame({"filed": pd.to_datetime(["2024-02-01", "2024-03-01"]), "amount": [100.0, -30.0]})
    out = t.insider_net(s, trades)
    assert out[pd.Timestamp("2024-01-31")] == 0
    assert out[pd.Timestamp("2024-02-01")] == 100
    assert out[pd.Timestamp("2024-03-01")] == 70
    assert out[pd.Timestamp("2024-05-02")] == -30  # first filing is over 90 days old


def test_asof_series_waits_for_publication_and_expires():
    s = pd.bdate_range("2024-01-01", periods=60)
    known = pd.Series([5.0], index=pd.to_datetime(["2024-01-10"]))
    out = t.asof_series(s, known, 14)
    assert out[pd.Timestamp("2024-01-09")] != out[pd.Timestamp("2024-01-09")]  # NaN before public
    assert out[pd.Timestamp("2024-01-10")] == 5
    assert np.isnan(out[pd.Timestamp("2024-02-15")])


def _db():
    c = sqlite3.connect(":memory:")
    c.executescript("""
    CREATE TABLE insider_trades (symbol, filed_date, code, value, shares, price, superseded_by);
    CREATE TABLE short_selling (symbol, date, source, position, value, total_volume);
    CREATE TABLE cot_positions (contract_code, date, symbol, open_interest, noncomm_long, noncomm_short);
    INSERT INTO insider_trades VALUES ('AAA','2024-01-05','P',1000,10,100,NULL),
        ('AAA','2024-01-05','S',400,4,100,NULL), ('AAA','2024-01-05','P',9999,1,1,'x');
    INSERT INTO short_selling VALUES ('0005.HK','2024-01-05','sfc_short',200,2000,NULL);
    INSERT INTO cot_positions VALUES ('c','2024-01-09','^GSPC',1000,300,100);
    """)
    return c


def test_slow_columns_dating():
    s = pd.bdate_range("2024-01-01", periods=30)
    us = t.slow_columns(s, "AAA", _db())
    assert us.loc["2024-01-05", "insider_net_90d"] == 600  # superseded row ignored
    assert np.isnan(us.loc["2024-01-11", "cot_net_noncomm"])  # Tuesday data, out Friday 12th
    assert us.loc["2024-01-12", "cot_net_noncomm"] == 200
    assert us.loc["2024-01-12", "cot_net_pct_oi"] == 20
    hk = t.slow_columns(s, "0005.HK", _db(), pd.DataFrame(
        {"symbol": ["0005.HK"], "date": pd.to_datetime(["2023-12-01"]), "shares": [1000.0]}))
    assert np.isnan(hk.loc["2024-01-09", "short_position"])  # published 5 days after the 5th
    assert hk.loc["2024-01-10", "short_position"] == 200
    assert hk.loc["2024-01-10", "short_pct_issued"] == 20
    assert t.slow_columns(s, "AAA", None)["insider_net_90d"].isna().all()


def test_build_table_lists_missing_symbols(monkeypatch):
    monkeypatch.setattr(t, "stored_source", lambda sym, iv="1d": "yahoo" if sym == "AAA" else None)
    monkeypatch.setattr(t.price_store, "read_bars", lambda *a, **k: _bars())
    table, missing = t.build_table([("AAA", "US"), ("0005.HK", "HK")], _db())
    assert missing == ["0005.HK"]
    assert table["symbol"].unique().tolist() == ["AAA"] and len(table) == 300
    assert {"market", "source", "open", "ret_252d", "fwd_5d", "rule_z", "dist_ma200",
            "insider_net_90d", "short_position", "cot_net_noncomm"} <= set(table.columns)


def test_failed_refresh_symbols_reads_utf16_log(tmp_path):
    log = tmp_path / "refresh_log.txt"
    text = "refresh yahoo: 215 symbols done, 0 failed, 5 bars added\n0005.HK 60m failed: no bars returned\n" \
           "refresh yahoo: 119 symbols done, 1 failed, 5 bars added\nALLDONE\n"
    log.write_bytes(b"\xff\xfe" + text.encode("utf-16-le"))
    assert t.failed_refresh_symbols(log) == ["0005.HK 60m failed: no bars returned"]


def _hourly(days=("2024-03-04", "2024-03-05")):
    idx = pd.DatetimeIndex([s for d in days for s in t.calendars.hourly_bar_starts("US", d)])
    close = pd.Series(np.arange(100.0, 100.0 + len(idx)), index=idx)
    return pd.DataFrame({"open": close - 0.5, "high": close + 1, "low": close - 1, "close": close,
                         "volume": 10.0, "no_trade": False}, index=idx)


def test_hourly_columns_returns_and_forward():
    b = _hourly()
    out = t.hourly_columns(b, "US")
    assert len(out) == 14
    assert np.isclose(out["ret_7b"].iloc[8], b["close"].iloc[8] / b["close"].iloc[1] - 1)
    assert np.isclose(out["fwd_1b"].iloc[2], b["open"].iloc[4] / b["open"].iloc[3] - 1)
    # bar 2 is in day 1; its next bar (3) is in day 1, whose close is bar 6's close
    assert np.isclose(out["fwd_to_close"].iloc[2], b["close"].iloc[6] / b["open"].iloc[3] - 1)
    # last bar of day 1 (index 6): the next bar opens day 2, so the next close is day 2's
    assert np.isclose(out["fwd_to_close"].iloc[6], b["close"].iloc[13] / b["open"].iloc[7] - 1)
    assert out["fwd_1b"].iloc[-2:].isna().all()


def test_hourly_columns_drops_off_grid_bars():
    b = _hourly()
    extra = b.iloc[[0]].copy()
    extra.index = extra.index + pd.Timedelta(minutes=5)
    assert len(t.hourly_columns(pd.concat([b, extra]).sort_index(), "US")) == 14


def test_build_table_hourly_flags_stale(monkeypatch):
    monkeypatch.setattr(t, "stored_source", lambda sym, iv="1d": "alpaca")
    monkeypatch.setattr(t.price_store, "read_bars", lambda sym, *a, **k: _hourly(
        ("2024-03-04", "2024-03-05") if sym == "AAA" else ("2024-03-04",)))
    table, missing = t.build_table([("AAA", "US"), ("BBB", "US")], None, interval="60m")
    assert missing == []
    assert table.groupby("symbol")["fresh_until"].first().to_dict() == {
        "AAA": table[table.symbol == "AAA"]["bar_start"].max(),
        "BBB": table[table.symbol == "BBB"]["bar_start"].max()}
    assert table[table.symbol == "BBB"]["stale"].all() and not table[table.symbol == "AAA"]["stale"].any()


def test_twenty_day_horizon_and_overnight_columns():
    from stock_advisor.bench import gates, signals
    b = _bars()
    b.iloc[40, b.columns.get_loc("open")] = 0.0
    out = t.price_columns(b)
    o, c = b["open"].to_numpy(), b["close"].to_numpy()
    assert np.isclose(out["fwd_20d"].iloc[10], o[31] / o[11] - 1)
    assert np.isclose(out["ret_overnight"].iloc[10], o[10] / c[9] - 1)
    assert np.isclose(out["ret_intraday"].iloc[10], c[10] / o[10] - 1)
    assert np.isclose(out["overnight_20d"].iloc[30], out["ret_overnight"].iloc[11:31].sum())
    assert np.isclose(out["intraday_20d"].iloc[30], out["ret_intraday"].iloc[11:31].sum())
    assert out["overnight_20d"].iloc[:19].isna().all()
    assert np.isnan(out[["ret_overnight", "ret_intraday"]].iloc[40]).all()  # open of 0
    assert gates.horizon_steps("20d") == 20
    assert signals.forward_column("20d") in out.columns


def test_sixty_day_horizon_is_exact_on_a_known_path():
    from stock_advisor.bench import gates, signals
    idx = pd.bdate_range("2024-01-01", periods=100)
    opens = pd.Series(np.arange(1.0, 101.0), index=idx)  # open on session i is i + 1
    b = pd.DataFrame({"open": opens, "high": opens + 1, "low": opens - 1, "close": opens + 0.5,
                      "volume": 1.0}, index=idx)
    out = t.price_columns(b)
    assert out["fwd_60d"].iloc[5] == 67.0 / 7.0 - 1  # entry at session 6's open, exit at session 66's
    assert out["fwd_60d"].iloc[38] == 100.0 / 40.0 - 1  # the last row with a full 60 sessions
    assert out["fwd_60d"].iloc[39:].isna().all()
    assert gates.horizon_steps("60d") == 60
    assert signals.forward_column("60d") in out.columns


def _long_table(n=320, seed=4):
    """Long daily table: index ^GSPC, stock A (2x the index plus noise), short stock B (199)."""
    rng = np.random.default_rng(seed)
    idx = pd.bdate_range("2020-01-01", periods=n)
    r_index = rng.normal(0, 0.01, n)
    r_a = 2.0 * r_index + rng.normal(0, 0.002, n)
    frames = []
    for symbol, r, rows in (("^GSPC", r_index, idx), ("A", r_a, idx), ("B", r_a[:199], idx[:199])):
        close = pd.Series(100 * np.exp(np.cumsum(r)), index=rows)
        bars = pd.DataFrame({"open": close, "high": close, "low": close, "close": close,
                             "volume": 1.0})
        frame = t.price_columns(bars)
        frame.insert(0, "market", "US")
        frame.insert(0, "symbol", symbol)
        frame.index.name = "date"
        frames.append(frame.reset_index())
    return t.add_beta(pd.concat(frames, ignore_index=True))


def test_risk_columns_use_only_the_past_and_need_200_sessions():
    table = _long_table()
    a = table[table["symbol"] == "A"].reset_index(drop=True)
    # Volatility and the one-year high read the last 250 sessions up to the row's own close.
    assert np.isclose(a["vol_250d"].iloc[300], a["ret_1d"].iloc[51:301].std())
    assert np.isclose(a["high_250d"].iloc[300], a["close"].iloc[300] / a["close"].iloc[51:301].max())
    assert a["vol_250d"].iloc[:199].isna().all() and a["vol_250d"].iloc[199:].notna().all()
    assert a["high_250d"].iloc[:199].isna().all() and a["high_250d"].iloc[199:].notna().all()
    # Beta: about 2, from the joint window of the stock and its market's index.
    assert a["beta_250d"].iloc[:200].isna().all()
    assert abs(a["beta_250d"].iloc[-1] - 2.0) < 0.05
    # Changing later prices of the stock and of its index leaves earlier values alone.
    later = table.copy()
    after = later["date"] > a["date"].iloc[250]
    mask = (later["symbol"] == "A") & after
    later.loc[mask, "ret_1d"] = 0.5
    later.loc[(later["symbol"] == "^GSPC") & after, "ret_1d"] = -0.3
    again = t.add_beta(later)
    assert np.allclose(again.loc[(again["symbol"] == "A") & ~mask, "beta_250d"].to_numpy(),
                       table.loc[(table["symbol"] == "A") & ~mask, "beta_250d"].to_numpy(),
                       equal_nan=True)
    assert not np.allclose(again.loc[mask, "beta_250d"].to_numpy(), table.loc[mask, "beta_250d"].to_numpy())
    # A stock with under 200 sessions gets no input at all; the index gets no beta.
    b = table[table["symbol"] == "B"]
    assert b[["vol_250d", "high_250d", "beta_250d"]].isna().all().all()
    assert table.loc[table["symbol"] == "^GSPC", "beta_250d"].isna().all()


# --- Results surprise (round 7 Task 1.2) -------------------------------------------------------

def _quarters(n=12, symbol="AAA", eps=None):
    """`n` quarters ending each quarter end from 2021, filed 30 days after the end."""
    ends = pd.date_range("2021-03-31", periods=n, freq="QE")
    eps = np.arange(1.0, n + 1) ** 1.5 if eps is None else np.asarray(eps, float)
    return pd.DataFrame({"symbol": symbol, "period_start": ends - pd.Timedelta(days=89),
                         "period_end": ends, "eps_diluted": eps, "eps_filed": ends + pd.Timedelta(days=30),
                         "eps_derived": False, "revenue": eps * 100, "revenue_filed": ends + pd.Timedelta(days=30),
                         "revenue_derived": False})


def _expected_sue(eps, i):
    change = np.array([eps[k] - eps[k - 4] if k >= 4 else np.nan for k in range(len(eps))])
    past = change[max(0, i - 8):i]
    past = past[~np.isnan(past)]
    return change[i] / past.std(ddof=1) if len(past) >= 6 else np.nan


def test_surprise_is_nan_on_the_filing_day_and_set_on_the_next_session():
    q = _quarters()
    # Quarter 12 is filed 15 days after its end (Monday 2024-01-15), while quarter 11's value
    # (filed 2023-10-30) is still within its 90 days.
    q.loc[11, "eps_filed"] = q.loc[11, "period_end"] + pd.Timedelta(days=15)
    eps = q["eps_diluted"].to_numpy()
    sessions = pd.bdate_range("2021-01-01", "2024-12-31")
    out = t.surprise_columns(sessions, q)
    filed = q["eps_filed"].iloc[10]  # quarter 11 has 6 past changes (quarters 5 to 10)
    nxt = sessions[sessions > filed][0]
    assert np.isclose(out.loc[nxt, "eps_sue"], _expected_sue(eps, 10))
    assert np.isclose(out.loc[nxt, "revenue_sue"], _expected_sue(eps, 10))  # same shape x100
    if filed in sessions:
        assert np.isnan(out.loc[filed, "eps_sue"])  # quarter 10 has only 5 past changes
    # Quarter 12's value replaces it from the session after its own filing.
    last_filed = q["eps_filed"].iloc[11]
    assert last_filed in sessions  # on its own filing date quarter 12 is not yet public
    assert np.isclose(out.loc[last_filed, "eps_sue"], _expected_sue(eps, 10))
    assert not np.isclose(_expected_sue(eps, 10), _expected_sue(eps, 11))
    assert np.isclose(out.loc[sessions[sessions > last_filed][0], "eps_sue"], _expected_sue(eps, 11))
    # 90 calendar days after the filing it is still set; from day 91 it is NaN.
    on_90 = sessions[sessions <= last_filed + pd.Timedelta(days=90)][-1]
    after = sessions[sessions > last_filed + pd.Timedelta(days=90)][0]
    assert out.loc[on_90, "eps_sue"] == out.loc[sessions[sessions > last_filed][0], "eps_sue"]
    assert np.isnan(out.loc[after, "eps_sue"])


def test_under_six_past_changes_gives_nan():
    sue = t.quarter_surprise(_quarters(), "eps_diluted", "eps_filed")
    # Quarters 5 to 10 have 0 to 5 past year-on-year changes; quarter 11 is the first with 6.
    assert sue.iloc[:10].isna().all() and sue.iloc[10:].notna().all()


def test_a_restated_value_never_replaces_the_first_filed_one():
    q = _quarters()
    restated = q.iloc[[11]].assign(eps_diluted=999.0, eps_filed=q["eps_filed"].iloc[11] + pd.Timedelta(days=60))
    sue = t.quarter_surprise(pd.concat([restated, q]), "eps_diluted", "eps_filed")
    assert len(sue) == 12 and np.isclose(sue.iloc[11], _expected_sue(q["eps_diluted"].to_numpy(), 11))


def test_a_quarter_filed_late_is_neither_scored_nor_used_before_its_filing():
    # Quarter 8 (index 7) first appears after quarter 16's filing, as in a 10-K a year later.
    q = _quarters(n=16)
    late = q["eps_filed"].iloc[15] + pd.Timedelta(days=5)
    q.loc[7, "eps_filed"] = late
    eps = q["eps_diluted"].to_numpy()
    sue = t.quarter_surprise(q, "eps_diluted", "eps_filed")
    # Its own late score would overwrite newer quarters' scores, so it has none.
    assert late not in sue.index and len(sue) == 15
    # Quarter 12 (index 11) has no public year-ago value (index 7) on its filing date.
    assert np.isnan(sue[q["eps_filed"].iloc[11]])
    # Quarter 15 (index 14): past changes of indices 5, 6, 8-13, without 7 and without 11
    # (whose year-ago is index 7).
    change = {k: eps[k] - eps[k - 4] for k in (5, 6, 8, 9, 10, 12, 13, 14)}
    past = np.array([change[k] for k in (5, 6, 8, 9, 10, 12, 13)])
    assert np.isclose(sue[q["eps_filed"].iloc[14]], change[14] / past.std(ddof=1))


def test_a_quarter_first_filed_over_120_days_after_its_end_gives_no_score_of_its_own():
    # Round 9 Task 1.1: quarter 12 (index 11) is first filed 125 days after its end, before
    # any later quarter (quarter 13 is filed 60 days after its own end). It is old news.
    q = _quarters(n=16)
    q.loc[11, "eps_filed"] = q.loc[11, "period_end"] + pd.Timedelta(days=125)
    q.loc[12, "eps_filed"] = q.loc[12, "period_end"] + pd.Timedelta(days=60)
    eps = q["eps_diluted"].to_numpy()
    sue = t.quarter_surprise(q, "eps_diluted", "eps_filed")
    assert q.loc[11, "eps_filed"] not in sue.index and len(sue) == 15
    # It still serves as quarter 16's year-ago value and in its past changes, so quarter 16
    # (index 15) scores exactly as with no late filing.
    assert np.isclose(sue[q["eps_filed"].iloc[15]], _expected_sue(eps, 15))
    # A quarter filed exactly 120 days after its end still scores.
    q.loc[11, "eps_filed"] = q.loc[11, "period_end"] + pd.Timedelta(days=120)
    assert q.loc[11, "eps_filed"] in t.quarter_surprise(q, "eps_diluted", "eps_filed").index


def test_eps_in_the_wrong_scale_is_dropped():
    eps = np.arange(1.0, 13) ** 1.5
    eps[3] = 500_000.0
    sue = t.quarter_surprise(_quarters(eps=eps), "eps_diluted", "eps_filed")
    assert len(sue) == 11


def test_hong_kong_stocks_and_funds_score_nan(monkeypatch):
    monkeypatch.setattr(t, "stored_source", lambda sym, iv="1d": "yahoo")
    monkeypatch.setattr(t.price_store, "read_bars", lambda *a, **k: _bars(n=900))
    quarters = pd.concat([_quarters(symbol="AAA"), _quarters(symbol="0005.HK")])
    table, _ = t.build_table([("AAA", "US"), ("0005.HK", "HK"), ("SPY", "US")], None, quarters=quarters)
    by = table.groupby("symbol")[["eps_sue", "revenue_sue"]].count()
    assert by.loc["AAA"].gt(0).all()
    assert by.loc["0005.HK"].eq(0).all() and by.loc["SPY"].eq(0).all()


# --- Fund holdings (round 20 Task 1.2) ----------------------------------------------------------

def _versions(funds=(100, 110, 121), shares=(1e6, 1.5e6, 1.2e6), symbol="AAA"):
    """One row per quarter from 2021 Q1, every report filed 30 days after the quarter's end."""
    ends = pd.date_range("2021-03-31", periods=len(funds), freq="QE")
    return pd.DataFrame({"symbol": symbol, "period": ends, "known_on": ends + pd.Timedelta(days=30),
                         "funds": list(funds), "shares": list(shares),
                         "first_filed": ends + pd.Timedelta(days=1),
                         "median_filed": ends + pd.Timedelta(days=20)})


def test_holdings_change_is_nan_up_to_and_on_the_deadline_and_set_on_the_next_session():
    v = _versions()
    sessions = pd.bdate_range("2021-01-01", "2022-06-30")
    out = t.holdings_columns(sessions, v)
    deadline = v["period"].iloc[1] + pd.Timedelta(days=45)  # 2021-08-14, a Saturday
    nxt = sessions[sessions > deadline][0]
    assert out.loc[sessions[sessions <= deadline], "inst_funds_chg"].isna().all()
    assert np.isclose(out.loc[nxt, "inst_funds_chg"], 0.10)
    assert np.isclose(out.loc[nxt, "inst_shares_chg"], 0.50)
    # Quarter 3 replaces it after its own deadline: 121 / 110 - 1, 1.2 / 1.5 - 1.
    deadline3 = v["period"].iloc[2] + pd.Timedelta(days=45)  # 2021-11-14, a Sunday
    assert np.isclose(out.loc[sessions[sessions <= deadline3][-1], "inst_shares_chg"], 0.50)
    after = sessions[sessions > deadline3][0]
    assert np.isclose(out.loc[after, "inst_funds_chg"], 0.10) and np.isclose(out.loc[after, "inst_shares_chg"], -0.2)
    # Carried 100 calendar days from the deadline, NaN after.
    on_100 = sessions[sessions <= deadline3 + pd.Timedelta(days=100)][-1]
    assert np.isclose(out.loc[on_100, "inst_shares_chg"], -0.2)
    assert out.loc[sessions[sessions > deadline3 + pd.Timedelta(days=100)][0]].isna().all()


def test_on_a_deadline_that_is_a_session_the_new_quarter_is_not_yet_public():
    v = _versions(funds=(100, 110, 121, 133.1), shares=(1e6, 1.5e6, 1.2e6, 0.6e6))
    sessions = pd.bdate_range("2021-01-01", "2022-06-30")
    out = t.holdings_columns(sessions, v)
    deadline4 = v["period"].iloc[3] + pd.Timedelta(days=45)  # Monday 2022-02-14
    assert deadline4 in sessions
    assert np.isclose(out.loc[deadline4, "inst_shares_chg"], -0.2)  # still quarter 3
    assert np.isclose(out.loc[sessions[sessions > deadline4][0], "inst_shares_chg"], -0.5)


def test_a_report_filed_after_the_deadline_does_not_change_the_value():
    v = _versions(funds=(100, 120), shares=(1e6, 1e6))
    deadline = v["period"].iloc[1] + pd.Timedelta(days=45)
    # A late report of either quarter, filed the day after the deadline, is not used.
    late_old = v.iloc[[0]].assign(known_on=deadline + pd.Timedelta(days=1), funds=200)
    late_new = v.iloc[[1]].assign(known_on=deadline + pd.Timedelta(days=1), funds=150)
    on_time = v.iloc[[1]].assign(known_on=deadline, funds=132)  # filed on the deadline: used
    ch = t.holdings_changes(pd.concat([v, late_old, late_new]))
    assert np.isclose(ch.loc[deadline, "inst_funds_chg"], 0.20)
    ch = t.holdings_changes(pd.concat([v, on_time, late_new]))
    assert np.isclose(ch.loc[deadline, "inst_funds_chg"], 0.32)


def test_under_two_quarters_or_a_previous_zero_gives_nan():
    one = t.holdings_changes(_versions(funds=(100,), shares=(1e6,)))
    assert one.isna().all().all()
    zero = t.holdings_changes(_versions(funds=(0, 5), shares=(0.0, 1e3)))
    assert zero.iloc[1].isna().all() and not np.isinf(zero.to_numpy()).any()
    # A missing quarter in between: no quarter before, so NaN.
    gap = _versions(funds=(100, 110, 121)).drop(index=1)
    assert t.holdings_changes(gap).isna().all().all()


def test_hong_kong_stocks_and_funds_have_no_holdings_change(monkeypatch):
    monkeypatch.setattr(t, "stored_source", lambda sym, iv="1d": "yahoo")
    monkeypatch.setattr(t.price_store, "read_bars", lambda *a, **k: _bars(n=900))
    holdings = pd.concat([_versions(funds=range(100, 112), shares=np.arange(1, 13) * 1e6, symbol="AAA"),
                          _versions(funds=range(100, 112), shares=np.arange(1, 13) * 1e6, symbol="0005.HK")])
    table, _ = t.build_table([("AAA", "US"), ("0005.HK", "HK"), ("SPY", "US")], None, holdings=holdings)
    by = table.groupby("symbol")[["inst_funds_chg", "inst_shares_chg"]].count()
    assert by.loc["AAA"].gt(0).all()
    assert by.loc["0005.HK"].eq(0).all() and by.loc["SPY"].eq(0).all()


# --- Trailing earnings and book value per share (round 29 Task 1.1) ----------------------------

def _eps_quarters(n=4, symbol="AAA"):
    """n quarters from 2023 Q1, EPS 1, 2, 3, ..., each filed 30 days after its end."""
    ends = pd.date_range("2023-03-31", periods=n, freq="QE")
    return pd.DataFrame({"symbol": symbol, "period_end": ends, "eps_diluted": np.arange(1.0, n + 1),
                         "eps_filed": ends + pd.Timedelta(days=30)})


def _book(rows, symbol="AAA"):
    """rows: (period_end, equity or None, shares or None, filed)."""
    return pd.DataFrame([{"symbol": symbol, "period_end": pd.Timestamp(e),
                          "equity": np.nan if q is None else q, "equity_filed": pd.Timestamp(f),
                          "shares": np.nan if s is None else s, "shares_filed": pd.Timestamp(f)}
                         for e, q, s, f in rows])


def _closes(sessions, split_on=None, ratio=2.0):
    """Raw close 100 (100 / ratio from ``split_on``); the adjusted close is 100 / ratio throughout."""
    raw = pd.Series(100.0, index=sessions)
    if split_on is not None:
        raw[sessions >= pd.Timestamp(split_on)] = 100.0 / ratio
    else:
        ratio = 1.0
    return raw, pd.Series(100.0 / ratio, index=sessions)


def test_trailing_eps_is_invisible_until_the_session_after_the_fourth_filing():
    q = _eps_quarters(4)
    sessions = pd.bdate_range("2023-06-01", "2024-06-28")
    raw, adj = _closes(sessions)
    out = t.value_columns(sessions, q, None, raw, adj)
    filed = q["eps_filed"].iloc[-1]  # 2024-01-30
    assert out.loc[:filed, "eps_ttm"].isna().all()
    assert np.isclose(out.loc[sessions[sessions > filed][0], "eps_ttm"], 1 + 2 + 3 + 4)


def test_three_filed_quarters_give_no_trailing_eps():
    q = _eps_quarters(3)
    sessions = pd.bdate_range("2023-06-01", "2024-06-28")
    raw, adj = _closes(sessions)
    assert t.value_columns(sessions, q, None, raw, adj)["eps_ttm"].isna().all()
    # Four quarters with one missing in between are not a year either.
    gap = _eps_quarters(5).drop(index=1)
    assert t.value_columns(sessions, gap, None, raw, adj)["eps_ttm"].isna().all()


def test_book_value_waits_for_its_filing_and_a_restatement_for_its_own():
    book = _book([("2023-03-31", 1000.0, 100.0, "2023-05-01"),
                  ("2023-03-31", 900.0, None, "2023-07-03")])  # restated, shares unchanged
    sessions = pd.bdate_range("2023-04-03", "2023-08-31")
    raw, adj = _closes(sessions)
    bv = t.value_columns(sessions, None, book, raw, adj)["book_ps"]
    assert bv.loc[:"2023-05-01"].isna().all()
    assert np.isclose(bv.loc["2023-05-02"], 10.0)
    assert np.isclose(bv.loc["2023-07-03"], 10.0)  # the restatement is not public yet
    assert np.isclose(bv.loc["2023-07-04"], 9.0)


def test_book_value_uses_the_latest_balance_date_with_its_own_share_count():
    book = _book([("2023-03-31", 1000.0, 100.0, "2023-05-01"),
                  ("2023-06-30", 1200.0, None, "2023-08-01")])  # no share count for June yet
    sessions = pd.bdate_range("2023-04-03", "2023-08-31")
    raw, adj = _closes(sessions)
    bv = t.value_columns(sessions, None, book, raw, adj)["book_ps"]
    assert np.isclose(bv.loc["2023-08-01"], 10.0)
    assert bv.loc["2023-08-02":].isna().all()  # equity of June over shares of March would mix dates


def test_a_split_after_the_filing_is_adjusted_to_the_tables_close():
    # EPS filed in the old share basis; a 2-for-1 split on 2024-03-01 halves the raw close.
    q = _eps_quarters(4)
    book = _book([("2023-12-31", 1000.0, 100.0, "2024-01-30")])
    sessions = pd.bdate_range("2023-06-01", "2024-06-28")
    raw, adj = _closes(sessions, split_on="2024-03-01")
    out = t.value_columns(sessions, q, book, raw, adj)
    for day in ("2024-02-15", "2024-03-15"):  # before and after the split
        # Divided by the table's (adjusted) close, the yield is the true one: 10 / 100 raw.
        assert np.isclose(out.loc[day, "eps_ttm"] / adj[day], 10 / 100)
        assert np.isclose(out.loc[day, "book_ps"] / adj[day], 10 / 100)
    # After the split, the figure in today's shares is half the filed one.
    assert np.isclose(out.loc["2024-03-15", "eps_ttm"] / raw["2024-03-15"], 0.1)
    assert np.isclose(out.loc["2024-03-15", "eps_ttm"], 5.0)


def test_value_columns_are_nan_without_raw_closes():
    q = _eps_quarters(4)
    sessions = pd.bdate_range("2023-06-01", "2024-06-28")
    out = t.value_columns(sessions, q, None, None, pd.Series(100.0, index=sessions))
    assert out.isna().all().all()


def test_a_derived_fourth_quarter_across_a_split_gives_no_trailing_eps():
    # Q4 = the 10-K's annual EPS (post-split shares) minus the 10-Q's nine months (pre-split):
    # with a split between the quarter's start and its filing the difference is meaningless.
    q = _eps_quarters(4).assign(period_start=lambda d: d["period_end"] - pd.offsets.QuarterBegin(startingMonth=1),
                                eps_derived=[False, False, False, True])
    sessions = pd.bdate_range("2023-06-01", "2024-06-28")
    raw, adj = _closes(sessions, split_on="2024-01-10")
    assert t.value_columns(sessions, q, None, raw, adj)["eps_ttm"].isna().all()
    # The same quarter reported directly (not derived) stays usable.
    direct = q.assign(eps_derived=False)
    assert t.value_columns(sessions, direct, None, raw, adj)["eps_ttm"].notna().any()
    # A derived quarter with no split in its span stays usable too.
    raw, adj = _closes(sessions, split_on="2024-03-01")
    assert t.value_columns(sessions, q, None, raw, adj)["eps_ttm"].notna().any()
