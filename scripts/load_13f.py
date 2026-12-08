"""Load what large funds held of each US watchlist stock per quarter, from the SEC's 13F data sets.

  python scripts/load_13f.py [--out DIR] [--env-file PATH] [--map-only] [--limit N]

Steps, each resumable (status.json in the output folder says where it is):
1. CUSIP to ticker match from the SEC's fails-to-deliver files (one a quarter since 2013, about
   1 MB each); each file's rows go to ftd/<name>.parquet and the zip is deleted.
2. Each 13F data set (about 54 zips of 36 to 100 MB, one at a time): parsed into
   sets/<name>.reports.parquet and .holdings.parquet, then the zip is deleted. Stored sets are skipped.
   A set missing a needed file is skipped and named in status.json "sets_failed"; a rerun tries it again.
   CUSIPs matched after the stored sets were parsed are named in "missing_cusips": delete sets/ to reload.
3. quarters.parquet: one row per stock, quarter and date its numbers changed
   (`holdings_13f.quarter_versions`).
Needs SEC_CONTACT_EMAIL (the SEC's fair-access rule) from .env or --env-file. Logs counts, no holdings.
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
from datetime import datetime
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[1]
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

import pandas as pd  # noqa: E402

from stock_advisor.bench import holdings_13f as h  # noqa: E402
from stock_advisor.news.settings import load_env, sec_contact_email  # noqa: E402
from stock_advisor.news.sources import PoliteSession  # noqa: E402
from stock_advisor.watchlist import load_watchlist  # noqa: E402

log = logging.getLogger("load_13f")


def us_stocks() -> list[str]:
    # The watchlist file only: holdings are never read here. Funds and indices are left out.
    return [i.symbol for i in load_watchlist(include_holdings=False) if i.market == "US" and i.kind == "stock"]


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--out", type=Path, default=_ROOT / "data" / "cache" / "holdings_13f")
    ap.add_argument("--env-file", type=Path, help=".env to read SEC_CONTACT_EMAIL from (a snapshot has none)")
    ap.add_argument("--map-only", action="store_true", help="stop after the CUSIP match")
    ap.add_argument("--limit", type=int, help="load at most N data sets this run")
    args = ap.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    if args.env_file:
        load_env(args.env_file)
    email = sec_contact_email()
    if not email:
        log.error("SEC_CONTACT_EMAIL is not set; the SEC requires a contact in the User-Agent")
        return 2
    http = PoliteSession(user_agent=f"stock_advisor {email}", min_delay=0.15, timeout=300)

    def download(url: str, path: Path) -> None:
        response = http.get(url, stream=True)
        part = path.with_suffix(".part")
        with part.open("wb") as out:
            for block in response.iter_content(1 << 20):
                out.write(block)
        part.replace(path)

    out = args.out
    status_path = out / "status.json"
    status = json.loads(status_path.read_text(encoding="utf-8")) if status_path.exists() else {}

    def save(**changes) -> None:
        status.update(changes, updated=datetime.now().isoformat(timespec="seconds"))
        out.mkdir(parents=True, exist_ok=True)
        status_path.write_text(json.dumps(status, indent=2), encoding="utf-8")

    # 1. CUSIP match
    ftd_dir = out / "ftd"
    ftd_dir.mkdir(parents=True, exist_ok=True)
    for url in h.ftd_links(http.get(h.FTD_PAGE).text):
        name = h.stem(url)
        if (ftd_dir / f"{name}.parquet").exists():
            continue
        zip_path = ftd_dir / f"{name}.zip"
        download(url, zip_path)
        seen = datetime.strptime(name[-7:-1], "%Y%m").date()
        h.read_ftd(zip_path, seen).to_parquet(ftd_dir / f"{name}.parquet", index=False)
        zip_path.unlink()
    cusips = h.cusip_map(pd.read_parquet(p) for p in sorted(ftd_dir.glob("*.parquet")))
    symbols = us_stocks()
    match = h.assign_cusips(cusips, symbols)
    cusips.to_parquet(out / "cusips.parquet", index=False)
    save(step="cusip match", us_stocks=len(symbols), matched=len(symbols) - len(match.unmatched),
         unmatched=match.unmatched, cusips=len(match.cusip_symbol),
         dropped_old_companies=[list(x) for x in match.dropped], added_classes=[list(x) for x in match.classes])
    log.info("CUSIP match: %d of %d US stocks, %d CUSIPs; unmatched %s; old companies dropped %s; classes added %s",
             status["matched"], len(symbols), len(match.cusip_symbol), match.unmatched, match.dropped, match.classes)
    if args.map_only:
        return 0

    # 2. Data sets, one at a time
    links = h.dataset_links(http.get(h.DATASET_PAGE).text)
    todo = links if args.limit is None else links[:args.limit]
    for url in todo:
        result = h.load_sets([url], out, download, match.cusip_symbol)
        failed = {**status.get("sets_failed", {}), **result["failed"]}
        for name in result["loaded"]:
            failed.pop(name, None)
        save(step="data sets", sets_on_page=len(links), sets_failed=failed,
             sets_stored=len(list((out / "sets").glob("*.reports.parquet"))),
             largest_zip_bytes=max(status.get("largest_zip_bytes", 0), result["largest_zip_bytes"]),
             missing_cusips=result["missing_cusips"])

    # 3. The per-stock table
    reports, holdings = h.read_sets(out)
    versions = h.quarter_versions(reports, holdings)
    versions.to_parquet(out / "quarters.parquet", index=False)
    final = versions.drop_duplicates(["symbol", "period"], keep="last")
    save(step="done", rows=len(versions), stock_quarters=len(final),
         stocks_with_rows=int(final.symbol.nunique()),
         first_period=str(final.period.min().date()), last_period=str(final.period.max().date()),
         median_funds_last_period=float(final[final.period == final.period.max()].funds.median()))
    log.info("done: %s", json.dumps(status))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
