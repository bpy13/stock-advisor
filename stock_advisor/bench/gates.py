"""The five gates of milestone 3, run in order on one signal variant; a fail stops the signal.

Method choices (Task 1.4; `docs/milestones.md` milestone 3 and the research file sections
2a to 3f give the rules, this module the details):

- **Periods.** Gates 2 to 5 read the table every `horizon` sessions, so no two forward returns
  overlap. The t-stat still uses Newey-West errors with one lag.
- **Hold-out.** Rows dated from `HOLDOUT_START` on are the hold-out. A row is in-sample only if
  its whole forward window ends before `HOLDOUT_START`, so nothing leaks either way. The
  ledger records the opening; a second opening of the same variant is refused.
- **Gate 3 portfolio.** Each period, buy the top group (a fraction of the universe ranked by
  the signal; an event signal only stocks scored above 0, `period_returns`) at the next open
  and hold it for the horizon; the return is the group's mean
  forward return minus the universe's mean forward return minus trading cost. Cost is charged
  on turnover only: the buy-side cost on names that enter the group and the sell-side cost on
  names that leave, at the dearer broker's rate for the smallest real trade
  (`default_cost_pct`). The top fraction is the one free choice, fitted on the training
  blocks of a combinatorial purged cross-validation (6 blocks, 2 held out, 15 splits; one
  period purged each side of a test block plus a 1% embargo). Each period's out-of-sample
  return is the mean over the splits that held it out. The Sharpe of that series is deflated
  by the ledger's count of tries (distinct signal and variant pairs, `ledger.count_tries`).
- **Pairs.** A pairs signal also runs long-short: buy the top group, short the bottom group
  through moomoo, both legs' costs plus the stock-loan interest. It is reported apart; a
  pairs signal passes gate 3 if either version meets the mark. The interest is each stock's
  rate from the stock-loan store (`borrow_rates`), today's rate applied to the whole history;
  a stock with no fresh rate gets `fees.MOOMOO_STOCK_LOAN_RATE`, and a stock the broker says
  may not be sold short never enters the short group (round 17 Task 1.2); today's list of
  such stocks is so applied to the whole history too. The report says both, and the result
  the ledger keeps names the date of the rates used, since a rerun on another day can differ
  (round 18).
- **Banded holding.** A variant with an exit mark (`Signal.exits`) keeps a stock it holds until
  its rank leaves that top fraction (never below the fitted one); the group's size then varies
  and its return is the equal-weight mean of the names held. Gates 3 to 5 use the same rule;
  the long-short version is not banded (round 6 Task 1.2).
- **Broker and trade size.** A variant with a cost (`Signal.costs`, round 8 Task 1.2) pays
  that broker's fees at that trade size (`cost_pct`) instead of the default, in gates 3 to 5;
  double the cost in gate 4 doubles the variant's own cost.
- **A basket of k positions.** A variant with `Signal.positions` holds at most k stocks, each
  1/k of the basket, and no fitted top fraction (`basket_holdings`): it sells a holding whose
  rank leaves the exit mark's top fraction and fills each free slot with the best-scored stock
  not held, both markets together. Ties go to the higher previous-period score, then the
  symbol. An empty slot earns 0; names entering and leaving pay 1/k of their cost.
- **Cost facts.** Gate 3 also reports, with no pass mark, the buy-only return before costs, the
  turnover and the break-even round-trip cost (`cost_facts`; round 5 Task 1.2).
- **Gate 4.** Mean out-of-sample return positive in both halves of the in-sample history, in
  each market with at least `MIN_MARKET_SYMBOLS` symbols, and at double the cost, each a
  purged out-of-sample series with the top fraction fitted on training periods only; the
  probability of backtest overfitting at most 0.05, computed on the row's own variant against
  three noise variants: its own scores handed to other stocks by one fixed reordering of the
  stocks within each market, so they trade as often and pay the same costs, with no link to
  the returns. A one-variant signal is checked too. The old number across the signal's own
  variants is reported beside it, without a pass mark (round 5 Task 1.1, repaired in round 6
  Task 1.1; the stock lead's working default).
- **Gate 5.** The effect is the mean out-of-sample return per period; the hold-out must keep
  its sign and at least half its size.
"""

from __future__ import annotations

import logging
import math
from dataclasses import dataclass, field
from datetime import date, datetime
from functools import lru_cache
from itertools import combinations
from pathlib import Path
from typing import Dict, List, Optional, Sequence

import numpy as np
import pandas as pd
from scipy import stats as sps

from .. import fees
from . import borrow_rates, stats
from . import ledger as ledger_mod
from .config import (
    GATE_DEFLATED_SHARPE,
    GATE_HOLDOUT_SIZE,
    GATE_OVERFITTING,
    GATE_T_STAT,
    HOLDOUT_START,
)
from .signals import Signal, forward_column

log = logging.getLogger(__name__)

TOP_FRACTIONS = (0.1, 0.2, 0.3)
CV_BLOCKS, CV_TEST_BLOCKS = 6, 2
EMBARGO = 0.01  # share of periods dropped after a test block (Lopez de Prado 2018)
MIN_MARKET_SYMBOLS = 5
MIN_PERIODS = 12
N_NOISE_VARIANTS = 3  # gate 4's overfitting check: the row's variant against this many noise variants
NOISE_BLOCK = 10  # a noise variant permutes stocks only within blocks this size, by first scored period
# The smallest real trade (milestone 4 minimum): HK$10,000, or US$1,300 for US stocks.
DEFAULT_TRADE = {"HK": (50.0, 200.0), "US": (100.0, 13.0)}  # market -> (price, shares)
UNIVERSE_NOTE = ("The universe holds today's watchlist members only, which flatters the "
                 "past (survivors only).")


class GateError(ValueError):
    """The run cannot proceed (bad input, not a failed gate)."""


