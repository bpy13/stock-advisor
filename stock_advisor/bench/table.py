"""Signal table: one row per watchlist symbol per session, price inputs and slow signals.

Every slow signal is dated by the day it was public, not by the period it describes, so a row
never holds information from after its close (milestone 3, gate 1). Read-only toward the news
store and the price store.

Run: ``python -m stock_advisor.bench.table --interval 1d``. The data folder comes from the
``STOCK_DATA_ROOT`` environment variable (default: this checkout's ``data/``); the table goes to
``<data root>/bench/table_<interval>.parquet``.
"""
from __future__ import annotations

import argparse
import os
import re
import sqlite3
import time
from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd

from stock_advisor import calendars, price_store, quality
from stock_advisor.bench.fundamentals import GAP_DAYS, QUARTER_DAYS, SUSPECT_DAYS
from stock_advisor.watchlist import load_watchlist

CHECKOUT_DATA = Path(__file__).resolve().parents[2] / "data"
# The SFC file's own date is the position date. The SFC posts a week's positions days later;
# 5 days (Friday to the next Wednesday) is the conservative reading, so a row never sees a file
# early. Inferred, not measured: the store keeps no fetch time.
SFC_PUBLICATION_LAG_DAYS = 5
SFC_MAX_AGE_DAYS = 14  # a stock missing from newer files is not carried forward past this
# The CFTC reports positions of Tuesday and publishes on Friday.
COT_RELEASE_LAG_DAYS = 3
COT_MAX_AGE_DAYS = 21
INSIDER_WINDOW_DAYS = 90
LOOKBACK = 252  # the current rule's window (AnalysisConfig.valuation_lookback)
# The CFTC market that stands for each symbol; US symbols not listed use the S&P 500.
COT_MARKET_FOR = {"QQQ": "^NDX", "^NDX": "^NDX", "^GSPC": "^GSPC", "^TNX": "^TNX", "CL=F": "CL=F"}
COT_DEFAULT_BY_MARKET = {"US": "^GSPC"}
RETURN_DAYS = (1, 5, 21, 252)
FORWARD_DAYS = (1, 5, 20, 60)
# Slow price inputs (round 5): a trailing window of 250 sessions, scored from 200 on, so a stock
# with under 200 sessions has none.
RISK_WINDOW = 250
RISK_MIN_SESSIONS = 200
# The index each market's beta is measured against.
BETA_INDEX = {"HK": "^HSI", "US": "^GSPC"}
SUM_DAYS = 20  # window of overnight_20d and intraday_20d
RETURN_BARS = (1, 7)
# Results surprise (round 7 Task 1.2): the year-on-year change of a quarter's value over the
# sample std of the 8 quarters' changes before it (at least 6), public from the first session
# after the filing date until 90 calendar days after it.
FUNDAMENTALS_FILE = Path("cache") / "fundamentals" / "quarters.parquet"
SUE_PAST_CHANGES = 8
SUE_MIN_CHANGES = 6
SUE_MAX_AGE_DAYS = 90
YEAR_AGO_DAYS = (350, 380)  # the same fiscal quarter a year earlier (52/53-week calendars)
# One company's early filings tag EPS in the wrong scale (500,000; known-issues); no other
# watchlist company's quarterly EPS exceeds a few hundred dollars.
EPS_LIMIT = 10_000.0
SUE_INPUTS = {"eps_sue": ("eps_diluted", "eps_filed"), "revenue_sue": ("revenue", "revenue_filed")}
# Value inputs (round 29 Task 1.1): trailing four-quarter diluted EPS and book value per share,
# public from the first session after the filing date and carried up to 200 calendar days (a
# company files every quarter; two missed filings end the figure).
BOOK_FILE = Path("cache") / "fundamentals" / "book.parquet"
VALUE_MAX_AGE_DAYS = 200
# A day's raw/adjusted close ratio moving by more than this is a split (dividends move it by
# a few percent at most).
SPLIT_STEP = 0.2
# Fund holdings (round 20 Task 1.2): a quarter's change in funds holding the stock and in their
# total shares, from reports filed by the 13F deadline (45 days after the quarter's end), public
# from the first session after it and carried up to 100 calendar days from it. The plan's first
# rule, the quarter's median filing date, compared a half-reported quarter with a full one
# (median change -45%); the stock lead moved it to the deadline before any return was read.
HOLDINGS_FILE = Path("cache") / "holdings_13f" / "quarters.parquet"
HOLDINGS_DEADLINE_DAYS = 45
HOLDINGS_MAX_AGE_DAYS = 100
HOLDINGS_INPUTS = {"inst_funds_chg": "funds", "inst_shares_chg": "shares"}
_LOCAL_TZ = {"HK": "Asia/Hong_Kong", "US": "America/New_York"}


