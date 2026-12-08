"""Per-stock stock-loan rates for the long-short gate (round 17 Task 1.2).

The store, `data/cache/borrow_rates/rates.parquet`, holds one row per symbol and day (Futu
keeps no history, so each day's read is kept; round 17 Task 1.5): the yearly rate as a fraction
(0.0089 = 0.89%), whether the broker lets the account sell it short, the date of the nightly
run that read it, the exact time read (UTC with its zone; an older file's local time is read as Hong Kong time), the shares left to borrow and the source (round 18).
Nothing else from the answer, and no account field, is stored. A store written before round 18
has no time or shares column; it loads with both unknown. The only source is
Futu's `get_margin_ratio` (research note `docs/research/2026-12-08-stock-loan-rate.md`): today's
rate for the owner's real securities account, on the trading side of OpenD (the owner, 2026-12-08:
read-only). The reader is on unless `FUTU_BORROW_RATES=0` is in `.env`; it opens a trade
connection and calls `get_margin_ratio` and `close` only, never an unlock, an order or any
other trading call (a test checks the module's names). The 22:00 recorder calls `read_today`.

The reader never lists or checks accounts (the owner's word covers the rate call only). Futu reads
with the first account it finds; a cash account answers "not shortable" for every stock, with
no error. So a market whose every stock comes back not shortable is treated as suspect: logged,
nothing stored for it (round 18 decision 6). A refusal in one market ends that market only.

A rate read today is today's rate: the gate applies each stock's newest row to the whole
history and says so. A stock with no row, no rate (`'N/A'`) or a newest row older than
`MAX_AGE_DAYS` gets the assumption `fees.MOOMOO_STOCK_LOAN_RATE`.
"""

from __future__ import annotations

import logging
import os
import re
import time
from dataclasses import dataclass
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Tuple

import numpy as np
import pandas as pd

from .. import fees

log = logging.getLogger(__name__)

_REPO_ROOT = Path(__file__).resolve().parent.parent.parent
STORE_PATH = _REPO_ROOT / "data" / "cache" / "borrow_rates" / "rates.parquet"
# read_at and available came in round 18; an older store lacks them (read_store fills them).
COLUMNS = ["symbol", "rate", "shortable", "read_on", "source", "read_at", "available"]
SOURCE = "futu get_margin_ratio"
SETTING = "FUTU_BORROW_RATES"
MAX_AGE_DAYS = 30
CODES_PER_REQUEST = 100  # Futu: at most 100 stocks per request, 10 requests per 30 seconds
REQUEST_PAUSE = 3.1  # seconds between requests, so 10 never fall within 30 seconds
NOT_ANSWERING = "OpenD is not answering; no rate read today"
SUSPECT = "every stock came back not shortable; likely the wrong account; nothing stored for {market}"


# --- The store ---------------------------------------------------------------------------------

def _utc(times: pd.Series) -> pd.Series:
    """Read times in UTC with their zone. A time with no zone (a round 18 file) was written as
    Hong Kong time, the PC's clock, and is read as that."""
    times = pd.to_datetime(times)
    if times.dt.tz is None:
        times = times.dt.tz_localize("Asia/Hong_Kong")
    return times.dt.tz_convert("UTC")


def read_store(path: Optional[Path] = None) -> pd.DataFrame:
    path = Path(path or STORE_PATH)
    if not path.exists():
        return pd.DataFrame(columns=COLUMNS)
    frame = pd.read_parquet(path).reindex(columns=COLUMNS)  # an older file: new columns unknown
    frame["read_on"] = pd.to_datetime(frame["read_on"]).dt.date
    frame["read_at"] = _utc(frame["read_at"])
    frame["available"] = frame["available"].astype(float)
    return frame


def write_store(rows: pd.DataFrame, path: Optional[Path] = None) -> pd.DataFrame:
    """Append `rows`; a row for a symbol and day already stored replaces it (a second read on
    the same day). Every other day's rows stay. Returns the whole store."""
    path = Path(path or STORE_PATH)
    old = read_store(path)
    new_keys = set(zip(rows["symbol"], rows["read_on"]))
    kept = old[[key not in new_keys for key in zip(old["symbol"], old["read_on"])]]
    rows = rows.reindex(columns=COLUMNS).astype({"available": float})
    rows["read_at"] = _utc(rows["read_at"])
    merged = pd.concat([kept, rows], ignore_index=True)
    merged = merged.sort_values(["symbol", "read_on"]).reset_index(drop=True)
    path.parent.mkdir(parents=True, exist_ok=True)
    # Futu keeps no history, so this file is the only copy: write a temporary file and rename
    # it, so a process stopped mid-write (the recorder's time limit) leaves the old file whole.
    tmp = path.with_suffix(".tmp")
    merged.assign(read_on=pd.to_datetime(merged["read_on"])).to_parquet(tmp, index=False)
    os.replace(tmp, path)
    return merged