@dataclass
class GateRow:
    gate: int
    check: str
    value: str
    mark: str
    passed: Optional[bool]  # None: informational, counts neither way


@dataclass
class GateResult:
    rows: List[GateRow] = field(default_factory=list)
    stopped_at: Optional[int] = None  # gate number that failed, None if all passed
    report_path: Optional[Path] = None
    ledger_id: Optional[str] = None
    details: Dict[str, object] = field(default_factory=dict)

    @property
    def passed(self) -> bool:
        return self.stopped_at is None


# --- Costs -----------------------------------------------------------------------------------

@lru_cache(maxsize=None)
def default_cost_pct(market: str, side: str) -> float:
    """One-way cost in percent of trade value: the dearer broker on the smallest real trade."""
    price, shares = DEFAULT_TRADE[market]
    return max(
        fees.trade_cost(b, market, "stock", price, shares, side).total / (price * shares) * 100
        for b in fees.BROKERS
    )


US_PER_HKD = (DEFAULT_TRADE["US"][0] * DEFAULT_TRADE["US"][1]) / (DEFAULT_TRADE["HK"][0] * DEFAULT_TRADE["HK"][1])

Cost = Optional[tuple]  # (broker, trade size in HK$) from Signal.costs; None: default_cost_pct


def cost_pct(market: str, side: str, cost: Cost = None) -> float:
    """One-way cost in percent of trade value: `cost`'s broker at its trade size (US trades at
    the bench's US$ equivalent, US_PER_HKD), or `default_cost_pct` when `cost` is None."""
    if cost is None:
        return default_cost_pct(market, side)
    broker, trade_hkd = cost
    price = DEFAULT_TRADE[market][0]
    value = trade_hkd if market == "HK" else trade_hkd * US_PER_HKD
    return fees.trade_cost(broker, market, "stock", price, value / price, side).total / value * 100


def cost_label(cost: Cost) -> str:
    return "the dearer broker at HK$10,000" if cost is None else f"{cost[0]} at HK${cost[1]:,.0f}"


def borrow_pct(market: str, days: float, rate: float = fees.MOOMOO_STOCK_LOAN_RATE) -> float:
    """Stock-loan interest for `days` as percent of the borrowed value (fees.borrow_interest)."""
    return fees.borrow_interest(100.0, days, market, rate)


# --- Table handling -------------------------------------------------------------------------

def horizon_steps(horizon: str) -> int:
    try:
        return int(horizon[:-1])
    except ValueError:
        raise GateError(f"horizon {horizon!r} should look like '1d', '5d' or '1b'") from None


def date_column(table: pd.DataFrame) -> str:
    return "bar_start" if "bar_start" in table.columns else "date"


def split_holdout(table: pd.DataFrame, horizon: str, holdout_start: str = HOLDOUT_START
                  ) -> tuple[pd.DataFrame, pd.DataFrame]:
    """In-sample rows (forward window ends before the hold-out) and hold-out rows."""
    col = date_column(table)
    when = pd.to_datetime(table[col])
    start = pd.Timestamp(holdout_start)
    if when.dt.tz is not None:
        start = start.tz_localize(when.dt.tz)
    # The forward return of row i runs to the open 1 + horizon rows later (same symbol).
    end = when.groupby(table["symbol"]).shift(-(1 + horizon_steps(horizon)))
    insample = table[end.notna() & (end < start)]
    holdout = table[when >= start]
    return insample, holdout


@dataclass
class Panel:
    dates: np.ndarray
    symbols: np.ndarray
    markets: np.ndarray  # per symbol
    score: np.ndarray  # dates x symbols
    fwd: np.ndarray  # dates x symbols


def make_panel(table: pd.DataFrame, scores: pd.Series, horizon: str) -> Panel:
    col = date_column(table)
    frame = pd.DataFrame({"date": table[col].to_numpy(), "symbol": table["symbol"].to_numpy(),
                          "score": scores.reindex(table.index).to_numpy(dtype=float),
                          "fwd": table[forward_column(horizon)].to_numpy(dtype=float)})
    score = frame.pivot_table(index="date", columns="symbol", values="score", aggfunc="first")
    fwd = frame.pivot_table(index="date", columns="symbol", values="fwd", aggfunc="first")
    fwd = fwd.reindex(index=score.index, columns=score.columns)
    market_of = table.drop_duplicates("symbol").set_index("symbol")["market"]
    return Panel(score.index.to_numpy(), score.columns.to_numpy(),
                 market_of.reindex(score.columns).to_numpy(), score.to_numpy(), fwd.to_numpy())


def non_overlapping(panel: Panel, horizon: str) -> Panel:
    """Every `horizon`-th date, so forward windows do not overlap."""
    idx = np.arange(0, len(panel.dates), horizon_steps(horizon))
    return Panel(panel.dates[idx], panel.symbols, panel.markets, panel.score[idx], panel.fwd[idx])


def restrict(panel: Panel, keep: np.ndarray) -> Panel:
    return Panel(panel.dates, panel.symbols[keep], panel.markets[keep],
                 panel.score[:, keep], panel.fwd[:, keep])


# --- Portfolio -------------------------------------------------------------------------------

def _groups(s: np.ndarray, ok: np.ndarray, top_fraction: float, event: bool,
            exit_mark: Optional[float] = None, held: frozenset = frozenset(),
            shortable: Optional[np.ndarray] = None) -> tuple[int, set, set]:
    """(k, top group, bottom group) of one period's scores `s` over the usable stocks `ok`.

    With an exit mark (banded holding, round 6 Task 1.2), the top group also keeps the names in
    `held` (last period's top group) that still rank within the top `exit_mark` fraction; the
    mark is never below `top_fraction`. The bottom group is never banded, holds only the
    stocks `shortable` allows (per symbol; None allows all), and never a stock of the top group:
    with many stocks barred from shorting, the lowest shortable ones can rank near the top."""
    k = max(1, int(round(len(ok) * top_fraction)))
    order = ok[np.argsort(-s[ok], kind="stable")]
    top_order = order[s[order] > 0] if event else order
    top = set(top_order[:k])
    if exit_mark is not None:
        band = max(1, int(round(len(ok) * max(exit_mark, top_fraction))))
        top |= held & set(top_order[:band])
    short_order = order if shortable is None else order[shortable[order]]
    short_order = short_order[~np.isin(short_order, list(top))]
    if event:
        bottom = set(short_order[s[short_order] < 0][::-1][:k])
    else:
        bottom = set(short_order[-k:])
    return k, top, bottom