def data_root() -> Path:
    return Path(os.environ.get("STOCK_DATA_ROOT") or CHECKOUT_DATA)


def stored_source(symbol: str, interval: str = "1d") -> str | None:
    """The source ``read_bars`` reads for this symbol (first preferred source holding it)."""
    order = price_store.PREFERRED_SOURCES[(quality.market_of(symbol), interval)]
    return next((s for s in order if price_store._path(s, interval, "raw", symbol).exists()), None)


def rule_stats(close: pd.Series, window: int = LOOKBACK) -> tuple[pd.Series, pd.Series]:
    """z-score and percentile (0 to 100) of each close within its own last ``window`` closes.

    Same arithmetic as ``price_analysis.analyze_valuation`` (population std, percentile counts
    values at or below the close). NaN until a full window exists.
    """
    values = close.to_numpy(dtype=float)
    z = np.full(len(values), np.nan)
    pct = np.full(len(values), np.nan)
    if len(values) >= window:
        win = np.lib.stride_tricks.sliding_window_view(values, window)
        mean, std = win.mean(axis=1), win.std(axis=1)
        last = win[:, -1]
        with np.errstate(divide="ignore", invalid="ignore"):
            zz = np.where(std == 0, 0.0, (last - mean) / std)
        z[window - 1:] = zz
        pct[window - 1:] = (win <= last[:, None]).mean(axis=1) * 100.0
    return pd.Series(z, index=close.index), pd.Series(pct, index=close.index)


def price_columns(bars: pd.DataFrame) -> pd.DataFrame:
    """Adjusted OHLCV with past returns, forward returns and rule columns for one symbol."""
    out = bars[["open", "high", "low", "close", "volume"]].astype(float).copy()
    close = out["close"]
    for n in RETURN_DAYS:
        out[f"ret_{n}d"] = close.pct_change(n)
    # A signal read at the close of day t trades at the open of day t+1 (the first tradable
    # open); the forward return of h days runs from that open to the open h sessions later.
    # An open of 0 or below is a data error (2800.HK in 2009): no trade at it, so no return.
    tradable = out["open"].where(out["open"] > 0)
    entry = tradable.shift(-1)
    for h in FORWARD_DAYS:
        out[f"fwd_{h}d"] = tradable.shift(-1 - h) / entry - 1
    # Overnight (previous close to open) and intraday (open to close) returns; a bad open of 0
    # gives neither. The 20-session sums include the row's own session.
    out["ret_overnight"] = tradable / close.shift(1) - 1
    out["ret_intraday"] = close / tradable - 1
    out["overnight_20d"] = out["ret_overnight"].rolling(SUM_DAYS, min_periods=SUM_DAYS).sum()
    out["intraday_20d"] = out["ret_intraday"].rolling(SUM_DAYS, min_periods=SUM_DAYS).sum()
    out["rule_z"], out["rule_pct"] = rule_stats(close)
    out["dist_ma200"] = close / close.rolling(200).mean() - 1
    # Slow inputs: daily-return volatility and the close against its highest close, both over
    # the last 250 sessions up to and including the row's own close.
    # 200 sessions give 199 daily returns, so both inputs start at the 200th session.
    out["vol_250d"] = out["ret_1d"].rolling(RISK_WINDOW, min_periods=RISK_MIN_SESSIONS - 1).std()
    out["high_250d"] = close / close.rolling(RISK_WINDOW, min_periods=RISK_MIN_SESSIONS).max()
    return out


