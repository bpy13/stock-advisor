"""Task 1.5: the bench proven end to end on a synthetic 200-stock, 15-year panel.

Synthetic data only; no file outside tmp_path, no network. Running this file as a module
(`python -m tests.test_bench_proof`) rewrites `docs/study-results/bench-proof.md` from the same
cases.

The planted edge is persistent (orchestrator's call, 2026-12-06): each stock gets a small fixed
drift and the planted signal is that drift plus noise drawn once per stock, so the top group
hardly turns over. A signal whose noise is fresh every period ("forward return plus noise")
replaces most of the top group each period and pays the default cost (about 2.2% a round trip
on the smallest real trade) each time; at a rank correlation of 0.05 that fails gate 3.
"""

from __future__ import annotations

import sys
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from scipy import stats as sps

from stock_advisor.bench import gates, ledger, stats
from stock_advisor.bench.config import GATE_T_STAT
from stock_advisor.bench.event_study import event_study
from stock_advisor.bench.signals import Signal, _planted
from stock_advisor.bench.table import price_columns

N_SYMBOLS = 200
START, END = "2011-07-01", "2026-06-30"  # 15 years; the hold-out starts 2024-12-01
HORIZON = "5d"
DRIFT_SD = 0.0005  # cross-sectional spread of the planted daily drift
NOISE_SD = 0.015  # daily idiosyncratic return
NOW = datetime(2026, 12, 6, 12, 0)


# --- The synthetic panel --------------------------------------------------------------------

def proof_returns(seed: int = 0, n_symbols: int = N_SYMBOLS, drift_sd: float = DRIFT_SD):
    """Daily log returns: market factor times beta, plus a fixed drift per stock, plus noise.

    Returns (returns dates x symbols, market returns, drift per symbol). Half the symbols are
    Hong Kong, half US.
    """
    rng = np.random.default_rng(seed)
    sessions = pd.bdate_range(START, END)
    symbols = [f"{i:04d}.HK" if i % 2 == 0 else f"SYN{i}" for i in range(n_symbols)]
    market = rng.normal(0.0003, 0.01, len(sessions))
    beta = rng.uniform(0.6, 1.4, n_symbols)
    drift = rng.normal(0.0, drift_sd, n_symbols)
    eps = rng.normal(0.0, NOISE_SD, (len(sessions), n_symbols))
    ret = market[:, None] * beta + drift + eps
    return (pd.DataFrame(ret, index=sessions, columns=symbols), pd.Series(market, index=sessions),
            pd.Series(drift, index=symbols))


