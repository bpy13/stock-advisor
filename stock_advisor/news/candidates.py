"""Candidates: live information that names a stock, raised before the news confirms it.

Proposal 2026-12-05 section 6.3, option 1 of 6.4 (US$0). Three kinds of live information raise
a candidate, each from a story the watcher has just stored and linked (`news/link.py`):

* ``filing``: an EDGAR 8-K on a watchlist symbol. The claim is the filing's 8-K item numbers.
* ``official_feed``: an item from an official RSS feed (HKMA, SFC, news.gov.hk, RTHK, Federal
  Reserve) that names a watchlist stock.
* ``share``: a research-inbox share from the owner that names any stock. It never alerts
  (the owner, 2026-11-26).

A price or volume move never raises a candidate (the owner, 2026-12-05). A move may only add
weight to a raised candidate, in the check of Task 3.4 (`check_candidates`), which also confirms,
rejects or expires candidates by the stories that follow them.

Times: ``raised_at`` is when this PC stored the story (``items.fetched_at``).
``first_tradable_at`` follows the next-open rule of ``reactions.py``: the raised time itself when
the market is open, else the next trading minute (the next open, or the end of the Hong Kong
lunch break). ``verify_by_1h`` is 60 minutes after ``raised_at``; ``verify_by_close`` is the
next close, the deadline for both the 1-day and the 5-day horizon.
"""

from __future__ import annotations

import logging
import re
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Mapping, Optional, Tuple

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


# ---- the check (Task 3.4) -------------------------------------------------------------------
#
# Readings of proposal 6.3 taken for Task 3.4 (orchestrator, 2026-12-06; the owner may change them):
# * The window of a candidate ends at verify_by_close (the 1-day and 5-day deadline). Whether a
#   confirmation was in time for the 1-hour horizon is confirmed_at <= verify_by_1h.
# * A labelled story confirms when its Haiku label says relevant and new, and its event type
#   equals the raising story's own (compared only when both are labelled). A later EDGAR filing on
#   the symbol (another accession) sharing an 8-K item confirms a filing candidate at once, and a
#   share from the owner on the symbol confirms any candidate.
# * match_only: a linked story that has no label yet decides nothing while the window is open
#   (the labeller runs after the fast poll). If the window closes with no labelled confirmation
#   and such a story exists, it confirms by symbol match only (match_only = 1).
# * A confirming story stored after the window is logged late and never acts: the status stays
#   expired or rejected; confirming_item_id and confirmed_at are filled. Closed candidates are
#   still checked for LATE_FOR.
# * The claim's direction is the sign of the raising story's FinBERT tone. With no tone, price
#   adds no weight; volume still can.

LATE_FOR = timedelta(days=7)
BAR_INTERVAL = "60m"
PRICE_FACTOR = 2.0   # a move above twice the median move of the same number of hourly bars
VOLUME_FACTOR = 3.0  # volume above three times its median over the same number of bars
USUAL_DAYS = 30      # history used for the usual move and volume
LATE_SPAN = timedelta(hours=1)
STORY_LOOKBACK = timedelta(days=1)  # confirming stories were published at most this before raise


def _time(text: Optional[str]) -> Optional[datetime]:
    return datetime.fromisoformat(text) if text else None


def _window_end(cand) -> datetime:
    return _time(cand["verify_by_close"]) or _time(cand["verify_by_1h"])


def _accession(url: str) -> Optional[str]:
    found = _ACCESSION.search(url or "")
    return found.group(0) if found else None


def _confirms(cand, story: dict, own_event_type: Optional[str]) -> Optional[bool]:
    """True: the story confirms; False: it is labelled and does not; None: unlabelled."""
    if story["source"] == SHARE_SOURCE:
        return True  # the owner is the source
    if cand["kind"] == "filing" and story["source"] == "edgar":
        claim_items = set(cand["claim"].removeprefix("8-K items ").split(", "))
        other = _accession(story["url"]) != cand["evidence"].removeprefix("edgar:")
        if other and claim_items & set(story["event_items"]):
            return True
    if story["label_status"] is None:
        return None
    if story["label_status"] != "ok":
        return False
    same_type = own_event_type is None or story["event_type"] == own_event_type
    return bool(story["relevant"]) and story["novelty"] == "new" and same_type