def add_beta(table: pd.DataFrame) -> pd.DataFrame:
    """The daily table with `beta_250d`: the slope of each stock's daily return on its market's
    index (``BETA_INDEX``) over the last 250 sessions, from 200 shared sessions on.

    Only sessions where both returns exist count. The index rows themselves, other markets and
    a market whose index is not in the table get NaN.
    """
    out = table.copy()
    out["beta_250d"] = np.nan
    dates = pd.to_datetime(out["date"])
    for market, index_symbol in BETA_INDEX.items():
        index_rows = out["symbol"] == index_symbol
        if not index_rows.any():
            continue
        index_ret = pd.Series(out.loc[index_rows, "ret_1d"].astype(float).to_numpy(),
                              index=dates[index_rows])
        index_ret = index_ret[~index_ret.index.duplicated(keep="last")]
        mine = (out["market"] == market) & ~index_rows
        for _, rows in out[mine].sort_values("date", kind="stable").groupby("symbol", sort=False):
            y = rows["ret_1d"].astype(float).to_numpy()
            x = index_ret.reindex(dates[rows.index]).to_numpy()
            both = ~(np.isnan(x) | np.isnan(y))
            x, y = pd.Series(np.where(both, x, np.nan)), pd.Series(np.where(both, y, np.nan))
            roll = dict(window=RISK_WINDOW, min_periods=RISK_MIN_SESSIONS)
            mx, my = x.rolling(**roll).mean(), y.rolling(**roll).mean()
            cov = (x * y).rolling(**roll).mean() - mx * my
            var = (x * x).rolling(**roll).mean() - mx * mx
            out.loc[rows.index, "beta_250d"] = (cov / var.where(var > 0)).to_numpy()
    return out


@lru_cache(maxsize=None)
def _grid_starts(market: str, day: pd.Timestamp) -> tuple:
    return tuple(calendars.hourly_bar_starts(market, day))


def hourly_columns(bars: pd.DataFrame, market: str) -> pd.DataFrame:
    """Hourly bars (index = UTC bar start) of one symbol with past and forward returns.

    Only bars on the canonical grid (``calendars.hourly_bar_starts``) are kept. A signal read at
    the close of bar t trades at the open of bar t+1; ``fwd_1b`` runs from that open to the open
    one bar later, ``fwd_to_close`` to the close of the session that holds bar t+1.
    """
    tz = _LOCAL_TZ[market]
    days = pd.DatetimeIndex(bars.index.tz_convert(tz).tz_localize(None).normalize().unique())
    grid = {s for d in days for s in _grid_starts(market, d)}
    out = bars[bars.index.isin(grid)][["open", "high", "low", "close", "volume"]].astype(float).copy()
    close = out["close"]
    for n in RETURN_BARS:
        out[f"ret_{n}b"] = close.pct_change(n)
    session = pd.Series(out.index.tz_convert(tz).tz_localize(None).normalize(), index=out.index)
    session_close = close.groupby(session).transform("last")
    entry = out["open"].shift(-1)
    out["fwd_1b"] = out["open"].shift(-2) / entry - 1
    out["fwd_to_close"] = session_close.shift(-1) / entry - 1
    return out


def insider_net(sessions: pd.DatetimeIndex, trades: pd.DataFrame) -> pd.Series:
    """Net open-market purchases in US$ over the last 90 days, dated by filing date.

    ``trades`` has ``filed`` (datetime) and ``amount`` (+ purchase, - sale), one row per trade.
    """
    if trades.empty:
        return pd.Series(np.nan, index=sessions)
    trades = trades.sort_values("filed")
    filed = trades["filed"].to_numpy("datetime64[ns]")
    cum = np.concatenate([[0.0], trades["amount"].cumsum().to_numpy()])
    days = sessions.to_numpy("datetime64[ns]")
    hi = np.searchsorted(filed, days, side="right")
    lo = np.searchsorted(filed, days - np.timedelta64(INSIDER_WINDOW_DAYS, "D"), side="right")
    return pd.Series(cum[hi] - cum[lo], index=sessions)