def basket_holdings(panel: Panel, positions: int, exit_mark: Optional[float] = None,
                    event: bool = False) -> List[Optional[frozenset]]:
    """The names a basket of `positions` slots holds each period (None where fewer than
    MIN_MARKET_SYMBOLS stocks are usable; the basket is then kept as it was).

    A holding stays while it ranks within the top `exit_mark` fraction of the usable stocks (at
    least the top `positions`; with no exit mark, the top `positions`); a free slot takes the
    best-scored stock not held (an event signal: only stocks scored above 0). Ties go to the
    higher previous-period score, then the symbol, so the alphabet decides only full ties."""
    symbol_rank = np.argsort(np.argsort(panel.symbols.astype(str), kind="stable"))
    out: List[Optional[frozenset]] = []
    held: frozenset = frozenset()
    for i in range(len(panel.dates)):
        s, f = panel.score[i], panel.fwd[i]
        ok = np.nonzero(~(np.isnan(s) | np.isnan(f)))[0]
        if len(ok) < MIN_MARKET_SYMBOLS:
            out.append(None)
            continue
        prev = panel.score[i - 1][ok] if i else np.full(len(ok), np.nan)
        order = ok[np.lexsort((symbol_rank[ok], -np.nan_to_num(prev, nan=-np.inf), -s[ok]))]
        if event:
            order = order[s[order] > 0]
        band = positions if exit_mark is None else max(positions, int(round(len(ok) * exit_mark)))
        keep = held & set(order[:band].tolist())
        fill = [j for j in order.tolist() if j not in keep][:positions - len(keep)]
        held = frozenset(keep | set(fill))
        out.append(held)
    return out


def _basket_returns(panel: Panel, positions: int, cost_multiplier: float, event: bool,
                    exit_mark: Optional[float], cost: Cost) -> tuple[np.ndarray, np.ndarray]:
    """(net return against the universe, round trips) per period of a basket of `positions`.

    Each slot is 1/k of the capital: the invested share is measured against the universe and an
    empty slot earns 0. Entering names pay the buy cost, leaving names the sell cost, each 1/k."""
    buy = np.array([cost_pct(m, "buy", cost) for m in panel.markets]) * cost_multiplier
    sell = np.array([cost_pct(m, "sell", cost) for m in panel.markets]) * cost_multiplier
    net, trips = np.full(len(panel.dates), np.nan), np.full(len(panel.dates), np.nan)
    prev: frozenset = frozenset()
    for i, held in enumerate(basket_holdings(panel, positions, exit_mark, event)):
        if held is None:
            continue
        f = panel.fwd[i]
        ok = ~(np.isnan(panel.score[i]) | np.isnan(f))
        enter, leave = list(held - prev), list(prev - held)
        idx = list(held)
        net[i] = ((f[idx].sum() - len(held) * f[ok].mean() if held else 0.0) / positions
                  - (buy[enter].sum() + sell[leave].sum()) / positions / 100)
        trips[i] = (len(enter) + len(leave)) / positions / 2
        prev = held
    return net, trips


def cost_facts(panel: Panel, top_fraction: float, periods_per_year: Optional[float],
               event: bool = False, exit_mark: Optional[float] = None,
               positions: Optional[int] = None) -> tuple[float, float, Optional[float]]:
    """Gate 3's facts without a mark (round 5 Task 1.2), buy-only at `top_fraction`:
    (top group over the universe before costs, round trips, both per year or per period when
    `periods_per_year` is None; break-even cost in percent of one round trip, None when the
    return before costs is not above 0).

    A round trip per period is (names entering / new group size + names leaving / old group
    size) / 2, the shares `period_returns` charges; so at a round-trip cost of c percent, half
    on each side, the net mean is the gross mean minus c / 100 x the mean round trips.
    """
    if positions is not None:  # a basket: round trips are entries plus exits over k, halved
        gross, trips = _basket_returns(panel, positions, 0.0, event, exit_mark, None)
    else:
        gross = period_returns(panel, top_fraction, cost_multiplier=0.0, event=event, exit_mark=exit_mark)
        trips = _group_trips(panel, top_fraction, event, exit_mark)
    scale = periods_per_year or 1.0
    mean_gross, mean_trips = float(np.nanmean(gross)), float(np.nanmean(trips))
    even = 100 * mean_gross / mean_trips if mean_gross > 0 and mean_trips > 0 else None
    return mean_gross * scale, mean_trips * scale, even


def _group_trips(panel: Panel, top_fraction: float, event: bool, exit_mark: Optional[float]) -> np.ndarray:
    trips = np.full(len(panel.dates), np.nan)
    prev: set = set()
    for i in range(len(panel.dates)):
        s, f = panel.score[i], panel.fwd[i]
        ok = np.nonzero(~(np.isnan(s) | np.isnan(f)))[0]
        if len(ok) < MIN_MARKET_SYMBOLS:
            continue
        k, top, _ = _groups(s, ok, top_fraction, event, exit_mark, frozenset(prev))
        new_n, old_n = (len(top), len(prev)) if event or exit_mark is not None else (k, k)
        trips[i] = ((len(top - prev) / new_n if top else 0.0) + (len(prev - top) / old_n if prev else 0.0)) / 2
        prev = top
    return trips


