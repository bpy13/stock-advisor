"""Read the S&P 500 change list and today's members from public sources and store them.

    conda run -n stock_advisor python scripts/load_index_changes.py

Writes `data/cache/index_changes/sp500_changes.csv` and `members.parquet` (members on each
date from 2016-01-04, as spells) and prints the counts the board file needs.
Four requests in all, one a second (see `stock_advisor/bench/index_changes.py`).
Round 12 Task 1.1: renames the change list misses are settled from the members page's
"Date added" and the dated member lists, and the walk is cross-checked against those lists
on the first session of each year.
"""

from __future__ import annotations

import json
import sys
from datetime import date
from pathlib import Path

import pandas as pd
from pandas.tseries.holiday import USFederalHolidayCalendar

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from stock_advisor.bench import index_changes as ic  # noqa: E402
from stock_advisor.news.sources import PoliteSession  # noqa: E402
from stock_advisor.watchlist import load_watchlist  # noqa: E402

# The universe window the study uses (round 11: no bar from 2024-12-01 on).
WINDOW_LAST = date(2024, 11, 29)


def first_sessions(first_year: int, last_year: int) -> list:
    """First weekday of each year that is not a US federal holiday (NYSE's first session in these years)."""
    day = pd.offsets.CustomBusinessDay(calendar=USFederalHolidayCalendar())
    return [(pd.Timestamp(f"{y}-01-01") - pd.Timedelta(days=1) + day).date() for y in range(first_year, last_year + 1)]


def additions_with_spell(changes: pd.DataFrame, spells: pd.DataFrame, first: str, last: str) -> dict:
    """Additions in [first, last], and how many have a spell (under the ticker or as its earlier name) from that date."""
    window = changes[(changes["effective_date"] >= first) & (changes["effective_date"] <= last)
                     & (changes["added"] != "")]
    starts = set(zip(spells["symbol"], spells["member_from"])) | set(zip(spells["earlier_name"], spells["member_from"]))
    hit = sum((r.added, r.effective_date) in starts for r in window.itertuples(index=False))
    return {"additions": len(window), "with_spell_from_that_date": int(hit)}


def main() -> None:
    today = date.today()
    session = PoliteSession()
    html, revid = ic.fetch_wikipedia(session)
    wiki, wiki_bad = ic.parse_wikipedia_changes(html, revid, today)
    csv_text, commit = ic.fetch_member_lists(session)
    members, members_bad = ic.changes_from_member_lists(csv_text, commit, today)
    lists, _ = ic.parse_member_lists(csv_text)
    changes = ic.combine(wiki, members)
    path = ic.save(changes)
    list_html, list_revid = ic.fetch_wikipedia(session, ic.WIKI_MEMBERS_PAGE)
    today_members = ic.parse_wikipedia_members(list_html)
    dates_added = ic.parse_wikipedia_dates_added(list_html)
    spells, impossible = ic.member_spells(changes, today_members, today,
                                          dates_added=dates_added, member_lists=lists)
    check_days = first_sessions(ic.MEMBERS_START.year, lists[-1][0].year)
    mismatches = ic.cross_check(spells, lists, check_days)
    spells, settled = ic.settle_with_lists(spells, lists, mismatches, dates_added)
    settled_symbols = set(settled["old"]) | set(settled["new"])
    unsettled = sorted(set(mismatches["symbol"]) - settled_symbols)
    # Every spell carries the member page's revision, so the table names its source.
    members_path = ic.save_members(spells.assign(members_page_revision=list_revid))
    watchlist = [w.symbol for w in load_watchlist(include_holdings=False)]
    report = ic.summary(changes, watchlist)
    report.update({
        "wikipedia_revision": revid, "wikipedia_rows": len(wiki), "wikipedia_bad_dates": wiki_bad,
        "members_commit": commit, "members_rows_2001_2006": len(members),
        "members_rows_kept": int((changes["source"] == ic.MEMBERS_SOURCE).sum()),
        "members_bad_dates": members_bad, "stored": str(path),
        "members_page_revision": list_revid, "members_today": len(today_members),
        "spells": len(spells), "symbols_with_spells": int(spells["symbol"].nunique()),
        "members_on_first_session": {d.isoformat(): ic.member_count(spells, d)
                                     for d in first_sessions(ic.MEMBERS_START.year, today.year)},
        "symbols_2016_01_04_to_2024_11_29": ic.symbols_between(spells, ic.MEMBERS_START, WINDOW_LAST),
        "impossible_changes": len(impossible),
        "impossible_list": impossible.to_dict("records"),
        "impossible_touching_today_members": sorted(set(impossible["symbol"]) & set(today_members)),
        "impossible_renamed": int((impossible["renamed_to"] != "").sum()),
        "member_lists_last": lists[-1][0].isoformat(),
        "cross_check_days": [d.isoformat() for d in check_days],
        "cross_check_symbols": int(mismatches["symbol"].nunique()),
        "settled": settled.to_dict("records"),
        "settled_by_action": settled["action"].value_counts().to_dict(),
        "unsettled_symbols": unsettled,
        "spells_with_earlier_name": int((spells["earlier_name"] != "").sum()),
        "additions_with_spell_from_that_date": additions_with_spell(changes, spells, "2016-01-01", "2024-11-30"),
        "members_stored": str(members_path),
    })
    print(json.dumps(report, indent=1))


if __name__ == "__main__":
    main()
