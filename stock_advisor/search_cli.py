"""Triggered web search (Task 3.6): the month's cost against the ceiling, and a one-off run.

    python -m stock_advisor.search_cli status
    python -m stock_advisor.search_cli run [--hours 2] [--limit 1]

`run` searches the triggers of the last `--hours` that were not searched yet (the watcher does
the same after each slow poll); it is paid and stops at the monthly ceiling.
"""

from __future__ import annotations

import argparse
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Optional, Sequence

from stock_advisor.news import search
from stock_advisor.news.settings import DEFAULT_DB_PATH
from stock_advisor.news.store import NewsStore


def main(argv: Optional[Sequence[str]] = None, out=print, client=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("command", choices=["status", "run"])
    parser.add_argument("--db", type=Path, default=DEFAULT_DB_PATH, help="news store")
    parser.add_argument("--hours", type=float, default=search.LOOKBACK.total_seconds() / 3600,
                        help="run: triggers stored this far back (default: %(default)s)")
    parser.add_argument("--limit", type=int, default=search.MAX_PER_RUN,
                        help="run: at most this many paid calls (default: %(default)s)")
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    now = datetime.now(timezone.utc)
    with NewsStore(args.db) as store:
        if args.command == "run":
            from stock_advisor.news.candidates import _default_watchlist
            from stock_advisor.news.label import names_map

            done = search.search_triggers(
                store, client or search.make_client(), names_map(), _default_watchlist(),
                now - timedelta(hours=args.hours), limit=args.limit)
            out(f"searched {done.calls} triggers: {done.claims} claims, {done.errors} errors, "
                f"US${done.cost_usd:.4f}" + (" (stopped at the ceiling)"
                                             if done.stopped_at_ceiling else ""))
        month = search.month_of(now)
        cost, calls, searches = store.search_month(month)
    ceiling = search.monthly_ceiling_usd()
    out(f"web search {month}: US${cost:.4f} of the US${ceiling:.2f} ceiling "
        f"({calls} calls, {searches} searches)"
        + ("; stopped until next month" if cost >= ceiling else ""))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
