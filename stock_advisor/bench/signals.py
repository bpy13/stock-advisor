"""Signals the bench can test, registered by name.

A signal is a function ``(table, horizon) -> score per row`` on the signal table
(`bench/table.py`): one row per symbol per date, the score aligned on the table's index. A
higher score means the stock is expected to do better. A signal may have several variants
(parameter choices); gate 4 measures overfitting across them, so every variant tried belongs
here, not only the best one.

Only the synthetic signals that prove the bench live here so far (Task 1.4). Round 1 adds the
real ones.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable, Dict

import numpy as np
import pandas as pd

from .table import price_columns

ScoreFn = Callable[[pd.DataFrame, str], pd.Series]


@dataclass(frozen=True)
class Signal:
    name: str
    family: str
    variants: Dict[str, ScoreFn] = field(default_factory=dict)
    # A pairs signal (buy the laggard, short its partner) also runs gate 3 long-short.
    pairs: bool = False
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
