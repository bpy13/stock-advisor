"""Read today's stock-loan rates for the watchlist from Futu OpenD into the rate store.

  python scripts/load_borrow_rates.py

The 22:00 recorder (scripts/record_minutes.py) runs the same read every night; this script is
for a read by hand. On by default; FUTU_BORROW_RATES=0 in .env switches it off. It checks that
OpenD's port answers first. A refused read (not logged in, no margin account) is reported, not
raised, and ends that market only; a market whose every stock comes back not shortable (likely
the wrong account) is reported and nothing is stored for it. Rows carry today's date. It calls Futu's get_margin_ratio only; it never unlocks trading or places an order.
Rows (one per stock and day) go to data/cache/borrow_rates/rates.parquet, which the long-short
gate reads (stock_advisor/bench/borrow_rates.py).
"""

from __future__ import annotations

import logging
import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parent.parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from stock_advisor.bench import borrow_rates  # noqa: E402


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    borrow_rates.read_today()
    return 0


if __name__ == "__main__":
    sys.exit(main())
