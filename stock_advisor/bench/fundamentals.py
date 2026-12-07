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


@dataclass
class LoadResult:
    quarters: pd.DataFrame
    loaded: List[str] = field(default_factory=list)
    no_cik: List[str] = field(default_factory=list)
    no_quarters: List[str] = field(default_factory=list)  # funds, or no XBRL facts
    failed: List[str] = field(default_factory=list)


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
    frames = []
    for symbol in symbols:
        cik = cik_by_symbol.get(symbol.upper())
        if cik is None:
            result.no_cik.append(symbol)
            continue
        try:
            frame = parse_quarters(fetch(cik), symbol)
        except Exception as exc:  # a 404 for a company with no XBRL, or a bad document
            log.warning("company facts for %s failed: %s", symbol, exc)
            result.failed.append(symbol)
            continue
        if frame.empty or frame["eps_diluted"].isna().all():
            result.no_quarters.append(symbol)
            continue
        result.loaded.append(symbol)
        frames.append(frame)
    if frames:
        result.quarters = pd.concat(frames, ignore_index=True)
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
