"""Analyst upgrade and downgrade history for US stocks, kept as first seen (round 22).

Source: `yfinance.Ticker(symbol).upgrades_downgrades` (Yahoo `quoteSummary`, module
`upgradeDowngradeHistory`), the library of the project's Yahoo adapters. One request per stock.
The probe `docs/research/2026-12-08-analyst-ratings-probe.md` covers the terms and depth.

The data carries no revision date, and old rows may be edited or dropped. So the store only
grows: one row per stock, stamp, firm, grades and action, with the date it was first read.
A later load adds rows it has not seen and never changes or removes a stored row. A stored row
the source no longer returns gets `gone_on`, the date of the load that missed it. A row that
changed shows as its old copy marked gone plus the new copy as a new row. A gone row that comes
back stays as it is (still marked gone); its first sighting is what the store keeps.
A stock that gives no answer is counted and its stored rows are left untouched.
"""

from __future__ import annotations

import json
import logging
import os
import time
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Callable, Iterable, List, Optional

import pandas as pd

log = logging.getLogger(__name__)

KEY = ["symbol", "stamp", "firm", "from_grade", "to_grade", "action"]
COLUMNS = KEY + ["has_time", "first_read", "gone_on"]
# Midnight, or exactly 04:00 or 05:00 (midnight New York read as UTC): a date with no time.
# The probe found 102 such rows, all in 2014 to 2016.
DATE_ONLY_TIMES = ("00:00:00", "04:00:00", "05:00:00")
STORE_NAME = "ratings.parquet"
PROGRESS_NAME = "progress.json"


def has_time_of_day(stamp: str) -> bool:
    """True when the stamp names a real time of day, not only a date."""
    return len(stamp) > 10 and stamp[11:19] not in DATE_ONLY_TIMES


def empty_store() -> pd.DataFrame:
    return pd.DataFrame({c: pd.Series(dtype="bool" if c == "has_time" else "object") for c in COLUMNS})


def normalize(symbol: str, raw: pd.DataFrame) -> pd.DataFrame:
    """The library's frame (index GradeDate; Firm, ToGrade, FromGrade, Action) as store rows
    without the read dates. Identical rows in one answer are kept once. A row with no date
    cannot be placed in time: it is left out and logged."""
    dated = pd.notna(pd.to_datetime(raw.index))
    if not dated.all():
        log.warning("%s: %d rows without a date left out", symbol, int((~dated).sum()))
        raw = raw[dated]
    stamps = pd.to_datetime(pd.Series(raw.index, index=raw.index))
    out = pd.DataFrame({
        "symbol": symbol,
        "stamp": [s.strftime("%Y-%m-%d %H:%M:%S") for s in stamps],
        "firm": raw["Firm"].fillna("").astype(str).to_numpy(),
        "from_grade": raw["FromGrade"].fillna("").astype(str).to_numpy(),
        "to_grade": raw["ToGrade"].fillna("").astype(str).to_numpy(),
        "action": raw["Action"].fillna("").astype(str).to_numpy(),
    })
    out["has_time"] = out["stamp"].map(has_time_of_day).astype(bool)
    return out.drop_duplicates(KEY).reset_index(drop=True)


def _keys(df: pd.DataFrame) -> list:
    return list(df[KEY].itertuples(index=False, name=None))


def merge(store: pd.DataFrame, symbol: str, fresh: pd.DataFrame, today: str) -> tuple[pd.DataFrame, int, int]:
    """Add the answer's unseen rows and mark the symbol's missing rows gone.
    Returns the new store, rows added and rows newly marked gone."""
    stored = set(_keys(store[store["symbol"] == symbol]))
    fresh_keys = _keys(fresh)
    new = fresh[pd.Series([k not in stored for k in fresh_keys], index=fresh.index, dtype=bool)].copy()
    new["first_read"] = today
    new["gone_on"] = ""
    store = store.copy()
    fresh_set = set(fresh_keys)
    mine = store["symbol"] == symbol
    absent = pd.Series(False, index=store.index)
    sub = store[mine]
    absent.loc[sub.index] = pd.Series([k not in fresh_set for k in _keys(sub)], index=sub.index, dtype=bool)
    missing = mine & (store["gone_on"] == "") & absent
    store.loc[missing, "gone_on"] = today
    if len(new):
        store = pd.concat([store, new[COLUMNS]], ignore_index=True) if len(store) else new[COLUMNS].reset_index(drop=True)
    return store, len(new), int(missing.sum())


