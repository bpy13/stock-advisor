"""Tests for scripts/study_survivor_bias.py on synthetic bars only."""

import importlib.util
from pathlib import Path

import numpy as np
import pandas as pd

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "study_survivor_bias.py"
spec = importlib.util.spec_from_file_location("study_survivor_bias", SCRIPT)
study = importlib.util.module_from_spec(spec)
spec.loader.exec_module(study)

SESSIONS = pd.bdate_range("2016-01-04", periods=600)


def random_walks(n: int, seed: int, losers: int = 0) -> pd.DataFrame:
    """Random walks; the first `losers` symbols drift down (the kind that leave the index)."""
    rng = np.random.default_rng(seed)
    frames = []
    for i in range(n):
        drift = -0.004 if i < losers else 0.0
        close = 50 * np.exp(np.cumsum(rng.normal(drift, 0.02, len(SESSIONS))))
        frames.append(pd.DataFrame({"symbol": f"S{i:03d}", "date": SESSIONS, "open": close,
                                    "high": close, "low": close, "close": close, "volume": 1e6}))
    return pd.concat(frames, ignore_index=True)


def losers_drop_out(bars: pd.DataFrame, losers: int) -> pd.DataFrame:
    """Every stock is a member throughout; the `losers` (the first symbols) left the index at
    its last session, so they are not members today and side B leaves them out."""
    symbols = sorted(bars["symbol"].unique())
    return pd.DataFrame({"symbol": symbols, "member_from": str(SESSIONS[0].date()),
                         "member_until": [str(SESSIONS[-1].date()) if i < losers else ""
                                          for i, _ in enumerate(symbols)]})


def gap(result: dict, name: str, variant: str, h: int, key: str = "ic") -> tuple[float, float]:
    r = result["results"][(name, variant, h)]
    mean, t, _ = study.mean_t(r["B"][key] - r["A"][key])
    return mean, t


def test_losers_dropping_out_flatter_reversal_and_not_noise():
    bars = random_walks(120, seed=1, losers=40)
    spells = losers_drop_out(bars, losers=40)
    result = study.run_study(bars, spells, start="2016-01-04", end=str(SESSIONS[-1].date()))
    # Side A holds the falling stocks, whose recent losers keep losing; side B does not.
    mean, t = gap(result, "reversal", "1w", 5)
    assert mean > 0 and t > 3
    mean_ret, _ = gap(result, "reversal", "1w", 5, "gross")
    assert mean_ret > 0
    # A random score has no link to who survived: no gap.
    rng = np.random.default_rng(7)
    fwd = study.wide(study.score_table(bars, SESSIONS), "fwd_5d", SESSIONS, sorted(bars["symbol"].unique()))
    noise = pd.DataFrame(rng.standard_normal(fwd.shape), index=fwd.index, columns=fwd.columns)
    members = study.member_mask(spells, SESSIONS, fwd.columns)
    today = spells.loc[spells["member_until"] == "", "symbol"]
    side_a = study.side_stats(noise.where(members), fwd, 5)
    side_b = study.side_stats(noise.where(members)[today], fwd[today], 5)
    _, t_noise, _ = study.mean_t(side_b["ic"] - side_a["ic"])
    assert abs(t_noise) < 2


def test_stock_that_stops_trading_is_sold_at_its_last_close():
    rows = pd.DataFrame({"open": [10.0, 11.0, 12.0, 13.0], "close": [10.5, 11.5, 12.5, 9.0]},
                        index=SESSIONS[:4])
    fwd = study.forward_returns(rows, 5, ends_early=True)
    # Bought at the next open, sold at the last stored close (9.0).
    assert fwd.iloc[0] == 9.0 / 11.0 - 1
    assert fwd.iloc[2] == 9.0 / 13.0 - 1
    assert np.isnan(fwd.iloc[3])  # no later open to buy at
    # A stock still trading when the data ends is not sold early: the window is cut instead.
    assert study.forward_returns(rows, 5, ends_early=False).isna().all()


def test_member_mask_reads_spells_as_half_open():
    spells = pd.DataFrame({"symbol": ["A", "B"], "member_from": ["2016-01-05", "2016-01-04"],
                           "member_until": ["2016-01-07", ""]})
    mask = study.member_mask(spells, SESSIONS[:5], ["A", "B"])
    assert mask["A"].tolist() == [False, True, True, False, False]
    assert mask["B"].all()


def test_scores_do_not_reach_across_a_gap_between_spells():
    # One symbol removed at session 300 and added again at 500: its kept bars skip 200 sessions.
    bars = random_walks(1, seed=3)
    bars = bars[(bars.index < 300) | (bars.index >= 500)]
    table = study.score_table(bars, SESSIONS).set_index("date")
    second = table.loc[SESSIONS[500]:]
    # 12-1 momentum needs a year of bars: none in the second block's first 100 sessions.
    assert second["past_year_winners/12_1"].iloc[:100].isna().all()
    # The first block ends before the data: a holding still open is sold at its last close.
    last_close = bars.set_index("date")["close"].loc[SESSIONS[299]]
    entry = bars.set_index("date")["open"].loc[SESSIONS[297]]
    assert table.loc[SESSIONS[296], "fwd_5d"] == last_close / entry - 1
