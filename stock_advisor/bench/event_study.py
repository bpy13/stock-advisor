"""Event-study statistics for news signals (research file section 2f).

Pure functions on pandas/numpy; no file or store access. The steps:

1. ``locate_events``: each event time maps to its start bar. An event inside a bar starts at
   that bar's open; an event outside trading hours starts at the next bar's open (the
   ``news/reactions.py`` rule). Trading hours come from the bars themselves.
2. ``event_study``: per event, the cumulative abnormal return (CAR) over ``horizon`` bars, from
   the start bar's open to the close ``horizon - 1`` bars later, minus what a market model
   predicts. The model is fitted by OLS on log close-to-close returns of the ``estimation``
   bars that end before the start bar, so the event never feeds its own benchmark. Without a
   market series (an index tested on its own) the model is the constant mean. The window
   starts at an open, so it lacks the start bar's overnight gap (previous close to open) that
   the close-to-close model holds; the expected return adds back the mean gap of the same
   estimation bars (stock gap minus beta times market gap). Without that, every CAR carried
   minus the mean gap (Task 5.1 review: about -0.0005 a day on the Hang Seng index).
3. Each CAR is divided by its forecast-error standard deviation (Campbell, Lo and MacKinlay
   1997, eq. 4.4.14 summed over the window) and the Boehmer-Musumeci-Poulsen (1991) t-stat is
   ``mean(SCAR) * sqrt(N) / sd(SCAR)``.
4. Kolari and Pynnönen (2010) multiply that t by ``sqrt((1 - r) / (1 + (N - 1) r))``. Their r
   is the mean cross-correlation of abnormal returns when all events share one day. Here
   events may spread over time, so r is the mean over all event pairs of the correlation of
   their CARs: the two symbols' residual correlation times the share of the window they
   overlap (0 for windows that do not overlap; same symbol counts as correlation 1). With all
   events on one day this is exactly the paper's r. A negative r is set to 0, so the
   correction never raises t.

Clusters: events of one symbol that start on the same bar (several stories about the same
thing, on a daily panel the same day) are one observation. ``EventStudyResult.n_raw`` keeps the
count before that.

Horizons (``HORIZONS``): 1 hour = one 60-minute bar, 1 day = one daily bar, 5 days = five
daily bars.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

import numpy as np
import pandas as pd
from scipy import stats as sps

# horizon name -> (bar interval, number of bars in the event window)
HORIZONS = {"1h": ("60m", 1), "1d": ("1d", 1), "5d": ("1d", 5)}

DEFAULT_ESTIMATION_BARS = 250
DEFAULT_MIN_ESTIMATION_BARS = 60


@dataclass(frozen=True)
class EventStudyResult:
    n_raw: int  # events given, after dropping unknown symbols and bars
    n: int  # events tested: one per (symbol, start bar), with a full window and fit
    mean_car: float
    mean_scar: float
    t_bmp: float  # Boehmer-Musumeci-Poulsen standardised cross-sectional t
    r: float  # mean pairwise correlation of the events' CARs (0 or more)
    t_kp: float  # t_bmp times the Kolari-Pynnönen factor
    p_kp: float  # two-sided normal p-value of t_kp
    events: pd.DataFrame  # one row per tested event: symbol, bar, car, sd, scar


def locate_events(bar_ends, times) -> np.ndarray:
    """Start bar position of each event time, or -1 when no bar ends after it.

    ``bar_ends``: sorted bar close times (one per panel row). The first bar ending after t is
    the bar covering t when t is in session, else the next bar, whose open is the first price
    after the event (overnight, lunch, weekend).
    """
    ends = pd.DatetimeIndex(bar_ends).asi8
    t = pd.DatetimeIndex(times).asi8
    pos = np.searchsorted(ends, t, side="right")
    return np.where(pos < len(ends), pos, -1)


def kolari_pynnonen_factor(r: float, n: int) -> float:
    """The Kolari-Pynnönen (2010) multiplier for a t-stat of n events with mean correlation r."""
    r = max(float(r), 0.0)
    return float(np.sqrt((1.0 - r) / (1.0 + (n - 1) * r)))


def bmp_t(scar) -> float:
    """Boehmer-Musumeci-Poulsen t: mean standardised CAR over its cross-sectional error."""
    scar = np.asarray(scar, float)
    n = len(scar)
    if n < 2:
        return float("nan")
    sd = scar.std(ddof=1)
    return float(scar.mean() * np.sqrt(n) / sd) if sd > 0 else float("nan")


def _fit_before(yv: np.ndarray, xv: Optional[np.ndarray], b, si, window: int, min_obs: int):
    """Market-model OLS of symbol si's returns on x over the ``window`` bars before bar b.

    One fit per event, from cumulative sums: bars b - window .. b - 1, so nothing at or after
    the event's start bar is used. Returns arrays (alpha, beta, s2, n, xbar, sxx); NaN where
    fewer than ``min_obs`` bars have both returns.
    """
    xs = np.zeros_like(yv) if xv is None else np.broadcast_to(xv[:, None], yv.shape)
    mask = np.isfinite(yv) & np.isfinite(xs)
    y0, x0 = np.where(mask, yv, 0.0), np.where(mask, xs, 0.0)
    lo = np.maximum(b - window, 0)

    def wsum(a):
        c = np.vstack([np.zeros((1, a.shape[1])), np.cumsum(a, axis=0)])
        return c[b, si] - c[lo, si]

    n = wsum(mask.astype(float))
    sx, sy = wsum(x0), wsum(y0)
    sxx, sxy, syy = wsum(x0 * x0), wsum(x0 * y0), wsum(y0 * y0)
    n = np.where(n >= min_obs, n, np.nan)
    xbar, ybar = sx / n, sy / n
    sxx_c, sxy_c, syy_c = sxx - sx * xbar, sxy - sx * ybar, syy - sy * ybar
    if xv is None:
        beta = np.where(np.isfinite(n), 0.0, np.nan)
        s2 = syy_c / (n - 1)
    else:
        sxx_c = np.where(sxx_c > 0, sxx_c, np.nan)
        beta = sxy_c / sxx_c
        s2 = (syy_c - beta * sxy_c) / (n - 2)
    alpha = ybar - beta * xbar
    return alpha, beta, np.where(s2 > 0, s2, np.nan), n, xbar, sxx_c


def _mean_before(v: np.ndarray, b, si, window: int) -> np.ndarray:
    """Mean of v[:, si] over bars b - window .. b - 1, ignoring NaN (NaN when none)."""
    ok = np.isfinite(v)
    c = np.vstack([np.zeros((1, v.shape[1])), np.cumsum(np.where(ok, v, 0.0), axis=0)])
    k = np.vstack([np.zeros((1, v.shape[1])), np.cumsum(ok, axis=0)])
    lo = np.maximum(b - window, 0)
    n = k[b, si] - k[lo, si]
    with np.errstate(invalid="ignore", divide="ignore"):
        return np.where(n > 0, (c[b, si] - c[lo, si]) / n, np.nan)


def _residual_correlation(y: pd.DataFrame, x: Optional[pd.Series]) -> np.ndarray:
    """Correlation between symbols of full-sample market-model residuals (NaN pairs -> 0)."""
    yv = y.to_numpy(float)
    if x is None:
        resid = yv - np.nanmean(yv, axis=0)
    else:
        xv = np.broadcast_to(x.to_numpy(float)[:, None], yv.shape)
        both = np.isfinite(yv) & np.isfinite(xv)
        xm, ym = np.where(both, xv, np.nan), np.where(both, yv, np.nan)
        dx, dy = xm - np.nanmean(xm, axis=0), ym - np.nanmean(ym, axis=0)
        with np.errstate(invalid="ignore", divide="ignore"):
            beta = np.nansum(dx * dy, axis=0) / np.nansum(dx * dx, axis=0)
        resid = dy - beta * dx
    corr = pd.DataFrame(resid).corr(min_periods=DEFAULT_MIN_ESTIMATION_BARS).fillna(0.0)
    out = corr.to_numpy(copy=True)
    np.fill_diagonal(out, 1.0)
    return out


def _mean_pair_correlation(sym_idx, bars, horizon: int, corr: np.ndarray, n_bars: int) -> float:
    """Mean over all ordered pairs i != j of corr[sym_i, sym_j] * overlap(i, j) / horizon."""
    n = len(bars)
    if n < 2:
        return 0.0
    counts = np.zeros((n_bars, corr.shape[0]))
    np.add.at(counts, (bars, sym_idx), 1.0)
    weighted = counts @ corr  # row t: sum over events starting at t of their correlation row
    total = 0.0
    for d in range(-(horizon - 1), horizon):
        w = (horizon - abs(d)) / horizon
        if d >= 0:
            total += w * float(np.sum(weighted[: n_bars - d] * counts[d:]))
        else:
            total += w * float(np.sum(weighted[-d:] * counts[: n_bars + d]))
    total -= n  # each event paired with itself (correlation 1, full overlap)
    return total / (n * (n - 1))


def event_study(
    open_: pd.DataFrame,
    close: pd.DataFrame,
    events: pd.DataFrame,
    horizon: int,
    market_open: Optional[pd.Series] = None,
    market_close: Optional[pd.Series] = None,
    estimation: int = DEFAULT_ESTIMATION_BARS,
    min_estimation: int = DEFAULT_MIN_ESTIMATION_BARS,
) -> EventStudyResult:
    """Test whether events move prices over ``horizon`` bars.

    ``open_`` / ``close``: bar prices, one row per bar (same index), one column per symbol.
    ``events``: columns ``symbol`` and ``bar`` (row position from ``locate_events``).
    ``market_open`` / ``market_close``: the market index on the same rows, or None for the
    constant-mean model.
    """
    if horizon < 1:
        raise ValueError("horizon must be at least 1 bar")
    if (market_open is None) != (market_close is None):
        raise ValueError("give both market_open and market_close, or neither")
    symbols = list(close.columns)
    n_bars = len(close)
    ev = events[["symbol", "bar"]].copy()
    ev = ev[ev["symbol"].isin(symbols) & (ev["bar"] >= 0) & (ev["bar"] < n_bars)]
    n_raw = len(ev)
    ev = ev.drop_duplicates().astype({"bar": int})

    logc = np.log(close)
    y = logc.diff()
    x = None if market_close is None else np.log(market_close).diff()

    col = {s: i for i, s in enumerate(symbols)}
    si = ev["symbol"].map(col).to_numpy(int)
    b = ev["bar"].to_numpy(int)
    end = b + horizon - 1
    inside = end < n_bars
    si, b, end = si[inside], b[inside], end[inside]

    r_w = logc.to_numpy()[end, si] - np.log(open_.to_numpy()[b, si])
    a, be, var_s, ne, xbar, sxx_c = _fit_before(
        y.to_numpy(float), None if x is None else x.to_numpy(float), b, si,
        estimation, min_estimation)
    gap_y = _mean_before((np.log(open_) - logc.shift(1)).to_numpy(float), b, si, estimation)
    if x is None:
        rm_w = np.zeros(len(b))
        gap_x = np.zeros(len(b))
        extra = 0.0
    else:
        rm_w = np.log(market_close.to_numpy()[end]) - np.log(market_open.to_numpy()[b])
        mgap = (np.log(market_open) - np.log(market_close).shift(1)).to_numpy(float)
        gap_x = _mean_before(mgap[:, None], b, np.zeros(len(b), int), estimation)
        extra = (rm_w - horizon * xbar) ** 2 / sxx_c
    # Start-bar gap missing from the window: add back its estimation-window mean.
    car = r_w - horizon * a - be * rm_w + np.nan_to_num(gap_y - be * gap_x)
    sd = np.sqrt(var_s * (horizon + horizon**2 / ne + extra))
    scar = car / sd
    keep = np.isfinite(scar)
    out = pd.DataFrame({
        "symbol": np.asarray(symbols, dtype=object)[si[keep]],
        "bar": b[keep],
        "car": car[keep],
        "sd": sd[keep],
        "scar": scar[keep],
    })

    n = len(out)
    t = bmp_t(out["scar"])
    r = 0.0
    if n >= 2:
        corr = _residual_correlation(y, x)
        r = max(_mean_pair_correlation(si[keep], b[keep], horizon, corr, n_bars), 0.0)
    t_kp = t * kolari_pynnonen_factor(r, n) if n >= 2 else float("nan")
    p = float(2 * sps.norm.sf(abs(t_kp))) if np.isfinite(t_kp) else float("nan")
    return EventStudyResult(
        n_raw=n_raw,
        n=n,
        mean_car=float(out["car"].mean()) if n else float("nan"),
        mean_scar=float(out["scar"].mean()) if n else float("nan"),
        t_bmp=t,
        r=r,
        t_kp=t_kp,
        p_kp=p,
        events=out,
    )
