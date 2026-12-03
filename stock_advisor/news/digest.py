"""Morning news digest for Telegram (plan requests.md, Task R8).

One plain-text message a day at 11:00 Hong Kong time: first stories on Brian's holdings and
watchlist, then the main market news (high-impact events). At most `MAX_LINES` story lines, with
a count of what was left out. Each line is ticker, headline, link; no item summary (Guardian
terms). No LLM is used, so the cost is 0.

The watcher calls `DigestJob` once per cycle. The job sends when it is 11:00 or later in Hong
Kong and no digest was recorded for today's Hong Kong date, so a PC that was off at 11:00 sends
once on its next start that day and a second call the same day sends nothing. The record is a
`sent_alerts` row with event id `digest-<date>` (kind 'digest'; the hourly alert cap ignores it).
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
MAX_LINES = 15
FIRST_WINDOW = timedelta(hours=24)  # when no digest was ever sent
SKIP_SOURCES = ("research_inbox",)  # Brian's own shares are never sent to Telegram (Task 9.2)


def digest_id(day) -> str:
    return f"digest-{day.isoformat()}"


def _story_line(label: str, title: str, url: str) -> str:
    return f"{label}: {title.strip()}" + (f"\n{url}" if url else "")


def build_digest(store, since: datetime, until: datetime, holdings: Iterable[str],
                 watchlist: Iterable[str] = ()) -> Optional[str]:
    """Message text for stories in [since, until), or None when there is nothing to say."""
    mine = {s.strip().upper() for s in holdings if s.strip()}
    watched = {s.strip().upper() for s in watchlist if s.strip()} - mine
    items = [i for i in store.query_items(since, until) if i.source not in SKIP_SOURCES]
    items.sort(key=lambda i: i.published_at, reverse=True)

    personal, seen_titles = [], set()
    for rank, group in enumerate((mine, watched)):
        for item in items:
            hit = [s for s in item.symbols if s.upper() in group]
            if hit and item.title not in seen_titles:
                seen_titles.add(item.title)
                personal.append((rank, item, hit[0].upper()))
    personal.sort(key=lambda t: t[0])  # stable: holdings first, newest first within each group

    market = []
    for event in sorted(store.query_events(since, until, high_impact_only=True),
                        key=lambda e: (-e.n_sources, -e.n_items)):
        stories = [i for i in store.items_for_event(event.id) if i.source not in SKIP_SOURCES]
        if not stories or event.title in seen_titles:
            continue
        seen_titles.add(event.title)
        market.append(("Market", event.title, stories[0].url))

    lines = [_story_line(sym, item.title, item.url) for _, item, sym in personal]
    lines += [_story_line(label, title, url) for label, title, url in market]
    total = len(lines)
    if not total:
        return None
    n_personal = len(personal)
    # Keep both sections visible: market news gets at most a third of the lines.
    keep_market = min(len(market), max(MAX_LINES // 3, MAX_LINES - n_personal))
    keep_personal = min(n_personal, MAX_LINES - keep_market)
    shown = lines[:keep_personal] + lines[n_personal:n_personal + keep_market]
    head = f"Morning news {until.astimezone(HK):%Y-%m-%d}: {total} stories"
    parts = [head, ""]
    if keep_personal:
        parts += ["Your holdings and watchlist:", *shown[:keep_personal], ""]
    if keep_market:
        parts += ["Market:", *shown[keep_personal:], ""]
    left_out = total - len(shown)
    if left_out:
        parts.append(f"{left_out} more left out. Run news_cli to see them.")
    return "\n".join(parts).rstrip()[:4096]


class DigestJob:
    """Called once per watcher cycle; sends the day's digest when it is due."""

    def __init__(self, store, client, chat_id: str, holdings: Sequence[str],
                 watchlist: Sequence[str] = (), outbox_path=None,
                 clock: Callable[[], datetime] = lambda: datetime.now(timezone.utc)) -> None:
        self.store, self.client, self.chat_id = store, client, chat_id
        self.holdings, self.watchlist = list(holdings), list(watchlist)
        self.outbox_path = outbox_path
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
        text = build_digest(self.store, since, now, self.holdings, self.watchlist)
        if text is None:
            self.store.record_alert(key, now, kind="digest")
            logger.info("%s skipped (no stories)", key)
            return False
        if self.client.send_message(self.chat_id, text):
            self.store.record_alert(key, now, kind="digest")
            logger.info("%s sent", key)
            return True
        if self.outbox_path is not None:
            from stock_advisor.news.notify import queue_message

            queue_message(self.outbox_path, key, text, now)
            self.store.record_alert(key, now, kind="digest")
            logger.warning("%s queued (send failed)", key)
        else:
            logger.warning("%s failed (will retry next cycle)", key)
        return False


def build_digest_job(store, holdings: Sequence[str], watchlist: Sequence[str] = (),
                     post=None, sleep=None) -> Optional[DigestJob]:
    """Job from the Telegram settings, or None when no token or chat id is set."""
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
                    outbox_path=DEFAULT_OUTBOX)
    logger.info("morning digest scheduled for %s Hong Kong time every day", f"{SEND_AT:%H:%M}")
    return job
