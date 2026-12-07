"""Telegram alerts for new severe news events (plan Task 5.4).

    python -m stock_advisor.news.notify --setup   # find the chat id from the bot's latest message
    python -m stock_advisor.news.notify --test    # send one test message

`news_cli --watch` builds a `TelegramNotifier` and passes it as `on_new_events`.

Alert rule (decision 2026-10-27; Task 8.2 replaced the old FinBERT flag with Claude labels): the
event is severe, meaning a member story is labelled relevant with severity 3 (the watcher only
passes those; a story without a label is not severe), and
at least one target (a holding, ^HSI or ^GSPC) has a predicted 1-day move of 1.5% or more. Alerts
run 24/7. Only the headline and link are sent, never an item summary (Guardian terms).

Safety rules kept here:
* The bot token comes from settings only. It is part of the Telegram URL, so no exception text
  is ever logged or printed: only the exception type or the HTTP status.
* An event is alerted at most once (`sent_alerts` table in the news store).
* At most `max_per_hour` alerts per rolling hour; the rest are recorded as suppressed and one
  "N more alerts suppressed" message follows.
* Sending goes through the shared `tg_bot` package: long texts are split, a failed send is tried
  4 times (waits 1, 3, 8 s). An alert still unsent goes to a `tg_bot.Outbox` folder on disk, is
  recorded as 'queued' (so it is not built again) and is sent at the start of the next call,
  marked late.
* Each alert logs one line: `alert <event_id> sent|queued|resent|suppressed|failed`.
* Without a token the notifier logs one warning and does nothing.
"""

from __future__ import annotations

import argparse
import json
import logging
import math
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Callable, Dict, List, Optional, Sequence

from tg_bot import Outbox, Telegram, http_transport

from stock_advisor.config import NEWS_ACTION_THRESHOLD_PCT
from stock_advisor.news import settings
from stock_advisor.news.analysis import EventAnalysis, TargetOutlook, strong_targets
from stock_advisor.proven import NEWS_TEST_PASSED, NOT_FIVE_GATES, UNPROVEN_WORD

logger = logging.getLogger(__name__)

API_URL = "https://api.telegram.org/bot{token}/{method}"
MAX_MESSAGE_CHARS = 4096
REQUEST_TIMEOUT = 15
RETRY_WAITS = (1, 3)  # seconds before the 2nd and 3rd attempt of a photo (messages: tg_bot)
_NEWS_CACHE = Path(__file__).resolve().parents[2] / "data" / "cache" / "news"
DEFAULT_OUTBOX = _NEWS_CACHE / "telegram-outbox"
OLD_OUTBOX_FILE = _NEWS_CACHE / "telegram_outbox.jsonl"  # before tg_bot (Task R9); moved once
NO_TOKEN_HELP = "Set TELEGRAM_BOT_TOKEN in .env first (create a bot with @BotFather)."

Post = Callable[..., object]  # requests.post-compatible


# ---- message text -------------------------------------------------------------------------------


def _pct(value: float) -> str:
    return "n/a" if value is None or math.isnan(value) else f"{value * 100:+.2f}%"


def _forecast_cell(forecast) -> str:
    if not forecast.available:
        return f"{forecast.horizon} n/a"
    return (f"{forecast.horizon} {_pct(forecast.predicted)} "
            f"({_pct(forecast.low)} to {_pct(forecast.high)})")


def _outlook_lines(outlook: TargetOutlook) -> List[str]:
    cells = " | ".join(_forecast_cell(f) for f in outlook.forecasts.values())
    flag = f" ({NEWS_TEST_PASSED}; {NOT_FIVE_GATES})" if outlook.action_proven else f" ({UNPROVEN_WORD})"
    return [f"{outlook.target}: {cells}",
            f"  action: {outlook.action}{flag}; window: {outlook.window_text}"]


def format_alert(analysis: EventAnalysis, targets: Optional[Sequence[str]] = None) -> str:
    """Plain-text alert (no markup, so nothing needs escaping), at most 4096 characters.

    `targets` default to those with a strong predicted move. The headline and link come first;
    when the message is too long the per-target lines are dropped from the end, then it is cut.
    """
    shown = list(targets) if targets is not None else strong_targets(analysis)
    outlooks = [analysis.outlooks[t] for t in shown if t in analysis.outlooks]
    unproven = any(not f.proven for o in outlooks for f in o.forecasts.values() if f.available)

    head = []
    if unproven:
        head.append(f"⚠ {UNPROVEN_WORD}")  # warning sign
    elif any(f.proven for o in outlooks for f in o.forecasts.values() if f.available):
        head.append(f"⚠ {NEWS_TEST_PASSED}; {NOT_FIVE_GATES}")
    head.append(f"{analysis.category or 'uncategorized'} - severe event")
    head.append(analysis.title)
    if analysis.link:
        head.append(analysis.link)
    if analysis.sources:
        head.append("sources: " + ", ".join(analysis.sources))

    blocks: List[str] = []
    for outlook in outlooks:
        blocks.append("\n".join(_outlook_lines(outlook)))

    more = "\n\n(more targets not shown)"
    text = "\n".join(head)
    for i, block in enumerate(blocks):
        candidate = text + "\n\n" + block
        # Leave room for the note whenever more blocks follow, so the cut never eats it.
        room = MAX_MESSAGE_CHARS - (len(more) if i < len(blocks) - 1 else 0)
        if len(candidate) > room:
            text += more
            break
        text = candidate
    return text[:MAX_MESSAGE_CHARS]


