"""Daily bars of every S&P 500 member since 2016-01-04, with a guard against reused tickers.

Round 11 Task 1.2. The symbols come from the membership spells of `index_changes`
(`members.parquet`). Each is asked once of a daily-bar source (the script passes the Alpaca
adapter's inner daily call, adjusted for splits and dividends like the bench's own bars).
What the source served is kept as it came, one file a symbol under `served/`, and a status
file records each answer, so a stopped download resumes where it stopped.

The guard then decides which bars belong to the member. A ticker can name another company
before or after its membership (a reused ticker), or start late (a late listing, a rename the
change list missed). So:
- bars with volume 0 are dropped (stale bars served after a delisting);
- a symbol's bars are kept only inside its spells, plus 30 sessions before and 260 after;
- a symbol is `suspect`, and left out of the study, when it served no bars, when its first bar
  comes more than 10 sessions after the start of its first spell, or when a spell holds a gap
  of more than 30 sessions without bars (a re-listing, or bars that stop early).
A renamed company's earlier ticker is not stitched to its later one: each ticker stands alone.

Layout under the store folder (`data/cache/universe/`, gitignored):
`served/<symbol>.parquet` (bars as served), `status.csv` (one row a symbol asked),
`bars.parquet` (kept bars of the symbols that pass, long form), `symbols.csv` (guard result).
"""

from __future__ import annotations

import csv
import time
from datetime import date
from pathlib import Path
from typing import Callable, Dict, Iterable, List, Tuple

import pandas as pd

_REPO_ROOT = Path(__file__).resolve().parent.parent.parent
STORE_DIR = _REPO_ROOT / "data" / "cache" / "universe"
START = "2016-01-04"  # first session of the member spells and of Alpaca's daily history
BEFORE, AFTER = 30, 260  # sessions kept around each membership spell
LATE_START = 10  # sessions the first bar may lag the first spell's start
MAX_GAP = 30  # sessions without a bar allowed inside a spell
RATE_LIMIT_WAIT = 60.0  # seconds slept on a rate-limit answer (HTTP 429)
RATE_LIMIT_TRIES = 5
OHLCV = ["open", "high", "low", "close", "volume"]
STATUS_COLUMNS = ["symbol", "outcome", "bars", "first", "last", "error", "asked_on"]
DONE = ("served", "empty")  # outcomes a resume does not ask again; an error is asked again


def http_status(exc: Exception):
    return getattr(getattr(exc, "response", None), "status_code", None)


def error_text(exc: Exception) -> str:
    """The error's type and HTTP status only: a message may carry a setting value."""
    status = http_status(exc)
    return type(exc).__name__ + (f" {status}" if status else "")


def read_status(store: Path) -> pd.DataFrame:
    path = store / "status.csv"
    if not path.exists():
        return pd.DataFrame(columns=STATUS_COLUMNS)
    return pd.read_csv(path, dtype=str, keep_default_na=False)


def _append_status(store: Path, row: dict) -> None:
    path = store / "status.csv"
    new = not path.exists()
    with path.open("a", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=STATUS_COLUMNS)
        if new:
            writer.writeheader()
        writer.writerow(row)


def download(
    symbols: Iterable[str],
    ask: Callable[[str], pd.DataFrame],
    store: Path = STORE_DIR,
    sleep: Callable[[float], None] = time.sleep,
    today: date | None = None,
    log: Callable[[str], None] = print,
) -> Dict[str, int]:
    """Ask `ask(symbol)` for each symbol not yet answered; returns counts of this run.

    The bars are written before the status row, so a stop between the two only asks again.
    A rate-limit answer (HTTP 429) sleeps and asks again, up to RATE_LIMIT_TRIES times.
    """
    served_dir = store / "served"
    served_dir.mkdir(parents=True, exist_ok=True)
    status = read_status(store)
    done = set(status.loc[status["outcome"].isin(DONE), "symbol"])
    counts = {"skipped": 0, "served": 0, "empty": 0, "error": 0}
    for symbol in symbols:
        if symbol in done:
            counts["skipped"] += 1
            continue
        bars, error = None, "rate limited"
        for _ in range(RATE_LIMIT_TRIES):
            try:
                bars, error = ask(symbol), ""
                break
            except Exception as exc:  # recorded by type and status, never the message
                if http_status(exc) == 429:
                    log(f"rate limited at {symbol}; sleeping {RATE_LIMIT_WAIT:.0f} s")
                    sleep(RATE_LIMIT_WAIT)
                    continue
                error = error_text(exc)
                break
        if error:
            outcome = "error"
        elif bars is None or bars.empty:
            outcome = "empty"
        else:
            outcome = "served"
            bars[OHLCV].sort_index().to_parquet(served_dir / f"{symbol}.parquet")
        counts[outcome] += 1
        _append_status(store, {
            "symbol": symbol, "outcome": outcome,
            "bars": len(bars) if outcome == "served" else 0,
            "first": str(bars.index.min().date()) if outcome == "served" else "",
            "last": str(bars.index.max().date()) if outcome == "served" else "",
            "error": error, "asked_on": (today or date.today()).isoformat(),
        })
    return counts