def asof_series(sessions: pd.DatetimeIndex, known: pd.Series, max_age_days: int) -> pd.Series:
    """Latest value public on each session (``known`` is indexed by the day it became public)."""
    if known.empty:
        return pd.Series(np.nan, index=sessions)
    known = known[~known.index.duplicated(keep="last")].sort_index()
    left = pd.DataFrame({"day": pd.DatetimeIndex(sessions).astype("datetime64[ns]")})
    right = pd.DataFrame({"public": pd.DatetimeIndex(known.index).astype("datetime64[ns]"),
                          "value": known.to_numpy()})
    merged = pd.merge_asof(left, right, left_on="day", right_on="public", direction="backward")
    value = merged["value"].where((merged["day"] - merged["public"]) <= pd.Timedelta(days=max_age_days))
    return pd.Series(value.to_numpy(), index=sessions)


def quarter_surprise(quarters: pd.DataFrame, value: str, filed: str) -> pd.Series:
    """Standardized surprise of each quarter of one company, indexed by its filing date.

    ``quarters``: rows of ``fundamentals.parse_quarters``. A quarter listed twice keeps the
    first-filed value, so a later restatement never replaces it. Each quarter's score uses
    only quarters filed on or before its own filing date (some quarters first appear a year
    later, as comparison figures). A quarter filed after a later-ending quarter is dropped,
    so a late filing never replaces a newer quarter's score. A quarter first filed more than
    ``SUSPECT_DAYS`` after its end (a comparison figure in a later report) is old news: it
    gets no score of its own, but still serves as a later quarter's year-ago value and past
    change once filed (round 9 Task 1.1).
    """
    q = quarters.dropna(subset=[value, filed])
    if value == "eps_diluted":
        q = q[q[value].abs() <= EPS_LIMIT]
    q = (q.sort_values(["period_end", filed]).drop_duplicates("period_end", keep="first")
         .reset_index(drop=True))
    ends = q["period_end"].to_numpy("datetime64[D]")
    fds = q[filed].to_numpy("datetime64[D]")
    vals = q[value].to_numpy(float)

    def change(j: int, asof: np.datetime64) -> float:
        """Quarter j's year-on-year change from values filed by ``asof``."""
        gap = (ends[j] - ends[:j]).astype(int)
        ago = np.flatnonzero((gap >= YEAR_AGO_DAYS[0]) & (gap <= YEAR_AGO_DAYS[1])
                             & (fds[:j] <= asof))
        return vals[j] - vals[ago[-1]] if len(ago) else np.nan

    # Drop a quarter when a later-ending quarter was already public by its filing date.
    keep = np.array([not (fds[i + 1:] <= fds[i]).any() for i in range(len(q))], dtype=bool)
    keep &= (fds - ends).astype(int) <= SUSPECT_DAYS
    sue = np.full(len(q), np.nan)
    for i in np.flatnonzero(keep):
        known = [j for j in range(i) if fds[j] <= fds[i]][-SUE_PAST_CHANGES:]
        past = np.array([change(j, fds[i]) for j in known])
        past = past[~np.isnan(past)]
        now = change(i, fds[i])
        if len(past) >= SUE_MIN_CHANGES and past.std(ddof=1) > 0:
            sue[i] = now / past.std(ddof=1)
    return pd.Series(sue[keep], index=pd.DatetimeIndex(q[filed])[keep])


def surprise_columns(sessions: pd.DatetimeIndex, quarters: pd.DataFrame | None) -> pd.DataFrame:
    """`eps_sue` and `revenue_sue` of one company on each session: the latest filed quarter's
    surprise (NaN when that quarter has none), from the session after its filing date."""
    out = pd.DataFrame(np.nan, index=sessions, columns=list(SUE_INPUTS))
    if quarters is None or quarters.empty:
        return out
    for col, (value, filed) in SUE_INPUTS.items():
        sue = quarter_surprise(quarters, value, filed)
        if sue.empty:
            continue
        # Public the day after filing (a filing may come after the close); asof_series then
        # carries it up to 89 days from that day, i.e. 90 days from the filing date. Of two
        # quarters filed the same day, the later quarter is the latest value.
        public = pd.Series(sue.to_numpy(), index=sue.index + pd.Timedelta(days=1))
        out[col] = asof_series(sessions, public, SUE_MAX_AGE_DAYS - 1).to_numpy()
    return out


