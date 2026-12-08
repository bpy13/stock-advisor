"""The stock-loan rate store and its Futu reader (round 17 Task 1.2). No network, no OpenD."""

import json
from datetime import date, datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from stock_advisor import fees
from stock_advisor.bench import borrow_rates as br

SAMPLE = Path(__file__).parent / "fixtures" / "futu_margin_ratio_doc_sample.json"
TODAY = date(2026, 12, 8)
YESTERDAY = date(2026, 12, 7)


def sample_frame() -> pd.DataFrame:
    return pd.DataFrame(json.loads(SAMPLE.read_text(encoding="utf-8"))["rows"])


OLD_COLUMNS = ["symbol", "rate", "shortable", "read_on", "source"]  # the store before round 18


def store(rows) -> pd.DataFrame:
    """Rows in the old five-column shape; the store fills the newer columns as unknown."""
    return pd.DataFrame(rows, columns=OLD_COLUMNS)


def test_recorded_sample_becomes_store_rows_in_yearly_fractions():
    rows = br.from_margin_ratio(sample_frame(), {"HK.00700": "0700.HK", "HK.09988": "9988.HK"}, TODAY)
    assert list(rows.columns) == br.COLUMNS
    assert rows.set_index("symbol")["rate"].to_dict() == pytest.approx({"0700.HK": 0.0089, "9988.HK": 0.0095})
    assert rows["shortable"].tolist() == [True, True]
    assert set(rows["read_on"]) == {TODAY} and set(rows["source"]) == {br.SOURCE}


def test_na_fields_give_no_rate_and_only_an_explicit_no_blocks_shorting():
    frame = sample_frame().astype(object)
    frame.loc[0, "short_fee_rate"] = "N/A"
    frame.loc[1, "is_short_permit"] = False
    rows = br.from_margin_ratio(frame, {"HK.00700": "0700.HK", "HK.09988": "9988.HK"}, TODAY).set_index("symbol")
    assert np.isnan(rows.loc["0700.HK", "rate"]) and rows.loc["0700.HK", "shortable"]
    assert not rows.loc["9988.HK", "shortable"]


def test_store_keeps_one_row_per_symbol_and_day_and_a_same_day_read_replaces_that_day_only(tmp_path):
    path = tmp_path / "rates.parquet"
    assert br.read_store(path).empty
    br.write_store(store([["AAPL", 0.01, True, YESTERDAY, br.SOURCE]]), path)
    br.write_store(store([["AAPL", 0.02, True, TODAY, br.SOURCE],
                          ["MSFT", 0.02, False, TODAY, br.SOURCE]]), path)
    br.write_store(store([["AAPL", 0.03, True, TODAY, br.SOURCE]]), path)  # a second read today
    got = br.read_store(path).set_index(["symbol", "read_on"])["rate"].to_dict()
    assert got == {("AAPL", YESTERDAY): 0.01, ("AAPL", TODAY): 0.03, ("MSFT", TODAY): 0.02}


def test_a_write_stopped_midway_leaves_the_old_store_whole(tmp_path, monkeypatch):
    path = tmp_path / "rates.parquet"
    br.write_store(store([["AAPL", 0.01, True, YESTERDAY, br.SOURCE]]), path)
    real = pd.DataFrame.to_parquet

    def half_then_fail(self, target, *a, **k):
        Path(target).write_bytes(b"PAR1 half")  # a truncated file, as if the process stopped
        raise OSError("stopped mid-write")

    monkeypatch.setattr(pd.DataFrame, "to_parquet", half_then_fail)
    with pytest.raises(OSError):
        br.write_store(store([["AAPL", 0.02, True, TODAY, br.SOURCE]]), path)
    monkeypatch.setattr(pd.DataFrame, "to_parquet", real)
    assert br.read_store(path)["rate"].tolist() == [0.01]


def test_us_share_class_codes_use_futus_dot_form():
    assert br.to_futu_code("BRK-B") == "US.BRK.B"
    assert br.to_futu_code("AAPL") == "US.AAPL"
    assert br.to_futu_code("0700.HK") == "HK.00700"


