"""Label a 200-story sample with Claude Haiku and report the measured cost (Task 5.5).

  python scripts/label_sample.py estimate            # prints the estimate; no API call
  python scripts/label_sample.py run [--seed 42]     # labels 200 stories (a real, paid call)
  python scripts/label_sample.py report              # writes the report from stored labels

The sample holds 100 linked stories from the last 30 days and 100 from earlier, each half spread
over the sources (round robin, fixed seed). Labels go through `news/label.py`, so the monthly
ceiling and the "already labelled" skip apply. The report lands in `data/reports/` and, without
the holdings, in `docs/study-results/label-sample.md`.
"""

from __future__ import annotations

import argparse
import json
import random
import sys
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

_ROOT = Path(__file__).resolve().parent.parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from stock_advisor.news import label as L  # noqa: E402
from stock_advisor.news.link import ALIASES_PATH, read_aliases  # noqa: E402
from stock_advisor.news.store import NewsStore, _to_text  # noqa: E402

EACH = 100
# Tokens of the fixed system prompt and the JSON answer, used only for the pre-run estimate.
CHARS_PER_TOKEN = 4
ANSWER_TOKENS = 30


def names_map() -> dict:
    names: dict = {}
    for a in read_aliases(ALIASES_PATH):
        if a.kind in ("name", "driver") and a.target not in names:
            names[a.target] = a.alias
    return names


def linked_of(store: NewsStore, item_id: str) -> list:
    row = store._conn.execute(
        "SELECT symbols, drivers FROM items WHERE id = ?", (item_id,)).fetchone()
    return json.loads(row[0] or "[]") + json.loads(row[1] or "[]")


def _spread(rows: list, n: int, rng: random.Random) -> list:
    """n rows spread over the sources: round robin over shuffled per-source lists."""
    by_source = defaultdict(list)
    for r in rows:
        by_source[r[1]].append(r)
    for lst in by_source.values():
        rng.shuffle(lst)
    sources = sorted(by_source)
    picked = []
    while len(picked) < n and any(by_source.values()):
        for s in sources:
            if by_source[s] and len(picked) < n:
                picked.append(by_source[s].pop())
    return picked


def pick_sample(store: NewsStore, seed: int, now: datetime) -> list:
    """200 (id, source, recent) tuples; the same seed and data give the same sample."""
    cut = _to_text(now - timedelta(days=30))
    rng = random.Random(seed)
    out = []
    for recent in (True, False):
        op = ">=" if recent else "<"
        rows = [tuple(r) for r in store._conn.execute(
            f"SELECT id, source FROM items WHERE link_state = 'linked' AND published_at {op} ? "
            "ORDER BY id", (cut,))]
        out += [(r[0], r[1], recent) for r in _spread(rows, EACH, rng)]
    return out


def mean_prompt_chars(store: NewsStore, sample: list, names: dict) -> float:
    total = 0
    for item_id, _s, _r in sample:
        item = store.get_item(item_id)
        total += len(L.build_prompt(item, linked_of(store, item_id), names))
    return total / len(sample)


def estimate(store: NewsStore, sample: list, names: dict) -> float:
    chars = mean_prompt_chars(store, sample, names)
    tok_in = chars / CHARS_PER_TOKEN + len(L.SYSTEM_PROMPT) / CHARS_PER_TOKEN + 150  # schema
    cost = L.cost_usd(int(tok_in), ANSWER_TOKENS) * len(sample)
    print(f"mean prompt {chars:.0f} chars; ~{tok_in:.0f} tokens in, {ANSWER_TOKENS} out per story; "
          f"estimate for {len(sample)} stories: US${cost:.4f}")
    return cost


def sample_rows(store: NewsStore, sample: list) -> list:
    out = []
    for item_id, source, recent in sample:
        lab = store.get_label(item_id, L.PROMPT_VERSION)
        item = store.get_item(item_id)
        if lab:
            out.append((item, source, recent, lab))
    return out


