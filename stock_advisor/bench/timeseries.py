"""The five gates for an index timing signal (`Signal.time_series`): a time-series test against
buy-and-hold, with the result shape and report of `gates.run_gates`.

Method choices (Task 1.2 of the round 2 plan; `gates.py` gives the shared rules):

- **Rule.** An index row's score is a position: hold the index while the score is above 0,
  hold cash (return 0) otherwise. Checked every `horizon` sessions, traded at the next open,
  so the table's forward return column is the period's return. The indices a signal covers
  are the symbols with at least one score that is not NaN.
- **Excess return.** Each period, the rule's return minus buy-and-hold's, averaged over the
  covered indices that have a score and a forward return that period. A switch pays the
  dearer broker's cost on the smallest real trade (`gates.default_cost_pct`): the sell side on
  stepping out, the buy side on stepping back in. Both start invested, so the first charge is
  the rule's first exit; buy-and-hold pays nothing after that.
- **Gate 2.** The mean difference between forward returns of "in" and "out" periods, pooled
  over the indices, as the slope of a regression on an in-or-out dummy. Its standard error is
  Newey-West (lag 1, `stats.newey_west_tstat`) on the regression scores summed within each
  date, so the indices' periods on one date count as one cluster.
- **Gate 3.** The deflated Sharpe of the excess return, deflated by the ledger's count of
  tries. The rule has no fitted parameter (the threshold is 0 by definition), so the purged
  splits of `gates.purged_portfolio` leave every period out of sample unchanged; the excess
  series is used as it is. The rule's own Sharpe and worst fall stand beside buy-and-hold's as
  facts without a mark.
- **Gate 4.** Mean excess positive in both halves of the in-sample history, for each index
  alone and at double the cost; the probability of backtest overfitting across the signal's
  variants on their excess series (not defined for one variant: reported, not failed).
- **Gate 5.** The hold-out from `HOLDOUT_START` opens once per variant; its mean excess must
  keep the in-sample sign and at least `GATE_HOLDOUT_SIZE` of the size.
"""

from __future__ import annotations

import logging
import math
from datetime import datetime
from pathlib import Path
from typing import List, Optional

import numpy as np
import pandas as pd

from . import ledger as ledger_mod
from . import stats
from .config import (
    GATE_DEFLATED_SHARPE,
    GATE_HOLDOUT_SIZE,
    GATE_OVERFITTING,
    GATE_T_STAT,
    HOLDOUT_START,
    TIMESERIES_START,
)
from .gates import (
    DEFAULT_TRADE,
    MIN_PERIODS,
    GateError,
    GateResult,
    GateRow,
    Panel,
    _failed,
    _finish,
    _fmt,
    _ledger_row,
    date_column,
    default_cost_pct,
    deflated_sharpe,
    horizon_steps,
    make_panel,
    periods_per_year,
    sharpe,
    split_holdout,
)
from .signals import Signal

log = logging.getLogger(__name__)

# The fee table that prices a fund on each index (an S&P 500 or Nasdaq-100 fund trades in the
# US, a Hang Seng fund in Hong Kong).
INDEX_MARKET = {"^GSPC": "US", "^NDX": "US", "^HSI": "HK"}


def index_market(symbol: str, table_market: str) -> str:
    market = INDEX_MARKET.get(symbol, table_market)
    if market not in DEFAULT_TRADE:
        raise GateError(f"no fee table for index {symbol!r} (market {table_market!r}); "
                        f"known indices: {sorted(INDEX_MARKET)}")
    return market


# --- Data -------------------------------------------------------------------------------------

def index_panel(table: pd.DataFrame, scores: pd.Series, horizon: str) -> Panel:
    """Non-overlapping periods of the covered indices, with the fee market per index.

    Each index keeps every `horizon`-th of its own sessions. A stride on the merged Hong Kong
    and US calendar would let one market's holidays shorten the other's periods, so its
    forward windows would overlap (pre-release review, round 2)."""
    panel = make_panel(table, scores, horizon)
    col = date_column(table)
    present = (table.assign(_row=1.0)
               .pivot_table(index=col, columns="symbol", values="_row", aggfunc="first")
               .reindex(index=panel.dates, columns=panel.symbols).notna()
               .to_numpy(dtype=bool))  # an empty table (a cut's hold-out) pivots to float
    keep = present & ((np.cumsum(present, axis=0) - 1) % horizon_steps(horizon) == 0)
    rows = keep.any(axis=1)
    score = np.where(keep, panel.score, np.nan)[rows]
    fwd = np.where(keep, panel.fwd, np.nan)[rows]
    market_of = table.drop_duplicates("symbol").set_index("symbol")["market"]
    markets = np.array([index_market(s, market_of.get(s, "OTHER")) for s in panel.symbols])
    return Panel(panel.dates[rows], panel.symbols, markets, score, fwd)


