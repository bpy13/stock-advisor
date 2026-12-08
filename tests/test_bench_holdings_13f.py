"""13F holdings loader on small synthetic data sets (no network)."""

import zipfile
from datetime import date

import pandas as pd
import pytest

from stock_advisor.bench import holdings_13f as h

SUB_HEAD = "ACCESSION_NUMBER\tFILING_DATE\tSUBMISSIONTYPE\tCIK\tPERIODOFREPORT"
COVER_HEAD = "ACCESSION_NUMBER\tREPORTCALENDARORQUARTER\tISAMENDMENT\tAMENDMENTNO\tAMENDMENTTYPE"
INFO_HEAD = "ACCESSION_NUMBER\tINFOTABLE_SK\tNAMEOFISSUER\tTITLEOFCLASS\tCUSIP\tFIGI\tVALUE\tSSHPRNAMT\tSSHPRNAMTTYPE\tPUTCALL"
AAA, BBB, OTHER = "000000AA1", "000000BB2", "999999ZZ9"
CUSIPS = {AAA: "AAA", BBB: "BBB"}


def make_zip(path, submissions, covers, infos, name=lambda member: member, leave_out=()):
    """submissions: (acc, filed, form, cik, period); covers: (acc, isamend, type); infos: (acc, cusip, shares, type, putcall).

    `name` maps each member's usual name to the one stored (a sub-folder, other letter case);
    members in `leave_out` are not written.
    """
    members = {
        "SUBMISSION.tsv": "\n".join([SUB_HEAD] + ["\t".join(r) for r in submissions]) + "\n",
        "COVERPAGE.tsv": "\n".join([COVER_HEAD] + [f"{a}\t30-JUN-2020\t{i}\t\t{t}" for a, i, t in covers]) + "\n",
        "INFOTABLE.tsv": "\n".join(
            [INFO_HEAD] + [f"{a}\t1\tX\tCOM\t{c}\t\t1\t{s}\t{t}\t{p}" for a, c, s, t, p in infos]) + "\n",
    }
    with zipfile.ZipFile(path, "w") as z:
        for member, text in members.items():
            if member not in leave_out:
                z.writestr(name(member), text)
    return path


def versions(tmp_path, submissions, covers, infos):
    reports, holdings = h.parse_dataset(make_zip(tmp_path / "s.zip", submissions, covers, infos), CUSIPS)
    return h.quarter_versions(reports, holdings)


def at(frame, symbol, day):
    """Funds and shares of `symbol` as known at the end of `day`."""
    rows = frame[(frame.symbol == symbol) & (frame.known_on <= pd.Timestamp(day))]
    return tuple(rows.iloc[-1][["funds", "shares"]]) if len(rows) else (0, 0.0)


def test_amendment_replaces_only_from_its_own_filing_date(tmp_path):
    v = versions(tmp_path, [
        ("a1", "10-AUG-2020", "13F-HR", "001", "30-JUN-2020"),
        ("a2", "12-AUG-2020", "13F-HR", "002", "30-JUN-2020"),
        ("a3", "01-OCT-2020", "13F-HR/A", "001", "30-JUN-2020"),  # restatement: 100 -> 300
        ("a4", "05-OCT-2020", "13F-HR/A", "002", "30-JUN-2020"),  # new holdings: +50
    ], [("a1", "", ""), ("a2", "", ""), ("a3", "Y", "RESTATEMENT"), ("a4", "Y", "NEW HOLDINGS")], [
        ("a1", AAA, 100, "SH", ""), ("a2", AAA, 10, "SH", ""),
        ("a3", AAA, 300, "SH", ""), ("a4", AAA, 50, "SH", ""),
    ])
    assert at(v, "AAA", "2020-09-30") == (2, 110.0)
    assert at(v, "AAA", "2020-10-01") == (2, 310.0)
    assert at(v, "AAA", "2020-10-05") == (2, 360.0)
    row = v.iloc[-1]
    assert row.first_filed == pd.Timestamp("2020-08-10")
    assert row.median_filed == pd.Timestamp("2020-08-11")  # amendments do not move the dates


