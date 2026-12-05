"""Statistics for the signal test bench (milestone 3).

Pure functions on numpy arrays: no file, store or network access. Formulas and sources are in
`docs/research/2026-11-10-strategy-verification.md`, sections 2a, 2c, 2d, 1b and 3a to 3d.
Each function is checked against a worked number from its source in
`tests/test_bench_stats.py`.

Sharpe ratios here are per period (not annualised) unless a docstring says otherwise, and
kurtosis is the raw fourth moment ratio (3 for a normal distribution), as in Bailey and
Lopez de Prado.
"""

from __future__ import annotations

from itertools import combinations
from math import comb

import numpy as np
from scipy import stats as sps

EULER_GAMMA = 0.5772156649015329


def rank_ic(signal: np.ndarray, forward_returns: np.ndarray, min_stocks: int = 5) -> np.ndarray:
    """Rank IC per date: the Spearman correlation across stocks of a signal and the return
    that followed (research 2a).

    Both inputs are (dates x stocks) arrays aligned on the same grid; NaN marks a missing
    value. A date with fewer than `min_stocks` complete pairs, or with no spread in either
    rank, gets NaN.
    """
    signal = np.asarray(signal, dtype=float)
    forward_returns = np.asarray(forward_returns, dtype=float)
    if signal.shape != forward_returns.shape or signal.ndim != 2:
        raise ValueError("signal and forward_returns must be 2-D arrays of the same shape")
    out = np.full(signal.shape[0], np.nan)
    for i, (s, r) in enumerate(zip(signal, forward_returns)):
        ok = ~(np.isnan(s) | np.isnan(r))
        if ok.sum() < min_stocks:
            continue
        rs, rr = sps.rankdata(s[ok]), sps.rankdata(r[ok])
        if rs.std() == 0 or rr.std() == 0:
            continue
        out[i] = np.corrcoef(rs, rr)[0, 1]
    return out


def newey_west_tstat(series: np.ndarray, lag: int) -> tuple[float, float, float]:
    """Mean of a series, its Newey-West standard error with Bartlett weights, and the t-stat
    (research 2c). NaNs are dropped first.

    Same as an OLS of the series on a constant with statsmodels `cov_type='HAC'`,
    `maxlags=lag`, `use_correction=False`.
    """
    x = np.asarray(series, dtype=float)
    x = x[~np.isnan(x)]
    n = x.size
    if lag < 0 or n <= lag + 1:
        raise ValueError(f"need lag >= 0 and more than lag + 1 observations (n={n}, lag={lag})")
    mean = x.mean()
    e = x - mean
    long_run_var = e @ e / n
    for j in range(1, lag + 1):
        long_run_var += 2 * (1 - j / (lag + 1)) * (e[j:] @ e[:-j]) / n
    se = float(np.sqrt(long_run_var / n))
    return float(mean), se, float(mean / se) if se > 0 else float("nan")


def ic_tstat(ic: np.ndarray, horizon: int, lag: int | None = None) -> tuple[float, float, float]:
    """Mean rank IC, its Newey-West standard error and t-stat for returns `horizon` periods
    ahead. Overlapping returns need a lag of at least horizon - 1 (research 2c); a smaller
    lag is refused.
    """
    if horizon < 1:
        raise ValueError("horizon must be at least 1")
    if lag is None:
        lag = horizon - 1
    if lag < horizon - 1:
        raise ValueError(f"lag {lag} is below horizon - 1 = {horizon - 1}")
    return newey_west_tstat(ic, lag)


def benjamini_yekutieli(pvalues: np.ndarray, level: float = 0.05) -> np.ndarray:
    """Which tests pass the Benjamini-Yekutieli step-up rule (research 3a): the largest k
    with p(k) <= (k / M) * level / c(M), c(M) = 1 + 1/2 + ... + 1/M; the k smallest p-values
    pass. Valid under any dependence between the tests. Returns a boolean mask in the input
    order.
    """
    p = np.asarray(pvalues, dtype=float)
    m = p.size
    if m == 0:
        return np.zeros(0, dtype=bool)
    order = np.argsort(p, kind="stable")
    c_m = np.sum(1.0 / np.arange(1, m + 1))
    thresholds = np.arange(1, m + 1) / m * level / c_m
    below = np.nonzero(p[order] <= thresholds)[0]
    reject = np.zeros(m, dtype=bool)
    if below.size:
        reject[order[: below[-1] + 1]] = True
    return reject


