"""Load reported quarterly diluted EPS and revenue, dated by first filing, for US watchlist stocks.

  python scripts/load_fundamentals.py

One SEC company-facts request per stock (about 100, at the EDGAR adapter's 0.15 s gap), kept
gzipped in data/cache/fundamentals/facts/ so a rerun makes no request (delete a file to refetch).
Writes data/cache/fundamentals/quarters.parquet, plus book.parquet (every filed version of
shareholders' equity and the share count), and logs counts without symbols.
Needs SEC_CONTACT_EMAIL in .env (the SEC's fair-access rule).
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

from stock_advisor.bench.fundamentals import fetch_facts, load, summary  # noqa: E402
from stock_advisor.news.settings import sec_contact_email  # noqa: E402
from stock_advisor.news.sources import PoliteSession  # noqa: E402
from stock_advisor.news.sources.edgar import EdgarSource  # noqa: E402
from stock_advisor.watchlist import load_watchlist  # noqa: E402

log = logging.getLogger("load_fundamentals")
OUT_DIR = _ROOT / "data" / "cache" / "fundamentals"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    email = sec_contact_email()
    if not email:
        log.error("SEC_CONTACT_EMAIL is not set; the SEC requires a contact in the User-Agent")
        return 2
    http = PoliteSession(user_agent=f"stock_advisor {email}", min_delay=0.15)
    # Funds (kind index_fund) are left out here; held funds have no EPS and count as skipped.
    symbols = [i.symbol for i in load_watchlist() if i.market == "US" and i.kind in ("stock", "holding")]
    allow = EdgarSource(tickers=symbols, email=email, session=http).allowlist()
    cik_by_symbol = {t: cik for cik, tickers in allow.items() for t in tickers}
    facts_dir = OUT_DIR / "facts"
    result = load(symbols, cik_by_symbol, lambda cik: fetch_facts(http, cik, facts_dir))
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    result.quarters.to_parquet(OUT_DIR / "quarters.parquet", index=False)
    result.book.to_parquet(OUT_DIR / "book.parquet", index=False)
    log.info("book: %d stocks, %d rows", result.book["symbol"].nunique(), len(result.book))
    log.info("summary: %s", json.dumps(summary(result)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
