"""Morning news digest for Telegram (plan requests.md, Task R8).

One plain-text message a day at 11:00 Hong Kong time: first stories on the owner's holdings and
watchlist, then the main market news (severe events: a story labelled relevant, severity 3). Only a few highlights (at most
`MAX_LINES`), no section titles and no left-out count (Task R8b). Each highlight is ticker, the
headline as its one sentence, and the link; no item summary (Guardian terms). No LLM is used, so
the cost is 0.

The watcher calls `DigestJob` once per cycle. The job sends when it is 11:00 or later in Hong
Kong and no digest was recorded for today's Hong Kong date, so a PC that was off at 11:00 sends
once on its next start that day and a second call the same day sends nothing. The record is a
`sent_alerts` row with event id `digest-<date>` (kind 'digest'; the hourly alert cap ignores it).
One story per symbol, and symbols from the last few digests rotate down (Task R11).
A failed send goes to the Telegram outbox like an alert.
"""

from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone
from datetime import time as dtime
from typing import Callable, Iterable, Optional, Sequence
from zoneinfo import ZoneInfo

logger = logging.getLogger(__name__)

HK = ZoneInfo("Asia/Hong_Kong")
SEND_AT = dtime(11, 0)
MAX_LINES = 5  # highlights per message (Task R8b)
RECENT_DIGESTS = 3  # a symbol in the last 3 digests is moved down (Task R11)
FIRST_WINDOW = timedelta(hours=24)  # when no digest was ever sent
SKIP_SOURCES = ("research_inbox",)  # the owner's own shares are never sent to Telegram (Task 9.2)


def digest_id(day) -> str:
    return f"digest-{day.isoformat()}"


def _story_line(label: str, title: str, url: str) -> str:
    return f"{label}: {title.strip()}" + (f"\n{url}" if url else "")


def pick_lines(store, since: datetime, until: datetime, holdings: Iterable[str],
               watchlist: Iterable[str] = (), recent: Iterable[str] = ()) -> list[tuple[str, str, str]]:
    """Up to `MAX_LINES` (label, title, url) highlights: one story per symbol, mixed.

    Round-robin over holdings, watchlist and market stories so the highlights cover different
    stocks and topics. A symbol in `recent` (it led the last few digests) goes after all the
    others and is used only when nothing else is left (Task R11).
    """
    mine = {s.strip().upper() for s in holdings if s.strip()}
    watched = {s.strip().upper() for s in watchlist if s.strip()} - mine
    stale = {s.strip().upper() for s in recent}
    items = [i for i in store.query_items(since, until) if i.source not in SKIP_SOURCES]
    items.sort(key=lambda i: i.published_at, reverse=True)

    seen_titles: set[str] = set()
    per_symbol: dict[str, tuple[str, str, str]] = {}  # newest story per symbol
    for group in (mine, watched):
        for item in items:
            hit = [s.upper() for s in item.symbols if s.upper() in group]
            if hit and item.title not in seen_titles and hit[0] not in per_symbol:
                seen_titles.add(item.title)
                per_symbol[hit[0]] = (hit[0], item.title, item.url)

    market = []
    for event in sorted(store.query_events(since, until, severe_only=True),
                        key=lambda e: (-e.n_sources, -e.n_items)):
        stories = [i for i in store.items_for_event(event.id) if i.source not in SKIP_SOURCES]
        if not stories or event.title in seen_titles:
            continue
        seen_titles.add(event.title)
        market.append(("Market", event.title, stories[0].url))

    def line_of(group: set[str], fresh: bool) -> list[tuple[str, str, str]]:
        return [v for k, v in per_symbol.items() if k in group and (k in stale) != fresh]

    queues = [line_of(mine, True), line_of(watched, True), market,
              line_of(mine, False), line_of(watched, False)]
    picked: list[tuple[str, str, str]] = []
    for tier in ([queues[0], queues[1], queues[2]], [queues[3], queues[4]]):
        while any(tier) and len(picked) < MAX_LINES:
            for q in tier:
                if q and len(picked) < MAX_LINES:
                    picked.append(q.pop(0))
    return picked


def build_digest(store, since: datetime, until: datetime, holdings: Iterable[str],
                 watchlist: Iterable[str] = (), recent: Iterable[str] = ()) -> Optional[str]:
    """Message text for stories in [since, until), or None when there is nothing to say."""
    picked = pick_lines(store, since, until, holdings, watchlist, recent)
    if not picked:
        return None
    head = f"Morning news {until.astimezone(HK):%Y-%m-%d}"
    return "\n\n".join([head, *(_story_line(*p) for p in picked)])[:4096]


class DigestJob:
    """Called once per watcher cycle; sends the day's digest when it is due."""

    def __init__(self, store, client, chat_id: str, holdings: Sequence[str],
                 watchlist: Sequence[str] = (), outbox=None,
                 clock: Callable[[], datetime] = lambda: datetime.now(timezone.utc)) -> None:
        self.store, self.client, self.chat_id = store, client, chat_id
        self.holdings, self.watchlist = list(holdings), list(watchlist)
        self.outbox = outbox
        self.clock = clock

    def __call__(self) -> bool:
        if self.client is None or not self.chat_id:
            return False
        now = self.clock()
        local = now.astimezone(HK)
        if local.time() < SEND_AT:
            return False
        key = digest_id(local.date())
        if self.store.alert_handled(key):
            return False
        since = self.store.last_digest_at() or now - FIRST_WINDOW
        recent = self.store.recent_digest_symbols(local.date(), RECENT_DIGESTS)
        picked = pick_lines(self.store, since, now, self.holdings, self.watchlist, recent)
        text = None
        if picked:
            head = f"Morning news {now.astimezone(HK):%Y-%m-%d}"
            text = "\n\n".join([head, *(_story_line(*p) for p in picked)])[:4096]
        symbols = [p[0] for p in picked if p[0] != "Market"]
        if text is None:
            self.store.record_alert(key, now, kind="digest")
            logger.info("%s skipped (no stories)", key)
            return False
        if self.client.send_message(self.chat_id, text):
            self.store.record_alert(key, now, kind="digest")
            self.store.record_digest_symbols(local.date(), symbols, now)
            logger.info("%s sent", key)
            return True
        if self.outbox is not None:
            from stock_advisor.news.notify import queue_message

            queue_message(self.outbox, key, text, now)
            self.store.record_alert(key, now, kind="digest")
            self.store.record_digest_symbols(local.date(), symbols, now)
            logger.warning("%s queued (send failed)", key)
        else:
            logger.warning("%s failed (will retry next cycle)", key)
        return False


def build_digest_job(store, holdings: Sequence[str], watchlist: Sequence[str] = (),
                     post=None, sleep=None) -> Optional[DigestJob]:
    """Job from the Telegram settings, or None when no token or chat id is set."""
    from tg_bot import Outbox

    from stock_advisor.news import settings
    from stock_advisor.news.notify import DEFAULT_OUTBOX, TelegramClient

    token, chat_id = settings.telegram_bot_token(), settings.telegram_chat_id()
    if not (token and chat_id):
        logger.warning("Morning digest is off: TELEGRAM_BOT_TOKEN or TELEGRAM_CHAT_ID is not set.")
        return None
    kwargs = {"post": post} if post else {}
    if sleep:
        kwargs["sleep"] = sleep
    job = DigestJob(store, TelegramClient(token, **kwargs), chat_id, holdings, watchlist,
                    outbox=Outbox(DEFAULT_OUTBOX))
    logger.info("morning digest scheduled for %s Hong Kong time every day", f"{SEND_AT:%H:%M}")
    return job
