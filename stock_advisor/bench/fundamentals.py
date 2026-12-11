"""Reported quarterly earnings and revenue from SEC company facts, dated by first filing.

Source: `data.sec.gov/api/xbrl/companyfacts/CIK##########.json`, one document per company
with every XBRL value it has filed. The SEC allows scripted use with no key: a User-Agent
with a contact and at most 10 requests a second (sec.gov "EDGAR Application Programming
Interfaces" and "Accessing EDGAR Data"). We reuse the EDGAR adapter's settings.

Each value in a document carries its period (start, end) and the date of the filing that
carried it (`filed`). The same period comes back in later filings as a comparison figure or a
restatement; we keep the value of the **first** filing, which is what an investor could know
then. A quarter given only inside a longer figure (six or nine months year to date, or the
year) is derived by subtraction: the longer figure minus the known pieces from the same start,
when what is left is one quarter long. Its filing date is the later of the two parts, and it
is marked derived. Derived diluted EPS is only approximate: the share count differs by period.

Book value (round 29) is kept differently: every **version** of a balance-sheet figure, each
with its own filing date, so a restatement replaces the first figure only from the day it was
filed (`parse_book`).
"""

from __future__ import annotations

import gzip
import json
import logging
from dataclasses import dataclass, field
from datetime import date, timedelta
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Tuple

import pandas as pd

from stock_advisor.review_tone import COMPANYFACTS_URL, REVENUE_TAGS

log = logging.getLogger(__name__)

EPS_TAGS = ("EarningsPerShareDiluted",)
QUARTER_DAYS = (80, 100)  # a fiscal quarter is 13 weeks, or 14 in a 53-week year
GAP_DAYS = 3  # pieces may meet with a day or two of slack (52/53-week calendars)
SAME_QUARTER_DAYS = 7  # quarter ends this close are one quarter
SUSPECT_DAYS = 120  # a quarter first filed later than this after its end is suspect

# Shareholders' equity: the parent's equity first, then equity including minority interests
# (some companies tag only that). Shares: the balance-sheet count, then the cover page's count,
# then the diluted weighted average of the period ending on the balance date (companies with
# several share classes tag neither of the first two without a class).
EQUITY_TAGS = ("StockholdersEquity",
               "StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest")
SHARES_TAG = "CommonStockSharesOutstanding"
COVER_SHARES_TAG = "EntityCommonStockSharesOutstanding"  # dei taxonomy, dated a few weeks later
WEIGHTED_SHARES_TAG = "WeightedAverageNumberOfDilutedSharesOutstanding"
# A share count this many times off the company's median is in the wrong scale (one company
# tagged two quarters in thousands); splits over the history stay well inside it.
SHARES_SCALE_LIMIT = 100.0
BOOK_COLUMNS = ["symbol", "period_end", "equity", "equity_filed", "shares", "shares_filed"]

COLUMNS = ["symbol", "period_start", "period_end",
           "eps_diluted", "eps_filed", "eps_derived",
           "revenue", "revenue_filed", "revenue_derived"]


@dataclass(frozen=True)
class Value:
    val: float
    filed: date
    derived: bool = False


Period = Tuple[date, date]


def _is_quarter(start: date, end: date) -> bool:
    return QUARTER_DAYS[0] <= (end - start).days <= QUARTER_DAYS[1]


def first_filed(facts: dict, tags: Iterable[str], unit: str) -> Dict[Period, Value]:
    """Every duration value of the tags in `unit`, keyed by (start, end); the first filing
    wins over later ones. On the same filing date an earlier tag in `tags` wins."""
    gaap = facts.get("facts", {}).get("us-gaap", {})
    out: Dict[Period, Value] = {}
    for tag in tags:
        for f in gaap.get(tag, {}).get("units", {}).get(unit, []):
            if "start" not in f or "filed" not in f:
                continue
            key = (date.fromisoformat(f["start"]), date.fromisoformat(f["end"]))
            filed = date.fromisoformat(f["filed"])
            if key not in out or filed < out[key].filed:
                out[key] = Value(float(f["val"]), filed)
    return out


def _covered(start: date, end: date, values: Dict[Period, Value],
             quarters: Dict[Period, Value]) -> Optional[Tuple[date, float, date]]:
    """The longest known span from `start` that ends before `end`: (its end, its value, its
    latest filing date). The span is one reported figure, or consecutive quarters."""
    best: Optional[Tuple[date, float, date]] = None
    for (s, e), v in values.items():  # a reported figure from the same start (YTD)
        if s == start and e < end and (best is None or e > best[0]):
            best = (e, v.val, v.filed)
    chain_end, total, filed = None, 0.0, date.min  # consecutive quarters from the start
    while True:
        nxt = start if chain_end is None else chain_end + timedelta(days=1)
        step = [(p, v) for p, v in quarters.items()
                if abs((p[0] - nxt).days) <= GAP_DAYS and p[1] < end]
        if not step:
            break
        (_, chain_end), v = step[0]
        total, filed = total + v.val, max(filed, v.filed)
    if chain_end is not None and (best is None or chain_end > best[0]):
        best = (chain_end, total, filed)
    return best


