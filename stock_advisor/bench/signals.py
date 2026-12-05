"""Signals the bench can test, registered by name.

A signal is a function ``(table, horizon) -> score per row`` on the signal table
(`bench/table.py`): one row per symbol per date, the score aligned on the table's index. A
higher score means the stock is expected to do better. A signal may have several variants
(parameter choices); gate 4 measures overfitting across them, so every variant tried belongs
here, not only the best one.

The synthetic signals prove the bench (Task 1.4); round 1's real signals follow them (Task 4.1).
"""

from __future__ import annotations

import json
import logging
import sqlite3
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Dict, Optional, Tuple

import numpy as np
import pandas as pd

from .table import price_columns

log = logging.getLogger(__name__)

ScoreFn = Callable[[pd.DataFrame, str], pd.Series]


@dataclass(frozen=True)
class Signal:
    name: str
    family: str
    variants: Dict[str, ScoreFn] = field(default_factory=dict)
    # A pairs signal (buy the laggard, short its partner) also runs gate 3 long-short.
    pairs: bool = False
    # A market-level signal scored on index rows only: it needs a time-series test, not a
    # rank across stocks (the gate runner's rank IC needs at least 5 stocks a date).
    time_series: bool = False
    reason: str = ""


REGISTRY: Dict[str, Signal] = {}


def register(signal: Signal) -> Signal:
    if signal.name in REGISTRY:
        raise ValueError(f"signal {signal.name!r} is already registered")
    if not signal.variants:
        raise ValueError(f"signal {signal.name!r} has no variants")
    REGISTRY[signal.name] = signal
    return signal


def get(name: str) -> Signal:
    try:
        return REGISTRY[name]
    except KeyError:
        raise KeyError(f"no signal {name!r}; known: {sorted(REGISTRY)}") from None


def forward_column(horizon: str) -> str:
    """The table column holding the return after `horizon` ("1d", "5d", "1b")."""
    return f"fwd_{horizon}"


# --- Synthetic signals (bench proof only) -------------------------------------------------

def _seeded(table: pd.DataFrame, seed: int) -> np.random.Generator:
    # The same table and seed always give the same scores, so a test can be repeated.
    return np.random.default_rng([seed, len(table)])


def _random(seed: int) -> ScoreFn:
    def score(table: pd.DataFrame, horizon: str) -> pd.Series:
        return pd.Series(_seeded(table, seed).standard_normal(len(table)), index=table.index)
    return score


def _planted(strength: float, seed: int) -> ScoreFn:
    """Forward return plus noise: the signal knows part of what comes next.

    `strength` is the planted rank correlation, roughly: the forward return is scaled to unit
    variance per date and noise of variance (1/strength^2 - 1) is added.
    """
    def score(table: pd.DataFrame, horizon: str) -> pd.Series:
        fwd = table[forward_column(horizon)]
        z = (fwd - fwd.mean()) / fwd.std()
        noise = _seeded(table, seed).standard_normal(len(table)) * np.sqrt(1 / strength**2 - 1)
        return (z.fillna(0.0) + noise).rename("score")
    return score


register(Signal(
    name="synthetic_random", family="synthetic",
    variants={f"seed{i}": _random(i) for i in range(3)},
    reason="bench proof: pure noise must fail",
))
register(Signal(
    name="synthetic_planted", family="synthetic",
    # Strong on purpose: at the default cost (about 2.2% a round trip on the smallest real
    # trade) a 5-day signal needs a rank correlation near 0.8 to pass gate 4's double cost.
    variants={"ic80": _planted(0.80, 1), "ic70": _planted(0.70, 2), "ic90": _planted(0.90, 3)},
    reason="bench proof: a planted edge must pass",
))
register(Signal(
    name="synthetic_planted_pairs", family="synthetic",
    variants={"ic80": _planted(0.80, 4)}, pairs=True,
    reason="bench proof: the long-short gate 3 runs for pairs signals",
))