def write_report(store: NewsStore, sample: list, now: datetime) -> str:
    rows = sample_rows(store, sample)
    ok = [r for r in rows if r[3]["status"] == "ok"]
    n = len(rows)
    cost = sum(r[3]["cost_usd"] for r in rows)
    tin = sum(r[3]["tokens_in"] for r in rows)
    tout = sum(r[3]["tokens_out"] for r in rows)
    per = cost / n if n else 0.0
    # Scale per source: each source's mean cost times its linked stories.
    src_cost = defaultdict(list)
    for _i, s, _r, lab in rows:
        src_cost[s].append(lab["cost_usd"])
    counts = {r[0]: r[1] for r in store._conn.execute(
        "SELECT source, COUNT(*) FROM items WHERE link_state='linked' GROUP BY source")}
    cut = _to_text(now - timedelta(days=30))
    recent_counts = {r[0]: r[1] for r in store._conn.execute(
        "SELECT source, COUNT(*) FROM items WHERE link_state='linked' AND published_at >= ? "
        "GROUP BY source", (cut,))}

    def scaled(cs: dict) -> float:
        fallback = per
        return sum(c * (sum(src_cost[s]) / len(src_cost[s]) if src_cost.get(s) else fallback)
                   for s, c in cs.items())

    month = scaled(recent_counts)
    history = scaled(counts)
    not_relevant = sum(1 for r in ok if not r[3]["relevant"])
    lines = [f"# Label sample, {now.date()} (Task 5.5)", "",
             f"Model {L.MODEL}, prompt {L.PROMPT_VERSION}. {n} stories labelled "
             f"({len(ok)} ok, {n - len(ok)} error).", "", "## Cost (measured)",
             f"- Real cost: US${cost:.4f}; tokens in {tin}, out {tout}.",
             f"- Cost per story: US${per:.6f}.",
             f"- Live labelling for a month at the last 30 days' rate "
             f"({sum(recent_counts.values())} linked stories): US${month:.2f} "
             f"(inferred: that rate and this sample's per-source cost).",
             f"- Whole linked history ({sum(counts.values())} stories): US${history:.2f} plain, "
             f"US${history / 2:.2f} as a batch job (batch is half price).",
             "", "## Labels"]
    for field in ("relevant", "event_type", "novelty", "severity"):
        c = Counter(str(r[3][field]) for r in ok)
        lines.append(f"- {field}: " + ", ".join(f"{k} {v}" for k, v in sorted(c.items())))
    lines += [f"- Called not relevant: {not_relevant} of {len(ok)}.", "",
              "## Sources in the sample",
              ", ".join(f"{k} {v}" for k, v in sorted(Counter(r[1] for r in rows).items())), "",
              "## 40 stories to read",
              "| source | when | title | linked | relevant | type | novelty | sev |",
              "|---|---|---|---|---|---|---|---|"]
    rng = random.Random(7)
    for item, source, _recent, lab in rng.sample(ok, min(40, len(ok))):
        title = item.title.replace("|", "/")[:110]
        lines.append(f"| {source} | {item.published_at.date()} | {title} | "
                     f"{', '.join(linked_of(store, item.id))} | "
                     f"{'yes' if lab['relevant'] else 'no'} | {lab['event_type']} | "
                     f"{lab['novelty']} | {lab['severity']} |")
    text = "\n".join(lines) + "\n"
    out = _ROOT / "data" / "reports" / f"label-sample-{date.today()}.md"
    out.write_text(text, encoding="utf-8")
    docs = _ROOT / "docs" / "study-results"
    docs.mkdir(parents=True, exist_ok=True)
    (docs / "label-sample.md").write_text(text, encoding="utf-8")
    print(text[:1500])
    return text


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("mode", choices=["estimate", "run", "report"])
    p.add_argument("--seed", type=int, default=42)
    a = p.parse_args()
    now = datetime.now(timezone.utc)
    store = NewsStore()
    names = names_map()
    sample = pick_sample(store, a.seed, now)
    print(f"sample: {len(sample)} stories; sources {dict(Counter(s[1] for s in sample))}")
    if a.mode == "estimate":
        estimate(store, sample, names)
    elif a.mode == "run":
        items = [store.get_item(i) for i, _s, _r in sample]
        run = L.label_items(store, items, names, linked=lambda it: linked_of(store, it.id))
        print(run)
        write_report(store, sample, now)
    else:
        write_report(store, sample, now)


if __name__ == "__main__":
    main()