@dataclass
class Rates:
    rate: np.ndarray  # yearly fraction per symbol
    fetched: np.ndarray  # True where the rate came from the store
    shortable: np.ndarray  # False only where a fresh row says the stock may not be sold short
    read_on: Optional[date]  # the newest date among the stored answers used, None if none was
    oldest: Optional[date] = None  # the oldest such date: a market read as suspect keeps older rows

    @property
    def dates(self) -> str:
        """The dates of the rates used, as the gate's report names them: one date, or a range."""
        if self.oldest is None or self.oldest == self.read_on:
            return str(self.read_on)
        return f"{self.oldest} to {self.read_on}"


def rates_for(symbols: np.ndarray, store: pd.DataFrame, today: date,
              max_age_days: int = MAX_AGE_DAYS) -> Rates:
    """Each symbol's yearly rate and short permit from its newest row; a missing or stale
    newest row is the assumption."""
    newest = store.sort_values("read_on").drop_duplicates("symbol", keep="last") if len(store) else store
    fresh = newest[newest["read_on"].map(lambda d: (today - d).days <= max_age_days)] if len(newest) else newest
    by_symbol = fresh.set_index("symbol")
    rate = np.full(len(symbols), fees.MOOMOO_STOCK_LOAN_RATE)
    fetched = np.zeros(len(symbols), bool)
    shortable = np.ones(len(symbols), bool)
    used = []
    for i, symbol in enumerate(symbols):
        if symbol not in by_symbol.index:
            continue
        row = by_symbol.loc[symbol]
        shortable[i] = bool(row["shortable"])
        used.append(row["read_on"])  # its permit is used even when it has no rate
        if pd.notna(row["rate"]):
            rate[i], fetched[i] = float(row["rate"]), True
    return Rates(rate, fetched, shortable, max(used) if used else None, min(used) if used else None)


# --- The Futu reader ---------------------------------------------------------------------------

def to_futu_code(symbol: str) -> str:
    """``0700.HK`` -> ``HK.00700``; a US symbol ``AAPL`` -> ``US.AAPL``; a US share class in
    Yahoo form ``BRK-B`` -> Futu's ``US.BRK.B``."""
    if symbol.upper().endswith(".HK"):
        from stock_advisor.price_sources.futu import to_futu_code as hk_code

        return hk_code(symbol)
    return f"US.{symbol.upper().replace('-', '.')}"


def _number(value) -> float:
    """Futu leaves out a field as the string 'N/A'."""
    try:
        return float(value)
    except (TypeError, ValueError):
        return float("nan")


def from_margin_ratio(frame: pd.DataFrame, code_to_symbol: Dict[str, str], read_on: date,
                      read_at: Optional[datetime] = None) -> pd.DataFrame:
    """Store rows from a `get_margin_ratio` answer. `short_fee_rate` is in percent (0.89 =
    0.89%) and taken as yearly; only an explicit False in `is_short_permit` blocks a short;
    `short_pool_remain` is the shares left to borrow."""
    rows = [{"symbol": code_to_symbol[r["code"]],
             "rate": _number(r["short_fee_rate"]) / 100,
             "shortable": str(r["is_short_permit"]).strip().lower() not in ("false", "0"),
             "read_on": read_on, "source": SOURCE, "read_at": read_at,
             "available": _number(r.get("short_pool_remain"))}
            for r in frame.to_dict("records") if r["code"] in code_to_symbol]
    return pd.DataFrame(rows, columns=COLUMNS)


def enabled() -> bool:
    """On by default (the owner, 2026-12-08); `FUTU_BORROW_RATES=0` in `.env` switches it off."""
    from stock_advisor.news.settings import get_setting

    return get_setting(SETTING) != "0"


