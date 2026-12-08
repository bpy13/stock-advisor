"""Read today's stock-loan rates for the watchlist from Futu OpenD into the rate store.

  python scripts/load_borrow_rates.py

Off by default: it reads nothing unless FUTU_BORROW_RATES=1 is in .env (Brian's switch, once
OpenD is logged in with the moomoo margin account). It calls Futu's get_margin_ratio only;
it never unlocks trading or places an order. Rows go to data/cache/borrow_rates/rates.parquet,
which the long-short gate reads (stock_advisor/bench/borrow_rates.py).
"""

from __future__ import annotations

import logging
import sys
from datetime import date
from pathlib import Path

_ROOT = Path(__file__).resolve().parent.parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from stock_advisor.bench import borrow_rates  # noqa: E402
from stock_advisor.watchlist import load_watchlist  # noqa: E402


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    symbols = [i.symbol for i in load_watchlist() if i.kind in ("stock", "index_fund", "holding")]
    try:
        rows = borrow_rates.fetch(symbols, date.today())
    except borrow_rates.ReaderOff as exc:
        print(f"Nothing read: {exc}.")
        return 0
    store = borrow_rates.write_store(rows)
    print(f"Read {len(rows)} rates for {len(symbols)} watchlist stocks "
          f"({int(rows['rate'].notna().sum())} with a rate, {int((~rows['shortable'].astype(bool)).sum())} "
          f"not shortable); the store holds {len(store)} rows: {borrow_rates.STORE_PATH}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
