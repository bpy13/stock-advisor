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

from stock_advisor.fees import BROKERS
from stock_advisor.news.label import PROMPT_VERSION

from .table import _LOCAL_TZ, price_columns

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
    # An event signal scores only the stocks with an event (a filing, a story): gate 3 buys
    # only stocks scored above 0 (and shorts only those below 0), never filler from the rest.
    # Set by hand, never inferred from the scores: a 0/1 rule on every stock is not an event.
    event: bool = False
    # Banded holding (round 6 Task 1.2): variant -> exit mark. Gate 3 keeps a stock it holds
    # until its rank leaves this top fraction; a variant not named here has no exit mark.
    exits: Dict[str, float] = field(default_factory=dict)
    # Round 8 Task 1.2: variant -> (broker, trade size in HK$). Gates 3 to 5 charge that broker's
    # fees at that trade size; a variant not named here pays `gates.default_cost_pct`.
    costs: Dict[str, Tuple[str, float]] = field(default_factory=dict)
    # Round 8 Task 1.2: variant -> k. Gate 3 holds a basket of at most k stocks, each 1/k of it,
    # instead of a fitted top fraction (`gates.basket_holdings`).
    positions: Dict[str, int] = field(default_factory=dict)


REGISTRY: Dict[str, Signal] = {}


def register(signal: Signal) -> Signal:
    if signal.name in REGISTRY:
        raise ValueError(f"signal {signal.name!r} is already registered")
    if not signal.variants:
        raise ValueError(f"signal {signal.name!r} has no variants")
    if set(signal.exits) - set(signal.variants) or not all(0 < m <= 1 for m in signal.exits.values()):
        raise ValueError(f"signal {signal.name!r}: exit marks need known variants and values in (0, 1]")
    if set(signal.costs) - set(signal.variants) or not all(
            broker in BROKERS and size > 0 for broker, size in signal.costs.values()):
        raise ValueError(f"signal {signal.name!r}: costs need known variants, a broker in {BROKERS} and a size")
    if set(signal.positions) - set(signal.variants) or not all(
            isinstance(k, int) and k >= 1 for k in signal.positions.values()):
        raise ValueError(f"signal {signal.name!r}: positions need known variants and a whole number >= 1")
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


def _momentum(months: int, skip: int = 1) -> ScoreFn:
    """Return from `months` months back up to `skip` months back (21 sessions a month)."""
    def score(table: pd.DataFrame, horizon: str) -> pd.Series:
        def one(rows: pd.DataFrame) -> pd.Series:
            close = rows["close"]
            return close.shift(21 * skip) / close.shift(21 * months) - 1
        return _by_symbol(table, one).rename("score")
    return score