def synthetic_table(n_symbols: int = 40, start: str = "2016-01-01", end: str = "2026-06-30",
                    seed: int = 0) -> pd.DataFrame:
    """A daily signal table of random-walk prices, half Hong Kong and half US symbols, with the
    same price columns the real builder writes (`table.price_columns`)."""
    rng = np.random.default_rng(seed)
    sessions = pd.bdate_range(start, end)
    frames = []
    for i in range(n_symbols):
        market = "HK" if i % 2 == 0 else "US"
        symbol = f"{i:04d}.HK" if market == "HK" else f"SYN{i}"
        log_close = np.cumsum(rng.normal(0.0003, 0.015, len(sessions)))
        close = 100 * np.exp(log_close)
        open_ = close * np.exp(rng.normal(0, 0.004, len(sessions)))
        bars = pd.DataFrame({
            "open": open_, "high": np.maximum(open_, close) * 1.005,
            "low": np.minimum(open_, close) * 0.995, "close": close,
            "volume": rng.integers(1_000, 100_000, len(sessions)).astype(float),
        }, index=sessions)
        frame = price_columns(bars)
        frame.insert(0, "source", "synthetic")
        frame.insert(0, "market", market)
        frame.insert(0, "symbol", symbol)
        frame.index.name = "date"
        frames.append(frame.reset_index())
    return pd.concat(frames, ignore_index=True)


# --- Round 1 (Task 4.1) ----------------------------------------------------------------------
# Each signal reads columns of the daily table (`bench/table.py`) and is causal: a row's score
# uses only what was public at that row's close. Variants are few and fixed (at most 4), since
# gate 4 counts them. Reasons quote the research file (docs/research/
# 2026-11-10-strategy-verification.md, section 4) or the plan that asked for the signal.

FILING_COLUMN = "filing_8k"  # comma-joined 8-K item numbers made public on the row's session
US_CLOSE = pd.Timedelta(hours=16)  # 16:00 New York: a filing after it counts on the next session
CFTC_SYMBOLS = ("^GSPC", "^NDX")


def _by_symbol(table: pd.DataFrame, fn: Callable[[pd.DataFrame], pd.Series]) -> pd.Series:
    """Apply `fn` to each symbol's rows in date order; the result is aligned on `table.index`."""
    ordered = table.sort_values(["symbol", "date"], kind="stable")
    parts = [fn(rows) for _, rows in ordered.groupby("symbol", sort=False)]
    if not parts:
        return pd.Series(np.nan, index=table.index, dtype=float)
    return pd.concat(parts).reindex(table.index).astype(float)


def _only(score: pd.Series, keep: pd.Series) -> pd.Series:
    return score.where(keep).astype(float).rename("score")


def _column(name: str, sign: float = 1.0) -> ScoreFn:
    def score(table: pd.DataFrame, horizon: str) -> pd.Series:
        return (sign * table[name].astype(float)).rename("score")
    return score


# Current rule: buy when the close is low within its own past year (price_analysis).
register(Signal(
    name="rule_zscore", family="valuation_rule",
    variants={"z": _column("rule_z", -1.0), "pct": _column("rule_pct", -1.0)},
    reason="The dashboard's current rule buys a close that is low within its own past year; "
           "it has never been tested, so it goes through the gates like any candidate.",
))


def _momentum(months: int) -> ScoreFn:
    def score(table: pd.DataFrame, horizon: str) -> pd.Series:
        def one(rows: pd.DataFrame) -> pd.Series:
            close = rows["close"]
            return close.shift(21) / close.shift(21 * months) - 1  # skips the last month
        return _by_symbol(table, one).rename("score")
    return score


register(Signal(
    name="past_year_winners", family="momentum",
    variants={"12_1": _momentum(12), "6_1": _momentum(6)},
    reason="3 to 12 month winners keep winning (Jegadeesh and Titman 1993); Brian's "
           "last-year's-best rule in its broad, testable form (research 4a). The last month is "
           "skipped because one-month returns reverse.",
))

register(Signal(
    name="reversal", family="reversal",
    variants={"1m": _column("ret_21d", -1.0), "1w": _column("ret_5d", -1.0)},
    reason="Last month's losers tend to rebound; the research warns the profit falls below "
           "likely costs (Avramov, Chordia, Goyal 2006), which gate 3 checks.",
))


def _above_ma200(table: pd.DataFrame, horizon: str) -> pd.Series:
    dist = table["dist_ma200"].astype(float)
    return (dist > 0).astype(float).where(dist.notna()).rename("score")


register(Signal(
    name="ma200_rule", family="trend",
    variants={"above": _above_ma200, "distance": _column("dist_ma200")},
    reason="The 200-day rule: hold a stock while its close is above its 200-day average, a "
           "common trend rule that the milestone lists among the price candidates.",
))