def period_returns(panel: Panel, top_fraction: float, cost_multiplier: float = 1.0,
                   long_short: bool = False, borrow: Optional[np.ndarray] = None,
                   event: bool = False, exit_mark: Optional[float] = None,
                   cost: Cost = None, positions: Optional[int] = None,
                   shortable: Optional[np.ndarray] = None) -> np.ndarray:
    """Net return per period of the top group against the universe (or against the bottom
    group, long-short). NaN where fewer than MIN_MARKET_SYMBOLS stocks have both values.

    `borrow` is the stock-loan interest per symbol for one holding period, in percent;
    `shortable` (per symbol) keeps the others out of the short group.
    `event` (Signal.event): the top group holds only stocks scored above 0, at most the top
    fraction, and the bottom group only stocks scored below 0. An empty group earns 0 (no
    benchmark); names leaving it still pay the exit cost, weighted by the old group's size.
    `exit_mark` (Signal.exits): a held name stays until its rank leaves that top fraction
    (`_groups`); the group's size then varies and its return is the mean of the names held.
    `cost` (Signal.costs): a broker and trade size (`cost_pct`). `positions` (Signal.positions):
    a basket of k names (`basket_holdings`); `top_fraction` is then unused. Buy-only.
    """
    if positions is not None:
        if long_short:
            raise GateError("a basket of positions is buy-only")
        return _basket_returns(panel, positions, cost_multiplier, event, exit_mark, cost)[0]
    buy = np.array([cost_pct(m, "buy", cost) for m in panel.markets]) * cost_multiplier
    sell = np.array([cost_pct(m, "sell", cost) for m in panel.markets]) * cost_multiplier
    sized = event or exit_mark is not None  # the group's size varies from period to period

    def turnover(new: set, old: set, enter: np.ndarray, leave: np.ndarray, k: int) -> float:
        """Cost in percent of the capital: entering names over the new group's size, leaving
        names over the old group's (both k for a dense signal, as before round 4)."""
        new_n, old_n = (len(new), len(old)) if sized else (k, k)
        return ((enter[list(new - old)].sum() / new_n if new else 0.0)
                + (leave[list(old - new)].sum() / old_n if old else 0.0))

    out = np.full(len(panel.dates), np.nan)
    prev_top: set = set()
    prev_bottom: set = set()
    for i in range(len(panel.dates)):
        s, f = panel.score[i], panel.fwd[i]
        ok = np.nonzero(~(np.isnan(s) | np.isnan(f)))[0]
        if len(ok) < MIN_MARKET_SYMBOLS:
            continue
        k, top, bottom = _groups(s, ok, top_fraction, event, exit_mark, frozenset(prev_top), shortable)
        top_idx = np.fromiter(top, int)
        net = (f[top_idx].mean() if top else 0.0) - turnover(top, prev_top, buy, sell, k) / 100
        if long_short:
            bottom_idx = np.fromiter(bottom, int)
            # Opening a short costs the sell side, closing it the buy side.
            short_cost = turnover(bottom, prev_bottom, sell, buy, k)
            loan = 0.0 if borrow is None or not bottom else borrow[bottom_idx].mean()
            net -= (f[bottom_idx].mean() if bottom else 0.0) + short_cost / 100 + loan / 100
            prev_bottom = bottom
        elif top:
            net -= f[ok].mean()
        out[i] = net
        prev_top = top
    return out


def sharpe(returns: np.ndarray) -> float:
    r = returns[~np.isnan(returns)]
    if len(r) < 2 or r.std() == 0:
        return float("nan")
    return float(r.mean() / r.std())


def purged_splits(n_periods: int, n_blocks: int = CV_BLOCKS, n_test: int = CV_TEST_BLOCKS,
                  embargo: float = EMBARGO) -> List[tuple[np.ndarray, np.ndarray]]:
    """(train, test) period indices for every choice of `n_test` test blocks out of `n_blocks`.

    Training drops the period on each side of a test block (its forward window touches the
    test block) and an embargo of `embargo` x periods after it.
    """
    blocks = np.array_split(np.arange(n_periods), n_blocks)
    gap = max(1, int(math.ceil(embargo * n_periods)))
    splits = []
    for chosen in combinations(range(n_blocks), n_test):
        test = np.concatenate([blocks[b] for b in chosen])
        banned = set(test.tolist())
        for b in chosen:
            lo, hi = blocks[b][0], blocks[b][-1]
            banned.update(range(lo - 1, lo))
            banned.update(range(hi + 1, hi + 1 + gap))
        train = np.array([p for p in range(n_periods) if p not in banned])
        splits.append((train, test))
    return splits


@dataclass
class PortfolioFit:
    oos: np.ndarray  # out-of-sample net return per period (mean over the splits holding it out)
    fractions: List[float]  # the top fraction chosen on each split's training blocks
    n_periods: int

    @property
    def fraction(self) -> float:
        return float(pd.Series(self.fractions).mode().iloc[0])


def purged_portfolio(panel: Panel, cost_multiplier: float = 1.0, long_short: bool = False,
                     borrow: Optional[np.ndarray] = None, event: bool = False,
                     exit_mark: Optional[float] = None, cost: Cost = None,
                     positions: Optional[int] = None, shortable: Optional[np.ndarray] = None) -> PortfolioFit:
    """Purged out-of-sample returns, the top fraction fitted on each split's training periods
    (a basket of `positions` has no fraction to fit: one candidate, unused)."""
    n = len(panel.dates)
    if n < MIN_PERIODS:
        raise GateError(f"only {n} non-overlapping periods; need at least {MIN_PERIODS}")
    candidates = TOP_FRACTIONS if positions is None else TOP_FRACTIONS[:1]
    by_fraction = {f: period_returns(panel, f, cost_multiplier, long_short, borrow, event, exit_mark, cost,
                                     positions, shortable) for f in candidates}
    total, count = np.zeros(n), np.zeros(n)
    fractions = []
    for train, test in purged_splits(n):
        best = max(candidates, key=lambda f: np.nan_to_num(sharpe(by_fraction[f][train]), nan=-np.inf))
        fractions.append(best)
        r = by_fraction[best][test]
        ok = ~np.isnan(r)
        total[test[ok]] += r[ok]
        count[test[ok]] += 1
    with np.errstate(invalid="ignore", divide="ignore"):
        oos = np.where(count > 0, total / count, np.nan)
    return PortfolioFit(oos, fractions, n)


