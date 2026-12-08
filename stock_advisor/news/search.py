"""Triggered web search: paid live information under a monthly ceiling (Task 3.6).

Proposal 2026-12-05 section 6, option 2 of 6.4; the owner allowed the spend on 2026-12-06 ("It's
fine to spend money on web search with the monthly API quota from Ultra plan").

One Claude Haiku 5.5 request with Anthropic's web search server tool (Anthropic runs the search;
this PC fetches no page) is asked only when live information arrives:

* a candidate raised from a filing, an official feed item or the owner's share (`candidates.py`);
* a stored story whose Haiku label says relevant and severity 3 (the owner's shares excluded).

Never on a price or volume move, never as a sweep: each trigger is searched once per symbol,
and only triggers of the last `LOOKBACK` count. HKEX domains are blocked (HKEX terms; the owner
2026-11-26 "Skip HKEX"). A found report is stored as a candidate of kind ``search`` whose time is
this PC's clock when it asked (pages rarely state a time; `docs/known-issues.md`) and whose
``links`` are the cited URLs. Every call's tokens, searches and US$ cost go into the `searches`
table; once the UTC month's logged cost reaches `SEARCH_MONTHLY_CEILING_USD` (default US$10;
0 turns search off) no call is made until the next month. One call costs a few cents, so the
month can end that much above the ceiling.

Prices read on 2026-12-06 (claude-api reference, cached 2026-10-06): Claude Haiku 5.5 US$0.10
in and US$0.50 out per million tokens for prompts up to 100,000 tokens, US$0.50 and US$2.50
beyond; web search US$10 per 1,000 searches. Search content is billed as input tokens.

The question is the tracked text in `config/search_question.txt`, so no worker invents a
question the owner has not seen (proposal 6.4).
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Callable, List, Mapping, Optional

from stock_advisor.news.settings import get_setting
from stock_advisor.news.store import NewsStore

log = logging.getLogger(__name__)

MODEL = "claude-haiku-5-5"
TOOL_TYPE = "web_search_20260209"
MAX_USES = 3  # searches per question (known-issues: keep it at 3 or less)
MAX_TOKENS = 4000
BLOCKED_DOMAINS = ["hkexnews.hk", "hkex.com.hk"]
TRIGGER_KINDS = ("filing", "official_feed", "share")  # candidate kinds that trigger a search
LOOKBACK = timedelta(hours=2)
STORY_AGE = timedelta(days=1)  # a severe story published longer before the lookback is not live
MAX_PER_RUN = 5
DEFAULT_MONTHLY_CEILING_USD = 10.0
PRICE_IN_PER_MTOK, PRICE_OUT_PER_MTOK = 0.10, 0.50
PRICE_IN_LONG_PER_MTOK, PRICE_OUT_LONG_PER_MTOK = 0.50, 2.50  # prompts over 100,000 tokens
LONG_PROMPT = 100_000
PRICE_PER_SEARCH = 10.0 / 1000
QUESTION_PATH = Path(__file__).resolve().parents[2] / "config" / "search_question.txt"


def cost_usd(tokens_in: int, tokens_out: int, searches: int) -> float:
    """US$ for one call. Over 100,000 input tokens the whole call is priced at the long rate
    (the bill applies it per request inside the call; this errs on the high side)."""
    long = tokens_in > LONG_PROMPT
    p_in = PRICE_IN_LONG_PER_MTOK if long else PRICE_IN_PER_MTOK
    p_out = PRICE_OUT_LONG_PER_MTOK if long else PRICE_OUT_PER_MTOK
    return tokens_in * p_in / 1e6 + tokens_out * p_out / 1e6 + searches * PRICE_PER_SEARCH


def monthly_ceiling_usd() -> float:
    """SEARCH_MONTHLY_CEILING_USD from the environment; a bad or missing value gives US$10."""
    try:
        return float(get_setting("SEARCH_MONTHLY_CEILING_USD") or DEFAULT_MONTHLY_CEILING_USD)
    except ValueError:
        return DEFAULT_MONTHLY_CEILING_USD


def month_of(moment: datetime) -> str:
    return moment.astimezone(timezone.utc).strftime("%Y-%m")


def build_question(trigger: dict, symbol: str, name: str) -> str:
    return QUESTION_PATH.read_text(encoding="utf-8").strip().format(
        name=name, symbol=symbol, claim=trigger["claim"],
        trigger=trigger["trigger"].replace("_", " "), seen=trigger["at"][:16].replace("T", " "),
    )


def web_search_tool() -> dict:
    return {"type": TOOL_TYPE, "name": "web_search", "max_uses": MAX_USES,
            "blocked_domains": list(BLOCKED_DOMAINS)}


@dataclass
class Answer:
    claim: Optional[str]
    links: List[str]
    tokens_in: int
    tokens_out: int
    searches: int
    ok: bool  # False: refused, cut off or paused; the cost is still logged


def ask(client, question: str) -> Answer:
    """One paid request. The claim is the text after "CLAIM:"; links are the cited URLs, or
    the result URLs when the answer cites none."""
    response = client.messages.create(
        model=MODEL, max_tokens=MAX_TOKENS, output_config={"effort": "low"},
        tools=[web_search_tool()], messages=[{"role": "user", "content": question}],
    )
    usage = response.usage
    tokens_in = sum(getattr(usage, k, 0) or 0 for k in
                    ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens"))
    server = getattr(usage, "server_tool_use", None)
    searches = (getattr(server, "web_search_requests", 0) or 0) if server else 0
    text, cited, found = [], [], []
    for block in response.content:
        if block.type == "text":
            text.append(block.text)
            cited += [c.url for c in (getattr(block, "citations", None) or [])
                      if getattr(c, "url", None)]
        elif block.type == "web_search_tool_result" and isinstance(block.content, list):
            found += [r.url for r in block.content if getattr(r, "url", None)]
    claim = None
    for line in "".join(text).splitlines():
        if line.strip().upper().startswith("CLAIM:"):
            claim = line.strip()[len("CLAIM:"):].strip() or None
            break
    links = list(dict.fromkeys(cited or found[:3]))
    return Answer(claim, links, tokens_in, usage.output_tokens or 0, searches,
                  response.stop_reason == "end_turn")


def _search_candidate(trigger: dict, symbol: str, claim: str, links: List[str], search_id: int,
                      asked_at: datetime, watchlist: Mapping[str, str]) -> dict:
    from stock_advisor.news.candidates import VERIFY_1H, _market, trading_times

    market = _market(symbol, watchlist)
    first, close = trading_times(market, asked_at)
    return {
        "raised_at": asked_at, "kind": "search", "symbol": symbol, "market": market,
        "claim": claim, "evidence": f"search:{search_id}", "item_id": trigger["item_id"],
        "page_time": None, "first_tradable_at": first, "verify_by_1h": asked_at + VERIFY_1H,
        "verify_by_close": close, "never_alerts": int(trigger["trigger"] == "share"),
        "links": json.dumps(links),
    }


@dataclass
class SearchRun:
    calls: int = 0
    claims: int = 0
    errors: int = 0
    cost_usd: float = 0.0
    stopped_at_ceiling: bool = False


def search_one(store: NewsStore, client, trigger: dict, symbol: str, names: Mapping[str, str],
                watchlist: Mapping[str, str], ceiling: float, run: SearchRun,
                now: Callable[[], datetime]) -> bool:
    """One paid call for one trigger and symbol, logged in `searches` and added to `run`.
    False (no call) when the month's logged cost has reached `ceiling`."""
    asked_at = now()
    if store.search_month(month_of(asked_at))[0] >= ceiling:
        run.stopped_at_ceiling = True
        return False
    question = build_question(trigger, symbol, names.get(symbol, symbol))
    try:
        answer = ask(client, question)
    except Exception as exc:  # noqa: BLE001 - one failed call must not stop the others
        # Nothing billed is known, so nothing is logged; the next run tries it again.
        log.warning("search error for %s %s: %s: %s", trigger["item_id"], symbol,
                    type(exc).__name__, exc)
        run.errors += 1
        return True
    cost = cost_usd(answer.tokens_in, answer.tokens_out, answer.searches)
    status = "error" if not answer.ok else ("claim" if answer.claim else "nothing")
    search_id = store.add_search({
        "item_id": trigger["item_id"], "symbol": symbol, "trigger": trigger["trigger"],
        "asked_at": asked_at, "model": MODEL, "question": question, "status": status,
        "claim": answer.claim, "links": json.dumps(answer.links), "tokens_in": answer.tokens_in,
        "tokens_out": answer.tokens_out, "searches": answer.searches, "cost_usd": cost,
    })
    run.calls += 1
    run.cost_usd += cost
    if status == "claim":
        store.add_candidates([_search_candidate(trigger, symbol, answer.claim, answer.links,
                                                search_id, asked_at, watchlist)])
        store.set_search_candidate(search_id, store.candidate_id(f"search:{search_id}", symbol))
        run.claims += 1
    elif status == "error":
        run.errors += 1
    return True