def test_rates_for_falls_back_on_missing_stale_and_unrated_rows():
    rows = store([["A", 0.20, True, TODAY, br.SOURCE],
                  ["B", 0.01, False, date(2026, 10, 1), br.SOURCE],  # 68 days old: ignored entirely
                  ["C", np.nan, False, TODAY, br.SOURCE]])           # no rate, but marked not shortable
    got = br.rates_for(np.array(["A", "B", "C", "D"]), rows, TODAY)
    assert got.rate.tolist() == [0.20] + [fees.MOOMOO_STOCK_LOAN_RATE] * 3
    assert got.fetched.tolist() == [True, False, False, False]
    assert got.shortable.tolist() == [True, True, False, True]
    assert got.read_on == TODAY


def test_rates_for_an_empty_store_is_all_assumed():
    got = br.rates_for(np.array(["A", "B"]), br.read_store(Path("no/such/rates.parquet")), TODAY)
    assert not got.fetched.any() and got.shortable.all() and got.read_on is None


def test_rates_for_uses_each_symbols_newest_row():
    rows = store([["A", 0.01, True, YESTERDAY, br.SOURCE],
                  ["A", 0.05, False, TODAY, br.SOURCE],
                  ["B", 0.02, True, YESTERDAY, br.SOURCE]])
    got = br.rates_for(np.array(["A", "B"]), rows, TODAY)
    assert got.rate.tolist() == [0.05, 0.02] and got.shortable.tolist() == [False, True]


# --- The daily reader, with a fake client (no OpenD, no network) ----------------------------------

class FakeTradeContext:
    """Has only the calls the reader may make; any other call (unlock, order) fails."""
    made = []
    answer = staticmethod(lambda codes: (0, sample_frame()[sample_frame()["code"].isin(codes)].reset_index(drop=True)))

    def __init__(self, market=None):
        self.market = market

    def get_margin_ratio(self, code_list):
        FakeTradeContext.made.append(list(code_list))
        return FakeTradeContext.answer(code_list)

    def close(self):
        pass


@pytest.fixture
def fake_futu(monkeypatch):
    """OpenD answers on its port; the trade context is the fake. Settings come from env only."""
    monkeypatch.setattr("stock_advisor.news.settings.load_env", lambda env_file=None: None)
    monkeypatch.delenv(br.SETTING, raising=False)
    monkeypatch.setattr(br, "_port_open", lambda: True)
    monkeypatch.setattr(br, "_trade_context", FakeTradeContext)
    FakeTradeContext.made = []
    monkeypatch.setattr(FakeTradeContext, "answer", FakeTradeContext.answer)
    return FakeTradeContext


def test_reader_is_on_by_default_and_reads_margin_ratios_per_market(fake_futu, tmp_path):
    line = br.read_today(["0700.HK", "9988.HK", "AAPL"], TODAY, tmp_path / "r.parquet", pause=0)
    assert fake_futu.made == [["HK.00700", "HK.09988"], ["US.AAPL"]]
    assert br.read_store(tmp_path / "r.parquet")["symbol"].tolist() == ["0700.HK", "9988.HK"]
    assert line.startswith("read 2 rates for 3 stocks")


def test_setting_zero_switches_the_reader_off(fake_futu, monkeypatch, tmp_path):
    monkeypatch.setenv(br.SETTING, "0")
    line = br.read_today(["0700.HK"], TODAY, tmp_path / "r.parquet", pause=0)
    assert fake_futu.made == [] and "off" in line and not (tmp_path / "r.parquet").exists()


def test_a_port_that_does_not_answer_gives_no_call_and_no_error(fake_futu, monkeypatch, tmp_path, caplog):
    opened = []
    monkeypatch.setattr(br, "_port_open", lambda: False)
    monkeypatch.setattr(br, "_trade_context", lambda market: opened.append(market))
    with caplog.at_level("INFO", logger=br.log.name):
        line = br.read_today(["0700.HK", "AAPL"], TODAY, tmp_path / "r.parquet", pause=0)
    assert opened == [] and line == "OpenD is not answering; no rate read today"
    assert caplog.text.count("OpenD is not answering; no rate read today") == 1
    assert not (tmp_path / "r.parquet").exists()


@pytest.mark.parametrize("answer", [lambda codes: (-1, "not logged in, acc 1234567890123"),
                                    lambda codes: (_ for _ in ()).throw(RuntimeError("no margin account"))])
