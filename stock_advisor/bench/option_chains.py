"""Nightly summaries of US stocks' option chains, kept as read (round 30).

Source: `yfinance.Ticker(symbol).options` (the expiry list) and `.option_chain(expiry)` (Yahoo
`v7/finance/options`). Yahoo keeps no history of option chains, so the store only exists if we
record it night by night. The probe `docs/research/2026-12-13-option-chain-probe.md` says what
the fields hold at the hour the nightly run reads them.

Per stock and night: the nearest expiry at least 7 days after the run date and the nearest at
least 20 days after (one row if they are the same expiry). One row per stock, run date and expiry.
The store only grows: a load adds rows whose (symbol, run_date, expiry) it does not hold and never
changes a stored row, so a rerun the same night adds nothing and skips the stocks already read.
A missing value stays empty (NaN or ""), never zero.
"""

from __future__ import annotations

import logging
import os
import time
from dataclasses import dataclass, field
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Callable, Iterable, List, Optional

import pandas as pd

log = logging.getLogger(__name__)

KEY = ["symbol", "run_date", "expiry"]
NEAR_DAYS, FAR_DAYS = 7, 20
# The four contracts summarised: (name, side, strike as a share of the spot).
CONTRACTS = [("atm_call", "calls", 1.0), ("atm_put", "puts", 1.0),
             ("put_90", "puts", 0.9), ("call_110", "calls", 1.1)]
IV_COLUMNS = {"atm_call": "atm_iv_call", "atm_put": "atm_iv_put",
              "put_90": "iv_put_90", "call_110": "iv_call_110"}
TEXT = KEY + ["read_at", "spot_source"] + [f"{n}_last_trade" for n, _, _ in CONTRACTS]
COLUMNS = (KEY + ["read_at", "spot", "spot_source", "call_volume", "put_volume",
                  "call_open_interest", "put_open_interest", "contracts"]
           + list(IV_COLUMNS.values())
           + [f"{n}_{part}" for n, _, _ in CONTRACTS for part in ("strike", "bid", "ask", "last_trade")])
STORE_NAME = "summary.parquet"
# Yahoo sends an implied volatility of 0 (or 0.00001) for a contract with no quote: the probe of
# 2026-12-13 found 0 exactly where bid and ask were empty. No listed stock option trades below
# 0.1%, so anything under it is stored empty.
IV_FLOOR = 0.001


def empty_store() -> pd.DataFrame:
    return pd.DataFrame({c: pd.Series(dtype="object" if c in TEXT else "float64") for c in COLUMNS})


def pick_expiries(expiries: Iterable[str], run_date: str) -> List[str]:
    """The nearest expiry at least NEAR_DAYS after the run date and the nearest at least
    FAR_DAYS after; one expiry if both are the same, none if the list ends too soon."""
    day = date.fromisoformat(run_date)
    ahead = sorted((date.fromisoformat(e) - day).days for e in expiries)
    out = []
    for floor in (NEAR_DAYS, FAR_DAYS):
        days = next((d for d in ahead if d >= floor), None)
        if days is not None:
            iso = date.fromordinal(day.toordinal() + days).isoformat()
            if iso not in out:
                out.append(iso)
    return out


def _sum(df: pd.DataFrame, col: str) -> float:
    """Yahoo leaves volume empty for a contract with no trade; all empty gives empty, not 0."""
    return float(pd.to_numeric(df[col], errors="coerce").sum(min_count=1)) if len(df) else float("nan")


def _contracts(calls: pd.DataFrame, puts: pd.DataFrame) -> float:
    """Contracts with open interest above zero; empty when no contract of the expiry has the figure."""
    oi = [pd.to_numeric(d["openInterest"], errors="coerce") for d in (calls, puts)]
    if all(o.isna().all() for o in oi):
        return float("nan")
    return float(sum(int((o > 0).sum()) for o in oi))


def _quote(value) -> float:
    """A bid or ask of 0 is Yahoo's "no quote": empty."""
    v = _num(value)
    return v if v > 0 else float("nan")


def _nearest(df: pd.DataFrame, target: float) -> Optional[pd.Series]:
    """The contract whose strike is nearest the target; the lower strike on a tie."""
    if df is None or not len(df) or pd.isna(target):
        return None
    order = df.assign(_d=(df["strike"] - target).abs()).sort_values(["_d", "strike"], kind="stable")
    return order.iloc[0]


def _num(value) -> float:
    return float(value) if value is not None and pd.notna(value) else float("nan")


def _stamp(value) -> str:
    if value is None or pd.isna(value):
        return ""
    ts = pd.Timestamp(value)
    ts = ts.tz_localize("UTC") if ts.tzinfo is None else ts.tz_convert("UTC")
    return ts.strftime("%Y-%m-%d %H:%M:%S")