def _split_base(raw_close: pd.Series, adj_close: pd.Series) -> pd.Series:
    """Shares today per share of the first session: the product of the split ratios up to and
    including each session (2 from a 2-for-1 split's first session on)."""
    ratio = (raw_close / adj_close).replace([np.inf, -np.inf], np.nan).ffill()
    step = (ratio / ratio.shift(1)).fillna(1.0)
    split = (step - 1).abs() > SPLIT_STEP
    return pd.Series(np.where(split, 1.0 / step, 1.0), index=raw_close.index).cumprod()


def value_columns(sessions: pd.DatetimeIndex, quarters: pd.DataFrame | None,
                  book: pd.DataFrame | None, raw_close: pd.Series | None,
                  adj_close: pd.Series) -> pd.DataFrame:
    """`eps_ttm` and `book_ps` of one company on each session, in the units of the table's
    adjusted close, so ``eps_ttm / close`` is the earnings yield the day's buyer saw.

    A filing states per-share figures in the shares of its filing date. Each figure is moved
    to the session's shares by the splits after its filing (read from the raw/adjusted close
    ratio), then onto the adjusted price scale by that session's adjusted/raw ratio. Without
    raw closes the splits are unknown and both columns are NaN.

    ``eps_ttm``: the sum of the four latest filed quarters' diluted EPS (first-filed values,
    `fundamentals.parse_quarters`), only when they are four consecutive quarters.
    ``book_ps``: equity over shares at the latest balance date with filed equity, each the
    latest version filed by then (`fundamentals.parse_book`); NaN until that date's share
    count is filed. Negative equity stays negative.
    """
    out = pd.DataFrame(np.nan, index=sessions, columns=["eps_ttm", "book_ps"])
    if raw_close is None:
        return out
    base = _split_base(raw_close.reindex(sessions), adj_close.reindex(sessions))
    to_adjusted = (adj_close / raw_close).reindex(sessions).to_numpy() / base.to_numpy()

    def first_shares(filed: pd.Series) -> np.ndarray:
        """The split base on each filing date: splits from the session after it are new."""
        at = np.searchsorted(sessions.to_numpy(), pd.DatetimeIndex(filed).to_numpy(), side="right") - 1
        return np.where(at >= 0, base.to_numpy()[np.clip(at, 0, None)], 1.0)

    def carry(events: dict) -> np.ndarray:
        """Figures in first-session shares, indexed by filing date, as of each session."""
        known = pd.Series(events, dtype=float).sort_index()
        public = pd.Series(known.to_numpy(), index=known.index + pd.Timedelta(days=1))
        return asof_series(sessions, public, VALUE_MAX_AGE_DAYS - 1).to_numpy()

    if quarters is not None and not quarters.empty:
        q = quarters.dropna(subset=["eps_diluted", "eps_filed"])
        q = q[q["eps_diluted"].abs() <= EPS_LIMIT].sort_values("period_end")
        if "eps_derived" in q and "period_start" in q:
            # A derived quarter (annual minus nine months) whose parts may straddle a split
            # mixes share bases (round 29 review: WMT 2024, ANET 2021). Drop it; the year it
            # belongs to then has no trailing figure.
            moved = first_shares(q["eps_filed"]) != first_shares(q["period_start"])
            q = q[~(q["eps_derived"].fillna(False).astype(bool).to_numpy() & moved)]
        q = q.assign(first=q["eps_diluted"].to_numpy() * first_shares(q["eps_filed"]))
        events = {}
        for filed in sorted(q["eps_filed"].unique()):
            last = q[q["eps_filed"] <= filed].tail(4)
            gaps = last["period_end"].diff().dt.days.dropna()
            year = len(last) == 4 and gaps.between(QUARTER_DAYS[0] - GAP_DAYS,
                                                   QUARTER_DAYS[1] + GAP_DAYS).all()
            events[filed] = last["first"].sum() if year else np.nan
        out["eps_ttm"] = carry(events) * to_adjusted
    if book is not None and not book.empty:
        eq = book.dropna(subset=["equity"])
        sh = book.dropna(subset=["shares"])
        events = {}
        for filed in sorted(set(eq["equity_filed"]) | set(sh["shares_filed"])):
            e = eq[eq["equity_filed"] <= filed]
            if e.empty:
                continue
            end = e["period_end"].max()
            e = e[e["period_end"] == end].sort_values("equity_filed").iloc[-1]
            s_ = sh[(sh["period_end"] == end) & (sh["shares_filed"] <= filed)].sort_values("shares_filed")
            if s_.empty or s_["shares"].iloc[-1] <= 0:
                events[filed] = np.nan
                continue
            s_ = s_.iloc[-1]
            events[filed] = e["equity"] / s_["shares"] * first_shares(pd.Series([s_["shares_filed"]]))[0]
        if events:
            out["book_ps"] = carry(events) * to_adjusted
    return out