def test_a_refused_call_is_logged_once_and_returns(fake_futu, monkeypatch, tmp_path, caplog, answer):
    monkeypatch.setattr(fake_futu, "answer", staticmethod(answer))
    symbols = [f"{n:04d}.HK" for n in range(1, 151)] + ["AAPL"]  # two HK requests and a US one
    with caplog.at_level("INFO", logger=br.log.name):
        line = br.read_today(symbols, TODAY, tmp_path / "r.parquet", pause=0)
    assert fake_futu.made == [symbols_hk_first_request(), ["US.AAPL"]]  # a refusal ends that market only
    assert line.startswith("OpenD refused the rate read") and caplog.text.count("refused") == 1
    assert "HK: " in line and "US: " in line
    assert "1234567890123" not in caplog.text and "1234567890123" not in line  # no account number
    assert not (tmp_path / "r.parquet").exists()


def symbols_hk_first_request():
    return [f"HK.{n:05d}" for n in range(1, 101)]


def answer_for(permit=lambda code: True, pool=1000.0, refuse=lambda code: False):
    """A fake `get_margin_ratio` answer with one row per code asked for, in Futu's shape."""
    def answer(codes):
        if any(refuse(c) for c in codes):
            return -1, "this market is refused"
        return 0, pd.DataFrame([{"code": c, "is_short_permit": permit(c), "short_pool_remain": pool,
                                 "short_fee_rate": 1.5} for c in codes])
    return staticmethod(answer)


def test_a_market_whose_every_stock_is_not_shortable_stores_nothing_for_it(fake_futu, monkeypatch, tmp_path, caplog):
    # A cash account answers "not shortable" for every stock, with no error (round 18 decision 6).
    monkeypatch.setattr(fake_futu, "answer", answer_for(permit=lambda c: c == "US.AAPL"))
    with caplog.at_level("INFO", logger=br.log.name):
        line = br.read_today(["0700.HK", "9988.HK", "AAPL", "MSFT"], TODAY, tmp_path / "r.parquet", pause=0)
    rows = br.read_store(tmp_path / "r.parquet").set_index("symbol")
    assert sorted(rows.index) == ["AAPL", "MSFT"]  # the mixed market is stored as answered
    assert rows.loc["AAPL", "shortable"] and not rows.loc["MSFT", "shortable"]
    note = "every stock came back not shortable; likely the wrong account; nothing stored for HK"
    assert note in line and note in caplog.text


def test_a_refusal_in_one_market_still_reads_and_stores_the_other(fake_futu, monkeypatch, tmp_path, caplog):
    monkeypatch.setattr(fake_futu, "answer", answer_for(refuse=lambda c: c.startswith("HK.")))
    with caplog.at_level("INFO", logger=br.log.name):
        line = br.read_today(["0700.HK", "AAPL", "MSFT"], TODAY, tmp_path / "r.parquet", pause=0)
    assert fake_futu.made == [["HK.00700"], ["US.AAPL", "US.MSFT"]]
    assert br.read_store(tmp_path / "r.parquet")["symbol"].tolist() == ["AAPL", "MSFT"]
    assert "OpenD refused the rate read (HK: this market is refused)" in caplog.text
    assert "read 2 rates for 3 stocks" in line


def test_a_read_after_midnight_keeps_the_runs_date_and_stores_the_exact_time(fake_futu, monkeypatch, tmp_path):
    # The 22:00 run began on 8 Dec; its rate read starts at 00:15 on 9 Dec (round 18 decision 5).
    # 00:15:07 in Hong Kong is 16:15:07 UTC the day before; the time is stored in UTC with its zone.
    monkeypatch.setattr(br, "_now", lambda: datetime(2026, 12, 8, 16, 15, 7, tzinfo=timezone.utc))
    br.read_today(["0700.HK"], TODAY, tmp_path / "r.parquet", pause=0)
    row = br.read_store(tmp_path / "r.parquet").iloc[0]
    assert row["read_on"] == TODAY
    assert row["read_at"] == pd.Timestamp(2026, 12, 8, 16, 15, 7, tz="UTC")
    assert str(pd.read_parquet(tmp_path / "r.parquet")["read_at"].dt.tz) == "UTC"


def test_an_older_store_with_a_local_read_time_loads_as_hong_kong_time(tmp_path):
    path = tmp_path / "r.parquet"
    old = store([["AAPL", 0.01, True, TODAY, br.SOURCE]])
    old["read_at"] = pd.Timestamp(2026, 12, 9, 0, 15, 7)  # naive, as round 18 wrote it
    old["available"] = 5.0
    old.assign(read_on=pd.to_datetime(old["read_on"])).to_parquet(path, index=False)
    got = br.read_store(path)
    assert got.loc[0, "read_at"] == pd.Timestamp(2026, 12, 8, 16, 15, 7, tz="UTC")
    assert got.loc[0, "read_on"] == TODAY