register(Signal(
    name="past_year_winners", family="momentum",
    # 3_0 (round 2, the owner's share 18): the last 63 sessions, the last month not skipped.
    variants={"12_1": _momentum(12), "6_1": _momentum(6), "3_0": _momentum(3, skip=0)},
    reason="3 to 12 month winners keep winning (Jegadeesh and Titman 1993); the owner's "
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


# Per-stock news (round 2, Task 1.4): labelled stories linked to a stock, per session.

NEWS_COLUMNS = ("news_n", "news_sev", "news_types", "news_tone", "news_last")
SESSION_CLOSE = pd.Timedelta(hours=16)  # 16:00 local in both Hong Kong and New York


def news_events(conn) -> pd.DataFrame:
    """New, relevant, exactly timed stories linked to a stock: one row per story and symbol.

    Columns: symbol, public_at (UTC), severity (1-3), event_type, tone (FinBERT positive minus
    negative probability; NaN when the story has no score). Source `edgar` is left out: its 8-Ks
    are the `filing_8k` signal already, so the two never count one filing twice.
    """
    rows = pd.read_sql_query(
        "SELECT i.symbols, i.published_at, l.severity, l.event_type, "
        "s.tone_pos - s.tone_neg AS tone "
        "FROM items i JOIN labels l ON l.item_id = i.id AND l.prompt_version = ? "
        "LEFT JOIN scores s ON s.item_id = i.id "
        "WHERE i.link_state = 'linked' AND i.source != 'edgar' AND i.time_precision = 'exact' "
        "AND l.status = 'ok' AND l.relevant = 1 AND l.novelty = 'new'",
        conn, params=(PROMPT_VERSION,))
    out = [(symbol, r.published_at, r.severity, r.event_type, r.tone)
           for r in rows.itertuples(index=False) for symbol in json.loads(r.symbols or "[]")]
    events = pd.DataFrame(out, columns=["symbol", "public_at", "severity", "event_type", "tone"])
    events["public_at"] = pd.to_datetime(events["public_at"], utc=True, format="ISO8601")
    events["tone"] = events["tone"].astype(float)
    return events


def add_news_columns(table: pd.DataFrame, events: pd.DataFrame) -> pd.DataFrame:
    """The table with `news_n`, `news_sev`, `news_types` and `news_tone` per session.

    A story counts on the first session of its stock whose 16:00 close (the stock's own market
    clock) comes after it: 12:30 Hong Kong counts that day, 16:30 New York the next session.
    Like `reactions.py`, a story at exactly 16:00 counts on the next session. A story before the
    stock's first row has no previous close in the table and is dropped. A session with no story
    has `news_n` 0, `news_sev` 0, `news_types` "" and `news_tone` NaN. `news_last` is the time
    (UTC) of the session's last story, when its tone became known (NaT without a story).
    """
    out = table.copy()
    out["news_n"], out["news_sev"], out["news_types"], out["news_tone"] = 0, 0, "", np.nan
    out["news_last"] = pd.Series(pd.NaT, index=out.index, dtype="datetime64[ns, UTC]")
    if events.empty:
        return out
    rows = pd.DataFrame({"row": table.index, "symbol": table["symbol"].to_numpy(),
                         "market": table["market"].to_numpy(),
                         "date": pd.to_datetime(table["date"]).astype("datetime64[ns]")})
    hits = []
    for market, tz in _LOCAL_TZ.items():
        mine = rows[rows["market"] == market].sort_values("date")
        ev = events[events["symbol"].isin(mine["symbol"].unique())]
        if ev.empty:
            continue
        local = ev["public_at"].dt.tz_convert(tz).dt.tz_localize(None)
        day = local.dt.normalize()
        key = (day + pd.to_timedelta((local - day >= SESSION_CLOSE).astype(int), "D"))
        ev = ev.assign(key=key.astype("datetime64[ns]")).sort_values("key")
        first = ev["symbol"].map(mine.groupby("symbol")["date"].min())
        ev = ev[ev["key"] >= first]
        hit = pd.merge_asof(ev, mine[["row", "symbol", "date"]], left_on="key", right_on="date",
                            by="symbol", direction="forward")
        hits.append(hit.dropna(subset=["row"]))
    if not hits:
        return out
    hit = pd.concat(hits)
    per_row = hit.groupby("row").agg(
        news_n=("symbol", "size"), news_sev=("severity", "max"), news_tone=("tone", "mean"),
        news_last=("public_at", "max"),
        news_types=("event_type", lambda s: ",".join(sorted(set(s.dropna())))))
    idx = per_row.index.astype(table.index.dtype)
    for col in NEWS_COLUMNS:
        out.loc[idx, col] = per_row[col].to_numpy()
    return out


STOCK_MARKETS = ("HK", "US")  # the gate runner ranks stocks; index rows (market OTHER) are dropped
INDEX_SYMBOLS = ("^GSPC", "^NDX", "^HSI")  # the indices `index_trend` times


def stock_table(table: pd.DataFrame, news_db) -> pd.DataFrame:
    """Hong Kong and US stock rows of ``table`` with the `filing_8k` and news columns.

    ``news_db``: the news store, opened read-only; when missing, every filing score is 0 and
    no session has news.
    """
    table = table[table["market"].isin(STOCK_MARKETS)].reset_index(drop=True)
    if Path(news_db).exists():
        conn = sqlite3.connect(f"file:{Path(news_db).as_posix()}?mode=ro", uri=True)
        try:
            events = filing_events(conn)
            news = news_events(conn)
        finally:
            conn.close()
    else:
        log.warning("no news store at %s: filing_8k scores are all 0, no news", news_db)
        events = pd.DataFrame(columns=["symbol", "public_at", "items"])
        news = pd.DataFrame(columns=["symbol", "public_at", "severity", "event_type", "tone"])
    return add_news_columns(add_filing_column(table, events), news)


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
    event=True,
))