def holdings_changes(versions: pd.DataFrame) -> pd.DataFrame:
    """Each quarter's change against the quarter before, indexed by its 13F deadline.

    ``versions``: one stock's rows of `holdings_13f.quarter_versions`. Both quarters are read as
    known on the newer quarter's deadline (reports filed on or before it). Columns of
    ``HOLDINGS_INPUTS``: (now - before) / before; NaN without the quarter before or when its
    value is 0 or below.
    """
    v = versions.sort_values(["period", "known_on"])
    rows = []
    for period, mine in v.groupby("period", sort=True):
        asof = period + pd.Timedelta(days=HOLDINGS_DEADLINE_DAYS)
        prev = v[(v["period"] == period - pd.offsets.QuarterEnd(1)) & (v["known_on"] <= asof)]
        now = mine[mine["known_on"] <= asof]
        row = {}
        for col, value in HOLDINGS_INPUTS.items():
            before = prev[value].iloc[-1] if len(prev) else np.nan
            after = now[value].iloc[-1] if len(now) else np.nan
            row[col] = (after - before) / before if before > 0 else np.nan
        rows.append((asof, row))
    if not rows:
        return pd.DataFrame(columns=list(HOLDINGS_INPUTS), dtype=float)
    return pd.DataFrame([r for _, r in rows], index=pd.DatetimeIndex([d for d, _ in rows]), dtype=float)


def holdings_columns(sessions: pd.DatetimeIndex, versions: pd.DataFrame | None) -> pd.DataFrame:
    """`inst_funds_chg` and `inst_shares_chg` of one stock on each session (US stocks only)."""
    out = pd.DataFrame(np.nan, index=sessions, columns=list(HOLDINGS_INPUTS))
    if versions is None or versions.empty:
        return out
    changes = holdings_changes(versions)
    # Public the day after the deadline; asof_series then carries it up to 99 days from that
    # day, i.e. 100 days from the deadline.
    public_index = changes.index + pd.Timedelta(days=1)
    for col in HOLDINGS_INPUTS:
        public = pd.Series(changes[col].to_numpy(), index=public_index)
        out[col] = asof_series(sessions, public, HOLDINGS_MAX_AGE_DAYS - 1).to_numpy()
    return out


def load_holdings(root: Path) -> pd.DataFrame | None:
    """The 13F quarters of `scripts/load_13f.py`, if loaded."""
    path = root / HOLDINGS_FILE
    return pd.read_parquet(path) if path.exists() else None


def load_quarters(root: Path) -> pd.DataFrame | None:
    """The SEC quarters of `scripts/load_fundamentals.py`, if loaded."""
    path = root / FUNDAMENTALS_FILE
    return pd.read_parquet(path) if path.exists() else None


def load_book(root: Path) -> pd.DataFrame | None:
    """The SEC equity and share counts of `scripts/load_fundamentals.py`, if loaded."""
    path = root / BOOK_FILE
    return pd.read_parquet(path) if path.exists() else None


def load_issued_shares(root: Path) -> pd.DataFrame | None:
    """Optional ``bench/issued_shares.csv`` (symbol,date,shares): dated issued-share counts."""
    path = root / "bench" / "issued_shares.csv"
    if not path.exists():
        return None
    df = pd.read_csv(path, parse_dates=["date"])
    return df.sort_values("date")


def _query(conn: sqlite3.Connection, sql: str, args=()) -> pd.DataFrame:
    return pd.read_sql_query(sql, conn, params=args)


