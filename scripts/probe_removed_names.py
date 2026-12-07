"""Can Alpaca and Yahoo price US stocks that left the S&P 500 (round 10, Task 1.2).

Reads Wikipedia's "Historical components of the S&P 500" change table once (the project's
`PoliteSession`: descriptive User-Agent, one request), keeps removals dated 2016 to 2024, and
picks 10 per period (2016-2018, 2019-2021, 2022-2024) with a fixed seed. For each picked name
it asks the Alpaca adapter's inner `_daily` (its `fetch` serves watchlist symbols only) and the
Yahoo adapter's `fetch` for daily bars from 2016-01-04, and records: bars returned or not, the
first and last bar date, and whether the bars reach the removal date (the last bar at most 10
sessions before it). The removal date stands in for the delisting date: the page gives no
delisting date, and a takeover or failure usually delists within days of the removal.

Read-only: nothing is written to the price store. The output holds names, dates and counts;
an error is recorded by its type and HTTP status only, never its message (no setting values).
The names are index history, not holdings.

Run: python scripts/probe_removed_names.py --out DIR [--settings-from CHECKOUT]
`--settings-from` loads that checkout's `.env` into the process (the adapter then reads its
keys as the nightly price refresh does); nothing from it is printed or written.
"""
from __future__ import annotations

import argparse
import json
import random
import sys
from datetime import date, datetime
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from stock_advisor import calendars  # noqa: E402

PAGE_URL = "https://en.wikipedia.org/wiki/Historical_components_of_the_S%26P_500"
START = "2016-01-04"  # Alpaca's daily history starts here
SEED = 20261207
PER_PERIOD = 10
PERIODS = [(2016, 2018), (2019, 2021), (2022, 2024)]
NEAR_SESSIONS = 10


def period_of(day: date) -> str | None:
    for lo, hi in PERIODS:
        if lo <= day.year <= hi:
            return f"{lo}-{hi}"
    return None


def parse_removals(html: str) -> list[dict]:
    """Rows of the first change table that remove a ticker: date, ticker, name, reason.

    The table has two header rows, then 7 cells a row (date, added ticker and name, removed
    ticker and name, reason, refs); a few rows lack the refs cell. Unparsable dates are skipped.
    """
    from bs4 import BeautifulSoup

    table = BeautifulSoup(html, "html.parser").select_one("table.wikitable")
    if table is None:
        raise ValueError("no change table on the page")
    out = []
    for tr in table.find_all("tr")[2:]:
        cells = [c.get_text(" ", strip=True) for c in tr.find_all(["th", "td"])]
        if len(cells) < 6:
            continue
        try:
            day = datetime.strptime(cells[0], "%B %d, %Y").date()
        except ValueError:
            continue
        if cells[3]:
            out.append({"removed": day.isoformat(), "ticker": cells[3], "name": cells[4],
                        "reason": cells[5]})
    return out


def pick(removals: list[dict], seed: int = SEED, per_period: int = PER_PERIOD) -> list[dict]:
    """`per_period` removals from each period, drawn with a fixed seed from a sorted list."""
    rng = random.Random(seed)
    picked = []
    for lo, hi in PERIODS:
        label = f"{lo}-{hi}"
        pool = sorted((r for r in removals if period_of(date.fromisoformat(r["removed"])) == label),
                      key=lambda r: (r["removed"], r["ticker"]))
        picked += [{**r, "period": label} for r in rng.sample(pool, min(per_period, len(pool)))]
    return picked


def describe(bars: pd.DataFrame | None, removed: str, error: str = "") -> dict:
    """Served or not, first and last bar, and whether the bars reach the removal date."""
    if error or bars is None or bars.empty:
        return {"served": False, "first": "", "last": "", "to_removal": False, "error": error}
    first, last = bars.index.min().normalize(), bars.index.max().normalize()
    removed_ts = pd.Timestamp(removed)
    if last >= removed_ts:
        gap = 0
    else:
        # Sessions after the last bar, up to and including the removal date.
        gap = len(calendars.sessions("US", last + pd.Timedelta(days=1), removed_ts))
    return {"served": True, "first": str(first.date()), "last": str(last.date()),
            "to_removal": bool(first <= removed_ts and gap <= NEAR_SESSIONS), "error": ""}


def _error(exc: Exception) -> str:
    status = getattr(getattr(exc, "response", None), "status_code", None)
    return type(exc).__name__ + (f" {status}" if status else "")