def quarterly(values: Dict[Period, Value]) -> Dict[Period, Value]:
    """Quarters reported directly, plus quarters derived from longer figures."""
    quarters = {p: v for p, v in values.items() if _is_quarter(*p)}
    longer = sorted((p for p in values if (p[1] - p[0]).days > QUARTER_DAYS[1]),
                    key=lambda p: p[1] - p[0])
    changed = True
    while changed:  # a new quarter can complete the pieces of a longer figure
        changed = False
        for start, end in longer:
            if any(abs((e - end).days) <= GAP_DAYS for _, e in quarters):
                continue
            piece = _covered(start, end, values, quarters)
            if piece is None or not _is_quarter(piece[0], end):
                continue
            whole = values[(start, end)]
            quarters[(piece[0] + timedelta(days=1), end)] = Value(
                whole.val - piece[1], max(whole.filed, piece[2]), derived=True)
            changed = True
    return quarters


def parse_quarters(facts: dict, symbol: str) -> pd.DataFrame:
    """One row per fiscal quarter: diluted EPS and revenue, each with its first filing date
    and whether it was derived. Empty when the company reports neither."""
    eps = quarterly(first_filed(facts, EPS_TAGS, "USD/shares"))
    revenue = quarterly(first_filed(facts, REVENUE_TAGS, "USD"))
    rows: Dict[date, dict] = {}
    for name, series in (("eps_diluted", eps), ("revenue", revenue)):
        prefix = name.split("_")[0]
        # Earliest filing first: the same quarter can come with ends a few days apart (a
        # 52/53-week calendar in one filing, the month end in another); the first one wins.
        for (start, end), v in sorted(series.items(), key=lambda item: item[1].filed):
            near = [e for e in rows if abs((e - end).days) <= SAME_QUARTER_DAYS]
            row = rows[near[0]] if near else rows.setdefault(
                end, {"symbol": symbol, "period_start": start, "period_end": end})
            if name not in row:
                row.update({name: v.val, f"{prefix}_filed": v.filed, f"{prefix}_derived": v.derived})
    frame = pd.DataFrame(list(rows.values()), columns=COLUMNS)
    for col in ("period_start", "period_end", "eps_filed", "revenue_filed"):
        frame[col] = pd.to_datetime(frame[col])
    return frame.sort_values("period_end", ignore_index=True)


def _versions(entries: List[Tuple[date, float, date]]) -> List[Value]:
    """The values of one date in filing order; a later one kept only when it differs."""
    out: List[Value] = []
    for _, val, filed in sorted(entries, key=lambda e: e[2]):
        if not out or val != out[-1].val:
            out.append(Value(val, filed))
    return out


def instant_versions(facts: dict, taxonomy: str, tags: Iterable[str],
                     unit: str) -> Dict[date, List[Value]]:
    """Every version of an instant (balance-sheet) figure, keyed by its date. A date takes the
    first tag in `tags` that has it."""
    group = facts.get("facts", {}).get(taxonomy, {})
    out: Dict[date, List[Value]] = {}
    for tag in tags:
        entries: Dict[date, list] = {}
        for f in group.get(tag, {}).get("units", {}).get(unit, []):
            if "start" in f or "filed" not in f:
                continue
            end = date.fromisoformat(f["end"])
            entries.setdefault(end, []).append((end, float(f["val"]), date.fromisoformat(f["filed"])))
        for end, items in entries.items():
            out.setdefault(end, _versions(items))
    return out