def summarize(symbol: str, run_date: str, read_at: str, expiry: str,
              calls: pd.DataFrame, puts: pd.DataFrame, underlying: Optional[dict]) -> dict:
    """One store row from one expiry's chain. The spot is the quote Yahoo sends with the chain
    (`regularMarketPrice`); `spot_source` names it with the quote's market state (PRE, REGULAR,
    CLOSED...), which says whether the read came before or after the US open."""
    calls = calls if calls is not None else pd.DataFrame(columns=["strike", "volume", "openInterest"])
    puts = puts if puts is not None else pd.DataFrame(columns=["strike", "volume", "openInterest"])
    quote = underlying or {}
    spot = _num(quote.get("regularMarketPrice"))
    row = {"symbol": symbol, "run_date": run_date, "expiry": expiry, "read_at": read_at,
           "spot": spot,
           "spot_source": f"regularMarketPrice ({quote.get('marketState', '')})" if pd.notna(spot) else "",
           "call_volume": _sum(calls, "volume"), "put_volume": _sum(puts, "volume"),
           "call_open_interest": _sum(calls, "openInterest"), "put_open_interest": _sum(puts, "openInterest"),
           "contracts": _contracts(calls, puts)}
    sides = {"calls": calls, "puts": puts}
    for name, side, share in CONTRACTS:
        c = _nearest(sides[side], spot * share)
        iv = _num(None if c is None else c.get("impliedVolatility"))
        row[IV_COLUMNS[name]] = iv if iv >= IV_FLOOR else float("nan")
        row[f"{name}_strike"] = _num(None if c is None else c.get("strike"))
        row[f"{name}_bid"] = _quote(None if c is None else c.get("bid"))
        row[f"{name}_ask"] = _quote(None if c is None else c.get("ask"))
        row[f"{name}_last_trade"] = _stamp(None if c is None else c.get("lastTradeDate"))
    return row


def _utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


def fetch(symbol: str, run_date: str, wait: Callable[[], None] = lambda: None,
          ticker: Callable = None, now: Callable[[], str] = _utc_now) -> Optional[List[dict]]:
    """The store rows for one stock, or None when it gives no answer (an error, no options, or
    no expiry far enough). `wait` runs before every request after the first."""
    if ticker is None:
        import yfinance as yf

        ticker = yf.Ticker
    try:
        t = ticker(symbol)
        wait()  # the expiry list is a request of its own
        expiries = pick_expiries(t.options or (), run_date)
        rows = []
        for expiry in expiries:
            wait()
            chain = t.option_chain(expiry)
            if chain.calls is None and chain.puts is None:
                continue
            rows.append(summarize(symbol, run_date, now(), expiry, chain.calls, chain.puts, chain.underlying))
    except Exception as exc:  # the library raises many kinds for a refused or missing answer
        log.warning("no answer for one stock: %s", type(exc).__name__)
        return None
    return rows or None


@dataclass
class LoadResult:
    store: pd.DataFrame
    loaded: List[str] = field(default_factory=list)
    no_answer: List[str] = field(default_factory=list)
    skipped_done: int = 0
    added: int = 0


def load(symbols: Iterable[str], out_dir: Path, run_date: str,
         fetch_one: Callable[..., Optional[List[dict]]] = fetch,
         pause: float = 0.5, sleep: Callable[[float], None] = time.sleep) -> LoadResult:
    """Read each stock once per run date and save after each one. A stock that already has rows
    for this run date is skipped, so a stopped load resumes where it stopped and a rerun adds
    nothing. Requests are `pause` seconds apart."""
    out_dir.mkdir(parents=True, exist_ok=True)
    store_path = out_dir / STORE_NAME
    store = pd.read_parquet(store_path) if store_path.exists() else empty_store()
    done = set(store.loc[store["run_date"] == run_date, "symbol"])
    result = LoadResult(store=store)
    started = False

    def wait() -> None:
        nonlocal started
        if started:
            sleep(pause)
        started = True

    for symbol in symbols:
        if symbol in done:
            result.skipped_done += 1
            continue
        rows = fetch_one(symbol, run_date, wait)
        if not rows:
            result.no_answer.append(symbol)
            continue
        new = pd.DataFrame(rows).reindex(columns=COLUMNS).astype(empty_store().dtypes.to_dict())
        held = set(store[KEY].itertuples(index=False, name=None))
        new = new[[k not in held for k in new[KEY].itertuples(index=False, name=None)]]
        store = pd.concat([store, new], ignore_index=True) if len(store) else new.reset_index(drop=True)
        result.added += len(new)
        result.loaded.append(symbol)
        # Write beside the store, then swap: a stop mid-write never corrupts the only copy.
        tmp = store_path.with_name(store_path.name + ".tmp")
        store.to_parquet(tmp, index=False)
        os.replace(tmp, store_path)
    result.store = store
    return result