def search_triggers(store: NewsStore, client, names: Mapping[str, str],
                    watchlist: Mapping[str, str], since: datetime,
                    ceiling_usd: Optional[float] = None,
                    now: Optional[Callable[[], datetime]] = None,
                    limit: int = MAX_PER_RUN) -> SearchRun:
    """Search each trigger since `since` not searched yet (newest first, at most `limit` calls),
    one call per trigger and watchlist symbol. Refuses at the monthly ceiling."""
    from stock_advisor.news.label import PROMPT_VERSION

    now = now or (lambda: datetime.now(timezone.utc))
    ceiling = monthly_ceiling_usd() if ceiling_usd is None else ceiling_usd
    run = SearchRun()
    triggers = store.search_triggers(since, TRIGGER_KINDS, PROMPT_VERSION, since - STORY_AGE)
    for trigger in triggers:
        symbols = json.loads(trigger["symbols"] or "[]")
        if trigger["trigger"] != "share":  # the owner's share may name any stock
            symbols = [s for s in symbols if s in watchlist]
        for symbol in dict.fromkeys(symbols):
            if run.calls + run.errors >= limit:
                return run
            if store.searched(trigger["item_id"], symbol):
                continue
            if not search_one(store, client, trigger, symbol, names, watchlist, ceiling, run, now):
                return run
    return run