def read_served(store: Path = STORE_DIR) -> Dict[str, pd.DataFrame]:
    return {p.stem: pd.read_parquet(p) for p in sorted((store / "served").glob("*.parquet"))}


def _spell_bounds(spells: pd.DataFrame, sessions: pd.DatetimeIndex) -> List[Tuple[int, int]]:
    """Each spell as session positions [first in, first out); a spell still open ends after the last session."""
    out = []
    for r in spells.sort_values("member_from").itertuples(index=False):
        a = int(sessions.searchsorted(pd.Timestamp(r.member_from)))
        b = int(sessions.searchsorted(pd.Timestamp(r.member_until))) if r.member_until else len(sessions)
        if b > a:
            out.append((a, b))
    return out


def _check(bounds: List[Tuple[int, int]], positions) -> str:
    """Why a symbol is suspect, or "" when its bars fit its spells."""
    if len(positions) == 0:
        return "no bars"
    first_start = bounds[0][0]
    after_first = positions[positions >= first_start]
    if len(after_first) == 0 or after_first[0] - first_start > LATE_START:
        return "late first bar"
    for a, b in bounds:
        inside = positions[(positions >= a) & (positions < b)]
        if len(inside) == 0:
            return "no bars in a spell"
        # Sessions without a bar between the spell's start, its bars and its end.
        edges = [a - 1, *inside.tolist(), b]
        gap = max(hi - lo - 1 for lo, hi in zip(edges, edges[1:]))
        if gap > MAX_GAP:
            return f"gap of {gap} sessions"
    return ""


def guard(
    spells: pd.DataFrame, served: Dict[str, pd.DataFrame], sessions: pd.DatetimeIndex,
) -> Tuple[pd.DataFrame, pd.DataFrame]:
    """Kept bars of the symbols that pass (long form) and one guard row per symbol.

    `sessions` are the US sessions from START to the end of the data.
    """
    kept_frames, rows = [], []
    for symbol, own in spells.groupby("symbol"):
        bounds = _spell_bounds(own, sessions)
        if not bounds:
            continue
        bars = served.get(symbol)
        if bars is None:
            bars = pd.DataFrame(columns=OHLCV, index=pd.DatetimeIndex([]))
        # Alpaca serves flat bars with volume 0 for months after a delisting (SBNY after its
        # 2023-03-10 failure): no trade happened, so they are not bars of the member.
        bars = bars[bars["volume"] != 0]
        pos = sessions.get_indexer(bars.index)
        bars, pos = bars[pos >= 0], pos[pos >= 0]
        reason = _check(bounds, pos)
        window = pd.Series(False, index=range(len(sessions)))
        for a, b in bounds:
            window.iloc[max(a - BEFORE, 0):min(b + AFTER, len(sessions))] = True
        kept = bars[window.to_numpy()[pos]] if len(pos) else bars
        rows.append({"symbol": symbol, "served": len(bars),
                     "first_bar": str(bars.index.min().date()) if len(bars) else "",
                     "last_bar": str(bars.index.max().date()) if len(bars) else "",
                     "kept": 0 if reason else len(kept), "suspect": bool(reason), "reason": reason})
        if not reason and len(kept):
            kept_frames.append(kept[OHLCV].astype(float).assign(symbol=symbol))
    if kept_frames:
        long = pd.concat(kept_frames).rename_axis("date").reset_index()
    else:
        long = pd.DataFrame(columns=["date", *OHLCV, "symbol"])
    long = long[["symbol", "date", *OHLCV]].sort_values(["symbol", "date"], ignore_index=True)
    return long, pd.DataFrame(rows, columns=["symbol", "served", "first_bar", "last_bar", "kept",
                                             "suspect", "reason"])


def lost_by_year(spells: pd.DataFrame, symbols: pd.DataFrame,
                 sessions: pd.DatetimeIndex) -> pd.DataFrame:
    """Member-sessions per year, and the share of them held by `suspect` symbols."""
    suspect = set(symbols.loc[symbols["suspect"], "symbol"])
    years = pd.Series(sessions.year)
    total = pd.Series(0, index=sorted(years.unique()))
    lost = total.copy()
    for symbol, own in spells.groupby("symbol"):
        for a, b in _spell_bounds(own, sessions):
            counts = years.iloc[a:b].value_counts()
            total = total.add(counts, fill_value=0)
            if symbol in suspect:
                lost = lost.add(counts, fill_value=0)
    out = pd.DataFrame({"year": total.index, "member_sessions": total.to_numpy().astype(int),
                        "lost": lost.to_numpy().astype(int)})
    out["share_lost"] = (out["lost"] / out["member_sessions"]).round(4)
    return out