def test_restatement_without_the_stock_removes_the_fund(tmp_path):
    v = versions(tmp_path, [
        ("a1", "10-AUG-2020", "13F-HR", "001", "30-JUN-2020"),
        ("a2", "01-SEP-2020", "13F-HR/A", "001", "30-JUN-2020"),
        ("a3", "02-SEP-2020", "13F-HR/A", "001", "30-JUN-2020"),  # no rows at all: ignored
    ], [("a1", "", ""), ("a2", "Y", "RESTATEMENT"), ("a3", "Y", "RESTATEMENT")], [
        ("a1", AAA, 100, "SH", ""), ("a2", OTHER, 5, "SH", ""),
    ])
    assert at(v, "AAA", "2020-08-31") == (1, 100.0)
    assert at(v, "AAA", "2020-09-02") == (0, 0.0)


def test_fund_filing_twice_in_a_quarter_counts_once(tmp_path):
    v = versions(tmp_path, [
        ("a1", "10-AUG-2020", "13F-HR", "0001", "30-JUN-2020"),
        ("a2", "11-AUG-2020", "13F-HR", "001", "30-JUN-2020"),  # same CIK, leading zeros differ
    ], [("a1", "", ""), ("a2", "", "")], [
        ("a1", AAA, 100, "SH", ""), ("a2", AAA, 120, "SH", ""),
        ("a2", AAA, 30, "SH", ""),  # a second row of the same stock is added
    ])
    assert at(v, "AAA", "2020-08-10") == (1, 100.0)
    assert at(v, "AAA", "2020-08-11") == (1, 150.0)
    assert v.groupby("symbol").first_filed.first()["AAA"] == pd.Timestamp("2020-08-10")


def test_puts_calls_principal_and_unmatched_cusips_are_left_out(tmp_path):
    reports, holdings = h.parse_dataset(make_zip(tmp_path / "s.zip", [
        ("a1", "10-AUG-2020", "13F-HR", "001", "30-JUN-2020"),
        ("n1", "10-AUG-2020", "13F-NT", "003", "30-JUN-2020"),
    ], [("a1", "", ""), ("n1", "", "")], [
        ("a1", AAA, 100, "SH", ""), ("a1", AAA, 7, "SH", "Put"), ("a1", BBB.lower(), 9, "SH", ""),
        ("a1", BBB, 1000, "PRN", ""), ("a1", OTHER, 5, "SH", ""),
    ]), CUSIPS)
    assert list(reports.accession) == ["a1"]
    assert reports.entries.iloc[0] == 5
    assert dict(zip(holdings.symbol, holdings.shares)) == {"AAA": 100.0, "BBB": 9.0}


def ftd(rows, seen):
    return pd.DataFrame(rows, columns=["cusip", "symbol", "description"]).assign(seen_on=pd.Timestamp(seen))


def test_cusip_match_skips_and_counts_stocks_without_a_match():
    cusips = h.cusip_map([
        ftd([("38259P508", "GOOG", "GOOGLE"), ("24702R101", "DELL", "DELL INC"),
             ("084670108", "BRK.A", "BERKSHIRE CL A"), ("084670702", "BRK.B", "BERKSHIRE CL B"),
             ("084670900", "BRK PR", "BERKSHIRE PFD")], "2015-03-02"),
        ftd([("02079K107", "GOOG", "ALPHABET"), ("38259P508", "GOOGL", "GOOGLE A")], "2015-12-01"),
        ftd([("24703L202", "DELL", "DELL TECH")], "2019-03-01"),
    ])
    m = h.assign_cusips(cusips, ["GOOG", "GOOGL", "DELL", "BRK-B", "ZZZZ"])
    assert m.unmatched == ["ZZZZ"]
    assert m.cusip_symbol["02079K107"] == "GOOG"
    assert m.cusip_symbol["38259P508"] == "GOOGL"  # its latest symbol
    assert m.cusip_symbol["24703L202"] == "DELL"
    assert ("DELL", "24702R101") in m.dropped  # old Dell, gone four years before the new one
    assert m.cusip_symbol["084670702"] == "BRK-B"
    assert m.classes == [("BRK-B", "084670108")]  # class A added; "BRK PR" is not on the root BRK
    assert "084670900" not in m.cusip_symbol


def test_unmatched_stock_has_no_rows(tmp_path):
    v = versions(tmp_path, [("a1", "10-AUG-2020", "13F-HR", "001", "30-JUN-2020")],
                 [("a1", "", "")], [("a1", AAA, 1, "SH", ""), ("a1", OTHER, 1, "SH", "")])
    assert set(v.symbol) == {"AAA"}