def ask_alpaca(ticker: str) -> tuple[pd.DataFrame | None, str]:
    from stock_advisor.price_sources import alpaca
    try:
        return alpaca._daily(ticker, "raw", START, None), ""
    except Exception as exc:  # recorded by type and status, never the message
        return None, _error(exc)


def ask_yahoo(ticker: str) -> tuple[pd.DataFrame | None, str]:
    from stock_advisor.price_sources import yahoo
    try:
        raw, _ = yahoo.fetch(ticker.replace(".", "-"), "1d")
        return raw[raw.index >= pd.Timestamp(START)], ""
    except Exception as exc:
        return None, _error(exc)


def probe(names: list[dict], alpaca_ask=ask_alpaca, yahoo_ask=ask_yahoo) -> list[dict]:
    rows = []
    for n in names:
        a_bars, a_err = alpaca_ask(n["ticker"])
        y_bars, y_err = yahoo_ask(n["ticker"])
        rows.append({**n, "alpaca": describe(a_bars, n["removed"], a_err),
                     "yahoo": describe(y_bars, n["removed"], y_err)})
    return rows


def summarise(rows: list[dict]) -> list[dict]:
    """One line per period plus a total: asked, served by each source, served to removal."""
    labels = [f"{lo}-{hi}" for lo, hi in PERIODS] + ["all"]
    out = []
    for label in labels:
        group = [r for r in rows if label == "all" or r["period"] == label]
        out.append({
            "period": label, "asked": len(group),
            "alpaca": sum(r["alpaca"]["served"] for r in group),
            "yahoo": sum(r["yahoo"]["served"] for r in group),
            "alpaca_to_removal": sum(r["alpaca"]["to_removal"] for r in group),
            "yahoo_to_removal": sum(r["yahoo"]["to_removal"] for r in group),
            "either_to_removal": sum(r["alpaca"]["to_removal"] or r["yahoo"]["to_removal"]
                                     for r in group),
        })
    return out


def markdown(rows: list[dict], summary: list[dict]) -> str:
    lines = ["| Period | Names asked | Served by Alpaca | Served by Yahoo | Alpaca to the removal date"
             " | Yahoo to the removal date | Either to the removal date |",
             "|---|---|---|---|---|---|---|"]
    lines += [f"| {s['period']} | {s['asked']} | {s['alpaca']} | {s['yahoo']} | "
              f"{s['alpaca_to_removal']} | {s['yahoo_to_removal']} | {s['either_to_removal']} |"
              for s in summary]
    lines += ["", "| Period | Removed | Ticker | Name | Reason | Alpaca first | Alpaca last"
              " | Alpaca to removal | Yahoo first | Yahoo last | Yahoo to removal |",
              "|---|---|---|---|---|---|---|---|---|---|---|"]
    for r in rows:
        a, y = r["alpaca"], r["yahoo"]
        cell = lambda d, k: d[k] or (d["error"] or "none")  # noqa: E731
        lines.append(f"| {r['period']} | {r['removed']} | {r['ticker']} | {r['name']} | "
                     f"{r['reason'][:80]} | {cell(a, 'first')} | {cell(a, 'last')} | "
                     f"{'yes' if a['to_removal'] else 'no'} | {cell(y, 'first')} | "
                     f"{cell(y, 'last')} | {'yes' if y['to_removal'] else 'no'} |")
    return "\n".join(lines) + "\n"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--settings-from", type=Path, default=None)
    args = ap.parse_args(argv)
    if args.settings_from:
        from stock_advisor.news.settings import load_env
        load_env(args.settings_from / ".env")
    from stock_advisor.news.sources import PoliteSession
    try:
        html = PoliteSession().get(PAGE_URL).text
        removals = parse_removals(html)
    except Exception as exc:
        print(f"Wikipedia page read failed ({_error(exc)}); the probe stops here.")
        return 1
    names = pick(removals)
    print(f"removals 2016-2024 on the page: "
          f"{sum(period_of(date.fromisoformat(r['removed'])) is not None for r in removals)}; "
          f"picked {len(names)}")
    rows = probe(names)
    summary = summarise(rows)
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "probe.json").write_text(
        json.dumps({"read": date.today().isoformat(), "page": PAGE_URL, "seed": SEED,
                    "summary": summary, "rows": rows}, indent=1), encoding="utf-8")
    text = markdown(rows, summary)
    (args.out / "probe.md").write_text(text, encoding="utf-8")
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