# --- Round 2 (plan 2026-12-07, Task 2.1) -----------------------------------------------------
# Variants and horizons are fixed by the plan; the ledger rows were written before any run.

register(Signal(
    name="overnight", family="overnight",
    variants={"overnight_20d": _column("overnight_20d"),
              "spread_20d": lambda table, horizon: (
                  table["overnight_20d"].astype(float) - table["intraday_20d"].astype(float)
              ).rename("score")},
    reason="The owner's share 28: a stock's overnight returns persist (Lou, Polk, Skouras 2019, "
           "'A tug of war: overnight versus intraday expected returns', Journal of Financial "
           "Economics 134(1)); the spread variant also uses the reversal between overnight and "
           "intraday returns they report.",
))


def _news(keep: Callable[[pd.DataFrame], pd.Series], move: bool) -> ScoreFn:
    """`news_tone` (or, with `move`, the session's close-to-close return) on sessions `keep`
    selects; NaN on every other session, like a stock with no such story."""
    def score(table: pd.DataFrame, horizon: str) -> pd.Series:
        value = table["ret_1d" if move else "news_tone"].astype(float)
        return _only(value, keep(table))
    return score


def _severe(table: pd.DataFrame) -> pd.Series:
    return table["news_sev"] == 3


def _has_type(*types: str) -> Callable[[pd.DataFrame], pd.Series]:
    def keep(table: pd.DataFrame) -> pd.Series:
        return table["news_types"].fillna("").apply(lambda s: any(t in s.split(",") for t in types))
    return keep


# The three news signals: too few stocks a session for the rank test (Task 1.4), so the news
# job tests them as a per-stock event study (round 2, Task 3.2a).
register(Signal(
    name="news_severe", family="news",
    variants={"tone": _news(_severe, False), "move": _news(_severe, True)},
    reason="A top-severity new story is rare live information; the owner 2026-11-10: capture "
           "news-induced swings. The move variant: the price move only adds weight to a signal "
           "the story raised (decision 2026-12-05).",
    event=True,
))
register(Signal(
    name="news_results", family="news",
    variants={"tone": _news(_has_type("results", "guidance"), False),
              "move": _news(_has_type("results", "guidance"), True)},
    reason="Drift after results (milestone backlog), from news stories this time, not 8-K "
           "filings: sessions with a results or guidance story.",
    event=True,
))
register(Signal(
    name="news_deal_rating", family="news",
    variants={"tone": _news(_has_type("deal", "rating"), False),
              "move": _news(_has_type("deal", "rating"), True)},
    reason="Deals and rating changes are dated, stock-specific events with published drift: "
           "sessions with a deal or rating story.",
    event=True,
))


def _index_trend(days: int) -> ScoreFn:
    def score(table: pd.DataFrame, horizon: str) -> pd.Series:
        def one(rows: pd.DataFrame) -> pd.Series:
            close = rows["close"]
            return close / close.rolling(days).mean() - 1
        index_rows = table[table["symbol"].isin(INDEX_SYMBOLS)]
        return _by_symbol(index_rows, one).reindex(table.index).rename("score")
    return score


register(Signal(
    name="index_trend", family="index_timing",
    variants={"ma200": _index_trend(200), "ma100": _index_trend(100), "ma50": _index_trend(50)},
    time_series=True,
    reason="The owner's share 14: hold the index only above its trend line; the three lengths are "
           "the sweep the share asks for, fixed in advance. S&P 500, Nasdaq-100 and Hang Seng.",
))


# --- Round 3 (plan 2026-12-07 round 3, Task 1.2) ---------------------------------------------
# Links between stocks: a stock that lags its most correlated peers. Peers are chosen once per
# calendar month and market from the 252 sessions before the month, so nothing after a row's
# session is used.

PEER_WINDOW = 252  # sessions of daily returns behind each month's peer choice
PEER_MIN_SHARED = 200  # sessions both stocks must have in the window to count as peers