def _insider_buy_only(table: pd.DataFrame, horizon: str) -> pd.Series:
    return table["insider_net_90d"].astype(float).clip(lower=0.0).rename("score")


register(Signal(
    name="insider_buying", family="insider",
    variants={"net": _column("insider_net_90d"), "buy_only": _insider_buy_only},
    reason="Insider purchases carry information, sales do not (Lakonishok and Lee 2001); "
           "usable long-only. US stocks only (Form 4, dated by filing date).",
))


def _days_to_cover(table: pd.DataFrame, horizon: str) -> pd.Series:
    def one(rows: pd.DataFrame) -> pd.Series:
        return rows["short_position"] / rows["volume"].rolling(63, min_periods=21).mean()
    return (-_by_symbol(table, one)).rename("score")


def _short_change(table: pd.DataFrame, horizon: str) -> pd.Series:
    def one(rows: pd.DataFrame) -> pd.Series:
        pos = rows["short_position"]
        return pos / pos.shift(20) - 1
    return (-_by_symbol(table, one)).rename("score")


register(Signal(
    name="sfc_short_position", family="short_interest",
    # Issued shares are not in the table yet, so the share of issued shares cannot be used;
    # days of volume to cover the position stands in for it.
    variants={"days_to_cover": _days_to_cover, "change_4w": _short_change},
    reason="Heavily shorted stocks lag by 1.16% over 20 days (Boehmer, Jones, Zhang 2008); "
           "long-only, short interest serves only as a list to avoid (research section 4). "
           "Hong Kong stocks only (SFC weekly positions, dated by publication).",
))


def _cftc_level(table: pd.DataFrame, horizon: str) -> pd.Series:
    def one(rows: pd.DataFrame) -> pd.Series:
        pct = rows["cot_net_pct_oi"]
        mean, std = pct.rolling(756, min_periods=252).mean(), pct.rolling(756, min_periods=252).std()
        return -(pct - mean) / std  # crowded speculator positioning is read as contrarian
    return _only(_by_symbol(table, one), table["symbol"].isin(CFTC_SYMBOLS))


def _cftc_change(table: pd.DataFrame, horizon: str) -> pd.Series:
    def one(rows: pd.DataFrame) -> pd.Series:
        return rows["cot_net_pct_oi"].diff(20)
    return _only(_by_symbol(table, one), table["symbol"].isin(CFTC_SYMBOLS))


register(Signal(
    name="cftc_positioning", family="positioning",
    variants={"level_contrarian": _cftc_level, "change_4w": _cftc_change},
    time_series=True,
    reason="Speculators' net futures position (CFTC, dated by the Friday release) may lead the "
           "index: crowded positions reverse, fresh buying continues. Index level only, a "
           "time-series test on the S&P 500 and the Nasdaq-100.",
))


# 8-K filings (the filing kind of candidate, proposal 2026-12-05 section 6.3).

def filing_events(conn) -> pd.DataFrame:
    """8-K filings in the news store: symbol, public_at (UTC), items (tuple of item numbers).

    Item numbers come from `event_items` (live feed) or the "Items: 2.02, 9.01" summary
    (history); filings before 2004-08-23 have none. A filing stamped at exactly 00:00 UTC has a
    date only (`edgar.py`).
    """
    rows = pd.read_sql_query(
        "SELECT symbols, event_items, summary, published_at FROM items WHERE source = 'edgar'", conn)
    out = []
    for r in rows.itertuples(index=False):
        items = json.loads(r.event_items or "[]")
        if not items and (r.summary or "").startswith("Items:"):
            items = [i.strip() for i in r.summary[len("Items:"):].split(",") if i.strip()]
        for symbol in json.loads(r.symbols or "[]"):
            out.append((symbol, pd.Timestamp(r.published_at).tz_convert("UTC"), tuple(items)))
    return pd.DataFrame(out, columns=["symbol", "public_at", "items"])


