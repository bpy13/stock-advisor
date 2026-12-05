"""Candidates: live information that names a stock, raised before the news confirms it.

Proposal 2026-12-05 section 6.3, option 1 of 6.4 (US$0). Three kinds of live information raise
a candidate, each from a story the watcher has just stored and linked (`news/link.py`):

* ``filing``: an EDGAR 8-K on a watchlist symbol. The claim is the filing's 8-K item numbers.
* ``official_feed``: an item from an official RSS feed (HKMA, SFC, news.gov.hk, RTHK, Federal
  Reserve) that names a watchlist stock.
* ``share``: a research-inbox share from Brian that names any stock. It never alerts
  (Brian, 2026-11-26).

A price or volume move never raises a candidate (Brian, 2026-12-05); this module reads no
bars. A move may only add weight to a raised candidate, in the check of Task 3.4.

Times: ``raised_at`` is when this PC stored the story (``items.fetched_at``).
``first_tradable_at`` follows the next-open rule of ``reactions.py``: the raised time itself when
the market is open, else the next trading minute (the next open, or the end of the Hong Kong
lunch break). ``verify_by_1h`` is 60 minutes after ``raised_at``; ``verify_by_close`` is the
next close, the deadline for both the 1-day and the 5-day horizon.
"""

from __future__ import annotations

import logging
import re
from datetime import datetime, timedelta
from typing import List, Mapping, Optional, Tuple

import pandas as pd

from stock_advisor import calendars
from stock_advisor.news.models import NewsItem
from stock_advisor.news.sources.research_inbox import SOURCE as SHARE_SOURCE
from stock_advisor.news.store import NewsStore

logger = logging.getLogger(__name__)

# RSS feed names (the "[name | category]" summary prefix of rss_feeds.py) that count as official.
OFFICIAL_FEED_PREFIXES = ("HKMA", "SFC", "news.gov.hk", "RTHK", "Federal Reserve")
SOURCES = ("edgar", "rss", SHARE_SOURCE)
VERIFY_1H = timedelta(minutes=60)

_ACCESSION = re.compile(r"\d{10}-\d{2}-\d{6}")
_FEED_NAME = re.compile(r"^\[([^|\]]+)\|")


def _market(symbol: str, watchlist: Mapping[str, str]) -> str:
    return watchlist.get(symbol) or ("HK" if symbol.endswith(".HK") else "US")


def _evidence(item: NewsItem) -> str:
    """What identifies the source. A filing reached twice (the live feed and the daily index,
    with different links) shares its accession number, so it raises one candidate."""
    if item.source == "edgar":
        found = _ACCESSION.search(item.url)
        if found:
            return f"edgar:{found.group(0)}"
    return item.url or f"item:{item.id}"


def _official_feed(item: NewsItem) -> bool:
    found = _FEED_NAME.match(item.summary)
    return bool(found) and found.group(1).strip().startswith(OFFICIAL_FEED_PREFIXES)


def _kind_and_claim(item: NewsItem) -> Optional[Tuple[str, str]]:
    """(kind, claim) for a story that is live information, else None."""
    if item.source == "edgar":
        if not item.event_items:
            return None  # an 8-K with no item numbers says nothing to check
        return "filing", "8-K items " + ", ".join(item.event_items)
    if item.source == "rss" and _official_feed(item):
        return "official_feed", item.title
    if item.source == SHARE_SOURCE:
        return "share", item.title
    return None


def trading_times(market: str, raised_at: datetime) -> Tuple[Optional[datetime], Optional[datetime]]:
    """(first tradable time, next close) in UTC; (None, None) for a market without a calendar."""
    if market not in ("HK", "US"):
        return None, None
    cal = calendars._calendar(market)
    minute = pd.Timestamp(raised_at).tz_convert("UTC").floor("min")
    if cal.is_open_on_minute(minute):
        first = pd.Timestamp(raised_at).tz_convert("UTC")
    else:
        first = cal.next_minute(minute)
    return first.to_pydatetime(), cal.next_close(minute).to_pydatetime()


def candidates_for(
    item: NewsItem, raised_at: datetime, watchlist: Mapping[str, str]
) -> List[dict]:
    """Candidate rows for one stored story: one per symbol it names, none if not live
    information. Filings and feed items count only for watchlist symbols."""
    found = _kind_and_claim(item)
    if found is None:
        return []
    kind, claim = found
    symbols = item.symbols if kind == "share" else [s for s in item.symbols if s in watchlist]
    rows = []
    for symbol in dict.fromkeys(symbols):
        market = _market(symbol, watchlist)
        first, close = trading_times(market, raised_at)
        rows.append({
            "raised_at": raised_at, "kind": kind, "symbol": symbol, "market": market,
            "claim": claim, "evidence": _evidence(item), "item_id": item.id,
            "page_time": item.published_at, "first_tradable_at": first,
            "verify_by_1h": raised_at + VERIFY_1H, "verify_by_close": close,
            "never_alerts": int(kind == "share"),
        })
    return rows


def _default_watchlist() -> Mapping[str, str]:
    from stock_advisor.watchlist import load_watchlist

    return {i.symbol: i.market for i in load_watchlist()}


def raise_candidates(
    store: NewsStore, since: datetime, watchlist: Optional[Mapping[str, str]] = None
) -> int:
    """Raise candidates from the stories stored at or after `since`; return how many are new.
    Called from the watcher cycle after the cycle's new stories are stored."""
    stored = store.items_fetched_since(since, SOURCES)
    if not stored:
        return 0
    watchlist = _default_watchlist() if watchlist is None else watchlist
    rows = [row for item, fetched_at in stored for row in candidates_for(item, fetched_at, watchlist)]
    return store.add_candidates(rows) if rows else 0
