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


# ---- members on each date (round 11 Task 1.1) ----

SAMPLE_LIST_HTML = """
<table class="wikitable" id="constituents">
<thead><tr><th>Symbol</th><th>Security</th><th>Date added</th></tr></thead>
<tbody>
<tr><td>AAA</td><td>Alpha</td><td>1990-01-01</td></tr>
<tr><td>BRK.B</td><td>Berkshire Hathaway</td><td>2010-02-16</td></tr>
<tr><td>NEW</td><td>New Co</td><td>2020-03-02</td></tr>
<tr><td>TWO</td><td>Twice Co</td><td>2022-06-01</td></tr>
</tbody>
</table>
"""


def _changes(rows):
    """Change rows from (date, added, removed) triples."""
    import pandas as pd

    out = []
    for when, added, removed in rows:
        row = dict.fromkeys(ic.COLUMNS, "")
        row.update({"effective_date": when, "added": added, "removed": removed})
        out.append(row)
    return pd.DataFrame(out, columns=ic.COLUMNS)


TODAY = date(2026, 12, 7)
# NEW joined in 2020 replacing GONE; TWO left in 2018 and came back in 2022;
# DUP is removed in 2019 though already gone by then (removed again in 2021).
WALK = _changes([
    ("2010-05-03", "OLD", ""),         # before 2016: not undone
    ("2018-03-01", "", "TWO"),
    ("2019-07-01", "", "DUP"),          # impossible: DUP is a member there when walking back
    ("2020-03-02", "NEW", "GONE"),
    ("2021-01-04", "", "DUP"),
    ("2022-06-01", "TWO", ""),
    ("2023-01-03", "GHOST", ""),        # impossible: GHOST is not a member today
    ("2027-01-04", "LATER", "AAA"),     # after today: not undone
])


def test_members_page_gives_symbols_in_watchlist_style():
    assert ic.parse_wikipedia_members(SAMPLE_LIST_HTML) == ["AAA", "BRK-B", "NEW", "TWO"]


def _spells():
    return ic.member_spells(WALK, ["AAA", "BRK-B", "NEW", "TWO"], TODAY)


def _spell_set(spells):
    return set(zip(spells["symbol"], spells["member_from"], spells["member_until"]))


def test_addition_and_removal_undone():
    spells, _ = _spells()
    got = _spell_set(spells)
    assert ("NEW", "2020-03-02", "") in got  # joined in 2020
    assert ("GONE", "2016-01-04", "2020-03-02") in got  # member from the start until 2020
    assert ("AAA", "2016-01-04", "") in got and ("BRK-B", "2016-01-04", "") in got
    assert ic.member_count(spells, date(2020, 3, 1)) == ic.member_count(spells, date(2020, 3, 2))


def test_symbol_with_two_spells():
    spells, _ = _spells()
    two = spells[spells["symbol"] == "TWO"]
    assert list(zip(two["member_from"], two["member_until"])) == [
        ("2016-01-04", "2018-03-01"), ("2022-06-01", "")]
    assert ic.member_count(spells, date(2019, 1, 2)) == 4  # AAA, BRK-B, GONE, DUP
    assert ic.member_count(spells, date(2017, 1, 3)) == 5  # plus TWO


def test_impossible_changes_are_counted_not_fatal():
    spells, impossible = _spells()
    got = sorted(zip(impossible["effective_date"], impossible["symbol"], impossible["kind"]))
    assert got == [("2019-07-01", "DUP", "removal of a member"),
                   ("2023-01-03", "GHOST", "addition of a non-member")]
    assert "GHOST" not in set(spells["symbol"])
    dup = spells[spells["symbol"] == "DUP"]  # the possible removal (2021) still applies
    assert list(zip(dup["member_from"], dup["member_until"])) == [("2016-01-04", "2021-01-04")]


def test_ticker_change_on_one_date_gives_two_spells():
    spells, impossible = ic.member_spells(
        _changes([("2021-06-01", "NEWT", "OLDT")]), ["NEWT"], TODAY)
    assert _spell_set(spells) == {("OLDT", "2016-01-04", "2021-06-01"), ("NEWT", "2021-06-01", "")}
    assert impossible.empty


def test_same_symbol_added_and_removed_on_one_date_keeps_one_spell():
    spells, impossible = ic.member_spells(_changes([("2021-06-01", "SAME", "SAME")]), ["SAME"], TODAY)
    assert _spell_set(spells) == {("SAME", "2016-01-04", "")}
    assert impossible.empty


def test_symbols_between_and_members_round_trip(tmp_path):
    spells, _ = _spells()
    # GONE left in 2020, NEW joined in 2020, TWO, DUP, AAA, BRK-B: six names.
    assert ic.symbols_between(spells, date(2016, 1, 4), date(2024, 11, 29)) == 6
    assert ic.symbols_between(spells, date(2022, 1, 3), date(2024, 11, 29)) == 4
    path = ic.save_members(spells, tmp_path / "members.parquet")
    assert ic.load_members(path).equals(spells)
