"""Backtest a long-or-cash timing rule against buy-and-hold (Task R5's code, shared since Task R7).

A position series says, after each day's close, whether the rule holds the instrument (1) or
cash (0). The decision on day t's close takes effect for the move from t to t+1, so a rule never
sees tomorrow's price. Each switch costs ``cost`` (0.1 %); buy-and-hold pays one entry trade.

Used by `scripts/backtest_ma_rule.py` (the 200-day rule) and `stock_advisor/ideas.py` (rules
drafted from shared posts).
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

COST = 0.001


def moving_average(close: pd.Series, window: int, kind: str) -> pd.Series:
    if kind == "sma":
        return close.rolling(window).mean()
    if kind == "ema":
        return close.ewm(span=window, adjust=False, min_periods=window).mean()
    raise ValueError(f"unknown kind {kind!r}")


def backtest_position(close: pd.Series, pos: pd.Series, cost: float = COST,
                      cash_daily: pd.Series | None = None) -> pd.DataFrame:
    """Daily equity of the rule and of buy-and-hold, both starting at 1 before the entry trade.

    ``close`` and ``pos`` share one index, which starts on the rule's first usable day.
    Columns: pos, rule, hold.
    """
    pos = pos.astype(int)
    ret = close.pct_change().fillna(0.0)
    cash = (pd.Series(0.0, index=close.index) if cash_daily is None
            else cash_daily.reindex(close.index).ffill().fillna(0.0))
    held = pos.shift(1, fill_value=0)              # position carried over the move into day t
    trades = (pos != held).astype(int)             # switch at day t's close
    rule = (1 + held * ret + (1 - held) * cash.shift(1, fill_value=0.0)) * (1 - cost) ** trades
    hold = (1 + ret)
    hold.iloc[0] *= 1 - cost
    return pd.DataFrame({"pos": pos, "rule": rule.cumprod(), "hold": hold.cumprod()})


def backtest(close: pd.Series, window: int = 200, kind: str = "sma", cost: float = COST,
             cash_daily: pd.Series | None = None) -> pd.DataFrame:
    """In while the close is above its ``window``-day average; starts when the average exists."""
    ma = moving_average(close, window, kind)
    start = ma.first_valid_index()
    close, ma = close.loc[start:], ma.loc[start:]
    return backtest_position(close, close > ma, cost, cash_daily)


def backtest_cross(close: pd.Series, fast: int, slow: int, kind: str = "sma",
                   cost: float = COST) -> pd.DataFrame:
    """In while the ``fast``-day average is above the ``slow``-day one."""
    fast_ma, slow_ma = moving_average(close, fast, kind), moving_average(close, slow, kind)
    start = max(fast_ma.first_valid_index(), slow_ma.first_valid_index())
    close = close.loc[start:]
    return backtest_position(close, fast_ma.loc[start:] > slow_ma.loc[start:], cost)


def metrics(equity: pd.Series, pos: pd.Series | None = None) -> dict:
    """Total and yearly return, deepest fall, trades and time in the market over ``equity``."""
    years = (equity.index[-1] - equity.index[0]).days / 365.25
    total = equity.iloc[-1] / equity.iloc[0]
    out = {"total": total - 1, "yearly": total ** (1 / years) - 1 if years > 0 else np.nan,
           "max_dd": (equity / equity.cummax() - 1).min()}
    if pos is not None:
        out["trades"] = int((pos.diff().fillna(0) != 0).sum())
        out["in_market"] = float(pos.shift(1).iloc[1:].mean())
    return out


def tbill_daily(irx: pd.Series) -> pd.Series:
    """^IRX is the 13-week T-bill yield in percent a year; turn it into a per-trading-day return."""
    return (1 + irx / 100) ** (1 / 252) - 1


def draw_equity_png(title: str, lines: dict[str, pd.Series], path: Path) -> None:
    """One phone-readable picture (1080 px wide): each equity line on a log scale, with legend."""
    from PIL import Image, ImageDraw, ImageFont

    width, height, pad_l, pad_r, pad_t, pad_b = 1080, 760, 130, 40, 150, 70
    img = Image.new("RGB", (width, height), "white")
    d = ImageDraw.Draw(img)
    font, small = ImageFont.load_default(size=30), ImageFont.load_default(size=24)
    palette = [(90, 90, 90), (0, 114, 178), (230, 120, 0)]
    index = next(iter(lines.values())).index
    lo = np.log10(min(s.min() for s in lines.values()))
    hi = np.log10(max(s.max() for s in lines.values()))
    hi = hi if hi > lo else lo + 1
    x0, x1, y0, y1 = pad_l, width - pad_r, pad_t, height - pad_b
    t0, t1 = index[0].value, max(index[-1].value, index[0].value + 1)

    def xy(ts, v):
        return (x0 + (ts.value - t0) / (t1 - t0) * (x1 - x0),
                y1 - (np.log10(v) - lo) / (hi - lo) * (y1 - y0))

    d.text((pad_l, 15), title[:60], fill="black", font=font)
    step = 0.5 if hi - lo > 1.5 else 0.1                        # grid in powers of ten
    for p in np.arange(np.floor(lo / step) * step, hi + step, step):
        if lo <= p <= hi:
            y = xy(index[0], 10.0 ** p)[1]
            d.line([(x0, y), (x1, y)], fill=(225, 225, 225), width=1)
            d.text((10, y - 12), f"x{10 ** p:,.2g}", fill="black", font=small)
    years = index.year
    step = max(1, (years[-1] - years[0]) // 6)
    for yr in range(years[0] + 1, years[-1] + 1, step):
        x = xy(pd.Timestamp(f"{yr}-01-01"), 1.0)[0]
        d.line([(x, y0), (x, y1)], fill=(235, 235, 235), width=1)
        d.text((x - 30, y1 + 15), str(yr), fill="black", font=small)
    for k, (name, s) in enumerate(lines.items()):
        colour = palette[k % len(palette)]
        weekly = s.resample("W").last().dropna()
        if len(weekly) > 1:
            d.line([xy(ts, v) for ts, v in weekly.items()], fill=colour, width=4)
        ly = 70 + k * 34
        d.line([(pad_l, ly + 12), (pad_l + 40, ly + 12)], fill=colour, width=6)
        d.text((pad_l + 50, ly), f"{name}: {s.iloc[-1]:,.2f}x", fill="black", font=small)
    img.save(path)
