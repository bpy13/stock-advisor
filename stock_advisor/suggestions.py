"""The owner's stock shares as suggestions for the signals bench to test (requests Task R22).

The owner, 2026-12-05: the posts he shares to research-inbox with the word `stock` are "as if I am
suggesting things for the stock module to test". Each share becomes one entry in the tracked
list `docs/suggestions.json`: the idea in one plain sentence, the claim as something the bench
could test (signal, market, horizon, data needed), whether the stored data can test it today,
and a status:

- `new`: not yet picked for a round.
- `in_round`: picked for a bench round (`status_note` names the round).
- `tested`: tested; `status_note` holds the ledger id (`docs/ledger/signals.csv`).
- `not_testable`: `status_note` says why.

`python -m stock_advisor.ideas_cli suggest` adds an entry for each share not in the list yet
(one Claude Haiku call each, about US$0.001) and never touches existing entries. Nothing runs
it on a schedule (orchestrator, 2026-12-06): the signals bench's round-end task and any worker
that works on suggestions runs it first and commits the file. The repo is public, so an entry
holds our own wording only: no creator, no person, no link, no quote. The news-watch path for
the same shares (source `research_inbox`) is separate and unchanged.
"""
from __future__ import annotations

import json
import logging
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Optional

from stock_advisor.ideas import build_prompt, make_client

log = logging.getLogger(__name__)

ROOT = Path(__file__).resolve().parents[1]
LIST_PATH = ROOT / "docs" / "suggestions.json"
STATUSES = ("new", "in_round", "tested", "not_testable")

# Same model and prices as the news labeller (`news/label.py`).
MODEL = "claude-haiku-5-5"
PRICE_IN_PER_MTOK = 0.10
PRICE_OUT_PER_MTOK = 0.50
MAX_TOKENS = 600

ENTRY_SCHEMA = {
    "type": "object",
    "properties": {
        "idea": {"type": "string"},
        "signal": {"type": "string"},
        "market": {"type": "string"},
        "horizon": {"type": "string"},
        "data_needed": {"type": "string"},
        "testable_now": {"type": "boolean"},
        "testable_note": {"type": "string"},
    },
    "required": ["idea", "signal", "market", "horizon", "data_needed", "testable_now",
                 "testable_note"],
    "additionalProperties": False,
}

SYSTEM_PROMPT = (
    "You turn a summary of a social-media post about investing into a suggestion for a "
    "signal-testing bench. The bench tests a signal on stored history: does it predict returns "
    "over a horizon, after costs, out of sample.\n"
    "Fields: idea (the post's idea in one plain sentence, in your own words); signal (the rule "
    "or measurement to test, concrete enough to code); market (which instruments: an index, "
    "Hong Kong or US stocks, a sector); horizon (how far ahead it predicts, e.g. 1 day, 5 days, "
    "1 month); data_needed (the data the test needs); testable_now (true only if the stored "
    "data below is enough); testable_note (one sentence: what is missing, or which stored data "
    "serves).\n"
    "Stored data: daily price bars for Hong Kong and US watchlist stocks, indexes and ETFs, "
    "many years back; hourly bars for some of them; news stories with labels (event type, "
    "severity, new or repeat) linked to stocks; US company filings (8-K) and insider trades "
    "(Form 4); Hong Kong weekly short positions (SFC); US weekly futures positions (CFTC) for "
    "the S&P 500, Nasdaq-100, crude oil and the 10-year note. Not stored: fundamentals, "
    "options, customer reviews, social media, order books.\n"
    "If the post is about tools or process rather than a market claim, state the nearest "
    "testable claim it implies.\n"
    "Never name the post's creator or any private person, never quote the post, never give a "
    "link or a promotional keyword. Plain English, short."
)


@dataclass
class Suggestion:
    share_id: int
    shared_on: str
    idea: str
    signal: str
    market: str
    horizon: str
    data_needed: str
    testable_now: bool
    testable_note: str
    status: str = "new"
    status_note: str = ""


def load(path: Path = LIST_PATH) -> list[Suggestion]:
    if not path.exists():
        return []
    return [Suggestion(**e) for e in json.loads(path.read_text(encoding="utf-8"))]


def save(entries: list[Suggestion], path: Path = LIST_PATH) -> None:
    for e in entries:
        if e.status not in STATUSES:
            raise ValueError(f"share {e.share_id}: unknown status {e.status!r}")
    entries = sorted(entries, key=lambda e: e.share_id)
    text = json.dumps([asdict(e) for e in entries], indent=2, ensure_ascii=False) + "\n"
    path.write_text(text, encoding="utf-8")


def cost_usd(tokens_in: int, tokens_out: int) -> float:
    return tokens_in * PRICE_IN_PER_MTOK / 1e6 + tokens_out * PRICE_OUT_PER_MTOK / 1e6


def write_entry(client, line: dict) -> tuple[Optional[Suggestion], float]:
    """One Claude call for one share: (the entry or None if the answer is unusable, cost)."""
    response = client.messages.create(
        model=MODEL,
        max_tokens=MAX_TOKENS,
        thinking={"type": "disabled"},
        system=SYSTEM_PROMPT,
        messages=[{"role": "user", "content": build_prompt(line)}],
        output_config={"format": {"type": "json_schema", "schema": ENTRY_SCHEMA}},
    )
    usage = response.usage
    cost = cost_usd(usage.input_tokens or 0, usage.output_tokens or 0)
    text = next((b.text for b in response.content if b.type == "text"), None)
    if response.stop_reason != "end_turn" or not text:
        return None, cost
    try:
        fields = json.loads(text)
        entry = Suggestion(share_id=int(line["id"]), shared_on=str(line["received_at"])[:10],
                           **{k: fields[k] for k in ENTRY_SCHEMA["required"]})
    except (ValueError, KeyError, TypeError):
        return None, cost
    return entry, cost


def add_new(entries: list[Suggestion], lines: list[dict], client=None
            ) -> tuple[list[Suggestion], float]:
    """Add one entry per share whose id is not in `entries` yet. Returns (added, total cost).

    A share whose answer is unusable is logged and left out, so the next run tries it again.
    """
    known = {e.share_id for e in entries}
    fresh = [line for line in lines if int(line["id"]) not in known]
    added, total = [], 0.0
    if fresh and client is None:
        client = make_client()
    for line in fresh:
        entry, cost = write_entry(client, line)
        total += cost
        if entry is None:
            log.warning("suggestions: share %s gave no usable answer; left for the next run",
                        line["id"])
            continue
        entries.append(entry)
        added.append(entry)
    return added, total
