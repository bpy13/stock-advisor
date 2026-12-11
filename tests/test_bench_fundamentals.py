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


# --- Book value (round 29 Task 1.1) -------------------------------------------------------------

def _instant(end, val, filed, accn):
    return {"end": end, "val": val, "filed": filed, "accn": accn}


def _book_doc():
    """Equity at two quarter ends; the 2023-03-31 figure is restated in a later filing."""
    return {"facts": {
        "us-gaap": {
            "StockholdersEquity": {"units": {"USD": [
                _instant("2023-03-31", 1000.0, "2023-05-01", "A1"),
                _instant("2023-03-31", 1000.0, "2023-08-01", "A2"),  # comparison figure, same value
                _instant("2023-06-30", 1100.0, "2023-08-01", "A2"),
                _instant("2023-03-31", 900.0, "2024-02-01", "A3")]}},  # restated
            # Only used where StockholdersEquity has no figure for the date.
            "StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest": {"units": {"USD": [
                _instant("2023-03-31", 1500.0, "2023-05-01", "A1"),
                _instant("2022-12-31", 950.0, "2023-02-01", "A0")]}},
            "CommonStockSharesOutstanding": {"units": {"shares": [
                _instant("2023-03-31", 100.0, "2023-05-01", "A1")]}}},
        "dei": {"EntityCommonStockSharesOutstanding": {"units": {"shares": [
            _instant("2023-04-25", 99.0, "2023-05-01", "A1"),  # the balance date has a us-gaap count
            _instant("2023-07-28", 110.0, "2023-08-01", "A2"),
            _instant("2023-01-30", 95.0, "2023-02-01", "A0")]}}}}}


def test_book_keeps_each_restatement_with_its_own_filing_date():
    b = fu.parse_book(_book_doc(), "AAA")
    eq = b.dropna(subset=["equity"]).set_index(["period_end", "equity_filed"])["equity"]
    assert eq.to_dict() == {
        (pd.Timestamp("2022-12-31"), pd.Timestamp("2023-02-01")): 950.0,  # fallback tag
        (pd.Timestamp("2023-03-31"), pd.Timestamp("2023-05-01")): 1000.0,
        (pd.Timestamp("2023-03-31"), pd.Timestamp("2024-02-01")): 900.0,  # the repeat is dropped
        (pd.Timestamp("2023-06-30"), pd.Timestamp("2023-08-01")): 1100.0}
    assert (b["symbol"] == "AAA").all()


def test_book_share_count_prefers_the_balance_sheet_then_the_cover_page():
    b = fu.parse_book(_book_doc(), "AAA")
    sh = b.dropna(subset=["shares"]).set_index(["period_end", "shares_filed"])["shares"]
    assert sh.to_dict() == {
        (pd.Timestamp("2022-12-31"), pd.Timestamp("2023-02-01")): 95.0,  # cover page, keyed to the balance date
        (pd.Timestamp("2023-03-31"), pd.Timestamp("2023-05-01")): 100.0,
        (pd.Timestamp("2023-06-30"), pd.Timestamp("2023-08-01")): 110.0}


def test_book_is_empty_without_equity():
    assert fu.parse_book({"facts": {}}, "AAA").empty


def test_book_share_count_falls_back_to_the_quarters_weighted_diluted_count():
    doc = _book_doc()
    del doc["facts"]["dei"]
    doc["facts"]["us-gaap"]["WeightedAverageNumberOfDilutedSharesOutstanding"] = {"units": {"shares": [
        {"start": "2023-04-01", "end": "2023-06-30", "val": 108.0, "filed": "2023-08-01"},
        {"start": "2023-01-01", "end": "2023-06-30", "val": 104.0, "filed": "2023-08-01"},  # six months
        {"start": "2023-01-01", "end": "2023-03-31", "val": 101.0, "filed": "2023-05-01"}]}}
    sh = fu.parse_book(doc, "AAA").dropna(subset=["shares"]).set_index("period_end")["shares"]
    assert sh.to_dict() == {pd.Timestamp("2023-03-31"): 100.0,  # the balance sheet's count wins
                            pd.Timestamp("2023-06-30"): 108.0}  # the shortest period ending there


def test_book_drops_a_share_count_in_the_wrong_scale():
    doc = _book_doc()
    doc["facts"]["us-gaap"]["CommonStockSharesOutstanding"]["units"]["shares"] += [
        _instant("2023-06-30", 0.11, "2023-08-01", "A2"),  # thousands, not shares
        _instant("2023-09-30", 112.0, "2023-11-01", "A4")]
    sh = fu.parse_book(doc, "AAA").dropna(subset=["shares"]).set_index("period_end")["shares"]
    assert pd.Timestamp("2023-06-30") in sh.index and sh[pd.Timestamp("2023-06-30")] == 110.0  # cover page
    assert sh.max() / sh.min() < 2