def prices(ret: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """(open, close): each bar opens at the previous close."""
    close = 100 * np.exp(ret.cumsum())
    open_ = close.shift(1).fillna(100.0)
    return open_, close


def to_table(ret: pd.DataFrame) -> pd.DataFrame:
    """The bench's signal table (same columns as `bench/table.py` writes)."""
    open_, close = prices(ret)
    frames = []
    for symbol in ret.columns:
        bars = pd.DataFrame({"open": open_[symbol], "close": close[symbol]})
        bars["high"] = bars[["open", "close"]].max(axis=1) * 1.005
        bars["low"] = bars[["open", "close"]].min(axis=1) * 0.995
        bars["volume"] = 10_000.0
        frame = price_columns(bars)
        frame.insert(0, "source", "synthetic")
        frame.insert(0, "market", "HK" if symbol.endswith(".HK") else "US")
        frame.insert(0, "symbol", symbol)
        frame.index.name = "date"
        frames.append(frame.reset_index())
    return pd.concat(frames, ignore_index=True)


# --- Signals --------------------------------------------------------------------------------

def persistent(drift: pd.Series, corr: float, seed: int, fresh: float = 0.0):
    """The planted drift plus noise drawn once per stock (`corr` = correlation with the drift).

    `fresh` > 0 adds noise drawn anew for every row, of that many standard deviations: the
    signal then turns over more and pays more cost.
    """
    rng = np.random.default_rng(seed)
    z = (drift - drift.mean()) / drift.std()
    fixed = corr * z + np.sqrt(1 - corr**2) * pd.Series(rng.standard_normal(len(z)), index=z.index)

    def score(table: pd.DataFrame, horizon: str) -> pd.Series:
        s = table["symbol"].map(fixed).astype(float)
        if fresh:
            s = s + fresh * np.random.default_rng([seed, len(table)]).standard_normal(len(table))
        return s.rename("score")
    return score


def random_scores(seed: int):
    def score(table: pd.DataFrame, horizon: str) -> pd.Series:
        return pd.Series(np.random.default_rng([seed, 7]).standard_normal(len(table)), index=table.index)
    return score


def planted_signal(drift: pd.Series) -> Signal:
    # Three strengths, so gate 4's overfitting check has variants to compare.
    return Signal("proof_planted", "synthetic_proof", reason="bench proof: a persistent edge must pass",
                  variants={"c70": persistent(drift, 0.7, 1), "c50": persistent(drift, 0.5, 2),
                            "c30": persistent(drift, 0.3, 3)})


def thin_signal(drift: pd.Series) -> Signal:
    # Same edge, but fresh noise each period: the top group turns over and costs eat the edge.
    return Signal("proof_thin_edge", "synthetic_proof",
                  reason="bench proof: an edge below double the cost must fail gate 4",
                  variants={"f": persistent(drift, 0.9, 4, fresh=THIN_FRESH)})


THIN_FRESH = 0.15  # tuned: edge after cost > 0 at the chosen top 30%, < 0 at double cost


def fast_signal() -> Signal:
    return Signal("proof_fresh_noise", "synthetic_proof",
                  reason="bench proof: forward return plus fresh noise at IC 0.05",
                  variants={"ic05": _planted(0.05, 5)})


def random_signal(seed: int) -> Signal:
    return Signal("proof_random", "synthetic_proof", reason="bench proof: noise must fail",
                  variants={f"seed{seed}": random_scores(seed)})


# --- Running a case -------------------------------------------------------------------------

def fresh_ledger(folder: Path) -> Path:
    path = folder / "signals.csv"
    path.write_text(",".join(ledger.COLUMNS) + "\n", encoding="utf-8")
    return path


def run_case(signal: Signal, table: pd.DataFrame, folder: Path, variant: str | None = None):
    folder.mkdir(parents=True, exist_ok=True)
    led = fresh_ledger(folder)
    variant = variant or next(iter(signal.variants))
    ledger.append_planned(signal.name, signal.family, variant, HORIZON, "watchlist", signal.reason,
                          path=led, transactions_path=folder / "no-transactions.csv")
    return gates.run_gates(signal, variant, HORIZON, table, led, folder / "out", dry_run=True, now=NOW)


def fast_rank_ic(scores: np.ndarray, fwd: np.ndarray) -> np.ndarray:
    """`stats.rank_ic` for a panel without gaps, all dates at once (100 seeds in seconds)."""
    assert not np.isnan(fwd).any() and not np.isnan(scores).any()
    a = sps.rankdata(scores, axis=1)
    b = sps.rankdata(fwd, axis=1)
    a -= a.mean(axis=1, keepdims=True)
    b -= b.mean(axis=1, keepdims=True)
    return (a * b).sum(axis=1) / np.sqrt((a * a).sum(axis=1) * (b * b).sum(axis=1))


def random_gate2_fails(panel: gates.Panel, n_seeds: int = 100) -> int:
    """How many of `n_seeds` random score matrices stay below gate 2's t-stat mark."""
    rng = np.random.default_rng(2026)
    first = rng.standard_normal(panel.fwd.shape)
    # The fast path equals the bench's own rank IC (checked on the first seed).
    np.testing.assert_allclose(fast_rank_ic(first, panel.fwd), stats.rank_ic(first, panel.fwd))
    fails = 0
    for i in range(n_seeds):
        scores = first if i == 0 else rng.standard_normal(panel.fwd.shape)
        t = stats.newey_west_tstat(fast_rank_ic(scores, panel.fwd), lag=1)[2]
        fails += t < GATE_T_STAT
    return fails


def insample_panel(table: pd.DataFrame) -> gates.Panel:
    """The in-sample, non-overlapping panel gate 2 reads."""
    insample, _ = gates.split_holdout(table, HORIZON)
    return gates.non_overlapping(gates.make_panel(insample, random_scores(0)(insample, HORIZON), HORIZON),
                                 HORIZON)


@pytest.fixture(scope="module")
def world():
    ret, market, drift = proof_returns(seed=0)
    return {"ret": ret, "market": market, "drift": drift, "table": to_table(ret)}


# --- Gate cases ------------------------------------------------------------------------------

def test_panel_is_200_stocks_over_15_years(world):
    table = world["table"]
    assert table["symbol"].nunique() == N_SYMBOLS
    days = pd.to_datetime(table["date"])
    assert (days.max() - days.min()).days / 365.25 > 14.9


def test_random_signal_fails_gate_2_in_95_of_100_seeds(world, tmp_path):
    table = world["table"]
    # One full run through the gate runner ...
    result = run_case(random_signal(0), table, tmp_path)
    assert result.stopped_at == 2
    # ... and the same statistic for 100 seeds on the same in-sample, non-overlapping panel.
    assert random_gate2_fails(insample_panel(table)) >= 95


def test_planted_persistent_signal_passes_all_five_gates(world, tmp_path):
    sig = planted_signal(world["drift"])
    result = run_case(sig, world["table"], tmp_path)
    assert result.passed, [(r.gate, r.check, r.value, r.passed) for r in result.rows]
    assert 0.03 <= result.details["ic_mean"] <= 0.08  # "IC about 0.05"
    assert {r.gate for r in result.rows} == {1, 2, 3, 4, 5}


def test_edge_below_double_cost_fails_gate_4(world, tmp_path):
    result = run_case(thin_signal(world["drift"]), world["table"], tmp_path)
    assert result.stopped_at == 4, [(r.gate, r.check, r.value, r.passed) for r in result.rows]
    failed = [r for r in result.rows if r.passed is False]
    assert [r.check for r in failed] == ["mean return at double the cost (out-of-sample)"]


def test_fresh_noise_ic_005_fails_gate_3_on_cost(world, tmp_path):
    # Not in the done-when; shows what the cost does to a fast signal (see module docstring).
    result = run_case(fast_signal(), world["table"], tmp_path)
    assert result.stopped_at == 3, [(r.gate, r.check, r.value, r.passed) for r in result.rows]


# --- Event study ------------------------------------------------------------------------------

N_EVENTS = 400
JUMP = 0.01


def news_case(world, jump: float, seed: int):
    """Event study on the panel: random events, each moving its stock by `jump` on the event day."""
    ret, market = world["ret"], world["market"]
    rng = np.random.default_rng(seed + 10_000)
    events = pd.DataFrame({"symbol": rng.choice(ret.columns, N_EVENTS),
                           "bar": rng.integers(300, len(ret) - 10, N_EVENTS)}).drop_duplicates()
    moved = ret.copy()
    if jump:
        for symbol, bar in events.itertuples(index=False):
            moved.iloc[bar, moved.columns.get_loc(symbol)] += jump
    open_, close = prices(moved)
    mclose = np.exp(market.cumsum())
    mopen = mclose.shift(1).fillna(1.0)
    return event_study(open_, close, events, 1, mopen, mclose)


def test_planted_news_effect_passes_the_event_study(world):
    res = news_case(world, JUMP, seed=0)
    assert res.t_kp >= GATE_T_STAT, res


def test_null_news_effect_fails_the_event_study(world):
    small = sum(abs(news_case(world, 0.0, seed).t_kp) < GATE_T_STAT for seed in range(20))
    assert small >= 19


# --- The report ---------------------------------------------------------------------------------

def write_proof(path: Path) -> None:
    import tempfile

    ret, market, drift = proof_returns(seed=0)
    w = {"ret": ret, "market": market, "drift": drift, "table": to_table(ret)}
    tmp = Path(tempfile.mkdtemp(prefix="bench-proof-"))
    cases = [
        ("Random signal (noise)", "stops at gate 2", random_signal(0)),
        ("Planted persistent edge, three strengths (variant c70 run)", "passes all five gates",
         planted_signal(drift)),
        ("Same edge with fresh noise each period (more turnover)", "stops at gate 4 (double cost)",
         thin_signal(drift)),
        ("Forward return plus fresh noise, IC 0.05", "stops at gate 3 (cost)", fast_signal()),
    ]
    rand_fails = random_gate2_fails(insample_panel(w["table"]))
    lines = [
        "# Bench proof (Task 1.5, synthetic data only)", "",
        f"Written by `python -m tests.test_bench_proof`; `pytest -q tests/test_bench_proof.py` checks "
        f"the same cases. Panel: {N_SYMBOLS} synthetic stocks (half HK, half US), {START} to {END}, "
        f"daily; horizon {HORIZON}; hold-out from 2024-12-01; default cost (the dearer broker on the "
        f"smallest real trade). Each stock has a fixed daily drift (spread {DRIFT_SD:.2%}) on top of a "
        f"market factor and {NOISE_SD:.1%} daily noise.", "",
        "The planted edge is persistent: the signal is the drift plus noise drawn once per stock, so "
        "the top group hardly turns over (orchestrator's call, 2026-12-06; the owner may change it). "
        "A forward-return-plus-fresh-noise signal at IC 0.05 fails gate 3 at this cost: its top group "
        "changes almost fully each period, and each change pays about 2.2% a round trip.", "",
        "| Case | Expected | Result |", "|---|---|---|",
    ]
    tables = []
    for title, expected, sig in cases:
        res = run_case(sig, w["table"], tmp / sig.name)
        got = "all five gates passed" if res.passed else f"stopped at gate {res.stopped_at}"
        lines.append(f"| {title} | {expected} | {got} |")
        tables.append((title, res))
    lines.append(f"| Random signal, 100 seeds (gate 2 statistic) | fails in at least 95 | fails in {rand_fails} |")
    planted = news_case(w, JUMP, 0)
    nulls = [news_case(w, 0.0, s) for s in range(20)]
    null_small = sum(abs(r.t_kp) < GATE_T_STAT for r in nulls)
    lines.append(f"| News: planted {JUMP:.0%} jump on {planted.n} events, 1 day | t >= {GATE_T_STAT} | "
                 f"t = {planted.t_kp:.2f} |")
    lines.append(f"| News: no effect, 20 seeds | \\|t\\| < {GATE_T_STAT} in at least 19 | in {null_small} |")
    for title, res in tables:
        lines += ["", f"## {title}", "", "| Gate | Check | Value | Pass mark | Result |", "|---|---|---|---|---|"]
        for r in res.rows:
            verdict = "pass" if r.passed else "FAIL" if r.passed is False else "reported, no mark"
            lines.append(f"| {r.gate} | {r.check} | {r.value} | {r.mark} | {verdict} |")
    lines += ["", "## Event study", "",
              "| Case | Events | Mean CAR | t (BMP) | r | t (Kolari-Pynnönen) |", "|---|---|---|---|---|---|",
              f"| planted {JUMP:.0%} jump | {planted.n} | {planted.mean_car:.4f} | {planted.t_bmp:.2f} | "
              f"{planted.r:.4f} | {planted.t_kp:.2f} |"]
    for s, r in enumerate(nulls[:3]):
        lines.append(f"| no effect, seed {s} | {r.n} | {r.mean_car:.4f} | {r.t_bmp:.2f} | {r.r:.4f} | {r.t_kp:.2f} |")
    lines.append("")
    path.write_text("\n".join(lines), encoding="utf-8")


if __name__ == "__main__":
    out = Path(__file__).resolve().parent.parent / "docs" / "study-results" / "bench-proof.md"
    write_proof(out)
    print(f"wrote {out}", file=sys.stderr)
