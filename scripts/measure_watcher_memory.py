"""Measure the news watcher's memory, cycle by cycle, on a copy of the news store.

    python scripts/measure_watcher_memory.py --cycles 40                  # copy the live store, run
    python scripts/measure_watcher_memory.py --cycles 40 --trace          # plus tracemalloc and object counts
    python scripts/measure_watcher_memory.py --db C:/tmp/news.db --cycles 10 --interval 30

It runs the real watcher (`news_cli --watch --no-alerts`) in this process for --cycles fast
cycles, on a copy of the store, so the live store is only read. After each step of a cycle
(collect, process, analysis of new severe events) and after each whole cycle it writes one JSON
line with this process's private memory (MB) to --out. With --trace it also records the top
growth by source line since the previous cycle (`tracemalloc`) and the commonest object types;
tracing slows the run and adds its own memory.

--no-alerts means no Telegram, no Claude labels and no paid web search. No live news source is
polled: each source is replaced by a replay of the stories it stored in the copy's last
--replay-hours, fed back --per-cycle at a time as new stories (new ids, published now), then empty
answers. The slow group still runs on its side thread, as in the live watcher. A temp copy made by
the script is deleted at the end. BLAS/OpenMP threads default to 4, as
`scripts/run_watcher.ps1` sets them (Task R29); pass --threads 20 to see the old default.

Heavy: the analysis child loads about 2.5 GB. Run it through the job queue on a PC with memory
free (round 26, Task 1.1). Written for round 26 Task 1.2, which reruns it after its change.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
import tempfile
import time
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]


class ReplaySource:
    """Stands in for a live source: answers `fetch_recent` with recorded stories, `per_cycle` at a
    time, as new ones (a fresh url so the id is new, published at `clock()`); empty when used up."""

    def __init__(self, name: str, items: list, per_cycle: int, clock=lambda: datetime.now(timezone.utc)):
        self.name, self._items, self._per_cycle, self._clock = name, list(items), per_cycle, clock
        self._next = 0

    def fetch_recent(self) -> list:
        batch = self._items[self._next:self._next + self._per_cycle]
        self._next += len(batch)
        now = self._clock()
        return [replace(item, id="", published_at=now,
                        url=f"{item.url or 'replay:' + item.title}#replay-{self._next - len(batch) + k}")
                for k, item in enumerate(batch)]


def replay_sources(db: Path, hours: float, per_cycle: int):
    """WatchSources of ReplaySource, one per source the copy stored stories from in its last `hours`;
    the live groups decide which replay runs fast and which on the slow side thread."""
    from stock_advisor.news import analysis as A
    from stock_advisor.news.store import NewsStore, _from_text

    with NewsStore(db) as store:
        names = list(store.counts_by_source())
        newest = store._conn.execute("SELECT MAX(fetched_at) FROM items").fetchone()[0]
        since = (_from_text(newest) if newest else datetime.now(timezone.utc)) - timedelta(hours=hours)
        by_source: dict = {}
        for item, _ in store.items_fetched_since(since, names):
            by_source.setdefault(item.source, []).append(item)
    slow = {"guardian", "nyt", "gdelt"}  # the live slow group (build_watch_sources); CISA rides in rss
    groups = A.WatchSources()
    for name, items in sorted(by_source.items()):
        (groups.slow if name in slow else groups.fast).append(ReplaySource(name, items, per_cycle))
    return groups


def parse_args(argv=None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--cycles", type=int, default=40, help="fast cycles to run (default: %(default)s)")
    parser.add_argument("--interval", type=float, default=60.0,
                        help="seconds between cycle starts (default: %(default)s, the live value)")
    parser.add_argument("--db", type=Path, default=None,
                        help="store copy to run on (default: a fresh copy of the live store in a temp folder)")
    parser.add_argument("--replay-hours", type=float, default=72.0,
                        help="replay the stories the copy stored in its last N hours (default: %(default)s)")
    parser.add_argument("--per-cycle", type=int, default=20,
                        help="replayed stories per source per cycle (default: %(default)s)")
    parser.add_argument("--out", type=Path, default=REPO / "data/cache/news/watcher_memory.jsonl",
                        help="JSON lines output (default: %(default)s)")
    parser.add_argument("--threads", type=int, default=4, help="BLAS/OpenMP threads (default: %(default)s)")
    parser.add_argument("--trace", action="store_true", help="add tracemalloc growth and object counts")
    return parser.parse_args(argv)


def copy_live_store(dest_dir: Path) -> Path:
    """A consistent copy of the live store through SQLite's backup API; the live file is opened read-only."""
    import sqlite3

    from stock_advisor.news.settings import DEFAULT_DB_PATH

    dest = dest_dir / "news.db"
    src = sqlite3.connect(f"file:{Path(DEFAULT_DB_PATH).resolve().as_posix()}?mode=ro", uri=True)
    dst = sqlite3.connect(dest)
    try:
        src.backup(dst)
    finally:
        dst.close()
        src.close()
    return dest


