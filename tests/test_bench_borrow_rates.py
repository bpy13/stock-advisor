"""The stock-loan rate store and its Futu reader (round 17 Task 1.2). No network, no OpenD."""

import json
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from stock_advisor import fees
from stock_advisor.bench import borrow_rates as br

SAMPLE = Path(__file__).parent / "fixtures" / "futu_margin_ratio_doc_sample.json"
TODAY = date(2026, 12, 8)


def sample_frame() -> pd.DataFrame:
    return pd.DataFrame(json.loads(SAMPLE.read_text(encoding="utf-8"))["rows"])


def store(rows) -> pd.DataFrame:
    return pd.DataFrame(rows, columns=br.COLUMNS)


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


def test_store_round_trip_keeps_rows_of_symbols_not_refreshed(tmp_path):
    path = tmp_path / "rates.parquet"
    assert br.read_store(path).empty
    br.write_store(store([["AAPL", 0.01, True, date(2026, 11, 1), br.SOURCE]]), path)
    br.write_store(store([["MSFT", 0.02, False, TODAY, br.SOURCE]]), path)
    got = br.read_store(path).set_index("symbol")
    assert got.loc["AAPL", "rate"] == 0.01 and got.loc["MSFT", "shortable"] == False  # noqa: E712
    assert got.loc["MSFT", "read_on"] == TODAY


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


class FakeTradeContext:
    """Has only the calls the reader may make; any other call (unlock, order) fails."""
    made = []

    def __init__(self, filter_trdmarket=None, host=None, port=None):
        self.market = filter_trdmarket

    def get_margin_ratio(self, code_list):
        FakeTradeContext.made.append(list(code_list))
        frame = sample_frame()
        return 0, frame[frame["code"].isin(code_list)].reset_index(drop=True)

    def close(self):
        pass


def test_reader_is_off_by_default_and_reads_only_margin_ratios_when_on(monkeypatch, tmp_path):
    monkeypatch.delenv(br.SETTING, raising=False)
    monkeypatch.setattr("stock_advisor.news.settings.load_env", lambda env_file=None: None)
    with pytest.raises(br.ReaderOff, match=br.SETTING):
        br.fetch(["0700.HK"], TODAY)
    monkeypatch.setenv(br.SETTING, "1")
    monkeypatch.setattr(br, "_trade_context", lambda market: FakeTradeContext(market))
    monkeypatch.setattr(br, "_port_open", lambda: True)
    FakeTradeContext.made = []
    rows = br.fetch(["0700.HK", "9988.HK", "AAPL"], TODAY, pause=0)
    assert FakeTradeContext.made == [["HK.00700", "HK.09988"], ["US.AAPL"]]
    assert rows["symbol"].tolist() == ["0700.HK", "9988.HK"]  # AAPL: no row came back