def short_side(panel: Panel, horizon: str, store: Optional[Path] = None,
               today: Optional[date] = None) -> tuple[np.ndarray, np.ndarray, borrow_rates.Rates]:
    """(stock-loan interest per symbol for one holding period in percent, may-short mask, the
    rates) from the store, today's rate for every period; the assumption where none is fresh."""
    rates = borrow_rates.rates_for(panel.symbols, borrow_rates.read_store(store),
                                   today or datetime.now().date())
    loan = np.array([borrow_pct(m, holding_days(horizon), r) for m, r in zip(panel.markets, rates.rate)])
    return loan, rates.shortable, rates


def short_positions(panel: Panel, fraction: float, event: bool, shortable: np.ndarray) -> np.ndarray:
    """How many periods each symbol sits in the short group at `fraction` (all periods)."""
    count = np.zeros(len(panel.symbols), int)
    for i in range(len(panel.dates)):
        s, f = panel.score[i], panel.fwd[i]
        ok = np.nonzero(~(np.isnan(s) | np.isnan(f)))[0]
        if len(ok) >= MIN_MARKET_SYMBOLS:
            count[list(_groups(s, ok, fraction, event, shortable=shortable)[2])] += 1
    return count


def deflated_sharpe(returns: np.ndarray, n_tries: int) -> tuple[float, float, int]:
    """(deflated Sharpe probability, per-period Sharpe, observations)."""
    r = returns[~np.isnan(returns)]
    n = len(r)
    sr = sharpe(r)
    if n < 3 or math.isnan(sr):
        return float("nan"), sr, n
    skew = float(sps.skew(r))
    kurt = float(sps.kurtosis(r, fisher=False))
    denom = 1 - skew * sr + (kurt - 1) / 4 * sr**2
    if denom <= 0:
        return float("nan"), sr, n
    # Variance of the Sharpe estimate itself, the spread luck gives skill-free tries.
    variance = denom / (n - 1)
    if n_tries <= 1:
        return stats.probabilistic_sharpe_ratio(sr, 0.0, n, skew, kurt), sr, n
    return stats.deflated_sharpe_ratio(sr, variance, n_tries, n, skew, kurt), sr, n


def periods_per_year(horizon: str) -> Optional[float]:
    return 252 / horizon_steps(horizon) if horizon.endswith("d") else None


def holding_days(horizon: str) -> float:
    """Calendar days one period's position is held (for stock-loan interest)."""
    h = horizon_steps(horizon)
    return h * 7 / 5 if horizon.endswith("d") else 1.0


# --- The gates ---------------------------------------------------------------------------------

def _fmt(x: float, digits: int = 3) -> str:
    return "n/a" if x is None or (isinstance(x, float) and math.isnan(x)) else f"{x:.{digits}f}"


def _ledger_row(rows: List[Dict[str, str]], signal: str, variant: str, horizon: str,
                status: Sequence[str]) -> Optional[Dict[str, str]]:
    for r in rows:
        if (r["signal"], r["variant"], r["horizon"]) == (signal, variant, horizon) and r["status"] in status:
            return r
    return None


