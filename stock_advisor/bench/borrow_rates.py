"""Per-stock stock-loan rates for the long-short gate (round 17 Task 1.2).

The store, `data/cache/borrow_rates/rates.parquet`, holds one row per symbol: the yearly rate
as a fraction (0.0089 = 0.89%), whether the broker lets the account sell it short, the date
read and the source. The only source is Futu's `get_margin_ratio` (research note
`docs/research/2026-12-08-stock-loan-rate.md`): today's rate for Brian's real securities
account, on the trading side of OpenD. The reader is off unless `FUTU_BORROW_RATES=1` is in
`.env`; it calls `get_margin_ratio` and `close` only, never an unlock or an order.

A rate read today is today's rate: the gate applies it to the whole history and says so. A
stock with no row, no rate (`'N/A'`) or a row older than `MAX_AGE_DAYS` gets the assumption
`fees.MOOMOO_STOCK_LOAN_RATE`.
"""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Dict, Iterable, Optional

import numpy as np
import pandas as pd

from .. import fees

log = logging.getLogger(__name__)

_REPO_ROOT = Path(__file__).resolve().parent.parent.parent
STORE_PATH = _REPO_ROOT / "data" / "cache" / "borrow_rates" / "rates.parquet"
COLUMNS = ["symbol", "rate", "shortable", "read_on", "source"]
SOURCE = "futu get_margin_ratio"
SETTING = "FUTU_BORROW_RATES"
MAX_AGE_DAYS = 30
CODES_PER_REQUEST = 100  # Futu: at most 100 stocks per request, 10 requests per 30 seconds
REQUEST_PAUSE = 3.1  # seconds between requests, so 10 never fall within 30 seconds


class ReaderOff(RuntimeError):
    """The Futu reader is switched off (the default)."""


# --- The store ---------------------------------------------------------------------------------

def read_store(path: Optional[Path] = None) -> pd.DataFrame:
    path = Path(path or STORE_PATH)
    if not path.exists():
        return pd.DataFrame(columns=COLUMNS)
    frame = pd.read_parquet(path)
    frame["read_on"] = pd.to_datetime(frame["read_on"]).dt.date
    return frame[COLUMNS]


def write_store(rows: pd.DataFrame, path: Optional[Path] = None) -> pd.DataFrame:
    """Replace the rows of the symbols in `rows`; keep the others. Returns the whole store."""
    path = Path(path or STORE_PATH)
    old = read_store(path)
    merged = pd.concat([old[~old["symbol"].isin(rows["symbol"])], rows[COLUMNS]], ignore_index=True)
    merged = merged.sort_values("symbol").reset_index(drop=True)
    path.parent.mkdir(parents=True, exist_ok=True)
    merged.assign(read_on=pd.to_datetime(merged["read_on"])).to_parquet(path, index=False)
    return merged


@dataclass
class Rates:
    rate: np.ndarray  # yearly fraction per symbol
    fetched: np.ndarray  # True where the rate came from the store
    shortable: np.ndarray  # False only where a fresh row says the stock may not be sold short
    read_on: Optional[date]  # the newest date among the rates used, None if none was


def rates_for(symbols: np.ndarray, store: pd.DataFrame, today: date,
              max_age_days: int = MAX_AGE_DAYS) -> Rates:
    """Each symbol's yearly rate and short permit; a missing or stale row is the assumption."""
    fresh = store[store["read_on"].map(lambda d: (today - d).days <= max_age_days)] if len(store) else store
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
        if pd.notna(row["rate"]):
            rate[i], fetched[i] = float(row["rate"]), True
            used.append(row["read_on"])
    return Rates(rate, fetched, shortable, max(used) if used else None)


# --- The Futu reader ---------------------------------------------------------------------------

def to_futu_code(symbol: str) -> str:
    """``0700.HK`` -> ``HK.00700``; a US symbol ``AAPL`` -> ``US.AAPL``."""
    if symbol.upper().endswith(".HK"):
        from stock_advisor.price_sources.futu import to_futu_code as hk_code

        return hk_code(symbol)
    return f"US.{symbol.upper()}"


def _number(value) -> float:
    """Futu leaves out a field as the string 'N/A'."""
    try:
        return float(value)
    except (TypeError, ValueError):
        return float("nan")


def from_margin_ratio(frame: pd.DataFrame, code_to_symbol: Dict[str, str], read_on: date) -> pd.DataFrame:
    """Store rows from a `get_margin_ratio` answer. `short_fee_rate` is in percent (0.89 =
    0.89%) and taken as yearly; only an explicit False in `is_short_permit` blocks a short."""
    rows = [{"symbol": code_to_symbol[r["code"]],
             "rate": _number(r["short_fee_rate"]) / 100,
             "shortable": str(r["is_short_permit"]).strip().lower() not in ("false", "0"),
             "read_on": read_on, "source": SOURCE}
            for r in frame.to_dict("records") if r["code"] in code_to_symbol]
    return pd.DataFrame(rows, columns=COLUMNS)


def enabled() -> bool:
    from stock_advisor.news.settings import get_setting

    return get_setting(SETTING) == "1"


def _port_open() -> bool:
    from stock_advisor.price_sources.futu import _port_open as port_open

    return port_open()


def _trade_context(market: str):
    """A securities trade context for one market. Used for `get_margin_ratio` only."""
    import futu

    from stock_advisor.price_sources.futu import HOST, PORT

    futu.SysConfig.set_all_thread_daemon(True)
    return futu.OpenSecTradeContext(filter_trdmarket=getattr(futu.TrdMarket, market), host=HOST, port=PORT)


def fetch(symbols: Iterable[str], read_on: date, pause: float = REQUEST_PAUSE) -> pd.DataFrame:
    """Today's rates for `symbols` from OpenD, one context per market, 100 codes a request.

    Raises ReaderOff unless the setting is on; a closed port or a refused request raises."""
    if not enabled():
        raise ReaderOff(f"the Futu stock-loan reader is off: set {SETTING}=1 in .env once OpenD is "
                        "logged in with the moomoo margin account (Brian's decision)")
    if not _port_open():
        from stock_advisor.price_sources.futu import FutuNotRunning

        raise FutuNotRunning("Futu OpenD is not running; no rates read")
    by_market: Dict[str, Dict[str, str]] = {}
    for symbol in symbols:
        by_market.setdefault("HK" if symbol.upper().endswith(".HK") else "US", {})[to_futu_code(symbol)] = symbol
    frames, first = [], True
    for market, codes in by_market.items():
        ctx = _trade_context(market)
        try:
            listed = list(codes)
            for start in range(0, len(listed), CODES_PER_REQUEST):
                if not first:
                    time.sleep(pause)
                first = False
                ret, data = ctx.get_margin_ratio(listed[start:start + CODES_PER_REQUEST])
                if ret != 0:
                    raise RuntimeError(f"Futu get_margin_ratio failed for {market}: {data}")
                frames.append(from_margin_ratio(data, codes, read_on))
        finally:
            ctx.close()
    log.info("read %d stock-loan rates", sum(len(f) for f in frames))
    return pd.concat(frames, ignore_index=True) if frames else pd.DataFrame(columns=COLUMNS)

