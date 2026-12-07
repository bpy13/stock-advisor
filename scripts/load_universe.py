"""Daily bars of every S&P 500 member since 2016-01-04, guarded (round 11, Task 1.2).

Reads the membership spells of `<root>/data/cache/index_changes/members.parquet`, asks the
Alpaca adapter's inner daily call (adjusted for splits and dividends, like the bench's bars; the
watchlist filter of its `fetch` is left as it is) for each symbol not yet answered, then runs
the guard of `stock_advisor.bench.universe` and writes everything to `<root>/data/cache/universe/`.
Prints a JSON report (counts, suspect reasons, the share of member-sessions lost to suspect
symbols per year) and writes it there as `report.json`. Nothing goes to the price store.
Errors are recorded by type and HTTP status only, never their message (no setting values).

Run: python scripts/load_universe.py [--root CHECKOUT] [--settings-from CHECKOUT]
                                    [--no-download] [--until YYYY-MM-DD]
`--no-download` rebuilds the guard from the stored downloads only (round 12 Task 1.1); a symbol
never asked then counts as "no bars". `--until` builds the in-sample universe: no bar and no
session from that date on is read, so the suspect flag and the gap check cannot use later bars
(the bench's hold-out starts 2024-12-01). The stored files then hold that universe.
`--settings-from` loads that checkout's `.env` into the process (the adapter then reads its
keys as the nightly price refresh does); nothing from it is printed or written.
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import date
from pathlib import Path

import pandas as pd

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))

from stock_advisor import calendars  # noqa: E402
from stock_advisor.bench import universe as uv  # noqa: E402


def ask_alpaca(symbol: str) -> pd.DataFrame:
    from stock_advisor.price_sources import alpaca
    return alpaca._daily(symbol, "all", uv.START, None)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--root", type=Path, default=REPO, help="checkout whose data/ is read and written")
    ap.add_argument("--settings-from", type=Path, default=None)
    ap.add_argument("--no-download", action="store_true", help="ask the source nothing")
    ap.add_argument("--until", default=None, help="first date not read (in-sample universe)")
    args = ap.parse_args(argv)
    if args.settings_from:
        from stock_advisor.news.settings import load_env
        load_env(args.settings_from / ".env")
    store = args.root / "data" / "cache" / "universe"
    spells = pd.read_parquet(args.root / "data" / "cache" / "index_changes" / "members.parquet")
    symbols = sorted(spells["symbol"].unique())
    print(f"symbols in the member spells: {len(symbols)}", flush=True)
    counts = "no download" if args.no_download else uv.download(
        symbols, ask_alpaca, store, log=lambda m: print(m, flush=True))
    print(f"this run: {counts}", flush=True)

    served = uv.read_served(store)
    end = max((b.index.max() for b in served.values()), default=pd.Timestamp(uv.START))
    sessions = calendars.sessions("US", uv.START, end)
    if args.until:
        sessions = sessions[sessions < pd.Timestamp(args.until)]  # later bars find no session: dropped
    kept, rows = uv.guard(spells, served, sessions)
    kept.to_parquet(store / "bars.parquet", index=False)
    rows.to_csv(store / "symbols.csv", index=False)
    lost = uv.lost_by_year(spells, rows, sessions)
    status = uv.read_status(store)
    report = {
        "run_on": date.today().isoformat(), "symbols_asked": len(symbols), "this_run": counts,
        "until": args.until,
        "outcomes": status.drop_duplicates("symbol", keep="last")["outcome"].value_counts().to_dict(),
        "data_end": str(sessions[-1].date()), "kept_symbols": int((~rows["suspect"]).sum()),
        "kept_bars": len(kept), "suspect": int(rows["suspect"].sum()),
        "suspect_reasons": rows.loc[rows["suspect"], "reason"]
        .str.replace(r"gap of \d+ sessions", "gap over 30 sessions", regex=True).value_counts().to_dict(),
        "suspect_symbols": rows.loc[rows["suspect"], ["symbol", "reason", "first_bar", "last_bar"]]
        .to_dict("records"),
        "lost_by_year": lost.to_dict("records"),
    }
    text = json.dumps(report, indent=1, default=str)
    (store / "report.json").write_text(text, encoding="utf-8")
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