def watchlist_symbols() -> list:
    from stock_advisor.price_sources.futu import ELIGIBLE_KINDS
    from stock_advisor.watchlist import load_watchlist

    return [i.symbol for i in load_watchlist() if i.kind in ELIGIBLE_KINDS]


def _port_open() -> bool:
    """A plain socket connect to OpenD's port with a short timeout; no Futu call."""
    from stock_advisor.price_sources.futu import _port_open as port_open

    return port_open()


def _trade_context(market: str):
    """A securities trade connection for one market. Used for `get_margin_ratio` only."""
    import futu

    from stock_advisor.price_sources.futu import HOST, PORT

    futu.SysConfig.set_all_thread_daemon(True)
    return futu.OpenSecTradeContext(filter_trdmarket=getattr(futu.TrdMarket, market), host=HOST, port=PORT)


def _now() -> datetime:
    return datetime.now(timezone.utc).replace(microsecond=0)


def _no_numbers(text: str) -> str:
    """Hide any long digit run (an account number) in a broker message before it is logged."""
    return re.sub(r"\d{6,}", "<number>", text)


def fetch(symbols: Iterable[str], read_on: date,
          pause: float = REQUEST_PAUSE) -> Tuple[pd.DataFrame, List[str], List[str]]:
    """Today's rates for `symbols`, one connection per market, 100 codes a request. `read_on`
    is the date the rows carry (the nightly run's start date); each row also gets the time its
    market's read began.

    Returns (rows to store, refusals, suspect notes). A refused request or SDK error (not
    logged in, no margin account) ends that market's read and keeps what it read before; the
    other market is still read. A market whose every stock came back not shortable is dropped
    with a suspect note (see the module note)."""
    by_market: Dict[str, Dict[str, str]] = {}
    for symbol in symbols:
        by_market.setdefault("HK" if symbol.upper().endswith(".HK") else "US", {})[to_futu_code(symbol)] = symbol
    frames, refusals, suspects, first = [], [], [], True
    for market, codes in by_market.items():
        listed, read, read_at = list(codes), [], _now()
        try:
            ctx = _trade_context(market)
            try:
                for offset in range(0, len(listed), CODES_PER_REQUEST):
                    if not first:
                        time.sleep(pause)
                    first = False
                    ret, data = ctx.get_margin_ratio(listed[offset:offset + CODES_PER_REQUEST])
                    if ret != 0:
                        refusals.append(_no_numbers(f"{market}: {data}"))
                        break
                    read.append(from_margin_ratio(data, codes, read_on, read_at))
            finally:
                ctx.close()
        except Exception as exc:
            refusals.append(_no_numbers(f"{market}: {type(exc).__name__}: {exc}"))
        market_rows = pd.concat(read, ignore_index=True) if read else None
        if market_rows is not None and len(market_rows) and not market_rows["shortable"].astype(bool).any():
            suspects.append(SUSPECT.format(market=market))
        elif market_rows is not None:
            frames.append(market_rows)
    rows = pd.concat(frames, ignore_index=True) if frames else pd.DataFrame(columns=COLUMNS)
    return rows, refusals, suspects


def read_today(symbols: Optional[Iterable[str]] = None, run_date: Optional[date] = None,
               path: Optional[Path] = None, pause: float = REQUEST_PAUSE) -> str:
    """Read today's rates for `symbols` (default: the watchlist) into the store; return one
    log line. `run_date` is the date the rows carry: the 22:00 recorder passes the day its run
    began, since the read often starts after midnight (default: today). Never raises for an
    expected failure: off, OpenD not answering, refused, or a suspect answer."""
    if not enabled():
        line = f"off ({SETTING}=0 in .env); no rate read today"
        log.info(line)
        return line
    if not _port_open():
        log.info(NOT_ANSWERING)
        return NOT_ANSWERING
    symbols = list(watchlist_symbols() if symbols is None else symbols)
    rows, refusals, suspects = fetch(symbols, run_date or date.today(), pause)
    if len(rows):
        write_store(rows, path)
    summary = (f"read {len(rows)} rates for {len(symbols)} stocks ({int(rows['rate'].notna().sum())} "
               f"with a rate, {int((~rows['shortable'].astype(bool)).sum())} not shortable)")
    line = "; ".join([summary, *suspects])
    if refusals:
        line = f"OpenD refused the rate read ({'; '.join(refusals)}); {line}"
    log.info(line)
    return line