# ---- Telegram API -------------------------------------------------------------------------------


class TelegramClient:
    """Bot API client. Messages go through `tg_bot.Telegram`; photos and `getUpdates` (setup only)
    use `requests`. Failures return None/False and never expose the token."""

    def __init__(self, token: str, post: Optional[Post] = None, get: Optional[Post] = None,
                 sleep: Callable[[float], None] = time.sleep, transport=None) -> None:
        import requests

        self._sleep = sleep
        self._token = token
        self._post = post or requests.post
        self._get = get or requests.get
        self._tg = Telegram(transport or http_transport(token), sleep=sleep)

    def _call(self, fn: Post, method: str, **kwargs) -> Optional[dict]:
        try:
            response = fn(API_URL.format(token=self._token, method=method),
                          timeout=REQUEST_TIMEOUT, **kwargs)
            status = response.status_code
            if status != 200:
                logger.warning("Telegram %s returned HTTP %s", method, status)
                return None
            data = response.json()
        except Exception as exc:  # exception text can contain the URL, hence the token
            logger.warning("Telegram %s failed (%s)", method, type(exc).__name__)
            return None
        if not data.get("ok"):
            logger.warning("Telegram %s refused the request", method)
            return None
        return data

    def send_message(self, chat_id: str, text: str) -> bool:
        return self._tg.try_send(chat_id, text)

    def send_photo(self, chat_id: str, path: Path, caption: str) -> bool:
        """One PNG with a caption (Telegram allows 1024 caption characters), same retries."""
        data = {"chat_id": chat_id, "caption": caption[:1024]}
        content = path.read_bytes()
        for wait in (0,) + RETRY_WAITS:
            if wait:
                self._sleep(wait)
            files = {"photo": (path.name, content, "image/png")}
            if self._call(self._post, "sendPhoto", data=data, files=files) is not None:
                return True
        return False

    def latest_chat(self) -> Optional[Dict[str, object]]:
        """The chat of the newest update that has one, as {"id": ..., "type": ...}."""
        data = self._call(self._get, "getUpdates", params={"timeout": 0})
        if data is None:
            return None
        for update in reversed(data.get("result", [])):
            for key in ("message", "edited_message", "channel_post"):
                chat = (update.get(key) or {}).get("chat")
                if chat and "id" in chat:
                    return {"id": chat["id"], "type": chat.get("type", "")}
        return None


def queue_message(outbox: Outbox, event_id: str, text: str, when: datetime) -> None:
    """Record one unsent message in the outbox (sent late by the next notifier call)."""
    outbox.put(text, event_id=event_id, queued_at=when.isoformat())


def move_old_outbox(outbox: Outbox, old_file: Path = OLD_OUTBOX_FILE) -> int:
    """Move the waiting lines of the old JSON-lines outbox into `outbox`, once; returns how many.
    The old file is renamed `.moved`, not deleted."""
    if not old_file.exists():
        return 0
    moved = 0
    for line in old_file.read_text(encoding="utf-8").splitlines():
        if line.strip():
            entry = json.loads(line)
            outbox.put(entry["text"], event_id=entry["event_id"], queued_at=entry["queued_at"])
            moved += 1
    old_file.replace(old_file.with_suffix(".jsonl.moved"))
    return moved


# ---- the notifier -------------------------------------------------------------------------------


