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

Members on each date (round 11 Task 1.1): today's members from Wikipedia "List of S&P 500
companies", then the change list walked backwards to 2016-01-04; stored as membership spells
in `data/cache/index_changes/members.parquet`.
"""

from __future__ import annotations

import csv
import io
import re
from datetime import date, datetime
from pathlib import Path
from typing import Dict, Iterable, List, Mapping, Optional, Sequence, Tuple

import pandas as pd

_REPO_ROOT = Path(__file__).resolve().parent.parent.parent
STORE_DIR = _REPO_ROOT / "data" / "cache" / "index_changes"
STORE_PATH = STORE_DIR / "sp500_changes.csv"
MEMBERS_PATH = STORE_DIR / "members.parquet"

WIKI_PAGE = "Historical components of the S&P 500"
# Today's members are on the other page; the change table left it (round 11 Task 1.1).
WIKI_MEMBERS_PAGE = "List of S&P 500 companies"
WIKI_SOURCE = "wikipedia"
MEMBERS_REPO = "fja05680/sp500"
MEMBERS_FILE = "S&P 500 Historical Components & Changes (Updated).csv"
MEMBERS_SOURCE = "fja05680/sp500"
# The member lists fill only the years the Wikipedia table leaves (nearly) empty.
FILL_START = date(2001, 1, 1)
FILL_END = date(2006, 12, 31)
# The backward walk to members on each date stops at the first session of 2016.
MEMBERS_START = date(2016, 1, 4)
# `earlier_name`: the ticker the member joined or traded under before a rename the change list
# does not record (round 12 Task 1.1); "" when none is known.
SPELL_COLUMNS = ["symbol", "member_from", "member_until", "earlier_name"]
IMPOSSIBLE_COLUMNS = ["effective_date", "symbol", "kind", "renamed_to"]
MISMATCH_COLUMNS = ["day", "symbol", "side"]
SETTLED_COLUMNS = ["old", "new", "changed_on", "action"]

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
    lists, bad_dates = parse_member_lists(csv_text)
    previous: Optional[frozenset] = None
    for when, members in lists:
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


MemberLists = List[Tuple[date, frozenset]]


def parse_member_lists(csv_text: str) -> Tuple[MemberLists, int]:
    """The dated member lists in file order, and how many lists were skipped for an unreadable date."""
    lists: MemberLists = []
    bad_dates = 0
    for record in csv.DictReader(io.StringIO(csv_text)):
        when = _parse_date(record.get("date"))
        if when is None:
            bad_dates += 1
            continue
        lists.append((when, frozenset({normalise_symbol(t) for t in (record.get("tickers") or "").split(",")} - {""})))
    return lists, bad_dates


def _arrivals_departures(lists: MemberLists) -> Tuple[Dict[str, set], Dict[str, set]]:
    """ISO dates on which each symbol enters, and leaves, the dated member lists."""
    arrive: Dict[str, set] = {}
    leave: Dict[str, set] = {}
    for (_, before), (when, after) in zip(lists, lists[1:]):
        for symbol in after - before:
            arrive.setdefault(symbol, set()).add(when.isoformat())
        for symbol in before - after:
            leave.setdefault(symbol, set()).add(when.isoformat())
    return arrive, leave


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


def parse_wikipedia_members(html: str) -> List[str]:
    """Today's members from the "Symbol" table of "List of S&P 500 companies", watchlist style."""
    for table in pd.read_html(io.StringIO(html)):
        if str(table.columns[0]).strip().lower() == "symbol":
            return sorted({normalise_symbol(s) for s in table.iloc[:, 0]} - {""})
    raise ValueError("no member table with a 'Symbol' column on the page")


def parse_wikipedia_dates_added(html: str) -> Dict[str, str]:
    """Today's members and the "Date added" the page gives each (ISO), where it gives a readable one."""
    for table in pd.read_html(io.StringIO(html)):
        if str(table.columns[0]).strip().lower() == "symbol" and "Date added" in table.columns:
            out = {}
            for symbol, added in zip(table.iloc[:, 0], table["Date added"]):
                when = _parse_date(added)
                if normalise_symbol(symbol) and when:
                    out[normalise_symbol(symbol)] = when.isoformat()
            return out
    raise ValueError("no member table with 'Symbol' and 'Date added' columns on the page")