def slow_columns(sessions: pd.DatetimeIndex, symbol: str, conn: sqlite3.Connection | None,
                 issued: pd.DataFrame | None = None) -> pd.DataFrame:
    """Insider, SFC short and CFTC columns of one symbol, each dated by when it was public."""
    out = pd.DataFrame(index=sessions, columns=[
        "insider_net_90d", "short_position", "short_value", "short_pct_issued",
        "cot_net_noncomm", "cot_net_pct_oi"], dtype=float)
    if conn is None:
        return out
    market = quality.market_of(symbol)
    if market == "US":
        t = _query(conn, "SELECT filed_date, code, value, shares, price FROM insider_trades "
                         "WHERE symbol = ? AND superseded_by IS NULL AND code IN ('P', 'S')",
                   (symbol,))
        if not t.empty:
            amount = t["value"].fillna(t["shares"] * t["price"]).fillna(0.0)
            t = pd.DataFrame({"filed": pd.to_datetime(t["filed_date"]),
                              "amount": np.where(t["code"] == "P", amount, -amount)})
            out["insider_net_90d"] = insider_net(sessions, t).to_numpy()
        else:
            out["insider_net_90d"] = 0.0 if not _query(
                conn, "SELECT 1 FROM insider_trades WHERE symbol = ? LIMIT 1", (symbol,)).empty else np.nan
    if market == "HK":
        s = _query(conn, "SELECT date, position, value FROM short_selling WHERE symbol = ?", (symbol,))
        if not s.empty:
            public = pd.to_datetime(s["date"]) + pd.Timedelta(days=SFC_PUBLICATION_LAG_DAYS)
            position = pd.Series(s["position"].to_numpy(), index=public)
            out["short_position"] = asof_series(sessions, position, SFC_MAX_AGE_DAYS).to_numpy()
            out["short_value"] = asof_series(
                sessions, pd.Series(s["value"].to_numpy(), index=public), SFC_MAX_AGE_DAYS).to_numpy()
            if issued is not None:
                sh = issued[issued["symbol"] == symbol]
                if not sh.empty:
                    count = asof_series(sessions, pd.Series(sh["shares"].to_numpy(), index=sh["date"]), 3650)
                    out["short_pct_issued"] = (out["short_position"] / count) * 100.0
    cot_symbol = COT_MARKET_FOR.get(symbol) or COT_DEFAULT_BY_MARKET.get(market)
    if cot_symbol:
        c = _query(conn, "SELECT date, noncomm_long - noncomm_short AS net, open_interest "
                         "FROM cot_positions WHERE symbol = ?", (cot_symbol,))
        if not c.empty:
            public = pd.to_datetime(c["date"]) + pd.Timedelta(days=COT_RELEASE_LAG_DAYS)
            net = pd.Series(c["net"].to_numpy(), index=public)
            oi = pd.Series(c["open_interest"].to_numpy(), index=public)
            out["cot_net_noncomm"] = asof_series(sessions, net, COT_MAX_AGE_DAYS).to_numpy()
            out["cot_net_pct_oi"] = (out["cot_net_noncomm"]
                                     / asof_series(sessions, oi, COT_MAX_AGE_DAYS).to_numpy()) * 100.0
    return out