def peer_table(table: pd.DataFrame, n_peers: int) -> pd.DataFrame:
    """Each stock's `n_peers` most correlated stocks of its own market, per calendar month.

    Columns: market, month (first day), symbol, peers (tuple, most correlated first). The
    window is the market's last `PEER_WINDOW` sessions before the month; a pair needs
    `PEER_MIN_SHARED` shared sessions in it. A stock with fewer than `n_peers` such partners has
    no row. Index symbols are never peers and get no peers.
    """
    out = []
    dates = pd.to_datetime(table["date"])
    for market in STOCK_MARKETS:
        mine = (table["market"] == market) & ~table["symbol"].isin(INDEX_SYMBOLS)
        if not mine.any():
            continue
        ret = (pd.DataFrame({"date": dates[mine], "symbol": table.loc[mine, "symbol"],
                             "r": table.loc[mine, "ret_1d"].astype(float)})
               .pivot_table(index="date", columns="symbol", values="r", aggfunc="last")
               .sort_index())
        sessions = ret.index
        for month in sessions.to_period("M").unique():
            start = month.start_time
            before = int(sessions.searchsorted(start))  # sessions strictly before the month
            if before < PEER_MIN_SHARED:
                continue
            window = ret.iloc[max(0, before - PEER_WINDOW):before]
            window = window.loc[:, window.notna().sum() >= PEER_MIN_SHARED]
            if window.shape[1] <= n_peers:
                continue
            corr = window.corr(min_periods=PEER_MIN_SHARED).to_numpy(copy=True)
            np.fill_diagonal(corr, np.nan)
            names = window.columns.to_numpy()
            for i, symbol in enumerate(names):
                row = corr[i]
                valid = np.flatnonzero(~np.isnan(row))
                if len(valid) < n_peers:
                    continue
                top = valid[np.argsort(-row[valid], kind="stable")[:n_peers]]
                out.append((market, start, symbol, tuple(names[top])))
    return pd.DataFrame(out, columns=["market", "month", "symbol", "peers"])


def _peer_lag(n_peers: int) -> ScoreFn:
    """Mean `ret_5d` of the stock's peers at the row's session minus its own: positive when
    the stock lags its peers. NaN when it has no peers that month or no peer has a `ret_5d`."""
    def score(table: pd.DataFrame, horizon: str) -> pd.Series:
        result = pd.Series(np.nan, index=table.index, dtype=float)
        peers = peer_table(table, n_peers)
        if peers.empty:
            return result.rename("score")
        stocks = table[~table["symbol"].isin(INDEX_SYMBOLS)]
        dates = pd.to_datetime(stocks["date"])
        groups = stocks.groupby([stocks["market"], dates.dt.to_period("M").dt.start_time]).indices
        for (market, start), group in peers.groupby(["market", "month"], sort=False):
            at = groups.get((market, start))
            if at is None:
                continue
            rows = stocks.iloc[at]
            long = pd.DataFrame({"date": dates.iloc[at], "symbol": rows["symbol"],
                                 "r": rows["ret_5d"].astype(float)})
            r5 = long.pivot_table(index="date", columns="symbol", values="r", aggfunc="last",
                                  dropna=False)
            col = {s: j for j, s in enumerate(r5.columns)}
            # weights[i, j] = 1 when stock j is a peer of stock i this month
            weights = np.zeros((len(col), len(col)))
            for symbol, plist in zip(group["symbol"], group["peers"]):
                if symbol in col:
                    weights[col[symbol], [col[p] for p in plist if p in col]] = 1.0
            values = r5.to_numpy()
            have = ~np.isnan(values)
            with np.errstate(invalid="ignore", divide="ignore"):
                peer_mean = (np.where(have, values, 0.0) @ weights.T) / (have @ weights.T)
            lag = pd.DataFrame(peer_mean - values, index=r5.index, columns=r5.columns)
            keys = pd.MultiIndex.from_arrays([long["date"], long["symbol"]])
            result.loc[rows.index] = lag.stack(future_stack=True).reindex(keys).to_numpy()
        return result.rename("score")
    return score