def run_gates(signal: Signal, variant: str, horizon: str, table: pd.DataFrame,
              ledger_path: Path, out_dir: Path, universe: str = "watchlist",
              holdout_start: str = HOLDOUT_START, dry_run: bool = False,
              now: Optional[datetime] = None, borrow_store: Optional[Path] = None) -> GateResult:
    """Take one signal variant through the five gates, update the ledger and write the report.

    `borrow_store`: the stock-loan rate store for the long-short version (default
    `borrow_rates.STORE_PATH`)."""
    now = now or datetime.now().astimezone()  # local time names the report
    result = GateResult()
    rows = result.rows
    if variant not in signal.variants:
        raise GateError(f"{signal.name} has no variant {variant!r}; known: {sorted(signal.variants)}")

    # Gate 1: a written reason and one planned test, in the ledger first.
    ledger_rows = ledger_mod.read_rows(ledger_path)
    planned = _ledger_row(ledger_rows, signal.name, variant, horizon, ("planned",))
    if planned is None:
        rows.append(GateRow(1, "planned ledger row", "none", "one `planned` row", False))
    elif not planned["reason"].strip():
        rows.append(GateRow(1, "written reason", "empty", "non-empty", False))
    else:
        rows.append(GateRow(1, "reason and planned test", f"ledger {planned['id']}", "present", True))
        result.ledger_id = planned["id"]
        ledger_mod.update_row(planned["id"], ledger_path, status="running")
    report_path = out_dir / f"{now.date().isoformat()}-{signal.name}.md"
    if _failed(rows):
        return _finish(result, 1, signal, variant, horizon, universe, ledger_path, report_path, dry_run, now)

    # Data: scores on the whole table, then the in-sample part only.
    scores = signal.variants[variant](table, horizon)
    insample, holdout = split_holdout(table, horizon, holdout_start)
    panel = non_overlapping(make_panel(insample, scores, horizon), horizon)
    result.details["in_sample_periods"] = len(panel.dates)
    if len(panel.dates) < MIN_PERIODS:
        raise GateError(f"only {len(panel.dates)} in-sample periods before {holdout_start}")

    # Gate 2: ranking power on non-overlapping periods.
    ic = stats.rank_ic(panel.score, panel.fwd)
    n_ic = int((~np.isnan(ic)).sum())
    if n_ic < 3:
        raise GateError(f"only {n_ic} periods with a rank IC")
    mean_ic, _, t = stats.newey_west_tstat(ic, lag=1)
    rows.append(GateRow(2, f"mean rank IC t-stat ({n_ic} non-overlapping periods, Newey-West lag 1)",
                        f"t = {_fmt(t, 2)} (mean IC {_fmt(mean_ic, 4)})", f">= {GATE_T_STAT}", t >= GATE_T_STAT))
    result.details.update(ic_mean=mean_ic, ic_t=t, ic_periods=n_ic)
    if _failed(rows):
        return _finish(result, 2, signal, variant, horizon, universe, ledger_path, report_path, dry_run, now)

    # Gate 3: money after costs, buy-only (and long-short for pairs), purged splits, DSR.
    n_tries = max(1, ledger_mod.count_tries(path=ledger_path))
    ppy = periods_per_year(horizon)
    exit_mark = signal.exits.get(variant)
    cost, positions = signal.costs.get(variant), signal.positions.get(variant)
    hold = dict(exit_mark=exit_mark, cost=cost, positions=positions)
    fit = purged_portfolio(panel, event=signal.event, **hold)
    dsr, sr, n_obs = deflated_sharpe(fit.oos, n_tries)
    cost_note = ", ".join(f"{m} {cost_pct(m, 'buy', cost) + cost_pct(m, 'sell', cost):.2f}%"
                          for m in sorted(set(panel.markets)))
    yearly = f", {sr * math.sqrt(ppy):.2f}/yr" if ppy and not math.isnan(sr) else ""
    group = f"top {fit.fraction:.0%}" if positions is None else f"{positions} position{'s' if positions != 1 else ''}"
    floor = fit.fraction if positions is None else 0.0
    band_note = "" if exit_mark is None else f", exit when out of the top {max(exit_mark, floor):.0%}"
    rows.append(GateRow(
        3, f"deflated Sharpe, buy-only ({group}{band_note}, {n_obs} periods, {n_tries} tries (distinct signal and variant pairs), "
           f"round trip {cost_note}, {cost_label(cost)})",
        f"{_fmt(dsr)} (Sharpe {_fmt(sr, 3)}/period{yearly})", f">= {GATE_DEFLATED_SHARPE}",
        dsr >= GATE_DEFLATED_SHARPE))
    result.details.update(fraction=fit.fraction, sharpe=sr, dsr=dsr, oos=fit.oos)
    if signal.pairs:
        borrow, shortable, rates = short_side(panel, horizon, borrow_store, now.date())
        fit_ls = purged_portfolio(panel, long_short=True, borrow=borrow, event=signal.event, cost=cost,
                                  shortable=shortable)
        dsr_ls, sr_ls, n_ls = deflated_sharpe(fit_ls.oos, n_tries)
        held = short_positions(panel, fit_ls.fraction, signal.event, shortable)
        barred = int((~shortable).sum())
        # The store holds today's answers only, so both caveats hold whenever it is used
        # (round 18 decisions 1 and 2); the date goes into the value, which the ledger keeps.
        caveats = (f"; rates read {rates.read_on}; today's rate is applied to the whole history; "
                   "today's list of stocks that may be sold short is applied to the whole history"
                   if rates.read_on else "")
        dated = f"rates of {rates.read_on}" if rates.read_on else "no stored rates"
        rows.append(GateRow(
            3, f"deflated Sharpe, long-short (reported apart; top and bottom {fit_ls.fraction:.0%}, "
               f"moomoo stock loan: {held[rates.fetched].sum()} short positions at a fetched rate, "
               f"{held[~rates.fetched].sum()} at {fees.MOOMOO_STOCK_LOAN_RATE:.1%}/yr assumed"
               + (f"; {barred} stock{'s' if barred != 1 else ''} not shortable left out" if barred else "")
               + caveats + ")",
            f"{dated}; {_fmt(dsr_ls)} (Sharpe {_fmt(sr_ls, 3)}/period)", f">= {GATE_DEFLATED_SHARPE}",
            dsr_ls >= GATE_DEFLATED_SHARPE))
        result.details.update(sharpe_long_short=sr_ls, dsr_long_short=dsr_ls)
        # Upper bound: the same at Futu's cash margin rates, in case a signal only pays at 3%.
        bound = np.array([borrow_pct(m, holding_days(horizon), fees.MOOMOO_MARGIN_RATE[m]) for m in panel.markets])
        dsr_hi, sr_hi, _ = deflated_sharpe(purged_portfolio(panel, long_short=True, borrow=bound, event=signal.event,
                                                               cost=cost, shortable=shortable).oos, n_tries)
        rates = ", ".join(f"{m} {fees.MOOMOO_MARGIN_RATE[m]:.1%}" for m in sorted(set(panel.markets)))
        rows.append(GateRow(
            3, f"deflated Sharpe, long-short at the margin-rate upper bound ({rates}; no mark)",
            f"{_fmt(dsr_hi)} (Sharpe {_fmt(sr_hi, 3)}/period)", f">= {GATE_DEFLATED_SHARPE}", None))
        if rows[-2].passed and not rows[-3].passed:
            rows[-3].passed = None  # pairs: either version meets the mark
            rows[-3].value += " (below the mark; the long-short version carries the gate)"
    gross, trips, even = cost_facts(panel, fit.fraction, ppy, signal.event, exit_mark, positions)
    per = "yr" if ppy else "period"
    rows += [
        GateRow(3, f"{group} over the universe before costs, buy-only (all in-sample periods)",
                f"{gross * 100:.2f}%/{per}", "none", None),
        GateRow(3, f"turnover of the {'top group' if positions is None else 'holdings'} (all in-sample periods)", f"{trips:.1f} round trips/{per}",
                "none", None),
        GateRow(3, "break-even cost (the mean after costs is zero; all in-sample periods)",
                "none (no return before costs)" if even is None else f"{even:.2f}% a round trip", "none", None),
    ]
    result.details.update(gross=gross, round_trips=trips, break_even_pct=even)
    if _failed(rows):
        return _finish(result, 3, signal, variant, horizon, universe, ledger_path, report_path, dry_run, now)

    # Gate 4: robustness.
    oos = fit.oos
    rows.extend(robustness_rows(panel, fit, signal.event, **hold))
    rows.extend(_pbo_rows(signal, horizon, insample, fit.fraction, panel, **hold))
    if _failed(rows):
        return _finish(result, 4, signal, variant, horizon, universe, ledger_path, report_path, dry_run, now)

    # Gate 5: the hold-out, opened once per variant. The row's own earlier opening counts too:
    # a resumed job reruns a "running" row, and must not open the hold-out a second time.
    opened = [r for r in ledger_rows if (r["signal"], r["variant"]) == (signal.name, variant)
              and r["holdout_opened_at"].strip()]
    if opened:
        when = opened[0]["holdout_opened_at"]
        log.warning("hold-out for %s/%s already opened at %s (ledger %s); refused",
                    signal.name, variant, when, opened[0]["id"])
        rows.append(GateRow(5, "hold-out opening", f"refused: already opened {when} (ledger {opened[0]['id']})",
                            "first opening", False))
        return _finish(result, 5, signal, variant, horizon, universe, ledger_path, report_path, dry_run, now)
    ledger_mod.update_row(result.ledger_id, ledger_path, holdout_opened_at=now.isoformat(timespec="seconds"))
    ho_panel = non_overlapping(make_panel(holdout, scores, horizon), horizon)
    ho = period_returns(ho_panel, fit.fraction, event=signal.event, **hold)
    effect_in, effect_out = float(np.nanmean(oos)), float(np.nanmean(ho))
    n_ho = int((~np.isnan(ho)).sum())
    keeps_sign = np.sign(effect_in) == np.sign(effect_out) and effect_out != 0
    rows.append(GateRow(
        5, f"hold-out mean return from {holdout_start} ({n_ho} periods) against in-sample "
           f"{effect_in * 100:.3f}%/period",
        f"{effect_out * 100:.3f}%/period", f"same sign, >= {GATE_HOLDOUT_SIZE:.0%} of the size",
        bool(keeps_sign and abs(effect_out) >= GATE_HOLDOUT_SIZE * abs(effect_in))))
    result.details.update(effect_in=effect_in, effect_out=effect_out)
    stopped = 5 if _failed(rows) else None
    return _finish(result, stopped, signal, variant, horizon, universe, ledger_path, report_path, dry_run, now)


