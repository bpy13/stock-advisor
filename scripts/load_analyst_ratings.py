"""Load the analyst upgrade and downgrade history of the US watchlist stocks (round 22).

  python scripts/load_analyst_ratings.py [--out <folder>]

One Yahoo request per stock through yfinance, 0.5 s apart; the first load of 101 stocks took about 15 minutes on a busy PC (2026-12-08).
Adds unseen rows to data/cache/analyst_ratings/ratings.parquet, marks rows the source no
longer returns as gone, and never changes a stored row. A stopped load rerun the same day
resumes after the last stock read. Logs counts without symbols. Funds, indices and holdings
are left out (the list comes from config/watchlist.csv only).
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[1]
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from stock_advisor.bench.analyst_ratings import load, summary, today_str  # noqa: E402
from stock_advisor.watchlist import load_watchlist  # noqa: E402

log = logging.getLogger("load_analyst_ratings")
OUT_DIR = _ROOT / "data" / "cache" / "analyst_ratings"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--out", type=Path, default=OUT_DIR,
                    help="store folder; a worker checkout passes the main checkout's data/cache/analyst_ratings")
    args = ap.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    symbols = [i.symbol for i in load_watchlist(include_holdings=False) if i.market == "US" and i.kind == "stock"]
    result = load(symbols, args.out, today_str())
    log.info("asked %d stocks: %d answered, %d gave no answer, %d already read today; "
             "%d rows added, %d rows marked gone",
             len(symbols), len(result.loaded), len(result.no_answer), result.skipped_done,
             result.added, result.marked_gone)
    log.info("summary: %s", json.dumps(summary(result.store)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