def make_client():
    """A real Anthropic client; it reads ANTHROPIC_API_KEY from the environment (`.env`)."""
    import anthropic

    get_setting("ANTHROPIC_API_KEY")  # loads `.env` into the environment; the value stays there
    return anthropic.Anthropic()


class LiveSearcher:
    """Runs the triggered searches after each slow poll in the watcher (after the labeller, so a
    story labelled severity 3 in that poll is a trigger). A missing key or package is logged once
    and turns search off for this run of the watcher; the ceiling is logged once a month."""

    def __init__(self, client=None, names: Optional[Mapping[str, str]] = None,
                 watchlist: Optional[Mapping[str, str]] = None,
                 now: Optional[Callable[[], datetime]] = None) -> None:
        self._client, self._names, self._watchlist = client, names, watchlist
        self.now = now or (lambda: datetime.now(timezone.utc))
        self._warned_month: Optional[str] = None
        self.disabled = False

    def run(self, store: NewsStore) -> SearchRun:
        run = SearchRun()
        if self.disabled:
            return run
        month = month_of(self.now())
        if store.search_month(month)[0] >= monthly_ceiling_usd():
            self._log_stopped(month)
            run.stopped_at_ceiling = True
            return run
        try:
            if self._client is None:
                self._client = make_client()
            if self._names is None:
                from stock_advisor.news.label import names_map

                self._names = names_map()
            if self._watchlist is None:
                from stock_advisor.news.candidates import _default_watchlist

                self._watchlist = _default_watchlist()
        except Exception as exc:  # no key, no package or no alias file: collect on without search
            log.warning("web search is off: %s: %s", type(exc).__name__, exc)
            self.disabled = True
            return run
        run = search_triggers(store, self._client, self._names, self._watchlist,
                              self.now() - LOOKBACK, now=self.now)
        if run.stopped_at_ceiling:
            self._log_stopped(month)
        if run.calls or run.errors:
            log.info("searched %d triggers: %d claims, %d errors, US$%.4f", run.calls,
                     run.claims, run.errors, run.cost_usd)
        return run

    def _log_stopped(self, month: str) -> None:
        if self._warned_month != month:
            self._warned_month = month
            log.warning("web search stopped: this month's search cost reached the US$%.2f "
                        "ceiling (SEARCH_MONTHLY_CEILING_USD); no paid call until next month",
                        monthly_ceiling_usd())