register(Signal(
    name="peer_lag", family="links",
    variants={"top5": _peer_lag(5), "top10": _peer_lag(10)},
    pairs=True,
    reason="a stock that lags its most correlated peers over a week tends to catch up (pairs "
           "trading; milestone backlog 'links between stocks'; the owner 2026-11-11: long-short "
           "version through moomoo); published source: Gatev, Goetzmann, Rouwenhorst 2006, 'Pairs "
           "Trading: Performance of a Relative-Value Arbitrage Rule', Review of Financial "
           "Studies 19(3), up to 11% a year on matched pairs, 1962 to 2002",
))


# --- Round 5 (plan 2026-12-07 round 5, Task 1.3) ---------------------------------------------
# Slow signals held 20 and 60 sessions. Their inputs are table columns over the last 250
# sessions (`table.price_columns`, `table.add_beta`), NaN before a stock's 200th session.

def _stock_column(name: str, sign: float = 1.0) -> ScoreFn:
    """A table column as the score on stock rows; the index symbols get no score."""
    def score(table: pd.DataFrame, horizon: str) -> pd.Series:
        return _only(sign * table[name].astype(float), ~table["symbol"].isin(INDEX_SYMBOLS))
    return score


register(Signal(
    name="low_risk", family="low_risk",
    variants={"vol_250d": _stock_column("vol_250d", -1.0),
              "beta_250d": _stock_column("beta_250d", -1.0)},
    reason="calm stocks have earned more for their risk than wild ones, and the ranking changes "
           "slowly, so it trades rarely (the low-risk anomaly); published sources: Frazzini and "
           "Pedersen 2014, 'Betting against beta', Journal of Financial Economics 111(1); Ang, "
           "Hodrick, Xing, Zhang 2006, 'The cross-section of volatility and expected returns', "
           "Journal of Finance 61(1)",
))

register(Signal(
    name="near_high", family="anchor",
    variants={"high_250d": _stock_column("high_250d")},
    reason="a stock near its one-year high tends to keep rising, as investors anchor on the high "
           "(the 52-week-high effect); published source: George and Hwang 2004, 'The 52-week "
           "high and momentum investing', Journal of Finance 59(5)",
))


# --- Round 6 (plan 2026-12-07 round 6, Task 1.2) ---------------------------------------------
# The base scores with banded holding: gate 3 buys as before and sells only when the rank
# leaves the exit mark's top fraction. The long-short version is not built for banded rows.

BANDED_REASON = (
    "these scores rank stocks strongly at one week (t 5 to 7.7 in rounds 1 and 3) and lose only "
    "to trading costs; selling only when the rank falls far cuts the number of trades; published "
    "source: Novy-Marx and Velikov 2016, 'A taxonomy of anomalies and their trading costs', Review "
    "of Financial Studies 29(1), where a buy/hold spread is the most effective of the cost cuts "
    "they test")
BAND_EXITS = {"exit30": 0.3, "exit50": 0.5}

# Round 8 (plan 2026-12-07 round 8, Task 1.2): the same scores at Futu's fees, exit at the top
# half; variant -> (positions, trade size in HK$). No positions: the top group of round 6.
FUTU_ROWS = {"exit50_futu": (None, 10_000), "top1_futu": (1, 10_000), "top3_futu": (3, 3_333),
             "top5_futu": (5, 2_000)}
FUTU_REASON = (
    "these scores rank stocks strongly at one week and earn about 0.6% a round trip before costs "
    "(rounds 1, 3, 6); the owner may now trade at Futu's fees (2026-12-07), which are below that at a "
    "HK$10,000 trade; the small-basket rows test small baskets at small trade sizes")


# Round 16 (plan 2026-12-08 round 16, Task 1.1): the same scores at a HK$50,000 trade, the cost
# table's main size, at each broker; variant -> (positions, broker). Exit at the top half.
TRADE_50K = 50_000
ROWS_50K = {"exit50_futu50k": (None, "futu"), "exit50_hsb50k": (None, "hang_seng_bank"),
            "top5_futu50k": (5, "futu"), "top5_hsb50k": (5, "hang_seng_bank")}