def test_resume_skips_stored_sets(tmp_path):
    calls = []

    def download(url, path):
        calls.append(url)
        make_zip(path, [("a1", "10-AUG-2020", "13F-HR", "001", "30-JUN-2020")], [("a1", "", "")],
                 [("a1", AAA, 1, "SH", "")])

    links = ["https://x/2020q3_form13f.zip", "https://x/01jun2024-31aug2024_form13f.zip"]
    first = h.load_sets(links[:1], tmp_path, download, CUSIPS)
    second = h.load_sets(links, tmp_path, download, CUSIPS)
    assert first["loaded"] == ["2020q3_form13f"]
    assert second == {"loaded": ["01jun2024-31aug2024_form13f"], "skipped": ["2020q3_form13f"], "failed": {},
                      "largest_zip_bytes": second["largest_zip_bytes"], "missing_cusips": []}
    assert calls == links
    assert not list(tmp_path.glob("*.zip"))  # each download deleted once read
    reports, _ = h.read_sets(tmp_path)
    assert len(reports) == 2


def test_a_cusip_matched_after_the_sets_were_stored_is_named(tmp_path):
    def download(url, path):
        make_zip(path, *ONE_FILING)

    h.load_sets(["https://x/2020q3_form13f.zip"], tmp_path, download, {AAA: "AAA"})
    # A stock added to the watchlist later: its CUSIP has no rows in the stored set.
    rerun = h.load_sets(["https://x/2020q3_form13f.zip"], tmp_path, download, CUSIPS)
    assert rerun["skipped"] == ["2020q3_form13f"]
    assert rerun["missing_cusips"] == [BBB]


ONE_FILING = ([("a1", "10-AUG-2020", "13F-HR", "001", "30-JUN-2020")], [("a1", "", "")],
              [("a1", AAA, 5, "SH", "")])


def test_members_in_a_sub_folder_with_other_letter_case_load(tmp_path):
    # The SEC's 01jun2025-31aug2025 set keeps its files under "01JUN2025-31AUG2025_form13f/".
    path = make_zip(tmp_path / "s.zip", *ONE_FILING, name=lambda m: f"01JUN2025-31AUG2025_form13f/{m.lower()}")
    reports, holdings = h.parse_dataset(path, CUSIPS)
    assert list(reports.accession) == ["a1"]
    assert holdings.to_dict("records") == [{"accession": "a1", "symbol": "AAA", "shares": 5.0}]


def test_set_without_a_needed_member_is_skipped_and_counted(tmp_path):
    def download(url, path):
        make_zip(path, *ONE_FILING, leave_out=("SUBMISSION.tsv",) if "bad" in url else ())

    links = ["https://x/bad_form13f.zip", "https://x/2020q3_form13f.zip"]
    result = h.load_sets(links, tmp_path, download, CUSIPS)
    assert result["loaded"] == ["2020q3_form13f"]
    assert result["failed"] == {"bad_form13f": "no SUBMISSION.tsv in the archive"}
    assert not list(tmp_path.glob("*.zip"))
    assert not (tmp_path / "sets" / "bad_form13f.reports.parquet").exists()


def test_links_and_windows():
    page = ('<a href="/files/structureddata/data/form-13f-data-sets/01mar2024-31may2024_form13f.zip">'
            '<a href="/files/structureddata/data/form-13f-data-sets/2023q4_form13f.zip">'
            '<a href="/files/data/fails-deliver-data/cnsfails201303a.zip">'
            '<a href="/files/data/fails-deliver-data/cnsfails201303b.zip">'
            '<a href="/files/data/fails-deliver-data/cnsfails201304a.zip">'
            '<a href="/files/data/fails-deliver-data/cnsfails201212a.zip">')
    assert [h.stem(u) for u in h.dataset_links(page)] == ["2023q4_form13f", "01mar2024-31may2024_form13f"]
    assert h.window_end("2023q4_form13f.zip") == date(2023, 12, 31)
    assert h.window_end("01mar2024-31may2024_form13f.zip") == date(2024, 5, 31)
    assert [h.stem(u) for u in h.ftd_links(page)] == ["cnsfails201303a", "cnsfails201304a"]
    with pytest.raises(ValueError):
        h.window_end("readme.zip")