def fetch(symbol: str, ticker: Callable = None) -> Optional[pd.DataFrame]:
    """The library's frame for one stock, or None when it gives no answer (error or empty)."""
    if ticker is None:
        import yfinance as yf

        ticker = yf.Ticker
    try:
        raw = ticker(symbol).upgrades_downgrades
    except Exception as exc:  # the library raises many kinds for a refused or missing answer
        log.warning("no answer for one stock: %s", type(exc).__name__)
        return None
    if raw is None or len(raw) == 0:
        return None
    return raw


@dataclass
class LoadResult:
    store: pd.DataFrame
    loaded: List[str] = field(default_factory=list)
    no_answer: List[str] = field(default_factory=list)
    skipped_done: int = 0
    added: int = 0
    marked_gone: int = 0


def load(symbols: Iterable[str], out_dir: Path, today: str,
         fetch_one: Callable[[str], Optional[pd.DataFrame]] = fetch,
         pause: float = 0.5, sleep: Callable[[float], None] = time.sleep) -> LoadResult:
    """Read each stock once per day and save after each one, so a stopped load resumes where it
    stopped (the progress file names the stocks already read today)."""
    out_dir.mkdir(parents=True, exist_ok=True)
    store_path, progress_path = out_dir / STORE_NAME, out_dir / PROGRESS_NAME
    store = pd.read_parquet(store_path) if store_path.exists() else empty_store()
    try:
        progress = json.loads(progress_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        # Missing, or cut off mid-write by an older version: reading again is harmless,
        # because merge never stores a row twice.
        progress = {}
    if progress.get("day") != today:
        progress = {"day": today, "loaded": [], "no_answer": []}
    done = set(progress["loaded"]) | set(progress["no_answer"])
    result = LoadResult(store=store)
    first = True
    for symbol in symbols:
        if symbol in done:
            result.skipped_done += 1
            continue
        if not first:
            sleep(pause)
        first = False
        raw = fetch_one(symbol)
        if raw is None:
            progress["no_answer"].append(symbol)
            result.no_answer.append(symbol)
        else:
            store, added, gone = merge(store, symbol, normalize(symbol, raw), today)
            result.added += added
            result.marked_gone += gone
            progress["loaded"].append(symbol)
            result.loaded.append(symbol)
            # Write beside the store, then swap: a stop mid-write never corrupts the only copy
            # of the first-seen dates.
            tmp = store_path.with_name(store_path.name + ".tmp")
            store.to_parquet(tmp, index=False)
            os.replace(tmp, store_path)
        progress_tmp = progress_path.with_name(progress_path.name + ".tmp")
        progress_tmp.write_text(json.dumps(progress), encoding="utf-8")
        os.replace(progress_tmp, progress_path)
    result.store = store
    return result


def summary(store: pd.DataFrame, start: str = "2016-01-01", end: str = "2024-11-30") -> dict:
    """Counts for the board file: no symbols, no judgement."""
    day = store["stamp"].str[:10]
    window = store[(day >= start) & (day <= end)]
    return {
        "stocks": int(store["symbol"].nunique()),
        "rows": int(len(store)),
        "rows_gone": int((store["gone_on"] != "").sum()),
        "upgrades_in_window": int((window["action"] == "up").sum()),
        "downgrades_in_window": int((window["action"] == "down").sum()),
        "share_no_time": round(float((~store["has_time"].astype(bool)).mean()), 4) if len(store) else 0.0,
        "first_stamp": store["stamp"].min() if len(store) else None,
        "last_stamp": store["stamp"].max() if len(store) else None,
        "window": [start, end],
    }


def watchlist_symbols() -> List[str]:
    """The US stocks whose ratings are read: config/watchlist.csv only, no funds, indices or holdings."""
    from stock_advisor.watchlist import load_watchlist
    return [i.symbol for i in load_watchlist(include_holdings=False) if i.market == "US" and i.kind == "stock"]


def today_str() -> str:
    return date.today().isoformat()
