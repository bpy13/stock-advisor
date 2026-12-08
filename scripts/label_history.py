"""Label the whole linked news history with Claude Haiku through the batch API (Task 7.3).

  python scripts/label_history.py run [--project-dir DIR] [--limit-usd 7.392] [--chunk 50000]  # paid
  python scripts/label_history.py status                                    # no API call

The owner approved all linked stories as a batch job at the quote of US$6.72 (Task 7.2); the spending
limit is that quote plus 10 % (US$7.39). `run` is resumable and sends nothing already labelled:
- it lists linked stories with no label under `PROMPT_VERSION` and none in a pending batch,
  trims the list so spent + pending + new estimate stays under the limit, and sends the chunks;
- batch ids are written to `data/cache/label_history_batches.json` before anything waits, so a
  rerun collects the same batches instead of sending again;
- it polls until every batch ended, stores each answer through `NewsStore.add_label` (batch price
  is half the plain price) and stops storing once the real cost passes the limit.
The last log line gives stories labelled, errors and the real cost against the quote.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import logging
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

_ROOT = Path(__file__).resolve().parent.parent
for _p in (_ROOT, Path(__file__).resolve().parent):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from label_sample import linked_of, names_map  # noqa: E402

from stock_advisor.news import label as L  # noqa: E402
from stock_advisor.news.settings import load_env  # noqa: E402
from stock_advisor.news.store import NewsStore  # noqa: E402

log = logging.getLogger("label_history")

QUOTE_USD = 6.72
LIMIT_USD = round(QUOTE_USD * 1.10, 3)  # the approved amount plus 10 %
BATCH_FACTOR = 0.5  # the batch API charges half the plain price
# Measured on the 200-story sample (Task 7.2): mean tokens per story, used to trim the submission.
EST_TOKENS_IN, EST_TOKENS_OUT = 821, 31.5
STATE_PATH = _ROOT / "data" / "cache" / "label_history_batches.json"


def _load_state(path: Path) -> dict:
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    return {"batches": [], "spent_usd": 0.0, "labelled": 0, "errors": 0}


def _save_state(path: Path, state: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(state), encoding="utf-8")
    tmp.replace(path)


def _est_cost() -> float:
    return L.cost_usd(EST_TOKENS_IN, EST_TOKENS_OUT) * BATCH_FACTOR


def _custom_id(item_id: str) -> str:
    # The API allows only [A-Za-z0-9_-]{1,64}; item ids may hold other characters.
    return hashlib.sha1(item_id.encode("utf-8")).hexdigest()


def _request(store: NewsStore, item_id: str, names: dict) -> dict:
    item = store.get_item(item_id)
    prompt = L.build_prompt(item, linked_of(store, item_id), names)
    return {"custom_id": _custom_id(item_id), "params": {
        "model": L.MODEL, "max_tokens": L.MAX_TOKENS, "thinking": {"type": "disabled"},
        "system": L.SYSTEM_PROMPT, "messages": [{"role": "user", "content": prompt}],
        "output_config": {"format": {"type": "json_schema", "schema": L.LABEL_SCHEMA}}}}


def pending_ids(state: dict) -> set:
    return {i for b in state["batches"] if not b.get("done") for i in b["ids"]}


def submit(store: NewsStore, client, state: dict, state_path: Path, limit: float, chunk: int,
           now: datetime) -> int:
    """Send the unlabelled linked stories that fit under the limit; returns how many were sent."""
    waiting = pending_ids(state)
    rows = store._conn.execute(
        "SELECT i.id FROM items i WHERE i.link_state = 'linked' AND NOT EXISTS "
        "(SELECT 1 FROM labels l WHERE l.item_id = i.id AND l.prompt_version = ?) ORDER BY i.id",
        (L.PROMPT_VERSION,)).fetchall()
    todo = [r[0] for r in rows if r[0] not in waiting]
    room = limit - state["spent_usd"] - len(waiting) * _est_cost()
    todo = todo[:max(0, int(room / _est_cost()))]
    if not todo:
        return 0
    names = names_map()
    for start in range(0, len(todo), chunk):
        ids = todo[start:start + chunk]
        batch = client.messages.batches.create(requests=[_request(store, i, names) for i in ids])
        state["batches"].append({"batch_id": batch.id, "ids": ids, "done": False,
                                 "submitted_at": now.isoformat()})
        _save_state(state_path, state)  # before any waiting: a rerun finds the batch by its id
        log.info("sent batch %s with %d stories", batch.id, len(ids))
    return len(todo)


def collect(store: NewsStore, client, state: dict, state_path: Path, limit: float,
            now: datetime) -> bool:
    """Store the answers of every ended batch. Returns True when no batch is still running."""
    all_ended = True
    for b in state["batches"]:
        if b.get("done"):
            continue
        if client.messages.batches.retrieve(b["batch_id"]).processing_status != "ended":
            all_ended = False
            continue
        by_id = {_custom_id(i): i for i in b["ids"]}
        for res in client.messages.batches.results(b["batch_id"]):
            item_id = by_id.get(res.custom_id)
            if item_id is None or store.has_label(item_id, L.PROMPT_VERSION):
                continue
            if res.result.type != "succeeded":
                state["errors"] += 1  # not stored: a rerun sends it again
                continue
            if state["spent_usd"] >= limit:
                log.warning("real cost reached the limit US$%.2f: remaining answers not stored", limit)
                break
            msg = res.result.message
            tin, tout = msg.usage.input_tokens or 0, msg.usage.output_tokens or 0
            cost = L.cost_usd(tin, tout) * BATCH_FACTOR
            text = next((c.text for c in msg.content if c.type == "text"), None)
            label = L.parse_label(text) if msg.stop_reason == "end_turn" and text else None
            store.add_label(item_id, L.PROMPT_VERSION, L.MODEL,
                            label.__dict__ if label else None, tin, tout, cost, now)
            state["spent_usd"] += cost
            state["labelled" if label else "errors"] += 1
        b["done"] = True
        _save_state(state_path, state)
    return all_ended


def run(store: NewsStore, client, state_path: Path = STATE_PATH, limit: float = LIMIT_USD,
        chunk: int = 50000, poll_s: float = 120, max_wait_s: float = 26 * 3600,
        sleep=time.sleep) -> dict:
    state = _load_state(state_path)
    now = datetime.now(timezone.utc)
    submit(store, client, state, state_path, limit, chunk, now)
    waited = 0.0
    while not collect(store, client, state, state_path, limit, datetime.now(timezone.utc)):
        if waited >= max_wait_s:
            log.warning("batches still running after %.0f h; rerun to collect them", waited / 3600)
            break
        sleep(poll_s)
        waited += poll_s
    log.info("done: %d stories labelled, %d errors, real cost US$%.4f against the quote of US$%.2f "
             "(limit US$%.2f)", state["labelled"], state["errors"], state["spent_usd"],
             QUOTE_USD, limit)
    return state


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    p = argparse.ArgumentParser()
    p.add_argument("mode", choices=["run", "status"])
    p.add_argument("--limit-usd", type=float, default=LIMIT_USD)
    p.add_argument("--chunk", type=int, default=50000)
    p.add_argument("--project-dir", default=str(_ROOT),
                   help="folder holding the real data/ and .env (a worktree has neither)")
    a = p.parse_args()
    root = Path(a.project_dir)
    load_env(root / ".env")
    store = NewsStore(root / "data" / "cache" / "news" / "news.db")
    state_path = root / "data" / "cache" / STATE_PATH.name
    if a.mode == "status":
        s = _load_state(state_path)
        print(f"batches {len(s['batches'])} (open {sum(not b.get('done') for b in s['batches'])}); "
              f"labelled {s['labelled']}, errors {s['errors']}, spent US${s['spent_usd']:.4f} "
              f"of limit US${a.limit_usd}")
        return
    run(store, L.make_client(), state_path=state_path, limit=a.limit_usd, chunk=a.chunk)


if __name__ == "__main__":
    main()
