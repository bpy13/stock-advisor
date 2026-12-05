"""Quote the cost of labelling the whole linked news history (Task 7.2). Reads only; no paid call.

  python scripts/label_history_quote.py [--db PATH]

Writes `data/reports/label-history-quote-<date>.md` under the project folder. Tokens per story
come from the sample's stored labels (per source; the sample mean for a source it missed).
"""

from __future__ import annotations

import argparse
import sqlite3
import sys
from collections import defaultdict
from datetime import date, datetime, timezone
from pathlib import Path

_ROOT = Path(__file__).resolve().parent.parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from stock_advisor.news import label as L  # noqa: E402
from stock_advisor.news.settings import DEFAULT_DB_PATH  # noqa: E402

BATCH_FACTOR = 0.5  # the batch API charges half
# Batch jobs finish within 24 hours by the API's own terms; most finish far sooner (inferred).
BATCH_MAX_HOURS = 24


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", default=str(DEFAULT_DB_PATH))
    ap.add_argument("--out-dir", default=str(_ROOT / "data" / "reports"))
    a = ap.parse_args()
    con = sqlite3.connect(f"file:{a.db}?mode=ro", uri=True)
    year_now = datetime.now(timezone.utc).year

    # One row per linked story: year, source, event group (its own id if it has no event).
    rows = con.execute(
        "SELECT i.id, i.source, substr(i.published_at,1,4), COALESCE(s.event_id, 'item:' || i.id) "
        "FROM items i LEFT JOIN scores s ON s.item_id = i.id WHERE i.link_state = 'linked'"
    ).fetchall()
    # Measured tokens per story from the sample, by source.
    tok = defaultdict(list)
    for src, tin, tout in con.execute(
            "SELECT i.source, l.tokens_in, l.tokens_out FROM labels l JOIN items i ON i.id = l.item_id "
            "WHERE l.status = 'ok' AND l.prompt_version = ?", (L.PROMPT_VERSION,)):
        tok[src].append((tin, tout))
    allv = [t for v in tok.values() for t in v]
    mean = (sum(t[0] for t in allv) / len(allv), sum(t[1] for t in allv) / len(allv))

    def per_story(src: str) -> float:
        v = tok.get(src)
        m = (sum(t[0] for t in v) / len(v), sum(t[1] for t in v) / len(v)) if v else mean
        return L.cost_usd(m[0], m[1])

    def total(sel: list) -> tuple:
        n = len(sel)
        plain = sum(per_story(r[1]) for r in sel)
        return n, plain, plain * BATCH_FACTOR, sum(m for m in [0])

    by_year_src = defaultdict(lambda: defaultdict(int))
    for _id, src, yr, _g in rows:
        by_year_src[yr][src] += 1
    sources = sorted({r[1] for r in rows})
    last8 = [r for r in rows if int(r[2]) > year_now - 8]
    first_of_group = {}
    for r in sorted(rows, key=lambda r: r[0]):
        first_of_group.setdefault(r[3], r)
    groups = list(first_of_group.values())
    groups8 = [r for r in groups if int(r[2]) > year_now - 8]

    cuts = [("All linked stories", rows), (f"Last 8 years only ({year_now - 7} to {year_now})", last8),
            ("One story per event group", groups),
            ("One story per event group, last 8 years", groups8)]
    lines = [f"# Label history quote, {date.today()} (Task 7.2)", "",
             f"Model {L.MODEL}, prompt {L.PROMPT_VERSION}. Nothing paid ran. Tokens per story are "
             f"measured on the 200-story sample ({len(allv)} labels; mean {mean[0]:.0f} in, "
             f"{mean[1]:.1f} out). Prices: US${L.PRICE_IN_PER_MTOK} in and US${L.PRICE_OUT_PER_MTOK} "
             "out per million tokens; the batch API charges half.", "",
             "## Cost", "| Cut | Stories | Plain | Batch (half price) |", "|---|---|---|---|"]
    for name, sel in cuts:
        n, plain, batch, _ = total(sel)
        lines.append(f"| {name} | {n} | US${plain:.2f} | US${batch:.2f} |")
    lines += ["", "The one-story-per-group cut labels one story per event and copies its label to the "
              "other stories of the group (inferred: a group's stories share a type and severity; "
              "not tested). Only recent stories sit in event groups; older ones count as their own group, so this cut saves little on the full history.", "",
              "## Run time (inferred, not measured)",
              f"- Batch: the API returns every result within {BATCH_MAX_HOURS} hours, usually much sooner.",
              "- Plain calls: the sample ran 200 stories one at a time; at that pace the full history "
              "is long (see the rate in the sample report), so the batch job is the practical route.",
              "", "## Linked stories per year and source",
              "| Year | " + " | ".join(sources) + " | Total |",
              "|---|" + "---|" * (len(sources) + 1)]
    for yr in sorted(by_year_src):
        c = by_year_src[yr]
        lines.append(f"| {yr} | " + " | ".join(str(c.get(s, 0)) for s in sources) +
                     f" | {sum(c.values())} |")
    text = "\n".join(lines) + "\n"
    out = Path(a.out_dir) / f"label-history-quote-{date.today()}.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(text, encoding="utf-8")
    print(text)


if __name__ == "__main__":
    main()