def robustness_rows(panel: Panel, fit: PortfolioFit, event: bool = False,
                    exit_mark: Optional[float] = None, cost: Cost = None,
                    positions: Optional[int] = None) -> List[GateRow]:
    """Gate 4's halves, per-market and double-cost rows, all on purged out-of-sample series.

    Each per-market and double-cost series is its own purged fit, so the top fraction behind
    every period's return was chosen on training periods that exclude it (Task 1.3, round 2:
    applying the gate 3 fraction to every period reused in-sample choices).
    """
    def row(check: str, series: np.ndarray) -> GateRow:
        m = float(np.nanmean(series))
        return GateRow(4, f"{check} (out-of-sample)", f"{m * 100:.3f}%/period", "> 0", m > 0)

    hold = dict(exit_mark=exit_mark, cost=cost, positions=positions)
    half = len(fit.oos) // 2
    rows = [row("mean return, first half of the history", fit.oos[:half]),
            row("mean return, second half of the history", fit.oos[half:])]
    for market in sorted(set(panel.markets)):
        keep = panel.markets == market
        if keep.sum() < MIN_MARKET_SYMBOLS:
            rows.append(GateRow(4, f"mean return, {market} only", f"n/a ({keep.sum()} symbols)", "> 0", None))
            continue
        rows.append(row(f"mean return, {market} only",
                        purged_portfolio(restrict(panel, keep), event=event, **hold).oos))
    rows.append(row("mean return at double the cost",
                    purged_portfolio(panel, cost_multiplier=2.0, event=event, **hold).oos))
    return rows


def noise_panels(panel: Panel, n: int = N_NOISE_VARIANTS) -> List[Panel]:
    """`n` noise variants of `panel` (fixed seeds 0 to n-1): each reorders the stock columns of
    the scores by one permutation within each market and leaves the returns in place. A noise
    variant so keeps the signal's scores over time, its turnover and its costs, and loses any
    link to the returns (round 6 Task 1.1: round 5 redrew the shuffle every period, so noise
    traded every period and any slow signal beat it on costs alone).

    The permutation stays inside blocks of NOISE_BLOCK stocks that the signal first scores at
    about the same time, so a copy never hands a long-listed stock's scores to one listed years
    later and holds about as many stocks as the signal in every period (round 7 Task 1.4). A
    last block of one stock joins the block before it; a market of one stock keeps it."""
    scored = ~np.isnan(panel.score)
    first = np.where(scored.any(axis=0), scored.argmax(axis=0), len(panel.dates))  # never: last
    blocks = []
    for market in np.unique(panel.markets):
        cols = np.nonzero(panel.markets == market)[0]
        cols = cols[np.argsort(first[cols], kind="stable")]
        cuts = list(range(NOISE_BLOCK, len(cols), NOISE_BLOCK))
        if cuts and len(cols) - cuts[-1] == 1:
            cuts.pop()
        blocks += [b for b in np.split(cols, cuts) if len(b) >= 2]
    out = []
    for seed in range(n):
        rng = np.random.default_rng(seed)
        order = np.arange(len(panel.symbols))
        while blocks and np.array_equal(order, np.arange(len(order))):  # never the signal itself
            for b in blocks:
                order[b] = b[rng.permutation(len(b))]
        out.append(Panel(panel.dates, panel.symbols, panel.markets, panel.score[:, order], panel.fwd))
    return out