def add_filing_column(table: pd.DataFrame, events: pd.DataFrame) -> pd.DataFrame:
    """The table with `filing_8k`: item numbers of the 8-Ks that became public on each session.

    A filing counts on the first session whose 16:00 New York close comes after it; one known
    by date only counts on the next session after that date. Rows with no filing hold "".
    """
    out = table.copy()
    out[FILING_COLUMN] = ""
    if events.empty:
        return out
    local = events["public_at"].dt.tz_convert("America/New_York")
    date_only = events["public_at"].dt.strftime("%H:%M:%S") == "00:00:00"
    day = local.dt.tz_localize(None).dt.normalize()
    after_close = (local.dt.tz_localize(None) - day) >= US_CLOSE
    known = pd.DataFrame({
        "symbol": events["symbol"].to_numpy(),
        # Date-only stamps: the UTC date is the filing date; count it from the next day.
        "key": np.where(date_only, events["public_at"].dt.tz_localize(None).dt.normalize()
                        + pd.Timedelta(days=1), day + pd.to_timedelta(after_close.astype(int), "D")),
        "items": [",".join(i) or "-" for i in events["items"]],  # "-": a filing with no item numbers
    }).astype({"key": "datetime64[ns]"}).sort_values("key")
    rows = pd.DataFrame({"row": table.index, "symbol": table["symbol"].to_numpy(),
                         "date": pd.to_datetime(table["date"]).astype("datetime64[ns]")})
    rows = rows.sort_values("date")
    # Each filing goes to the first session of its symbol on or after its key day.
    hit = pd.merge_asof(known, rows, left_on="key", right_on="date", by="symbol", direction="forward")
    hit = hit.dropna(subset=["row"])
    joined = hit.groupby("row")["items"].agg(",".join)
    out.loc[joined.index.astype(table.index.dtype), FILING_COLUMN] = joined.to_numpy()
    return out


STOCK_MARKETS = ("HK", "US")  # the gate runner ranks stocks; index rows (market OTHER) are dropped


def stock_table(table: pd.DataFrame, news_db) -> pd.DataFrame:
    """Hong Kong and US stock rows of ``table`` with the `filing_8k` column, as a real run needs.

    ``news_db``: the news store, opened read-only; when missing, every filing score is 0.
    """
    table = table[table["market"].isin(STOCK_MARKETS)].reset_index(drop=True)
    if Path(news_db).exists():
        conn = sqlite3.connect(f"file:{Path(news_db).as_posix()}?mode=ro", uri=True)
        try:
            events = filing_events(conn)
        finally:
            conn.close()
    else:
        log.warning("no news store at %s: filing_8k scores are all 0", news_db)
        events = pd.DataFrame(columns=["symbol", "public_at", "items"])
    return add_filing_column(table, events)


def _filed(table: pd.DataFrame, items: Optional[Tuple[str, ...]]) -> pd.Series:
    """1 where a matching 8-K became public on the row's session, 0 on other US rows, NaN
    elsewhere. `items` None matches any 8-K."""
    if FILING_COLUMN not in table:
        raise KeyError(f"table has no {FILING_COLUMN!r} column; add it with add_filing_column")
    text = table[FILING_COLUMN].fillna("")
    hit = text != "" if items is None else text.apply(lambda s: any(i in s.split(",") for i in items))
    return hit.astype(float).where(table["market"] == "US")


def _move_weight(table: pd.DataFrame) -> pd.Series:
    """Direction of the filing session's move when it was more than twice its usual size
    (median absolute daily return of the 30 sessions before), else 0. The same factor as the
    candidate table's weight (`news/candidates.py`, PRICE_FACTOR)."""
    def one(rows: pd.DataFrame) -> pd.Series:
        ret = rows["ret_1d"]
        usual = ret.abs().shift(1).rolling(30, min_periods=20).median()
        return np.sign(ret).where(ret.abs() > 2.0 * usual, 0.0)
    return _by_symbol(table, one)


def _filing(items: Optional[Tuple[str, ...]], weighted: bool) -> ScoreFn:
    def score(table: pd.DataFrame, horizon: str) -> pd.Series:
        filed = _filed(table, items)
        if weighted:
            # The move gives the filing a direction; a filing without a big move scores 0.
            filed = filed * _move_weight(table).reindex(table.index)
        return filed.rename("score")
    return score


register(Signal(
    name="filing_8k", family="filings",
    variants={"any": _filing(None, False), "any_weighted": _filing(None, True),
              "results_202": _filing(("2.02",), False),
              "results_202_weighted": _filing(("2.02",), True)},
    reason="An 8-K is live information that arrives before most news (proposal 2026-12-05, "
           "section 6.3); results filings (item 2.02) drift afterwards in older data (Bernard "
           "and Thomas 1989, faded for large stocks since 2006). With and without move weight, "
           "as the proposal asks the bench to compare.",
))
