"""Tests for scripts/study_planned_purchase.py on synthetic tables only."""

import importlib.util
from pathlib import Path

import numpy as np
import pandas as pd

from stock_advisor.bench import signals

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "study_planned_purchase.py"
spec = importlib.util.spec_from_file_location("study_planned_purchase", SCRIPT)
study = importlib.util.module_from_spec(spec)
spec.loader.exec_module(study)

EDGE = 0.02  # log return the chosen stock gains in the week after it is chosen


def planted_table(per_market: int = 10, n_sessions: int = 1500, seed: int = 0):
    """Opens with a one-week edge: on session t, stock i (of 10 per market) scores 1 when
    (i + t) % 10 == 0, gains EDGE between the next open and the open after it, and gives it back
    five opens later. Every session one cohort gains and an older one gives back, so the
    average stock earns nothing extra; the chosen one is ahead by EDGE after 5 sessions and
    level again after 250."""
    rng = np.random.default_rng(seed)
    dates = pd.bdate_range("2010-01-01", periods=n_sessions)
    frames, scores = [], []
    for market in ("HK", "US"):
        for i in range(per_market):
            chosen = (i + np.arange(n_sessions)) % 10 == 0
            step = rng.normal(0, 0.0001, n_sessions)  # step[s]: log open s minus log open s-1
            # Choices before the first session are planted too, so the first weeks also hold
            # older cohorts giving back.
            for t in range(-10, n_sessions):
                if (i + t) % 10 == 0:
                    for at, move in ((t + 2, EDGE), (t + 7, -EDGE)):
                        if 0 <= at < n_sessions:
                            step[at] += move
            frames.append(pd.DataFrame({"date": dates, "symbol": f"{market}{i}", "market": market,
                                        "open": 100 * np.exp(np.cumsum(step))}))
            scores.append(chosen.astype(float))
    table = pd.concat(frames, ignore_index=True)
    return table, pd.Series(np.concatenate(scores), index=table.index)


def _pooled(table, scores, horizon):
    fwd = study.forward_returns(table)[f"fwd_{horizon}"]
    return study.summarise(study.session_excess(table, scores, fwd), horizon)


def test_planted_one_week_edge_shows_at_5_sessions_and_not_at_250():
    table, scores = planted_table()
    label, n, mean, t, share = _pooled(table, scores, 5)[0]
    assert label == "All" and n > 200
    assert abs(mean - (np.exp(EDGE) - 1)) < 0.001
    assert t > 10 and share == 1.0
    _, n250, mean250, _, _ = _pooled(table, scores, 250)[0]
    assert n250 >= 4
    assert abs(mean250) < EDGE / 10  # the edge does not grow: it is gone after the week


def test_rows_cover_each_market_and_both_halves():
    table, scores = planted_table()
    labels = [row[0] for row in _pooled(table, scores, 5)]
    assert labels[:3] == ["All", "HK", "US"]
    assert labels[3].startswith("First half") and labels[4].startswith("Second half")


def test_market_session_with_too_few_stocks_is_left_out():
    table, scores = planted_table(per_market=10)
    keep = ~table["symbol"].isin(["US0"])  # 9 US stocks: below MIN_STOCKS
    table, scores = table[keep], scores[keep]
    fwd = study.forward_returns(table)["fwd_5"]
    assert set(study.session_excess(table, scores, fwd)["market"]) == {"HK"}


def test_forward_returns_match_the_bench_table():
    table = signals.synthetic_table(n_symbols=4, start="2020-01-01", end="2021-12-31")
    fwd = study.forward_returns(table, horizons=(5, 20))
    pd.testing.assert_series_equal(fwd["fwd_5"], table["fwd_5d"], check_names=False)
    pd.testing.assert_series_equal(fwd["fwd_20"], table["fwd_20d"], check_names=False)