def member_spells(
    changes: pd.DataFrame, today_members: Iterable[str], today: date, start: date = MEMBERS_START,
    dates_added: Optional[Mapping[str, str]] = None, member_lists: Optional[MemberLists] = None,
) -> Tuple[pd.DataFrame, pd.DataFrame]:
    """Membership spells from `start` on, by walking the change list backwards from today.

    Each change dated after `start` and on or before `today` is undone: an addition closes
    the symbol's spell (it joined that day), a removal opens one (it left that day). A change
    the walk cannot apply (undoing the addition of a non-member, or the removal of a member)
    is skipped and returned in the second frame. Spells still open at `start` begin there.

    A ticker change listed as a removal and an addition on one date gives two spells, one
    per ticker; one not listed at all leaves today's ticker standing for the whole history.

    Renames the list misses (round 12 Task 1.1): when the walk meets the addition of a
    non-member, it looks for the one member still open in the walk that joined that day
    under another ticker: today's members page dates that member's addition on that day
    (`dates_added`), or the dated member lists show it arriving that day, or arriving on the
    day the added ticker leaves them. With exactly one such member, its spell starts on the
    addition's date and records the added ticker as `earlier_name`; the row is still returned
    in the second frame, with `renamed_to` set. Otherwise the addition is skipped, as before.

    Spell columns: `symbol`, `member_from` (first date in), `member_until` (first date out,
    "" while still a member), `earlier_name`. Dates are ISO strings, as in the change list.
    """
    dates_added = dates_added or {}
    arrive, leave = _arrivals_departures(member_lists or [])
    members = set(today_members)
    open_until = {s: "" for s in members}  # symbol -> member_until of its open spell
    spells: List[dict] = []
    impossible: List[dict] = []
    window = changes[(changes["effective_date"] > start.isoformat())
                     & (changes["effective_date"] <= today.isoformat())]
    for when, group in sorted(window.groupby("effective_date"), key=lambda g: g[0], reverse=True):
        added = [s for s in group["added"] if s]
        # Possible additions first: a member they close is no longer a rename candidate.
        # Additions before removals, so a symbol both added and removed on one date ends as two touching spells.
        for symbol in sorted(added, key=lambda s: s not in members):
            if symbol in members:
                members.discard(symbol)
                spells.append({"symbol": symbol, "member_from": when,
                               "member_until": open_until.pop(symbol), "earlier_name": ""})
                continue
            later = {d for d in leave.get(symbol, ()) if d > when}
            found = [m for m in members if dates_added.get(m) == when
                     or when in arrive.get(m, ()) or later & arrive.get(m, set())]
            renamed_to = found[0] if len(found) == 1 else ""
            impossible.append({"effective_date": when, "symbol": symbol,
                               "kind": "addition of a non-member", "renamed_to": renamed_to})
            if renamed_to:
                members.discard(renamed_to)
                spells.append({"symbol": renamed_to, "member_from": when,
                               "member_until": open_until.pop(renamed_to), "earlier_name": symbol})
        for symbol in (s for s in group["removed"] if s):
            if symbol in members:
                impossible.append({"effective_date": when, "symbol": symbol, "kind": "removal of a member",
                                   "renamed_to": ""})
                continue
            members.add(symbol)
            open_until[symbol] = when
    spells += [{"symbol": s, "member_from": start.isoformat(), "member_until": u, "earlier_name": ""}
               for s, u in open_until.items()]
    out = pd.DataFrame(spells, columns=SPELL_COLUMNS)
    out = _join_touching(out.sort_values(["symbol", "member_from"], ignore_index=True))
    return out, pd.DataFrame(impossible, columns=IMPOSSIBLE_COLUMNS)


def _members_on(spells: pd.DataFrame, on: str) -> set:
    hit = (spells["member_from"] <= on) & ((spells["member_until"] == "") | (spells["member_until"] > on))
    return set(spells.loc[hit, "symbol"])


def _list_on(lists: MemberLists, day: date) -> Optional[frozenset]:
    """The latest dated member list on or before `day`."""
    found = None
    for when, members in lists:
        if when > day:
            break
        found = members
    return found


def cross_check(spells: pd.DataFrame, lists: MemberLists, days: Sequence[date]) -> pd.DataFrame:
    """Symbols that the walk and the dated member lists disagree on, for each of `days`.

    `side` is "walk only" or "list only": a rename or a miss of one source. Days after the
    last list, or before the first, are skipped.
    """
    rows = []
    for day in days:
        listed = _list_on(lists, day)
        if listed is None or day > lists[-1][0]:
            continue
        walk = _members_on(spells, day.isoformat())
        for side, symbols in (("walk only", walk - listed), ("list only", listed - walk)):
            rows += [{"day": day.isoformat(), "symbol": s, "side": side} for s in sorted(symbols)]
    return pd.DataFrame(rows, columns=MISMATCH_COLUMNS)


