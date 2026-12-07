"""Dated list of S&P 500 additions and removals (round 10 Task 1.3).

Sources, both read by script under terms that allow it (`docs/research/2026-12-07-past-index-members.md`):
- English Wikipedia "Historical components of the S&P 500": the change table moved there from
  "List of S&P 500 companies", which now lists today's members only. Read through the MediaWiki
  API with the news adapter's `PoliteSession` (descriptive User-Agent, one request a second).
  Wikipedia terms: no "automated uses ... that are abusive or disruptive"; text under CC BY-SA 4.0.
- GitHub `fja05680/sp500` (MIT licence): dated lists of all members. The Wikipedia table has
  no rows for 2001-2004 and one or two a year for 2005-2006, so the changes between consecutive
  lists fill 2001-2006. Those rows carry `source = fja05680/sp500`, no reason, and one side each
  (a date's additions and removals cannot be paired from member lists).

Dates are effective dates only: neither source gives announcement dates.
The store is `data/cache/index_changes/sp500_changes.csv` (gitignored, like all caches).
"""

from __future__ import annotations

import csv
import io
import re
from datetime import date, datetime
from pathlib import Path
from typing import Iterable, List, Optional, Tuple

import pandas as pd

_REPO_ROOT = Path(__file__).resolve().parent.parent.parent
STORE_DIR = _REPO_ROOT / "data" / "cache" / "index_changes"
STORE_PATH = STORE_DIR / "sp500_changes.csv"

WIKI_PAGE = "Historical components of the S&P 500"
WIKI_SOURCE = "wikipedia"
MEMBERS_REPO = "fja05680/sp500"
MEMBERS_FILE = "S&P 500 Historical Components & Changes (Updated).csv"
MEMBERS_SOURCE = "fja05680/sp500"
# The member lists fill only the years the Wikipedia table leaves (nearly) empty.
FILL_START = date(2001, 1, 1)
FILL_END = date(2006, 12, 31)

COLUMNS = [
    "effective_date", "added", "added_name", "removed", "removed_name", "reason",
    "source", "source_revision", "read_on",
]

_FOOTNOTE = re.compile(r"\[[^\]]*\]")


def normalise_symbol(raw) -> str:
    """Write a US ticker the way `config/watchlist.csv` does (Yahoo style: BRK.B -> BRK-B)."""
    if raw is None or (isinstance(raw, float) and pd.isna(raw)):
        return ""
    # The first ticker-like run only: a few cells carry stray marks, e.g. "ITT |".
    match = re.match(r"[A-Z0-9][A-Z0-9.-]*", _FOOTNOTE.sub("", str(raw)).strip().upper())
    if not match or match.group() == "NAN":
        return ""
    return match.group().replace(".", "-")


def _clean_text(raw) -> str:
    if raw is None or (isinstance(raw, float) and pd.isna(raw)):
        return ""
    return re.sub(r"\s+", " ", _FOOTNOTE.sub("", str(raw))).strip()


def _parse_date(raw) -> Optional[date]:
    text = _clean_text(raw)
    for fmt in ("%B %d, %Y", "%b %d, %Y", "%Y-%m-%d"):
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    return None


def parse_wikipedia_changes(html: str, revision: str, read_on: date) -> Tuple[pd.DataFrame, int]:
    """Rows of the page's change table, and how many rows were skipped for an unreadable date.

    A row with only an addition or only a removal is kept; a row with neither is dropped.
    """
    tables = pd.read_html(io.StringIO(html))
    table = next(
        (t for t in tables if isinstance(t.columns, pd.MultiIndex)
         and str(t.columns[0][0]).strip().lower() == "effective date"),
        None,
    )
    if table is None:
        raise ValueError("no change table with an 'Effective Date' column on the page")
    # Columns by position: date, added ticker, added name, removed ticker, removed name, reason.
    rows: List[dict] = []
    bad_dates = 0
    for values in table.itertuples(index=False):
        when = _parse_date(values[0])
        if when is None:
            bad_dates += 1
            continue
        added, removed = normalise_symbol(values[1]), normalise_symbol(values[3])
        if not added and not removed:
            continue
        rows.append({
            "effective_date": when.isoformat(),
            "added": added, "added_name": _clean_text(values[2]) if added else "",
            "removed": removed, "removed_name": _clean_text(values[4]) if removed else "",
            "reason": _clean_text(values[5]),
            "source": WIKI_SOURCE, "source_revision": str(revision), "read_on": read_on.isoformat(),
        })
    return pd.DataFrame(rows, columns=COLUMNS), bad_dates


