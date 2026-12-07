"""S&P 500 change list: parsing a saved sample of the Wikipedia table and the member lists."""

from datetime import date

from stock_advisor.bench import index_changes as ic

READ_ON = date(2026, 12, 7)

# Same shape as the live page: two header rows, then one row per change.
SAMPLE_HTML = """
<table class="wikitable">
<thead>
<tr><th rowspan="2">Effective Date</th><th colspan="2">Added</th><th colspan="2">Removed</th>
<th rowspan="2">Reason</th><th rowspan="2">Refs</th></tr>
<tr><th>Ticker</th><th>Security</th><th>Ticker</th><th>Security</th></tr>
</thead>
<tbody>
<tr><td>December 4, 2026</td><td>RKT</td><td>Rocket Companies</td><td>TECH</td><td>Bio-Techne</td>
<td>Merck KGaA acquired Bio-Techne.[2]</td><td>[2]</td></tr>
<tr><td>April 3, 2020</td><td>CARR</td><td>Carrier Global</td><td></td><td></td>
<td>Spin-off.</td><td>[5]</td></tr>
<tr><td>April 6, 2020</td><td></td><td></td><td>M</td><td>Macy's</td>
<td>Market capitalization changes.</td><td>[6]</td></tr>
<tr><td>sometime in 1999</td><td>XYZ</td><td>Unknown</td><td>OLD</td><td>Old Co</td><td></td><td></td></tr>
<tr><td>February 1, 2010</td><td>BRK.B</td><td>Berkshire Hathaway</td><td>ITT |</td><td>ITT</td>
<td>Market capitalization changes.</td><td>[7]</td></tr>
</tbody>
</table>
"""

SAMPLE_MEMBERS = (
    "date,tickers\n"
    '2000-12-01,"AAA,BBB,BF.B"\n'
    '2001-03-01,"AAA,BBB,BF.B,CCC"\n'
    'not a date,"AAA"\n'
    '2001-06-01,"AAA,BF.B,CCC,DDD"\n'
    '2007-01-01,"AAA,BF.B,CCC,EEE"\n'
)


def _wiki():
    return ic.parse_wikipedia_changes(SAMPLE_HTML, "123", READ_ON)


def test_one_sided_rows_are_kept():
    rows, _ = _wiki()
    carr = rows[rows["added"] == "CARR"].iloc[0]
    assert carr["removed"] == "" and carr["effective_date"] == "2020-04-03"
    macy = rows[rows["removed"] == "M"].iloc[0]
    assert macy["added"] == "" and macy["removed_name"] == "Macy's"


def test_unreadable_date_is_counted_and_skipped():
    rows, bad = _wiki()
    assert bad == 1
    assert "XYZ" not in set(rows["added"])
    assert len(rows) == 4


def test_symbols_follow_the_watchlist_style():
    rows, _ = _wiki()
    row = rows[rows["effective_date"] == "2010-02-01"].iloc[0]
    assert row["added"] == "BRK-B"  # the watchlist writes BRK-B
    assert row["removed"] == "ITT"  # stray mark dropped
    assert ic.normalise_symbol(" brk.b[a] ") == "BRK-B"
    assert ic.normalise_symbol(None) == "" and ic.normalise_symbol("—") == ""


def test_reason_loses_footnotes_and_rows_carry_their_source():
    rows, _ = _wiki()
    first = rows[rows["added"] == "RKT"].iloc[0]
    assert first["reason"] == "Merck KGaA acquired Bio-Techne."
    assert (first["source"], first["source_revision"], first["read_on"]) == ("wikipedia", "123", "2026-12-07")


def test_member_lists_give_one_sided_rows_inside_the_fill_years():
    rows, bad = ic.changes_from_member_lists(SAMPLE_MEMBERS, "abc", READ_ON)
    assert bad == 1
    got = sorted(zip(rows["effective_date"], rows["added"], rows["removed"]))
    # 2000-12-01 is the first list (no change); 2007 lies outside 2001-2006.
    assert got == [("2001-03-01", "CCC", ""), ("2001-06-01", "", "BBB"), ("2001-06-01", "DDD", "")]
    assert set(rows["source"]) == {"fja05680/sp500"}


def test_combine_drops_member_rows_wikipedia_already_records():
    wiki = ic.parse_wikipedia_changes(
        SAMPLE_HTML.replace("April 3, 2020", "March 2, 2001").replace("CARR", "CCC"), "1", READ_ON)[0]
    members = ic.changes_from_member_lists(SAMPLE_MEMBERS, "abc", READ_ON)[0]
    both = ic.combine(wiki, members)
    assert list(both[both["added"] == "CCC"]["source"]) == ["wikipedia"]
    assert len(both) == len(wiki) + 2
    assert list(both["effective_date"]) == sorted(both["effective_date"])


def test_save_load_and_summary(tmp_path):
    rows, _ = _wiki()
    path = ic.save(rows, tmp_path / "x" / "changes.csv")
    back = ic.load(path)
    assert back.equals(rows.astype(str))
    s = ic.summary(back, ["BRK-B", "AAPL"], start="2010-01-01", end="2020-12-31")
    assert (s["first"], s["last"]) == ("2010-02-01", "2026-12-04")
    assert (s["window_additions"], s["window_removals"]) == (2, 2)
    assert s["added_on_watchlist"] == 1
    assert s["per_year"] == {"2010": 1, "2020": 2, "2026": 1}
