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
(one Claude Haiku call each, about US$0.001) and never touches existing entries. The signals
bench's round-end task and any worker that works on suggestions runs it first and commits the
file. Since requests Task R31 a new share also arrives at once: the framework's tick runs
`ideas_cli intake` with SHARE_FILE set (`intake` below), which adds and pushes its entry. The repo is public, so an entry
holds our own wording only: no creator, no person, no link, no quote. The news-watch path for
the same shares (source `research_inbox`) is separate and unchanged.
"""
from __future__ import annotations

import json
import logging
import shutil
import subprocess
import tempfile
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


# ---- share intake (requests Task R31; framework contract `docs/share-intake.md`) ----------------


def share_line(share: dict) -> dict:
    """The inbox-line fields `write_entry` reads, from a framework share file.

    Only the id, title, summary and arrival time pass on: never the link or the creator.
    """
    summary = share.get("summary") or []
    return {"id": int(share["id"]), "title": str(share.get("title") or ""),
            "summary": [summary] if isinstance(summary, str) else list(summary),
            "received_at": str(share.get("received") or "")}


def _git(*args: str, cwd: Path) -> subprocess.CompletedProcess:
    return subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True,
                          encoding="utf-8", errors="replace")


def intake(share_file: Path, client=None, repo: Path = ROOT, branch: str = "main",
           out=print) -> int:
    """Add one share to `docs/suggestions.json` on `origin/<branch>` and push it. Exit code.

    The framework's tick runs this in the project folder with SHARE_FILE set; 0 tells it the
    entry is stored. It works in a temporary worktree of origin/<branch>, so no checkout is
    touched, and pushes only that file (a docs-only push, which the pre-push check passes at
    once). A share id already listed is skipped. A rejected push is retried three times with
    the same entry, so the Claude call runs once.
    """
    share = json.loads(Path(share_file).read_text(encoding="utf-8-sig"))
    if share.get("project") != "stock":
        out(f"share file is for {share.get('project')!r}, not stock")
        return 2
    line = share_line(share)
    share_id = line["id"]
    entry = None
    tmp = Path(tempfile.mkdtemp(prefix="stock-share-intake-"))
    tmp.rmdir()  # git worktree add wants a missing folder
    try:
        for _ in range(3):
            _git("worktree", "remove", "--force", str(tmp), cwd=repo)
            shutil.rmtree(tmp, ignore_errors=True)
            for args in (("fetch", "-q", "origin", branch),
                         ("worktree", "add", "-q", "--detach", str(tmp), f"origin/{branch}")):
                r = _git(*args, cwd=repo)
                if r.returncode:
                    out(f"git {' '.join(args)} failed: {r.stderr.strip()}")
                    return 1
            path = tmp / LIST_PATH.relative_to(ROOT)
            entries = load(path)
            if any(e.share_id == share_id for e in entries):
                out(f"share {share_id} already in suggestions.json")
                return 0
            if entry is None:
                added, cost = add_new([], [line], client=client)
                if not added:
                    out(f"share {share_id}: no usable answer (cost US${cost:.4f}); try again")
                    return 1
                entry = added[0]
                out(f"{share_id} ({entry.shared_on}): {entry.idea} (cost US${cost:.4f})")
            save(entries + [entry], path)
            rel = path.relative_to(tmp).as_posix()
            for args in (("add", rel),
                         ("commit", "-q", "-m",
                          f"Suggestions: research-inbox share {share_id} (share intake, Task R31)")):
                r = _git(*args, cwd=tmp)
                if r.returncode:
                    out(f"git {args[0]} failed: {r.stderr.strip()}")
                    return 1
            if _git("push", "-q", "origin", f"HEAD:{branch}", cwd=tmp).returncode == 0:
                out(f"share {share_id} added to suggestions.json and pushed")
                return 0
        out(f"push to {branch} rejected 3 times")
        return 1
    finally:
        _git("worktree", "remove", "--force", str(tmp), cwd=repo)
        shutil.rmtree(tmp, ignore_errors=True)
