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