def settle_with_lists(
    spells: pd.DataFrame, lists: MemberLists, mismatches: pd.DataFrame, dates_added: Mapping[str, str],
) -> Tuple[pd.DataFrame, pd.DataFrame]:
    """Spells fixed where the dated member lists settle a rename the change list misses.

    A pair settles when a "list only" ticker leaves the lists on the very date a "walk only"
    ticker arrives in them, that date falls inside a spell of the walk's ticker, and no other
    pair claims either ticker. Today's members page then decides what the change was:
    - it dates the new ticker's addition on that date: a new company kept the old one's
      place (WRK to SW). The old ticker gets the spell up to that date, the new one starts
      there ("split");
    - otherwise the same member changed ticker: one spell under today's ticker, the old
      ticker stored as `earlier_name`, dates unchanged ("renamed").
    Returns the fixed spells and one row per settled pair.
    """
    arrive, leave = _arrivals_departures(lists)
    walk_only = set(mismatches.loc[mismatches["side"] == "walk only", "symbol"])
    list_only = set(mismatches.loc[mismatches["side"] == "list only", "symbol"])
    pairs = [(old, new, day) for old in sorted(list_only) for new in sorted(walk_only)
             for day in sorted(leave.get(old, set()) & arrive.get(new, set()))]
    olds = pd.Series([p[0] for p in pairs]).value_counts()
    news = pd.Series([p[1] for p in pairs]).value_counts()
    rows = spells.to_dict("records")
    settled = []
    for old, new, day in pairs:
        if olds[old] > 1 or news[new] > 1:
            continue
        hit = [r for r in rows if r["symbol"] == new and r["member_from"] < day
               and (r["member_until"] == "" or r["member_until"] > day)]
        if len(hit) != 1:
            continue
        spell = hit[0]
        if dates_added.get(new) == day:
            rows.append({"symbol": old, "member_from": spell["member_from"], "member_until": day,
                         "earlier_name": ""})
            spell["member_from"] = day
            action = "split"
        else:
            spell["earlier_name"] = spell["earlier_name"] or old
            action = "renamed"
        settled.append({"old": old, "new": new, "changed_on": day, "action": action})
    out = pd.DataFrame(rows, columns=SPELL_COLUMNS).sort_values(["symbol", "member_from"], ignore_index=True)
    return out, pd.DataFrame(settled, columns=SETTLED_COLUMNS)


def _join_touching(spells: pd.DataFrame) -> pd.DataFrame:
    rows: List[dict] = []
    for row in spells.to_dict("records"):
        last = rows[-1] if rows else None
        if last and last["symbol"] == row["symbol"] and last["member_until"] == row["member_from"]:
            last["member_until"] = row["member_until"]
        else:
            rows.append(row)
    return pd.DataFrame(rows, columns=SPELL_COLUMNS)


def member_count(spells: pd.DataFrame, day: date) -> int:
    """How many symbols were members on `day`."""
    on = day.isoformat()
    return int(((spells["member_from"] <= on)
                & ((spells["member_until"] == "") | (spells["member_until"] > on))).sum())


def symbols_between(spells: pd.DataFrame, first: date, last: date) -> int:
    """Distinct symbols that were members on any date from `first` to `last`."""
    hit = (spells["member_from"] <= last.isoformat()) & (
        (spells["member_until"] == "") | (spells["member_until"] > first.isoformat()))
    return int(spells.loc[hit, "symbol"].nunique())


def save_members(spells: pd.DataFrame, path: Path = MEMBERS_PATH) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    spells.to_parquet(path, index=False)
    return path


def load_members(path: Path = MEMBERS_PATH) -> pd.DataFrame:
    return pd.read_parquet(path)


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

def fetch_wikipedia(session, page: str = WIKI_PAGE) -> Tuple[str, str]:
    """Rendered HTML and revision id of a page (the change table by default), through the MediaWiki API."""
    from stock_advisor.news.sources.wikipedia_events import API_URL

    data = session.get(API_URL, params={
        "action": "parse", "page": page, "prop": "text|revid", "redirects": 1,
        "format": "json", "formatversion": 2,
    }).json()
    if "error" in data:
        raise RuntimeError(f"Wikipedia API error for {page}: {data['error']}")
    return data["parse"]["text"], str(data["parse"]["revid"])


def fetch_member_lists(session) -> Tuple[str, str]:
    """The member-list CSV and the commit it was read at (GitHub's public API, no key)."""
    from urllib.parse import quote

    commit = session.get(f"https://api.github.com/repos/{MEMBERS_REPO}/commits/master").json()["sha"]
    url = f"https://raw.githubusercontent.com/{MEMBERS_REPO}/{commit}/{quote(MEMBERS_FILE)}"
    return session.get(url).text, commit