def _decide(cand, stories: List[dict], own_event_type: Optional[str], now: datetime) -> dict:
    """The check's column updates for one candidate from its symbol's stories."""
    end = _window_end(cand)
    status = cand["status"]
    inside = [(s, _confirms(cand, s, own_event_type)) for s in stories if s["fetched_at"] <= end]
    after = [(s, _confirms(cand, s, own_event_type)) for s in stories if s["fetched_at"] > end]
    if status == "unverified":
        hit = next((s for s, ok in inside if ok), None)
        if hit is not None:
            return {"status": "confirmed", "confirming_item_id": hit["id"],
                    "confirmed_at": hit["fetched_at"]}
        if now <= end:
            return {}
        unlabelled = next((s for s, ok in inside if ok is None), None)
        if unlabelled is not None:
            return {"status": "confirmed", "confirming_item_id": unlabelled["id"],
                    "confirmed_at": unlabelled["fetched_at"], "match_only": 1}
        status = "rejected" if inside else "expired"
        update = {"status": status}
    elif cand["confirmed_at"] is None:
        update = {}
    else:
        return {}
    late = next(((s, ok) for s, ok in after if ok is not False), None)
    if late is not None:
        story, ok = late
        logger.info("candidate %s (%s %s) confirmed late by %s; never acts",
                    cand["id"], cand["kind"], cand["symbol"], story["id"])
        update.update(confirming_item_id=story["id"], confirmed_at=story["fetched_at"],
                      match_only=int(ok is None))
    return update


def _moved(bars: pd.DataFrame, start: datetime, end: datetime, direction: int) -> Optional[bool]:
    """Whether bars starting in [start, end) moved more than usual: the price by more than
    PRICE_FACTOR times its median move over the same number of bars, in `direction` (0: price
    never counts), or volume above VOLUME_FACTOR times its median. None without bars there."""
    start, end = pd.Timestamp(start), pd.Timestamp(end)
    span = bars[(bars.index >= start) & (bars.index < end)]
    before = bars[bars.index < start]
    if span.empty or before.empty:
        return None
    n = len(span)
    history = before[before.index >= start - pd.Timedelta(days=USUAL_DAYS)]
    move = span["close"].iloc[-1] / before["close"].iloc[-1] - 1
    usual_move = history["close"].pct_change(n).abs().median()
    usual_volume = history["volume"].rolling(n).sum().median()
    price = (direction != 0 and pd.notna(usual_move) and move * direction > 0
             and abs(move) > PRICE_FACTOR * usual_move)
    volume = pd.notna(usual_volume) and span["volume"].sum() > VOLUME_FACTOR * usual_volume
    return bool(price or volume)


def _weigh(cand, bars: pd.DataFrame, tone: Optional[float], now: datetime) -> dict:
    """Move weight and the late mark once the bars reach the window's end (or LATE_FOR has
    passed, then with what there is). {} while the bars are still to come."""
    raised, end = _time(cand["raised_at"]), _window_end(cand)
    newest = bars.index.max() if not bars.empty else None
    if (newest is None or newest + pd.Timedelta(hours=1) < pd.Timestamp(end)) and now < end + LATE_FOR:
        return {}
    direction = 0 if not tone else (1 if tone > 0 else -1)
    weight = _moved(bars, raised, end, direction)
    late = _moved(bars, raised - LATE_SPAN, raised, direction)
    return {"move_weight": int(bool(weight)), "late": int(bool(late)), "weighed_at": now}


def _hourly_bars(symbol: str, raised: datetime) -> pd.DataFrame:
    from stock_advisor import price_store

    bars = price_store.read_bars(symbol, BAR_INTERVAL,
                                 start=raised - timedelta(days=USUAL_DAYS + 5))
    if not bars.empty and bars.index.tz is None:
        bars.index = bars.index.tz_localize("UTC")
    return bars


def check_candidates(
    store: NewsStore, now: Optional[datetime] = None, read_bars=_hourly_bars
) -> Dict[str, int]:
    """Check open candidates against the stories stored since they were raised, and weigh
    closed ones by their move. Returns counts per outcome. Reads no network.
    `read_bars(symbol, raised_at)` gives hourly bars indexed by UTC bar start."""
    from stock_advisor.news.label import PROMPT_VERSION

    now = now or datetime.now(timezone.utc)
    counts: Dict[str, int] = {}
    for cand in store.candidates_to_check(now, LATE_FOR):
        raised = _time(cand["raised_at"])
        tone, own_type = store.story_tone_and_label(cand["item_id"], PROMPT_VERSION)
        update = {}
        if cand["status"] == "unverified" or cand["confirmed_at"] is None:
            stories = [s for s in store.stories_on_symbol(cand["symbol"], raised, PROMPT_VERSION,
                                                          raised - STORY_LOOKBACK)
                       if s["id"] != cand["item_id"]]
            update = _decide(cand, stories, own_type, now)
        if update.get("status", cand["status"]) != "unverified" and cand["weighed_at"] is None:
            update.update(_weigh(cand, read_bars(cand["symbol"], raised), tone, now))
        if update:
            store.update_candidate(cand["id"], **update)
            key = update.get("status") or ("late confirmation" if "confirmed_at" in update
                                           else "weighed")
            counts[key] = counts.get(key, 0) + 1
    return counts