def probabilistic_sharpe_ratio(
    sharpe: float, benchmark: float, n_obs: int, skew: float = 0.0, kurtosis: float = 3.0
) -> float:
    """Chance that the true per-period Sharpe exceeds `benchmark` (research 2d, Bailey and
    Lopez de Prado 2012):
    Z((SR - SR*) * sqrt(T - 1) / sqrt(1 - skew * SR + (kurtosis - 1) / 4 * SR^2)).
    """
    denom = 1 - skew * sharpe + (kurtosis - 1) / 4 * sharpe**2
    if n_obs < 2 or denom <= 0:
        raise ValueError(f"need n_obs >= 2 and a positive variance term (got {denom:.4g})")
    return float(sps.norm.cdf((sharpe - benchmark) * np.sqrt(n_obs - 1) / np.sqrt(denom)))


def expected_max_sharpe(n_tries: float, sharpe_variance: float = 1.0) -> float:
    """Expected best Sharpe among `n_tries` independent tries with no skill (research 1b and
    3c; Bailey, Borwein, Lopez de Prado, Zhu 2014, eq. 3.1):
    sqrt(V) * ((1 - g) * Zinv(1 - 1/N) + g * Zinv(1 - 1/(N e))), g = Euler's constant.

    `sharpe_variance` is V, the variance of the Sharpe estimates across tries, in the units
    the result should have. For yearly Sharpe ratios of skill-free strategies over Y years,
    V is about 1 / Y.
    """
    if n_tries <= 1:
        raise ValueError("n_tries must be above 1")
    z = sps.norm.ppf
    return float(
        np.sqrt(sharpe_variance)
        * ((1 - EULER_GAMMA) * z(1 - 1 / n_tries) + EULER_GAMMA * z(1 - 1 / (n_tries * np.e)))
    )


def deflated_sharpe_ratio(
    sharpe: float,
    sharpe_variance: float,
    n_tries: float,
    n_obs: int,
    skew: float = 0.0,
    kurtosis: float = 3.0,
) -> float:
    """Deflated Sharpe ratio (research 3c, Bailey and Lopez de Prado 2014): the probabilistic
    Sharpe ratio with the benchmark set to the best Sharpe luck would give over `n_tries`
    independent tries. `sharpe` and `sharpe_variance` are per period, like `n_obs`.
    """
    benchmark = expected_max_sharpe(n_tries, sharpe_variance)
    return probabilistic_sharpe_ratio(sharpe, benchmark, n_obs, skew, kurtosis)


def _sharpe_from_sums(total: np.ndarray, total_sq: np.ndarray, count: int) -> np.ndarray:
    mean = total / count
    var = np.maximum(total_sq / count - mean**2, 0.0)
    with np.errstate(divide="ignore", invalid="ignore"):
        return np.where(var > 0, mean / np.sqrt(var), 0.0)


def probability_of_backtest_overfitting(
    returns: np.ndarray, n_blocks: int = 16
) -> tuple[float, np.ndarray]:
    """Probability of backtest overfitting by combinatorially symmetric cross-validation
    (research 3d; Bailey, Borwein, Lopez de Prado, Zhu 2017, algorithm 2.3).

    `returns` is a (periods x variants) array. Time is cut into `n_blocks` equal blocks
    (rows past the last whole block are dropped). For each choice of half the blocks, the
    variant with the best Sharpe on that half is ranked on the other half; its relative rank
    w = rank / (N + 1) gives a logit ln(w / (1 - w)). PBO is the share of logits at or below
    zero. Returns (pbo, logits).
    """
    r = np.asarray(returns, dtype=float)
    if r.ndim != 2 or r.shape[1] < 2:
        raise ValueError("returns must be (periods x variants) with at least 2 variants")
    if n_blocks < 2 or n_blocks % 2:
        raise ValueError("n_blocks must be even and at least 2")
    if np.isnan(r).any():
        raise ValueError("returns must have no NaN")
    rows = r.shape[0] // n_blocks
    if rows < 2:
        raise ValueError("too few periods for that many blocks")
    n_variants = r.shape[1]
    blocks = r[: rows * n_blocks].reshape(n_blocks, rows, n_variants)
    block_sum, block_sq = blocks.sum(axis=1), (blocks**2).sum(axis=1)

    # One row per split: 1 for blocks in the training half. Matrix products then give each
    # variant's sums on the training and testing halves for all splits at once.
    n_splits = comb(n_blocks, n_blocks // 2)
    train = np.zeros((n_splits, n_blocks))
    for i, chosen in enumerate(combinations(range(n_blocks), n_blocks // 2)):
        train[i, list(chosen)] = 1.0
    test = 1.0 - train
    half = rows * n_blocks // 2
    sr_train = _sharpe_from_sums(train @ block_sum, train @ block_sq, half)
    sr_test = _sharpe_from_sums(test @ block_sum, test @ block_sq, half)

    best = np.argmax(sr_train, axis=1)
    # Rank 1 is the worst variant out of sample, N the best.
    oos_rank = sps.rankdata(sr_test, axis=1)[np.arange(n_splits), best]
    w = oos_rank / (n_variants + 1)
    logits = np.log(w / (1 - w))
    return float(np.mean(logits <= 0)), logits