def _pbo(series: List[np.ndarray]) -> tuple[float, int, int]:
    """(probability of backtest overfitting, blocks, periods); NaN with 0 blocks if too short."""
    returns = np.column_stack(series)
    returns = returns[~np.isnan(returns).any(axis=1)]
    n_blocks = 16 if len(returns) >= 64 else 8 if len(returns) >= 16 else 0
    if not n_blocks:
        return float("nan"), 0, len(returns)
    return stats.probability_of_backtest_overfitting(returns, n_blocks)[0], n_blocks, len(returns)


def noise_check(panel: Panel, fraction: float, event: bool = False,
                exit_mark: Optional[float] = None, cost: Cost = None,
                positions: Optional[int] = None) -> GateRow:
    """Gate 4's overfitting check: `panel`'s returns at the top `fraction` against
    `N_NOISE_VARIANTS` noise variants (`noise_panels`). Across a signal's own equally good
    variants the probability is about 0.5 (`docs/study-results/2026-12-07-overfitting-check.md`),
    so the check compares against noise instead."""
    series = [period_returns(p, fraction, event=event, exit_mark=exit_mark, cost=cost, positions=positions)
              for p in [panel, *noise_panels(panel)]]
    check = f"overfitting probability across this variant and {N_NOISE_VARIANTS} noise variants"
    pbo, n_blocks, n_rows = _pbo(series)
    if not n_blocks:
        return GateRow(4, check, f"n/a ({n_rows} periods)", f"<= {GATE_OVERFITTING}", None)
    return GateRow(4, f"{check} ({n_blocks} blocks)", _fmt(pbo), f"<= {GATE_OVERFITTING}", pbo <= GATE_OVERFITTING)


def _pbo_rows(signal: Signal, horizon: str, insample: pd.DataFrame, fraction: float,
              panel: Panel, exit_mark: Optional[float] = None, cost: Cost = None,
              positions: Optional[int] = None) -> List[GateRow]:
    """The overfitting check on the row's own variant (`panel`), then the old number across
    the signal's variants (each with its own exit mark, cost and positions), no pass mark."""
    rows = [noise_check(panel, fraction, signal.event, exit_mark, cost, positions)]
    if len(signal.variants) >= 2:
        series = [period_returns(non_overlapping(make_panel(insample, fn(insample, horizon), horizon), horizon),
                                 fraction, event=signal.event, exit_mark=signal.exits.get(name),
                                 cost=signal.costs.get(name), positions=signal.positions.get(name))
                  for name, fn in signal.variants.items()]
        old, old_blocks, old_rows = _pbo(series)
        rows.append(GateRow(4, f"overfitting probability across {len(series)} variants (old check, no pass mark)",
                            _fmt(old) if old_blocks else f"n/a ({old_rows} periods)", "none", None))
    return rows


def _failed(rows: List[GateRow]) -> bool:
    return any(r.passed is False for r in rows)


def _finish(result: GateResult, stopped: Optional[int], signal: Signal, variant: str, horizon: str,
            universe: str, ledger_path: Path, report_path: Path, dry_run: bool, now: datetime) -> GateResult:
    result.stopped_at = stopped
    result.report_path = report_path
    write_report(result, signal, variant, horizon, universe, dry_run, now)
    if result.ledger_id:
        last = max(r.gate for r in result.rows)
        parts = [f"g{r.gate} {r.check.split(' (')[0]}: {r.value}" for r in result.rows if r.passed is not None]
        # Cut to 500 characters, but keep the deciding (last) line whole: shorten the earlier ones.
        tail = parts[-1][:500] if parts else ""
        head = "; ".join(parts[:-1])
        room = 500 - len(tail) - 2
        summary = tail if not head or room <= 0 else f"{head[:room]}; {tail}"
        # A planned row may already carry a note (ledger.reopen_skipped): keep it after the result.
        before = next((r["result"] for r in ledger_mod.read_rows(ledger_path)
                       if r["id"] == result.ledger_id), "")
        if before:
            summary = f"{summary}; before this run: {before}"
        ledger_mod.update_row(result.ledger_id, ledger_path, status="failed" if stopped else "passed",
                              gate_reached=str(last), result=summary,
                              report_path=str(report_path).replace("\\", "/"))
    return result


def write_report(result: GateResult, signal: Signal, variant: str, horizon: str, universe: str,
                 dry_run: bool, now: datetime) -> None:
    path = result.report_path
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = [
        f"# Gate report: {signal.name} / {variant} / {horizon} ({now.date().isoformat()})", "",
        f"Family {signal.family}; universe {universe}; ledger row {result.ledger_id or 'none'}; "
        f"hold-out from {HOLDOUT_START}; run at {now.isoformat(timespec='seconds')}"
        + (" **(dry run on synthetic data)**" if dry_run else "") + ".", "",
        UNIVERSE_NOTE, "",
        "| Gate | Check | Value | Pass mark | Result |", "|---|---|---|---|---|",
    ]
    for r in result.rows:
        verdict = "pass" if r.passed else "FAIL" if r.passed is False else "reported, no mark"
        lines.append(f"| {r.gate} | {r.check} | {r.value} | {r.mark} | {verdict} |")
    lines.append("")
    lines.append(f"**Stopped at gate {result.stopped_at}: failed.**" if result.stopped_at
                 else "**All five gates passed.**")
    lines.append("")
    path.write_text("\n".join(lines), encoding="utf-8")
