"""Each bench statistic reproduces a worked number from its source.

Sources and formulas: docs/research/2026-11-10-strategy-verification.md (sections named per
test) and the notes in docs/research/2026-11-10-notes/research5-multiple-testing.md.
Synthetic data only.
"""

import numpy as np
import pytest
import statsmodels.api as sm
from statsmodels.stats.multitest import multipletests

from stock_advisor.bench import stats

# Bailey and Lopez de Prado (2014), "The Deflated Sharpe Ratio", J. Portfolio Management
# 40(5), its numerical example: yearly Sharpe 2.5 over 5 years of daily returns
# (T = 1,250), skew -3, kurtosis 10, variance of the yearly Sharpe across tries 0.5.
DSR_SHARPE = 2.5 / np.sqrt(250)
DSR_VARIANCE = 0.5 / 250
DSR_T = 1250


def test_ic_tstat_matches_statsmodels_hac_on_fixed_series():
    # Research 2c: Newey-West errors with lag at least horizon - 1, as statsmodels
    # `cov_type='HAC'` computes them (Newey and West 1987, Bartlett weights).
    rng = np.random.default_rng(0)
    ic = np.convolve(rng.normal(0.02, 0.1, 500), np.ones(5) / 5, "same")  # overlap like h=5
    mean, se, t = stats.ic_tstat(ic, horizon=5)
    fit = sm.OLS(ic, np.ones_like(ic)).fit(
        cov_type="HAC", cov_kwds={"maxlags": 4, "use_correction": False}
    )
    assert mean == pytest.approx(fit.params[0], rel=1e-12)
    assert se == pytest.approx(fit.bse[0], rel=1e-12)
    assert t == pytest.approx(fit.tvalues[0], rel=1e-12)
    with pytest.raises(ValueError):
        stats.ic_tstat(ic, horizon=5, lag=3)


def test_rank_ic_is_spearman_per_date():
    rng = np.random.default_rng(1)
    signal = rng.normal(size=(3, 30))
    fwd = signal + rng.normal(size=(3, 30))
    fwd[1, 0] = np.nan  # a missing stock drops out of that date only
    signal[2, :26] = np.nan  # four stocks left: below the minimum
    from scipy.stats import spearmanr

    ic = stats.rank_ic(signal, fwd)
    assert ic[0] == pytest.approx(spearmanr(signal[0], fwd[0]).statistic)
    assert ic[1] == pytest.approx(spearmanr(signal[1, 1:], fwd[1, 1:]).statistic)
    assert np.isnan(ic[2])


def test_benjamini_yekutieli_on_benjamini_hochberg_worked_list():
    # Benjamini and Hochberg (1995), JRSS-B 57(1), worked example: 15 p-values from a
    # myocardial-infarction trial. The paper's step-up rule (c = 1) rejects 4. With the
    # Benjamini-Yekutieli c(15) = 3.318 (research 3a; BY 2001, Annals of Statistics 29(4),
    # theorem 1.3) the thresholds are k * 0.001005, so only the 3 smallest pass:
    # 0.0019 <= 0.0030 but 0.0095 > 0.0040. Second check: statsmodels `fdr_by`.
    p = np.array([0.0001, 0.0004, 0.0019, 0.0095, 0.0201, 0.0278, 0.0298, 0.0344,
                  0.0459, 0.3240, 0.4262, 0.5719, 0.6528, 0.7590, 1.0000])
    assert multipletests(p, 0.05, "fdr_bh")[0].sum() == 4  # the paper's own count
    shuffled = np.random.default_rng(2).permutation(len(p))
    reject = stats.benjamini_yekutieli(p[shuffled], 0.05)
    assert reject.sum() == 3
    assert set(p[shuffled][reject]) == {0.0001, 0.0004, 0.0019}
    assert (reject == multipletests(p[shuffled], 0.05, "fdr_by")[0]).all()


def test_probabilistic_sharpe_ratio_on_deflated_sharpe_paper_example():
    # The 2012 PSR paper (Bailey and Lopez de Prado, J. Risk 15(2)) did not open (research
    # section 9). Second source: the 2014 DSR paper's example is a PSR with benchmark
    # SR0 = 0.1132 per day, and the paper states about 0.90 (research 3c; reproduced 0.9004).
    assert stats.probabilistic_sharpe_ratio(DSR_SHARPE, 0.11317, DSR_T, -3, 10) == (
        pytest.approx(0.9004, abs=5e-4)
    )
    # Normal returns, benchmark 0: reduces to Z(SR * sqrt(T - 1) / sqrt(1 + SR^2 / 2)).
    sr = 0.05
    expected = stats.sps.norm.cdf(sr * np.sqrt(999) / np.sqrt(1 + sr**2 / 2))
    assert stats.probabilistic_sharpe_ratio(sr, 0.0, 1000) == pytest.approx(expected)


