"""Morning digest tests (Task R8). Telegram is faked; nothing touches the network."""

from __future__ import annotations

from datetime import datetime, timezone

from tg_bot import Outbox

from stock_advisor.news import digest
from stock_advisor.news.models import Event, ItemScore, NewsItem
from stock_advisor.news.store import NewsStore

UTC = timezone.utc
# 11:00 Hong Kong is 03:00 UTC.
BEFORE = datetime(2026, 12, 4, 2, 30, tzinfo=UTC)   # 10:30 HK
AFTER = datetime(2026, 12, 4, 3, 5, tzinfo=UTC)     # 11:05 HK
LATER = datetime(2026, 12, 4, 9, 0, tzinfo=UTC)     # 17:00 HK, a late start of the PC
NEXT_DAY = datetime(2026, 12, 5, 3, 5, tzinfo=UTC)


class FakeClient:
    def __init__(self, ok=True):
        self.sent, self.ok = [], ok

    def send_message(self, chat_id, text):
        self.sent.append(text)
        return self.ok


def add(store, title, symbols, hour, source="yahoo", day=4):
    item = NewsItem(source=source, published_at=datetime(2026, 12, day, hour, 0, tzinfo=UTC),
                    title=title, url=f"https://x/{title.replace(' ', '-')}", symbols=symbols)
    store.add_items([item])
    return item


def make_store(tmp_path):
    store = NewsStore(tmp_path / "news.db")
    add(store, "Tencent beats estimates", ["0700.HK"], 1)
    add(store, "Apple launches phone", ["AAPL"], 2)
    add(store, "Random other company", ["ZZZ"], 2)
    add(store, "Shared by Brian", ["0700.HK"], 2, source="research_inbox")
    war = add(store, "Oil jumps on war news", [], 2, source="guardian")
    store.upsert_event(Event(id="e1", started_at=war.published_at, category="war",
                             title="Oil jumps on war news", n_items=1, n_sources=1,
                             high_impact=True))
    store.update_scores(ItemScore(item_id=war.id, event_id="e1", high_impact=True))
    return store


def job(store, client, now, outbox=None):
    return digest.DigestJob(store, client, "chat", ["0700.HK"], ["AAPL"], outbox=outbox,
                            clock=lambda: now)


def test_message_has_holdings_first_then_watchlist_then_market(tmp_path):
    store = make_store(tmp_path)
    text = digest.build_digest(store, datetime(2026, 12, 3, tzinfo=UTC), AFTER, ["0700.HK"],
                               ["AAPL"])
    assert text.index("0700.HK: Tencent") < text.index("AAPL: Apple") < text.index("Market: Oil jumps")
    assert "https://x/Tencent-beats-estimates" in text
    assert "Random other company" not in text
    assert "Shared by Brian" not in text


def test_message_holds_at_most_five_highlights_each_with_a_link(tmp_path):
    store = NewsStore(tmp_path / "news.db")
    for n in range(30):
        add(store, f"Story {n}", ["0700.HK"], 1)
    text = digest.build_digest(store, datetime(2026, 12, 3, tzinfo=UTC), AFTER, ["0700.HK"])
    assert text.count("0700.HK: Story") == 5
    assert text.count("https://") == 5
    assert "left out" not in text and "Market:" not in text


def test_nothing_is_sent_before_eleven_hong_kong_time(tmp_path):
    client = FakeClient()
    assert job(make_store(tmp_path), client, BEFORE)() is False
    assert client.sent == []


def test_sends_once_a_day_and_a_second_run_sends_nothing(tmp_path):
    store, client = make_store(tmp_path), FakeClient()
    assert job(store, client, AFTER)() is True
    assert job(store, client, AFTER)() is False
    assert job(store, client, LATER)() is False
    assert len(client.sent) == 1


def test_catch_up_sends_once_after_a_missed_eleven_oclock(tmp_path):
    store, client = make_store(tmp_path), FakeClient()
    assert job(store, client, LATER)() is True  # the PC started at 17:00 HK
    assert len(client.sent) == 1


def test_next_day_covers_only_stories_since_the_last_digest(tmp_path):
    store, client = make_store(tmp_path), FakeClient()
    job(store, client, AFTER)()
    add(store, "Tencent new product", ["0700.HK"], 20)
    job(store, client, NEXT_DAY)()
    assert len(client.sent) == 2
    assert "Tencent new product" in client.sent[1]
    assert "Tencent beats" not in client.sent[1]


def test_quiet_day_sends_nothing_but_is_recorded(tmp_path):
    store, client = NewsStore(tmp_path / "news.db"), FakeClient()
    assert job(store, client, AFTER)() is False
    assert client.sent == []
    assert store.alert_handled("digest-2026-12-04")


def test_failed_send_goes_to_the_outbox_and_is_not_built_again(tmp_path):
    store, client = make_store(tmp_path), FakeClient(ok=False)
    outbox = Outbox(tmp_path / "outbox")
    job(store, client, AFTER, outbox)()
    assert "digest-2026-12-04" in "".join(f.read_text(encoding="utf-8") for f in outbox.dir.glob("*.json"))
    job(store, client, LATER, outbox)()
    assert len(client.sent) == 1


def test_no_token_means_no_job(monkeypatch, tmp_path):
    monkeypatch.setattr("stock_advisor.news.settings.telegram_bot_token", lambda: "")
    assert digest.build_digest_job(make_store(tmp_path), ["0700.HK"]) is None
