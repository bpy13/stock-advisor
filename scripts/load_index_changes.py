"""Read the S&P 500 change list from its two public sources and store it.

    conda run -n stock_advisor python scripts/load_index_changes.py

Writes `data/cache/index_changes/sp500_changes.csv` and prints the counts the board file needs.
Three requests in all, one a second (see `stock_advisor/bench/index_changes.py`).
"""

from __future__ import annotations

import json
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from stock_advisor.bench import index_changes as ic  # noqa: E402
from stock_advisor.news.sources import PoliteSession  # noqa: E402
from stock_advisor.watchlist import load_watchlist  # noqa: E402


def main() -> None:
    today = date.today()
    session = PoliteSession()
    html, revid = ic.fetch_wikipedia(session)
    wiki, wiki_bad = ic.parse_wikipedia_changes(html, revid, today)
    csv_text, commit = ic.fetch_member_lists(session)
    members, members_bad = ic.changes_from_member_lists(csv_text, commit, today)
    changes = ic.combine(wiki, members)
    path = ic.save(changes)
    watchlist = [w.symbol for w in load_watchlist(include_holdings=False)]
    report = ic.summary(changes, watchlist)
    report.update({
        "wikipedia_revision": revid, "wikipedia_rows": len(wiki), "wikipedia_bad_dates": wiki_bad,
        "members_commit": commit, "members_rows_2001_2006": len(members),
        "members_rows_kept": int((changes["source"] == ic.MEMBERS_SOURCE).sum()),
        "members_bad_dates": members_bad, "stored": str(path),
    })
    print(json.dumps(report, indent=1))


if __name__ == "__main__":
    main()