def test_deflated_sharpe_ratio_reproduces_paper_example():
    # Bailey and Lopez de Prado (2014), numerical example: about 0.90 at N = 100 (fails 0.95); 0.9505
    # with N = 46; with normal returns the 95% line is reached at N = 88 (research 3c).
    dsr = stats.deflated_sharpe_ratio
    assert dsr(DSR_SHARPE, DSR_VARIANCE, 100, DSR_T, -3, 10) == pytest.approx(0.9004, abs=5e-4)
    assert dsr(DSR_SHARPE, DSR_VARIANCE, 46, DSR_T, -3, 10) == pytest.approx(0.9505, abs=5e-4)
    assert dsr(DSR_SHARPE, DSR_VARIANCE, 88, DSR_T, 0, 3) == pytest.approx(0.9505, abs=5e-4)
    assert dsr(DSR_SHARPE, DSR_VARIANCE, 47, DSR_T, -3, 10) < 0.95


def test_expected_max_sharpe_of_n_tries():
    # Bailey, Borwein, Lopez de Prado, Zhu (2014), "Pseudo-mathematics and financial
    # charlatanism", Notices AMS 61(5), eq. 3.1 and its example: with 5 years of data, at
    # most 45 independent tries before luck alone gives a yearly Sharpe of 1 (research line
    # 40 and 50). The yearly Sharpe of a skill-free strategy over Y years has variance 1 / Y.
    assert stats.expected_max_sharpe(45, 1 / 5) == pytest.approx(1.0, abs=1e-3)
    assert stats.expected_max_sharpe(46, 1 / 5) > 1.0
    # Research 1b table [calc]: 10 years, 50 tries -> 0.72; 2 years, 500 tries -> 2.16.
    assert stats.expected_max_sharpe(50, 1 / 10) == pytest.approx(0.72, abs=5e-3)
    assert stats.expected_max_sharpe(500, 1 / 2) == pytest.approx(2.16, abs=5e-3)
    # The DSR paper's SR0 (research notes: 0.1132 per day at N = 100).
    assert stats.expected_max_sharpe(100, DSR_VARIANCE) == pytest.approx(0.1132, abs=1e-4)


def test_pbo_is_about_half_when_every_variant_is_noise():
    # Bailey, Borwein, Lopez de Prado, Zhu (2017), J. Computational Finance 20(4), section
    # 2.3 (algorithm) and 3: with no skill anywhere, the in-sample winner's out-of-sample rank
    # is uniform, so PBO is 0.5 in expectation. One draw varies widely because the
    # splits share blocks, so the test averages 20 draws (12 blocks, 924 splits, for speed).
    pbos = []
    for seed in range(20):
        returns = np.random.default_rng(seed).normal(0, 0.01, (1600, 20))
        pbo, logits = stats.probability_of_backtest_overfitting(returns, n_blocks=12)
        assert logits.size == 924  # C(12, 6)
        pbos.append(pbo)
    assert np.mean(pbos) == pytest.approx(0.5, abs=0.1)


def test_pbo_is_near_zero_with_one_strong_variant():
    # Same paper: a real edge keeps the in-sample winner on top out of sample (its real
    # instrument example gives 0.04%). Variant 7 earns 0.3 per-period Sharpe; the rest noise.
    returns = np.random.default_rng(3).normal(0, 0.01, (1600, 20))
    returns[:, 7] += 0.003
    pbo, logits = stats.probability_of_backtest_overfitting(returns, n_blocks=16)
    assert logits.size == 12870  # C(16, 8), the paper's choice of 16 blocks
    assert pbo < 0.01
    assert (logits > 0).mean() > 0.99


def test_pbo_refuses_bad_input():
    with pytest.raises(ValueError):
        stats.probability_of_backtest_overfitting(np.zeros((100, 5)), n_blocks=15)
    with pytest.raises(ValueError):
        stats.probability_of_backtest_overfitting(np.zeros((100, 1)))