def covered(table: pd.DataFrame, scores: pd.Series) -> pd.DataFrame:
    """The rows from ``TIMESERIES_START`` of the indices the signal scores (a score that is
    not NaN on some row). Scores are computed on the whole table first, so a rule that reads
    past sessions still sees the years before the start."""
    when = pd.to_datetime(table[date_column(table)])
    start = pd.Timestamp(TIMESERIES_START)
    if when.dt.tz is not None:
        start = start.tz_localize(when.dt.tz)
    table = table[when >= start]
    has_score = scores.reindex(table.index).notna().groupby(table["symbol"]).any()
    symbols = has_score[has_score].index
    if len(symbols) == 0:
        raise GateError("the signal scores no row of the table")
    return table[table["symbol"].isin(symbols)]


def panels(table: pd.DataFrame, scores: pd.Series, horizon: str,
           holdout_start: str = HOLDOUT_START) -> tuple[Panel, Panel]:
    """(in-sample, hold-out) panels of the covered indices (`gates.split_holdout` rules)."""
    rows = covered(table, scores)
    insample, holdout = split_holdout(rows, horizon, holdout_start)
    return index_panel(insample, scores, horizon), index_panel(holdout, scores, horizon)


# --- The rule -----------------------------------------------------------------------------------

def positions(panel: Panel) -> np.ndarray:
    """In (1.0) or out (0.0) per period and index; NaN where the score or return is missing."""
    ok = ~(np.isnan(panel.score) | np.isnan(panel.fwd))
    return np.where(ok, (panel.score > 0).astype(float), np.nan)


def switch_costs(panel: Panel, cost_multiplier: float = 1.0) -> np.ndarray:
    """Cost per period and index, as a fraction: the sell side on stepping out, the buy side
    on stepping back in. Both start invested. A missing period leaves the position as it was."""
    pos = positions(panel)
    buy = np.array([default_cost_pct(m, "buy") for m in panel.markets]) * cost_multiplier / 100
    sell = np.array([default_cost_pct(m, "sell") for m in panel.markets]) * cost_multiplier / 100
    cost = np.zeros(pos.shape)
    prev = np.ones(pos.shape[1])
    for i in range(pos.shape[0]):
        now = np.where(np.isnan(pos[i]), prev, pos[i])
        cost[i] = np.where(now < prev, sell, 0.0) + np.where(now > prev, buy, 0.0)
        prev = now
    return cost


def rule_returns(panel: Panel, cost_multiplier: float = 1.0) -> tuple[np.ndarray, np.ndarray]:
    """(rule, buy-and-hold) net return per period, each the mean over the indices with a
    position that period; NaN where none has one."""
    pos = positions(panel)
    ok = ~np.isnan(pos)
    net = np.where(ok, pos * panel.fwd - switch_costs(panel, cost_multiplier), 0.0)
    count = ok.sum(axis=1)
    with np.errstate(invalid="ignore", divide="ignore"):
        rule = np.where(count > 0, net.sum(axis=1) / count, np.nan)
        hold = np.where(count > 0, np.where(ok, panel.fwd, 0.0).sum(axis=1) / count, np.nan)
    return rule, hold


def excess_returns(panel: Panel, cost_multiplier: float = 1.0) -> np.ndarray:
    rule, hold = rule_returns(panel, cost_multiplier)
    return rule - hold


def worst_fall(returns: np.ndarray) -> float:
    """Largest fall from a peak of the compounded series (a fraction, 0 or negative)."""
    r = returns[~np.isnan(returns)]
    if len(r) == 0:
        return float("nan")
    wealth = np.cumprod(1 + r)
    return float((wealth / np.maximum.accumulate(wealth) - 1).min())


def one_index(panel: Panel, j: int) -> Panel:
    keep = np.zeros(len(panel.symbols), dtype=bool)
    keep[j] = True
    return Panel(panel.dates, panel.symbols[keep], panel.markets[keep], panel.score[:, keep], panel.fwd[:, keep])