class TelegramNotifier:
    """Callable for `news_cli.watch(on_new_events=...)`. Returns how many alerts it sent."""

    def __init__(self, store, client: Optional[TelegramClient], chat_id: str,
                 max_per_hour: int = 10, threshold_pct: float = NEWS_ACTION_THRESHOLD_PCT,
                 clock: Callable[[], datetime] = lambda: datetime.now(timezone.utc),
                 outbox: Optional[Outbox] = None) -> None:
        self.outbox = outbox
        self.store = store
        self.client = client
        self.chat_id = chat_id
        self.max_per_hour = max_per_hour
        self.threshold_pct = threshold_pct
        self.clock = clock
        self.enabled = client is not None and bool(chat_id)
        if not self.enabled:
            logger.warning("Telegram alerts are off: set TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID "
                           "in .env (see python -m stock_advisor.news.notify --setup).")

    def __call__(self, analyses: Sequence[EventAnalysis]) -> int:
        if not self.enabled:
            return 0
        self._flush_outbox()
        sent, suppressed = 0, 0
        for analysis in analyses:
            targets = strong_targets(analysis, self.threshold_pct)
            if not (analysis.severe and targets):
                continue
            if self.store.alert_handled(analysis.event_id):
                continue
            now = self.clock()
            if self.store.alerts_sent_since(now - timedelta(hours=1)) >= self.max_per_hour:
                self.store.record_alert(analysis.event_id, now, kind="suppressed")
                suppressed += 1
                logger.info("alert %s suppressed", analysis.event_id)
                continue
            text = format_alert(analysis, targets)
            if self.client.send_message(self.chat_id, text):
                self.store.record_alert(analysis.event_id, now)
                sent += 1
                logger.info("alert %s sent; alert latency: published->sent %.0f s",
                            analysis.event_id, (now - analysis.started_at).total_seconds())
            elif self.outbox is not None:
                self._queue(analysis.event_id, text, now)
                self.store.record_alert(analysis.event_id, now, kind="queued")
                logger.warning("alert %s queued (send failed)", analysis.event_id)
            else:
                # Not recorded, so a later batch can try it again.
                logger.warning("alert %s failed (will retry next batch)", analysis.event_id)
        if suppressed:
            word = "alert" if suppressed == 1 else "alerts"
            self.client.send_message(
                self.chat_id,
                f"{suppressed} more {word} suppressed (limit {self.max_per_hour} per hour). "
                "Run news_cli to see them.")
        return sent

    def _queue(self, event_id: str, text: str, when: datetime) -> None:
        queue_message(self.outbox, event_id, text, when)

    def _flush_outbox(self) -> None:
        """Send queued alerts (marked late), oldest first; stop at the first failure."""
        if self.outbox is None:
            return

        def send(record: dict) -> bool:
            late = datetime.fromisoformat(record["queued_at"]).strftime("%Y-%m-%d %H:%M UTC")
            if not self.client.send_message(self.chat_id, f"(late, queued {late})\n{record['text']}"):
                logger.warning("alert %s still queued", record["event_id"])
                return False
            logger.info("alert %s resent", record["event_id"])
            return True

        self.outbox.deliver(send)


def build_notifier(store, post: Optional[Post] = None,
                   sleep: Callable[[float], None] = time.sleep) -> TelegramNotifier:
    """Notifier from the settings (token, chat id, hourly limit). Inert when no token is set."""
    token = settings.telegram_bot_token()
    chat_id = settings.telegram_chat_id()
    client = TelegramClient(token, post=post, sleep=sleep) if token else None
    outbox = Outbox(DEFAULT_OUTBOX)
    move_old_outbox(outbox)
    return TelegramNotifier(store, client, chat_id, settings.telegram_max_alerts_per_hour(),
                            outbox=outbox)


# ---- command line -------------------------------------------------------------------------------


def main(argv: Optional[Sequence[str]] = None, post: Optional[Post] = None,
         get: Optional[Post] = None, env_file=None, out=print, transport=None) -> int:
    parser = argparse.ArgumentParser(description="Telegram alert setup and test.")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--setup", action="store_true",
                       help="find the chat id from the bot's latest message and save it to .env")
    group.add_argument("--test", action="store_true", help="send one test message")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(name)s: %(message)s")

    token = settings.telegram_bot_token()
    if not token:
        out(NO_TOKEN_HELP)
        return 1
    client = TelegramClient(token, post=post, get=get, transport=transport)

    if args.setup:
        chat = client.latest_chat()
        if chat is None:
            out("No chat found. Send any message to your bot in Telegram, then run --setup again.")
            return 1
        settings.set_env_value("TELEGRAM_CHAT_ID", str(chat["id"]), env_file)
        out(f"Saved TELEGRAM_CHAT_ID (chat type: {chat['type'] or 'unknown'}) to .env. "
            "Now run --test.")
        return 0

    chat_id = settings.telegram_chat_id()
    if not chat_id:
        out("TELEGRAM_CHAT_ID is not set. Run --setup first.")
        return 1
    if client.send_message(chat_id, "Test alert from stock_advisor news monitor. "
                                    "If you can read this, alerts work."):
        out("Test message sent. Check your phone.")
        return 0
    out("Sending failed (see the warning above for the HTTP status).")
    return 1


if __name__ == "__main__":
    sys.exit(main())