def changes_from_member_lists(
    csv_text: str, revision: str, read_on: date,
    start: date = FILL_START, end: date = FILL_END,
) -> Tuple[pd.DataFrame, int]:
    """One-sided rows from the differences between consecutive dated member lists.

    A change is dated by the list on which it first shows, kept when that date lies in
    [start, end]. Returns the rows and how many lists were skipped for an unreadable date.
    """
    rows: List[dict] = []
    bad_dates = 0
    previous: Optional[set] = None
    for record in csv.DictReader(io.StringIO(csv_text)):
        when = _parse_date(record.get("date"))
        if when is None:
            bad_dates += 1
            continue
        members = {normalise_symbol(t) for t in (record.get("tickers") or "").split(",")} - {""}
        if previous is not None and start <= when <= end:
            for side, symbols in (("added", members - previous), ("removed", previous - members)):
                for symbol in sorted(symbols):
                    row = dict.fromkeys(COLUMNS, "")
                    row.update({
                        "effective_date": when.isoformat(), side: symbol,
                        "source": MEMBERS_SOURCE, "source_revision": revision,
                        "read_on": read_on.isoformat(),
                    })
                    rows.append(row)
        previous = members
    return pd.DataFrame(rows, columns=COLUMNS), bad_dates


def combine(wiki: pd.DataFrame, members: pd.DataFrame) -> pd.DataFrame:
    """Wikipedia rows, plus member-list rows that Wikipedia does not already record.

    A member-list row is dropped when Wikipedia names the same symbol on the same side
    within the fill years (the two sources may date one change a day or two apart).
    """
    in_fill = wiki[(wiki["effective_date"] >= FILL_START.isoformat())
                   & (wiki["effective_date"] <= FILL_END.isoformat())]
    known = {("added", s) for s in in_fill["added"] if s} | {("removed", s) for s in in_fill["removed"] if s}
    keep = [
        not (("added", r.added) in known or ("removed", r.removed) in known)
        for r in members.itertuples(index=False)
    ]
    out = pd.concat([wiki, members[keep]], ignore_index=True)
    return out.sort_values(["effective_date", "source", "added", "removed"], ignore_index=True)


def save(changes: pd.DataFrame, path: Path = STORE_PATH) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    changes.to_csv(path, index=False, columns=COLUMNS)
    return path


def load(path: Path = STORE_PATH) -> pd.DataFrame:
    return pd.read_csv(path, dtype=str, keep_default_na=False)


def summary(changes: pd.DataFrame, watchlist: Iterable[str],
            start: str = "2016-01-01", end: str = "2024-11-30") -> dict:
    """Counts for the board file: per year, first and last date, a window's sides, watchlist overlap."""
    years = changes["effective_date"].str[:4]
    window = changes[(changes["effective_date"] >= start) & (changes["effective_date"] <= end)]
    listed = set(watchlist)
    added = {s for s in changes["added"] if s}
    return {
        "rows": len(changes),
        "per_year": years.value_counts().sort_index().to_dict(),
        "by_source": changes["source"].value_counts().to_dict(),
        "first": changes["effective_date"].min(),
        "last": changes["effective_date"].max(),
        "window_additions": int((window["added"] != "").sum()),
        "window_removals": int((window["removed"] != "").sum()),
        "added_on_watchlist": len(added & listed),
        "added_symbols": len(added),
    }


# ---- live reads (not used by tests) ----

def fetch_wikipedia(session) -> Tuple[str, str]:
    """Rendered HTML and revision id of the page, through the MediaWiki API."""
    from stock_advisor.news.sources.wikipedia_events import API_URL

    data = session.get(API_URL, params={
        "action": "parse", "page": WIKI_PAGE, "prop": "text|revid", "redirects": 1,
        "format": "json", "formatversion": 2,
    }).json()
    if "error" in data:
        raise RuntimeError(f"Wikipedia API error for {WIKI_PAGE}: {data['error']}")
    return data["parse"]["text"], str(data["parse"]["revid"])


def fetch_member_lists(session) -> Tuple[str, str]:
    """The member-list CSV and the commit it was read at (GitHub's public API, no key)."""
    from urllib.parse import quote

    commit = session.get(f"https://api.github.com/repos/{MEMBERS_REPO}/commits/master").json()["sha"]
    url = f"https://raw.githubusercontent.com/{MEMBERS_REPO}/{commit}/{quote(MEMBERS_FILE)}"
    return session.get(url).text, commit
