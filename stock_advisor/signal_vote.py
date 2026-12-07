"""A layered trading setup against the single-rule bot it would replace (Task R7a, idea 20).

The post says: don't build one monolithic bot; build a data layer, a research layer of several
analysts, and a framework layer that combines them. Without an LLM (it would cost money and it
already knows the future of any past date), the same shape is tested on daily prices:

- data layer: the stored daily closes;
- research layer: three analysts, each saying "hold" or "cash" after each close:
  trend (close above its 200-day average), momentum (up over the last 126 days),
  mean reversion (14-day RSI below 70, so not overbought);
- framework layer: hold when at least two of the three say hold.

The baseline is the single trend rule alone, and buy-and-hold. Same costs (0.1 % a trade).
"""
from __future__ import annotations

from typing import Callable

import pandas as pd

from stock_advisor import indicators, rule_backtest
from stock_advisor.proven import BENCH_UNTESTED

# One LLM call per instrument per trading day: about 3,000 tokens in and 300 out, at Claude
# Sonnet 5.5's US$2 / US$10 per million tokens (ideas.py), about US$0.009 a call.
LLM_CALLS_PER_YEAR = 252
LLM_COST_PER_CALL = 3000 * 2 / 1e6 + 300 * 10 / 1e6


def analysts(close: pd.Series) -> pd.DataFrame:
    return pd.DataFrame({
        "trend": close > rule_backtest.moving_average(close, 200, "sma"),
        "momentum": close / close.shift(126) - 1 > 0,
        "mean_reversion": indicators.rsi(close, 14) < 70,
    })


def backtest(close: pd.Series) -> pd.DataFrame:
    """Columns hold, single (trend rule alone), layered (two of three), with their positions."""
    votes = analysts(close).iloc[200:]
    close = close.loc[votes.index]
    single = rule_backtest.backtest_position(close, votes["trend"])
    layered = rule_backtest.backtest_position(close, votes.sum(axis=1) >= 2)
    return pd.DataFrame({"hold": single["hold"], "single": single["rule"],
                         "single_pos": single["pos"], "layered": layered["rule"],
                         "layered_pos": layered["pos"]})


def _pct(x: float) -> str:
    return f"{x * 100:.1f}%"


def verdict_lines(symbol: str, bt: pd.DataFrame) -> tuple[str, bool, int]:
    """(text, layered beats single over the whole period, halves where it beats single)."""
    mid = bt.index[0] + (bt.index[-1] - bt.index[0]) / 2
    out, wins, beats = [], 0, False
    for label, part in {"whole": bt, "1st half": bt.loc[:mid], "2nd half": bt.loc[mid:]}.items():
        m = {k: rule_backtest.metrics(part[k], part.get(f"{k}_pos")) for k in ("hold", "single", "layered")}
        better = m["layered"]["yearly"] > m["single"]["yearly"]
        if label == "whole":
            beats = better
        else:
            wins += int(better)
        out.append(f"  {label} {part.index[0]:%Y}-{part.index[-1]:%Y}: layered "
                   f"{_pct(m['layered']['yearly'])} a year (fall {_pct(m['layered']['max_dd'])}), "
                   f"single {_pct(m['single']['yearly'])} (fall {_pct(m['single']['max_dd'])}), "
                   f"hold {_pct(m['hold']['yearly'])} (fall {_pct(m['hold']['max_dd'])})")
    return "\n".join([f"{symbol}:", *out]), beats, wins


def run(instruments: list[str], loader: Callable[[str], pd.Series]) -> tuple[str, dict[str, pd.DataFrame]]:
    """Verdict text and each instrument's backtest."""
    results, texts, score = {}, [], 0
    for symbol in instruments:
        close = loader(symbol)
        if len(close) < 400:
            texts.append(f"{symbol}: too few daily bars ({len(close)})")
            continue
        results[symbol] = bt = backtest(close)
        text, beats, wins = verdict_lines(symbol, bt)
        score += int(beats and wins == 2)
        texts.append(text)
    years = sum((bt.index[-1] - bt.index[0]).days / 365.25 for bt in results.values())
    head = (f"Layered setup (3 analysts, 2-of-3 vote) beat the single trend rule in this backtest "
            f"in both halves on {score} of {len(results)} instruments.")
    return "\n".join([
        head, *texts,
        "Costs 0.1% a trade; cash earns nothing. A proxy without the LLM: the analysts are price rules.",
        f"A real-LLM test needs point-in-time news for each day (none after it) and about "
        f"US${LLM_CALLS_PER_YEAR * LLM_COST_PER_CALL * years:,.0f} of API calls for these "
        f"{years:.0f} instrument-years. {BENCH_UNTESTED}",
    ]), results
