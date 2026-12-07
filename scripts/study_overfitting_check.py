"""How gate 4's overfitting check scores equally good variants (round 2, Task 1.3).

Synthetic 200-stock panels (half HK, half US), 600 non-overlapping 5-day periods (about the
in-sample length of the real daily table). A planted variant's score is the period's forward
return, scaled per period, plus its own fresh noise, for a rank correlation (IC) of about 0.05
(the `_planted` recipe in `bench/signals.py`). A noise variant is pure noise. Each variant's
net returns come from `gates.period_returns` at the default cost and a 20% top group; the
probability of backtest overfitting from `stats.probability_of_backtest_overfitting` with 16
blocks, as `gates._pbo_row` does. 100 seeds a case.

Run: python scripts/study_overfitting_check.py [--seeds 100] [--noise-check]
"""

from __future__ import annotations

import argparse
import time

import numpy as np

from stock_advisor.bench import gates, stats
from stock_advisor.bench.config import GATE_OVERFITTING

N_SYMBOLS, N_PERIODS, IC, TOP, BLOCKS = 200, 600, 0.05, 0.2, 16
CASES = [(k, 0) for k in (1, 2, 3, 4)] + [(1, j) for j in (1, 2, 3)]  # (planted, noise)
# --noise-check (round 5 Task 1.1): the gate's new rule, best variant against noise variants.
NOISE_CHECK_CASES = [(1, 0), (2, 0), (4, 0), (0, 1), (0, 2), (0, 4)]


def one_seed(seed: int, n_planted: int, n_noise: int, noise_check: bool = False) -> float:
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
    if noise_check:  # as gates._pbo_rows: best in-sample Sharpe against shuffled-score variants
        best = int(np.argmax([gates.sharpe(r) for r in series]))
        series = [series[best]] + [gates.period_returns(p, TOP) for p in gates.noise_panels(panels[best])]
    returns = np.column_stack(series)
    return stats.probability_of_backtest_overfitting(returns, BLOCKS)[0]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--seeds", type=int, default=100)
    parser.add_argument("--noise-check", action="store_true",
                        help="the round 5 rule: best variant against noise variants")
    args = parser.parse_args()
    print(f"| Planted variants (IC {IC}) | Noise variants | Mean overfitting probability "
          f"| Median | Share of seeds at most {GATE_OVERFITTING} |")
    print("|---|---|---|---|---|")
    for n_planted, n_noise in NOISE_CHECK_CASES if args.noise_check else CASES:
        if n_planted + n_noise < 2 and not args.noise_check:
            print(f"| {n_planted} | {n_noise} | n/a (one variant: the gate reports, no mark) | | |")
            continue
        started = time.time()
        pbo = np.array([one_seed(s, n_planted, n_noise, args.noise_check) for s in range(args.seeds)])
        print(f"| {n_planted} | {n_noise} | {pbo.mean():.3f} | {np.median(pbo):.3f} "
              f"| {np.mean(pbo <= GATE_OVERFITTING):.0%} |", flush=True)
        print(f"<!-- {args.seeds} seeds in {time.time() - started:.0f} s -->", flush=True)


if __name__ == "__main__":
    main()