def build_table(symbols: list[tuple[str, str]], conn: sqlite3.Connection | None,
                issued: pd.DataFrame | None = None, interval: str = "1d",
                quarters: pd.DataFrame | None = None,
                holdings: pd.DataFrame | None = None,
                book: pd.DataFrame | None = None) -> tuple[pd.DataFrame, list[str]]:
    """Table for (symbol, market) pairs, plus the symbols with no bars in the store.

    ``quarters``: SEC quarters (`load_quarters`) for the US surprise columns; ``holdings``: 13F
    quarters (`load_holdings`) for the fund-holdings columns; ``book``: SEC equity and share
    counts (`load_book`) for ``book_ps``. Hong Kong stocks and funds (no rows in any) score NaN.
    """
    frames, missing = [], []
    for symbol, market in symbols:
        source = stored_source(symbol, interval)
        bars = price_store.read_bars(symbol, interval, adjusted=True, source=source) if source else None
        if bars is None or bars.empty:
            missing.append(symbol)
            continue
        bars = bars[~bars["no_trade"]]
        if interval == "60m":
            frame = hourly_columns(bars, market)
            if frame.empty:
                missing.append(symbol)
                continue
            frame["fresh_until"] = frame.index.max()
        else:
            frame = price_columns(bars)
            frame = frame.join(slow_columns(frame.index, symbol, conn, issued))
            mine = (quarters[quarters["symbol"] == symbol]
                    if quarters is not None and market == "US" else None)
            frame = frame.join(surprise_columns(frame.index, mine))
            my_book = book[book["symbol"] == symbol] if book is not None and market == "US" else None
            raw = None
            if mine is not None or my_book is not None:
                raw_bars = price_store.read_bars(symbol, interval, adjusted=False, source=source)
                raw = raw_bars["close"].astype(float) if raw_bars is not None and not raw_bars.empty else None
            frame = frame.join(value_columns(frame.index, mine, my_book, raw, frame["close"]))
            held = (holdings[holdings["symbol"] == symbol]
                    if holdings is not None and market == "US" else None)
            frame = frame.join(holdings_columns(frame.index, held))
        frame.insert(0, "source", source)
        frame.insert(0, "market", market)
        frame.insert(0, "symbol", symbol)
        frame.index.name = "bar_start" if interval == "60m" else "date"
        frames.append(frame.reset_index())
    table = pd.concat(frames, ignore_index=True) if frames else pd.DataFrame()
    if interval == "1d" and not table.empty:
        table = add_beta(table)
    if interval == "60m" and not table.empty:
        # A row is stale when its symbol's newest bar is older than the newest bar of its market.
        table["stale"] = table["fresh_until"] < table.groupby("market")["fresh_until"].transform("max")
    return table, missing


def failed_refresh_symbols(log_path: Path) -> list[str]:
    """Symbols (with interval and reason) that failed in the newest refresh block of the log."""
    if not log_path.exists():
        return []
    raw = log_path.read_bytes()
    text = raw.decode("utf-16" if raw[:2] in (b"\xff\xfe", b"\xfe\xff") else "utf-8", errors="replace")
    lines = text.splitlines()
    starts = [i for i, ln in enumerate(lines) if ln.startswith("refresh ")]
    # A block's failure lines come before its summary line; take those after the previous summary.
    for end in reversed(starts):
        prev = max([s for s in starts if s < end], default=-1)
        found = [ln.strip() for ln in lines[prev + 1:end] if re.match(r"^\S+ \w+ failed:", ln)]
        if found or re.search(r"[1-9]\d* failed", lines[end]):
            return found
    return []


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--interval", default="1d", choices=["1d", "60m"])
    parser.add_argument("--out", default=None, help="output file (default: <data root>/bench/...)")
    args = parser.parse_args(argv)
    start = time.perf_counter()
    root = data_root()
    price_store.STORE_ROOT = root / "cache" / "store"
    db = root / "cache" / "news" / "news.db"
    conn = sqlite3.connect(f"file:{db.as_posix()}?mode=ro", uri=True) if db.exists() else None
    if conn is None:
        print(f"warning: {db} not found; slow-signal columns stay empty")
    watch = load_watchlist(include_holdings=False)
    table, missing = build_table([(w.symbol, w.market) for w in watch], conn,
                                 load_issued_shares(root), args.interval, load_quarters(root),
                                 load_holdings(root), load_book(root))
    out = Path(args.out) if args.out else root / "bench" / f"table_{args.interval}.parquet"
    out.parent.mkdir(parents=True, exist_ok=True)
    table.to_parquet(out)
    failed = failed_refresh_symbols(price_store.STORE_ROOT / "refresh_log.txt")
    time_col = "bar_start" if args.interval == "60m" else "date"
    print(f"rows {len(table)}, symbols {table['symbol'].nunique()}, "
          f"first {table[time_col].min():%Y-%m-%d}, last {table[time_col].max():%Y-%m-%d}, "
          f"built in {time.perf_counter() - start:.1f}s -> {out}")
    if args.interval == "60m":
        for market, newest in table.groupby("market")["fresh_until"].max().items():
            print(f"newest {market} bar: {newest:%Y-%m-%d %H:%M} UTC")
    print(f"watchlist symbols with no bars in the store ({len(missing)}): {', '.join(missing) or 'none'}")
    print(f"failed in the last refresh ({len(failed)}):")
    for line in failed:
        print(f"  {line}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