# --- Gate 2 statistic --------------------------------------------------------------------------

def timing_tstat(panel: Panel) -> tuple[float, float, int, int]:
    """(mean forward return of in periods minus out periods, its t-stat, in count, out count).

    The difference is the slope of an OLS of the forward return on the in-or-out dummy. Its
    error is Newey-West (lag 1) on the per-date sums of the regression scores x e, so the
    indices' periods on one date are one cluster.
    """
    pos = positions(panel)
    ok = ~np.isnan(pos)
    y, d = panel.fwd[ok], pos[ok]
    date_idx = np.broadcast_to(np.arange(len(panel.dates))[:, None], pos.shape)[ok]
    n_in, n_out = int(d.sum()), int((1 - d).sum())
    if n_in < 2 or n_out < 2:
        return float("nan"), float("nan"), n_in, n_out
    x = d - d.mean()
    sxx = float(x @ x)
    slope = float(x @ y) / sxx
    resid = y - y.mean() - slope * x
    cluster_scores = np.bincount(date_idx, weights=x * resid, minlength=len(panel.dates))
    cluster_scores = cluster_scores[np.bincount(date_idx, minlength=len(panel.dates)) > 0]
    n_dates = len(cluster_scores)
    # newey_west_tstat gives se_mean = sqrt(LRV / T); the slope's variance is T x LRV / sxx^2.
    _, se_mean, _ = stats.newey_west_tstat(cluster_scores, lag=1)
    se_slope = se_mean * n_dates / sxx
    t = slope / se_slope if se_slope > 0 else float("nan")
    return slope, t, n_in, n_out


# --- The gates ---------------------------------------------------------------------------------