def main(argv=None) -> int:
    args = parse_args(argv)
    for name in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS"):
        os.environ[name] = str(args.threads)  # before numpy or torch is imported
    sys.path.insert(0, str(REPO))

    from stock_advisor.news.settings import DEFAULT_DB_PATH

    temp_dir = None if args.db else Path(tempfile.mkdtemp(prefix="watcher_memory_"))
    try:
        db = args.db or copy_live_store(temp_dir)
        if db.resolve() == Path(DEFAULT_DB_PATH).resolve():
            sys.exit("refusing to run on the live store; pass a copy with --db or leave --db out")
        return _run(args, db)
    finally:
        if temp_dir is not None:
            shutil.rmtree(temp_dir, ignore_errors=True)


def _run(args, db: Path) -> int:
    import gc
    import tracemalloc
    from collections import Counter

    from stock_advisor import memory_guard, news_cli
    from stock_advisor.news import analysis as A

    sources = replay_sources(db, args.replay_hours, args.per_cycle)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    out = args.out.open("a", encoding="utf-8")
    state = {"cycle": 0, "started": time.monotonic(), "snapshot": None}

    def record(step: str, **extra) -> None:
        mb = (memory_guard.private_bytes() or 0) / 2**20
        line = {"cycle": state["cycle"], "step": step, "private_mb": round(mb, 1),
                "seconds": round(time.monotonic() - state["started"], 1), **extra}
        out.write(json.dumps(line) + "\n")
        out.flush()
        print(f"cycle {line['cycle']:>3} {step:<10} {line['private_mb']:>8.1f} MB")

    def after(step: str, fn):
        def wrapped(*a, **k):
            try:
                return fn(*a, **k)
            finally:
                record(step)
        return wrapped

    # `watch` and `_cycle` look these names up at call time, so wrapping them here is enough.
    A.collect_group = after("collect", A.collect_group)
    news_cli.process = after("process", news_cli.process)
    A.NewsAnalyzer.analyze_in_child = after("analysis", A.NewsAnalyzer.analyze_in_child)
    inner_cycle = news_cli._cycle

    def cycle(*a, **k):
        state["cycle"] += 1
        try:
            return inner_cycle(*a, **k)
        finally:
            extra = {}
            if args.trace:
                snap = tracemalloc.take_snapshot()
                if state["snapshot"] is not None:
                    extra["top_growth"] = [
                        f"{s.traceback[0].filename}:{s.traceback[0].lineno} {s.size_diff / 2**10:+.0f} KB"
                        for s in snap.compare_to(state["snapshot"], "lineno")[:5]]
                state["snapshot"] = snap
                extra["top_types"] = Counter(type(o).__name__ for o in gc.get_objects()).most_common(5)
            record("cycle", **extra)

    news_cli._cycle = cycle
    if args.trace:
        tracemalloc.start()
    record("start", db=str(db), threads=args.threads,
           replay={s.name: len(s._items) for s in sources.fast + sources.slow})
    try:
        return news_cli.main(["--watch", "--no-alerts", "--db", str(db)], sources=sources,
                             max_cycles=args.cycles, fast_interval=args.interval)
    finally:
        out.close()


if __name__ == "__main__":
    sys.exit(main())