REASON_50K = (
    "these scores rank stocks strongly at one week and earn about 0.6% a round trip before costs "
    "(rounds 1, 3, 6, 8); at a HK$50,000 trade the cost is 0.28% (Hong Kong) and 0.06% (US) at "
    "Futu and 0.72% and 0.46% at Hang Seng Bank, below the sizes round 8 tested; this is the main "
    "trade size of the cost table")


def _banded(score: ScoreFn, **kw) -> Signal:
    variants = [*BAND_EXITS, *FUTU_ROWS, *ROWS_50K]
    return Signal(
        variants={v: score for v in variants},
        exits={**BAND_EXITS, **{v: 0.5 for v in [*FUTU_ROWS, *ROWS_50K]}},
        costs={**{v: ("futu", size) for v, (_, size) in FUTU_ROWS.items()},
               **{v: (broker, TRADE_50K) for v, (_, broker) in ROWS_50K.items()}},
        positions={v: k for v, (k, _) in [*FUTU_ROWS.items(), *ROWS_50K.items()] if k},
        reason=BANDED_REASON, **kw)


register(_banded(_column("ret_5d", -1.0), name="reversal_band", family="reversal"))
register(_banded(_peer_lag(10), name="peer_lag_band", family="links"))


# --- Round 7 (plan 2026-12-07 round 7, Task 1.2) ---------------------------------------------
# The latest quarter's year-on-year change over its own past spread (`table.surprise_columns`),
# held from the session after the SEC filing for 90 days. US stocks only.

register(Signal(
    name="results_surprise", family="results",
    variants={"eps_sue": _stock_column("eps_sue"), "revenue_sue": _stock_column("revenue_sue")},
    reason="stocks that beat their own year-ago quarter by a wide margin tend to keep drifting up "
           "for weeks (drift after results; the milestone's backlog); the signal changes once a "
           "quarter, so it trades rarely; published sources: Bernard and Thomas 1989, "
           "'Post-earnings-announcement drift: delayed price response or risk premium?', Journal "
           "of Accounting Research 27 (Supplement); Jegadeesh and Livnat 2006, 'Revenue surprises "
           "and stock returns', Journal of Accounting and Economics 41(1-2)",
))


# --- Round 20 (plan 2026-12-08 round 20, Task 1.2) -------------------------------------------
# A quarter's change in the funds holding a stock and in their total shares (`table.holdings_columns`),
# from reports filed by the 45-day 13F deadline, public from the session after it for 100 days.

register(Signal(
    name="inst_holdings_change", family="institutional",
    variants={"manager_count": _stock_column("inst_funds_chg"),
              "share_change": _stock_column("inst_shares_chg")},
    # The round's money gate (plan 2026-12-08 round 20): Futu's fees at a HK$50,000 trade.
    costs={"manager_count": ("futu", TRADE_50K), "share_change": ("futu", TRADE_50K)},
    reason="stocks that large funds buy have beaten stocks they sell (Chen, Jegadeesh and Wermers "
           "2000, as read in `docs/research/2026-12-08-new-data-candidates.md`); the reports are "
           "public only weeks after the quarter, so the test uses only reports filed by, and dated at, "
           "the 45-day filing deadline",
))


# --- Round 29 (plan 2026-12-11 round 29, Task 1.2) -------------------------------------------
# Value: trailing earnings and book value per share (`table.value_columns`, each public from the
# session after its SEC filing, in the adjusted close's units) over the day's close. US stocks only.

def _per_price(name: str, positive_only: bool = False) -> ScoreFn:
    """A per-share figure over the day's close; with ``positive_only``, no score at or below 0."""
    def score(table: pd.DataFrame, horizon: str) -> pd.Series:
        figure = table[name].astype(float)
        keep = ~table["symbol"].isin(INDEX_SYMBOLS) & (figure > 0 if positive_only else True)
        return _only(figure / table["close"].astype(float), keep)
    return score


register(Signal(
    name="value", family="value",
    variants={"earnings_yield": _per_price("eps_ttm"),
              "book_to_price": _per_price("book_ps", positive_only=True)},
    reason="cheap stocks earn more because investors overpay for exciting ones (the logic of "
           "`docs/suggestions.json` entry 40, a value-investing framework); published source: Fama "
           "and French 1992, 'The cross-section of expected stock returns', Journal of Finance 47(2)",
))