def run_timeseries_gates(signal: Signal, variant: str, horizon: str, table: pd.DataFrame,
                         ledger_path: Path, out_dir: Path, universe: str = "indices",
                         holdout_start: str = HOLDOUT_START, dry_run: bool = False,
                         now: Optional[datetime] = None) -> GateResult:
    """Take one index timing signal variant through the five gates; ledger and report as
    `gates.run_gates`."""
    if not signal.time_series:
        raise GateError(f"{signal.name} is not a time-series signal (Signal.time_series is False); "
                        "use gates.run_gates")
    if variant not in signal.variants:
        raise GateError(f"{signal.name} has no variant {variant!r}; known: {sorted(signal.variants)}")
    now = now or datetime.now().astimezone()
    result = GateResult()
    rows = result.rows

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

    scores = signal.variants[variant](table, horizon)
    panel, ho_panel = panels(table, scores, horizon, holdout_start)
    result.details["in_sample_periods"] = len(panel.dates)
    result.details["indices"] = list(panel.symbols)
    if len(panel.dates) < MIN_PERIODS:
        raise GateError(f"only {len(panel.dates)} in-sample periods before {holdout_start}")

    # Gate 2: do in periods beat out periods?
    diff, t, n_in, n_out = timing_tstat(panel)
    if n_in < 2 or n_out < 2:
        raise GateError(f"the rule is in on {n_in} and out on {n_out} index periods; need 2 of each")
    rows.append(GateRow(
        2, f"in minus out forward return t-stat ({n_in} in, {n_out} out index periods over "
           f"{len(panel.dates)} non-overlapping dates, {len(panel.symbols)} indices; Newey-West lag 1, "
           "dates as clusters)",
        f"t = {_fmt(t, 2)} (difference {diff * 100:.3f}%/period)", f">= {GATE_T_STAT}", t >= GATE_T_STAT))
    result.details.update(timing_diff=diff, timing_t=t, in_periods=n_in, out_periods=n_out)
    if _failed(rows):
        return _finish(result, 2, signal, variant, horizon, universe, ledger_path, report_path, dry_run, now)

    # Gate 3: the rule against buy-and-hold after switch costs.
    n_tries = max(1, ledger_mod.count_tries(path=ledger_path))
    rule, hold = rule_returns(panel)
    excess = rule - hold
    dsr, sr, n_obs = deflated_sharpe(excess, n_tries)
    ppy = periods_per_year(horizon)
    cost_note = ", ".join(f"{m} sell {default_cost_pct(m, 'sell'):.2f}% / buy {default_cost_pct(m, 'buy'):.2f}%"
                          for m in sorted(set(panel.markets)))
    switches = int((switch_costs(panel) > 0).sum())
    yearly = f", {sr * math.sqrt(ppy):.2f}/yr" if ppy and not math.isnan(sr) else ""
    rows.append(GateRow(
        3, f"deflated Sharpe of the excess over buy-and-hold ({n_obs} periods, {n_tries} tries (distinct signal and variant pairs), "
           f"{switches} switches at {cost_note})",
        f"{_fmt(dsr)} (Sharpe {_fmt(sr, 3)}/period{yearly}; mean excess {np.nanmean(excess) * 100:.3f}%/period)",
        f">= {GATE_DEFLATED_SHARPE}", dsr >= GATE_DEFLATED_SHARPE))
    for name, series in (("the rule", rule), ("buy-and-hold", hold)):
        rows.append(GateRow(
            3, f"{name}: Sharpe and worst fall (no mark)",
            f"Sharpe {_fmt(sharpe(series), 3)}/period, mean {np.nanmean(series) * 100:.3f}%/period, "
            f"worst fall {worst_fall(series) * 100:.1f}%", "reported", None))
    result.details.update(sharpe=sr, dsr=dsr, oos=excess, rule=rule, hold=hold, switches=switches)
    if _failed(rows):
        return _finish(result, 3, signal, variant, horizon, universe, ledger_path, report_path, dry_run, now)

    # Gate 4: robustness.
    half = len(excess) // 2
    for name, part in (("first half", excess[:half]), ("second half", excess[half:])):
        m = float(np.nanmean(part))
        rows.append(GateRow(4, f"mean excess, {name} of the history", f"{m * 100:.3f}%/period", "> 0", m > 0))
    for j, symbol in enumerate(panel.symbols):
        m = float(np.nanmean(excess_returns(one_index(panel, j))))
        rows.append(GateRow(4, f"mean excess, {symbol} only", f"{m * 100:.3f}%/period", "> 0", m > 0))
    m2 = float(np.nanmean(excess_returns(panel, cost_multiplier=2.0)))
    rows.append(GateRow(4, "mean excess at double the cost", f"{m2 * 100:.3f}%/period", "> 0", m2 > 0))
    rows.append(_pbo_row(signal, horizon, table, holdout_start))
    if _failed(rows):
        return _finish(result, 4, signal, variant, horizon, universe, ledger_path, report_path, dry_run, now)

    # Gate 5: the hold-out, opened once per variant (the row's own earlier opening counts too).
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
    ho = excess_returns(ho_panel)
    effect_in, effect_out = float(np.nanmean(excess)), float(np.nanmean(ho))
    n_ho = int((~np.isnan(ho)).sum())
    keeps_sign = np.sign(effect_in) == np.sign(effect_out) and effect_out != 0
    rows.append(GateRow(
        5, f"hold-out mean excess from {holdout_start} ({n_ho} periods) against in-sample "
           f"{effect_in * 100:.3f}%/period",
        f"{effect_out * 100:.3f}%/period", f"same sign, >= {GATE_HOLDOUT_SIZE:.0%} of the size",
        bool(keeps_sign and abs(effect_out) >= GATE_HOLDOUT_SIZE * abs(effect_in))))
    result.details.update(effect_in=effect_in, effect_out=effect_out)
    stopped = 5 if _failed(rows) else None
    return _finish(result, stopped, signal, variant, horizon, universe, ledger_path, report_path, dry_run, now)


def _pbo_row(signal: Signal, horizon: str, table: pd.DataFrame, holdout_start: str) -> GateRow:
    check = "overfitting probability across variants"
    if len(signal.variants) < 2:
        return GateRow(4, check, "n/a (one variant)", f"<= {GATE_OVERFITTING}", None)
    series: List[pd.Series] = []
    for fn in signal.variants.values():
        panel, _ = panels(table, fn(table, horizon), horizon, holdout_start)
        series.append(pd.Series(excess_returns(panel), index=panel.dates))
    returns = pd.concat(series, axis=1).dropna().to_numpy()
    n_blocks = 16 if len(returns) >= 64 else 8 if len(returns) >= 16 else 0
    if not n_blocks:
        return GateRow(4, check, f"n/a ({len(returns)} periods)", f"<= {GATE_OVERFITTING}", None)
    pbo, _ = stats.probability_of_backtest_overfitting(returns, n_blocks)
    return GateRow(4, f"overfitting probability across {len(series)} variants ({n_blocks} blocks, excess series)",
                   _fmt(pbo), f"<= {GATE_OVERFITTING}", pbo <= GATE_OVERFITTING)
