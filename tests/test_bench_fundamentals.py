"""Tests for the SEC company-facts loader. Small saved sample documents; no network."""

import json
from datetime import date
from pathlib import Path

import pandas as pd
import pytest

from stock_advisor.bench import fundamentals as fu

FIXTURES = Path(__file__).resolve().parent / "fixtures" / "fundamentals"


def facts(name):
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


def test_first_filing_wins_over_later_restatement():
    (row,) = fu.parse_quarters(facts("restated.json"), "AAA").to_dict("records")
    assert row["eps_diluted"] == 1.10  # not the 1.05 restated a year later
    assert row["eps_filed"] == pd.Timestamp("2023-05-04")
    assert row["revenue"] == 990  # the first filing is listed second in the document
    assert row["revenue_filed"] == pd.Timestamp("2023-05-04")
    assert not row["eps_derived"] and not row["revenue_derived"]


def test_fourth_quarter_is_annual_minus_three_quarters():
    q = fu.parse_quarters(facts("fourth_quarter.json"), "BBB").set_index("period_end")
    assert len(q) == 4
    q4 = q.loc[pd.Timestamp("2023-09-30")]
    assert q4["eps_diluted"] == pytest.approx(2.40 - 0.50 - 0.60 - 0.70)
    assert q4["eps_derived"]
    assert q4["eps_filed"] == pd.Timestamp("2023-11-03")  # known once the annual report is
    assert q4["period_start"] == pd.Timestamp("2023-07-02")
    assert q4["revenue"] == pytest.approx(460 - 330)  # annual minus nine months to date
    assert q4["revenue_derived"]


def test_quarter_inside_year_to_date_figure_is_derived():
    q = fu.parse_quarters(facts("fourth_quarter.json"), "BBB").set_index("period_end")
    q2 = q.loc[pd.Timestamp("2023-04-01")]
    assert q2["revenue"] == pytest.approx(210 - 100)  # six months to date minus the first quarter
    assert q2["revenue_derived"] and not q2["eps_derived"]
    assert q2["revenue_filed"] == pd.Timestamp("2023-05-01")


def test_quarter_ends_days_apart_are_one_row():
    doc = {"facts": {"us-gaap": {
        "EarningsPerShareDiluted": {"units": {"USD/shares": [
            {"start": "2009-04-04", "end": "2009-07-03", "val": 1.0, "filed": "2009-08-01"},
            {"start": "2009-04-01", "end": "2009-06-30", "val": 1.2, "filed": "2010-08-01"}]}},
        "Revenues": {"units": {"USD": [
            {"start": "2009-04-01", "end": "2009-06-30", "val": 50, "filed": "2009-08-01"}]}}}}}
    (row,) = fu.parse_quarters(doc, "CCC").to_dict("records")
    assert (row["eps_diluted"], row["revenue"]) == (1.0, 50)
    assert row["period_end"] == pd.Timestamp("2009-07-03")


def test_no_derivation_without_all_pieces():
    values = {(date(2022, 10, 1), date(2022, 12, 31)): fu.Value(1.0, date(2023, 2, 1)),
              (date(2022, 10, 1), date(2023, 9, 30)): fu.Value(4.0, date(2023, 11, 3))}
    assert list(fu.quarterly(values)) == [(date(2022, 10, 1), date(2022, 12, 31))]


def test_stock_without_cik_is_skipped_and_counted():
    docs = {1: facts("restated.json"), 2: facts("fourth_quarter.json"), 3: facts("fund.json")}
    result = fu.load(["AAA", "BBB", "FUND", "NOCIK"], {"AAA": 1, "BBB": 2, "FUND": 3},
                     docs.__getitem__)
    assert result.loaded == ["AAA", "BBB"]
    assert result.no_cik == ["NOCIK"]
    assert result.no_quarters == ["FUND"]
    s = fu.summary(result)
    assert (s["stocks_loaded"], s["skipped_no_cik"], s["skipped_no_earnings"]) == (2, 1, 1)
    assert s["quarters"] == 5
    assert s["first_filed"] == "2023-02-01"
    assert s["last_filed"] == "2023-11-03"
    assert s["share_derived"] == pytest.approx(2 / 5)
    assert s["suspect_late_filed"] == 0


def test_failed_fetch_is_counted():
    def broken(cik):
        raise OSError("404")
    result = fu.load(["AAA"], {"AAA": 1}, broken)
    assert result.failed == ["AAA"] and result.quarters.empty


def test_facts_are_cached(tmp_path):
    class Http:
        calls = 0

        def get(self, url):
            Http.calls += 1
            return type("R", (), {"content": json.dumps({"cik": 7}).encode()})()
    assert fu.fetch_facts(Http(), 7, tmp_path) == {"cik": 7}
    assert fu.fetch_facts(Http(), 7, tmp_path) == {"cik": 7}
    assert Http.calls == 1