def parse_book(facts: dict, symbol: str) -> pd.DataFrame:
    """Shareholders' equity and the share count, one row per version of a balance date.

    A row holds equity or shares (the other is NaN), each with the filing date it was known
    from. A date with no balance-sheet share count takes the cover page's count of the same
    filing (keyed to that filing's latest balance date), else the diluted weighted average of
    the shortest period ending on it. Share counts in the wrong scale are dropped first.
    """
    gaap = facts.get("facts", {}).get("us-gaap", {})
    equity = instant_versions(facts, "us-gaap", EQUITY_TAGS, "USD")
    shares = instant_versions(facts, "us-gaap", (SHARES_TAG,), "shares")
    balance_date: Dict[str, date] = {}  # filing number -> its latest equity date
    for tag in EQUITY_TAGS:
        for f in gaap.get(tag, {}).get("units", {}).get("USD", []):
            if "accn" in f and "start" not in f:
                end = date.fromisoformat(f["end"])
                balance_date[f["accn"]] = max(end, balance_date.get(f["accn"], end))
    cover: Dict[date, list] = {}
    dei = facts.get("facts", {}).get("dei", {}).get(COVER_SHARES_TAG, {})
    for f in dei.get("units", {}).get("shares", []):
        end = balance_date.get(f.get("accn"))
        if end is not None and "filed" in f:
            cover.setdefault(end, []).append((end, float(f["val"]), date.fromisoformat(f["filed"])))
    weighted: Dict[date, list] = {}  # the shortest period ending on each date
    for f in gaap.get(WEIGHTED_SHARES_TAG, {}).get("units", {}).get("shares", []):
        if "start" not in f or "filed" not in f:
            continue
        end = date.fromisoformat(f["end"])
        entry = ((end - date.fromisoformat(f["start"])).days, float(f["val"]), date.fromisoformat(f["filed"]))
        weighted.setdefault(end, []).append(entry)
    weighted = {end: [e for e in items if e[0] == min(i[0] for i in items)]
                for end, items in weighted.items()}
    sources = [shares, {end: _versions(i) for end, i in cover.items()},
               {end: _versions(i) for end, i in weighted.items()}]
    counts = [v.val for src in sources for vs in src.values() for v in vs if v.val > 0]
    median = float(pd.Series(counts).median()) if counts else 0.0
    shares = {}
    for src in sources:  # in order of preference; a date keeps the first plausible source
        for end, vs in src.items():
            ok = [v for v in vs if median / SHARES_SCALE_LIMIT <= v.val <= median * SHARES_SCALE_LIMIT]
            if ok and end not in shares:
                shares[end] = ok
    rows = [{"symbol": symbol, "period_end": end, "equity": v.val, "equity_filed": v.filed}
            for end, vs in equity.items() for v in vs]
    rows += [{"symbol": symbol, "period_end": end, "shares": v.val, "shares_filed": v.filed}
             for end, vs in shares.items() for v in vs]
    frame = pd.DataFrame(rows, columns=BOOK_COLUMNS)
    if frame["equity"].isna().all():
        return pd.DataFrame(columns=BOOK_COLUMNS)
    for col in ("period_end", "equity_filed", "shares_filed"):
        frame[col] = pd.to_datetime(frame[col])
    return frame.sort_values(["period_end", "equity_filed", "shares_filed"], ignore_index=True)


@dataclass
class LoadResult:
    quarters: pd.DataFrame
    loaded: List[str] = field(default_factory=list)
    no_cik: List[str] = field(default_factory=list)
    no_quarters: List[str] = field(default_factory=list)  # funds, or no XBRL facts
    failed: List[str] = field(default_factory=list)
    book: pd.DataFrame = field(default_factory=lambda: pd.DataFrame(columns=BOOK_COLUMNS))


def fetch_facts(http, cik: int, cache_dir: Path) -> dict:
    """The company's facts document, fetched once and kept gzipped in `cache_dir`."""
    path = cache_dir / f"CIK{cik:010d}.json.gz"
    if path.exists():
        return json.loads(gzip.decompress(path.read_bytes()))
    content = http.get(COMPANYFACTS_URL.format(cik=cik)).content
    cache_dir.mkdir(parents=True, exist_ok=True)
    path.write_bytes(gzip.compress(content))
    return json.loads(content)


def load(symbols: Iterable[str], cik_by_symbol: Dict[str, int], fetch) -> LoadResult:
    """Quarters for each symbol with a CIK. `fetch(cik)` returns the facts document."""
    result = LoadResult(quarters=pd.DataFrame(columns=COLUMNS))
    frames, books = [], []
    for symbol in symbols:
        cik = cik_by_symbol.get(symbol.upper())
        if cik is None:
            result.no_cik.append(symbol)
            continue
        try:
            doc = fetch(cik)
            frame = parse_quarters(doc, symbol)
            book = parse_book(doc, symbol)
        except Exception as exc:  # a 404 for a company with no XBRL, or a bad document
            log.warning("company facts for %s failed: %s", symbol, exc)
            result.failed.append(symbol)
            continue
        if not book.empty:
            books.append(book)
        if frame.empty or frame["eps_diluted"].isna().all():
            result.no_quarters.append(symbol)
            continue
        result.loaded.append(symbol)
        frames.append(frame)
    if frames:
        result.quarters = pd.concat(frames, ignore_index=True)
    if books:
        result.book = pd.concat(books, ignore_index=True)
    return result


def summary(result: LoadResult) -> dict:
    """Counts for the board file, with no symbols."""
    q = result.quarters
    first = q[["eps_filed", "revenue_filed"]].min(axis=1)
    derived = q["eps_derived"].fillna(False).astype(bool) | q["revenue_derived"].fillna(False).astype(bool)
    return {
        "stocks_loaded": len(result.loaded),
        "skipped_no_cik": len(result.no_cik),
        "skipped_no_earnings": len(result.no_quarters),
        "failed": len(result.failed),
        "quarters": len(q),
        "median_quarters_per_stock": float(q.groupby("symbol").size().median()) if len(q) else 0.0,
        "first_filed": str(first.min().date()) if len(q) else None,
        "last_filed": str(first.max().date()) if len(q) else None,
        "share_derived": round(float(derived.mean()), 3) if len(q) else 0.0,
        "suspect_late_filed": int(((first - q["period_end"]).dt.days > SUSPECT_DAYS).sum()),
    }