def test_shares_left_to_borrow_are_stored_and_survive_a_second_read_the_same_day(fake_futu, monkeypatch, tmp_path):
    path = tmp_path / "r.parquet"
    monkeypatch.setattr(fake_futu, "answer", answer_for(pool=500.0))
    br.read_today(["AAPL"], YESTERDAY, path, pause=0)
    br.read_today(["AAPL"], TODAY, path, pause=0)
    monkeypatch.setattr(fake_futu, "answer", answer_for(pool=700.0))
    br.read_today(["AAPL"], TODAY, path, pause=0)  # a second read today
    got = br.read_store(path).set_index("read_on")["available"].to_dict()
    assert got == {YESTERDAY: 500.0, TODAY: 700.0}


def test_an_older_store_without_the_new_columns_still_loads_and_takes_new_rows(fake_futu, tmp_path):
    path = tmp_path / "r.parquet"
    old = store([["AAPL", 0.01, True, YESTERDAY, br.SOURCE]])
    old.assign(read_on=pd.to_datetime(old["read_on"])).to_parquet(path, index=False)
    got = br.read_store(path)
    assert list(got.columns) == br.COLUMNS and got["read_on"].tolist() == [YESTERDAY]
    assert pd.isna(got.loc[0, "available"]) and pd.isna(got.loc[0, "read_at"])
    br.read_today(["0700.HK"], TODAY, path, pause=0)
    rows = br.read_store(path).set_index("symbol")
    assert rows.loc["AAPL", "rate"] == 0.01 and rows.loc["0700.HK", "available"] == 1826900.0
    assert br.rates_for(np.array(["AAPL"]), br.read_store(path), TODAY).rate.tolist() == [0.01]


def test_two_days_of_reads_leave_two_days_of_rows_and_the_gate_uses_the_newer(fake_futu, monkeypatch, tmp_path):
    path = tmp_path / "r.parquet"
    br.read_today(["0700.HK"], YESTERDAY, path, pause=0)

    def dearer(codes):
        frame = sample_frame()
        frame["short_fee_rate"] = 5.0
        return 0, frame[frame["code"].isin(codes)].reset_index(drop=True)

    monkeypatch.setattr(fake_futu, "answer", staticmethod(dearer))
    br.read_today(["0700.HK"], TODAY, path, pause=0)
    rows = br.read_store(path)
    assert sorted(rows["read_on"]) == [YESTERDAY, TODAY]
    assert br.rates_for(np.array(["0700.HK"]), rows, TODAY).rate.tolist() == pytest.approx([0.05])


def test_store_keeps_only_symbol_date_rate_permit_and_source(fake_futu, tmp_path):
    br.read_today(["0700.HK"], TODAY, tmp_path / "r.parquet", pause=0)
    assert list(pd.read_parquet(tmp_path / "r.parquet").columns) == br.COLUMNS


def test_the_reader_names_no_trading_call_but_open_close_and_get_margin_ratio():
    """Every public method of Futu's trade context except close and get_margin_ratio (unlock,
    orders, account queries) must not appear anywhere in the reader's module."""
    import ast
    import inspect

    futu = pytest.importorskip("futu")
    forbidden = {m for m in dir(futu.OpenSecTradeContext) if not m.startswith("_")} - {"close", "get_margin_ratio"}
    forbidden |= {"unlock_trade", "place_order", "modify_order", "cancel_all_order", "accinfo_query"}
    tree = ast.parse(inspect.getsource(br))
    names = {n.attr for n in ast.walk(tree) if isinstance(n, ast.Attribute)}
    names |= {n.id for n in ast.walk(tree) if isinstance(n, ast.Name)}
    names |= {n.value for n in ast.walk(tree) if isinstance(n, ast.Constant) and isinstance(n.value, str)}
    assert not names & forbidden
    calls_on_ctx = {n.func.attr for n in ast.walk(tree) if isinstance(n, ast.Call)
                    and isinstance(n.func, ast.Attribute) and isinstance(n.func.value, ast.Name)
                    and n.func.value.id == "ctx"}
    assert calls_on_ctx == {"get_margin_ratio", "close"}
