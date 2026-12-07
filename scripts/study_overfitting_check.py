"""How gate 4's overfitting check scores equally good variants (round 2, Task 1.3).

Synthetic 200-stock panels (half HK, half US), 600 non-overlapping 5-day periods (about the
in-sample length of the real daily table). A planted variant's score is the period's forward
return, scaled per period, plus its own fresh noise, for a rank correlation (IC) of about 0.05
(the `_planted` recipe in `bench/signals.py`). A noise variant is pure noise. Each variant's
net returns come from `gates.period_returns` at the default cost and a 20% top group; the
probability of backtest overfitting from `stats.probability_of_backtest_overfitting` with 16
blocks, as `gates._pbo_row` does. 100 seeds a case.

--noise-check runs gate 4's rule since round 6 Task 1.1 (`gates.noise_check`): the row's own
variant against three copies of its scores handed to other stocks within each market. Its
cases: a no-skill signal that changes slowly (a random walk per stock) and one redrawn every
period; a planted signal with 2 and with 4 equally good variants (the row is the first); and a
planted slow signal (a random walk per stock that the returns follow, IC about 0.05).

Run: python scripts/study_overfitting_check.py [--seeds 100] [--noise-check]
"""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

_ROOT = Path(__file__).resolve().parent.parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

import numpy as np  # noqa: E402

from stock_advisor.bench import gates, stats  # noqa: E402
from stock_advisor.bench.config import GATE_OVERFITTING  # noqa: E402

N_SYMBOLS, N_PERIODS, IC, TOP, BLOCKS = 200, 600, 0.05, 0.2, 16
CASES = [(k, 0) for k in (1, 2, 3, 4)] + [(1, j) for j in (1, 2, 3)]  # (planted, noise)
# --noise-check (round 6 Task 1.1): (label, planted variants, slow scores).
NOISE_CHECK_CASES = [("no skill, slow (random walk per stock)", 0, True),
                     ("no skill, redrawn every period", 0, False),
                     ("planted, 2 equally good variants", 2, False),
                     ("planted, 4 equally good variants", 4, False),
                     ("planted, slow (random walk per stock)", 1, True)]


def one_seed(seed: int, n_planted: int, n_noise: int) -> float:
    rng = np.random.default_rng([seed, n_planted, n_noise])
    fwd = rng.normal(0.0, 0.04, (N_PERIODS, N_SYMBOLS))
    z = (fwd - fwd.mean(axis=1, keepdims=True)) / fwd.std(axis=1, keepdims=True)
    scale = np.sqrt(1 / IC**2 - 1)
    scores = [z + rng.standard_normal(z.shape) * scale for _ in range(n_planted)]
    scores += [rng.standard_normal(z.shape) for _ in range(n_noise)]
    dates, symbols = np.arange(N_PERIODS), np.array([f"s{i}" for i in range(N_SYMBOLS)])
    markets = np.array(["HK", "US"] * (N_SYMBOLS // 2))
    panels = [gates.Panel(dates, symbols, markets, s, fwd) for s in scores]
    series = [gates.period_returns(p, TOP) for p in panels]
    returns = np.column_stack(series)
    return stats.probability_of_backtest_overfitting(returns, BLOCKS)[0]


def noise_check_seed(seed: int, n_planted: int, slow: bool) -> bool:
    """Does the row (the first variant) pass gate 4's overfitting check on this seed?"""
    rng = np.random.default_rng([seed, n_planted, int(slow), 6])
    shape = (N_PERIODS, N_SYMBOLS)

    def fresh() -> np.ndarray:
        x = np.cumsum(rng.standard_normal(shape), axis=0) if slow else rng.standard_normal(shape)
        return (x - x.mean(axis=1, keepdims=True)) / x.std(axis=1, keepdims=True)

    scale = np.sqrt(1 / IC**2 - 1)
    if not n_planted:
        scores, fwd = [fresh()], rng.normal(0.0, 0.04, shape)
    elif slow:  # the returns follow the slow score
        z = fresh()
        scores, fwd = [z], 0.04 * (z + rng.standard_normal(shape) * scale) / np.sqrt(1 + scale**2)
    else:  # as one_seed: each variant is the return plus its own fresh noise
        fwd = rng.normal(0.0, 0.04, shape)
        z = (fwd - fwd.mean(axis=1, keepdims=True)) / fwd.std(axis=1, keepdims=True)
        scores = [z + rng.standard_normal(shape) * scale for _ in range(n_planted)]
    markets = np.array(["HK", "US"] * (N_SYMBOLS // 2))
    panel = gates.Panel(np.arange(N_PERIODS), np.array([f"s{i}" for i in range(N_SYMBOLS)]), markets,
                        scores[0], fwd)
    return gates.noise_check(panel, TOP).passed is True


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--seeds", type=int, default=100)
    parser.add_argument("--noise-check", action="store_true",
                        help="the round 6 rule: the row's variant against noise variants")
    args = parser.parse_args()
    if args.noise_check:
        print(f"| Case | Seeds passing (overfitting probability at most {GATE_OVERFITTING}) |")
        print("|---|---|")
        for label, n_planted, slow in NOISE_CHECK_CASES:
            started = time.time()
            passed = sum(noise_check_seed(s, n_planted, slow) for s in range(args.seeds))
            print(f"| {label} | {passed} of {args.seeds} |", flush=True)
            print(f"<!-- {args.seeds} seeds in {time.time() - started:.0f} s -->", flush=True)
        return
    print(f"| Planted variants (IC {IC}) | Noise variants | Mean overfitting probability "
          f"| Median | Share of seeds at most {GATE_OVERFITTING} |")
    print("|---|---|---|---|---|")
    for n_planted, n_noise in CASES:
        if n_planted + n_noise < 2:
            print(f"| {n_planted} | {n_noise} | n/a (one variant: the gate reports, no mark) | | |")
            continue
        started = time.time()
        pbo = np.array([one_seed(s, n_planted, n_noise) for s in range(args.seeds)])
        print(f"| {n_planted} | {n_noise} | {pbo.mean():.3f} | {np.median(pbo):.3f} "
              f"| {np.mean(pbo <= GATE_OVERFITTING):.0%} |", flush=True)
        print(f"<!-- {args.seeds} seeds in {time.time() - started:.0f} s -->", flush=True)


if __name__ == "__main__":
    main()
