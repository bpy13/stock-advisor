"""Event-study statistics (stock_advisor/bench/event_study.py), synthetic data only.

Sources: market model and CAR variance, Campbell, Lo and MacKinlay (1997), ch. 4 (eq. 4.4.14
for the forecast-error variance); standardised test, Boehmer, Musumeci and Poulsen (1991);
correlation correction, Kolari and Pynnönen (2010), "Event study testing with cross-sectional
correlation of abnormal returns", Review of Financial Studies 23(11), eq. for the adjusted BMP.
"""

import numpy as np
import pandas as pd
import pytest

from stock_advisor.bench.event_study import (
    HORIZONS,
    _mean_pair_correlation,
    bmp_t,
    event_study,
    kolari_pynnonen_factor,
    locate_events,
)


def _panel(seed, n_bars=500, n_sym=30, alpha=0.0002, beta=1.2, sd=0.02, rho=0.0):
    """Prices whose log returns follow a market model; residuals equicorrelated at rho.

    Each bar opens at the previous close, so a window's open-to-close return is the sum of its
    bars' close-to-close returns.
    """
    rng = np.random.default_rng(seed)
    idx = pd.RangeIndex(n_bars)
    m = rng.normal(0.0003, 0.01, n_bars)
    common = rng.normal(0, 1, n_bars)
    eps = sd * (np.sqrt(rho) * common[:, None] + np.sqrt(1 - rho) * rng.normal(0, 1, (n_bars, n_sym)))
    ret = alpha + beta * m[:, None] + eps
    cols = [f"S{i}" for i in range(n_sym)]
    ret = pd.DataFrame(ret, index=idx, columns=cols)
    return ret, pd.Series(m, index=idx)


def _prices(ret, mret):
    close = np.exp(ret.cumsum())
    open_ = close.shift(1).fillna(np.exp(0.0))
    mclose = np.exp(mret.cumsum())
    mopen = mclose.shift(1).fillna(1.0)
    return open_, close, mopen, mclose


def _random_events(seed, n_events, symbols, lo, hi):
    rng = np.random.default_rng(seed + 10_000)
    return pd.DataFrame({
        "symbol": rng.choice(symbols, n_events),
        "bar": rng.integers(lo, hi, n_events),
    }).drop_duplicates()


def test_horizons_are_1h_1d_5d():
    assert HORIZONS == {"1h": ("60m", 1), "1d": ("1d", 1), "5d": ("1d", 5)}


def test_locate_events_in_session_and_outside_hours():
    # Close times of Hong Kong hourly bars opening at 09:30, 10:30, 11:30, 13:00 and 09:30 the
    # next day: the lunch break 12:00-13:00 and the night have no bar.
    tz = "Asia/Hong_Kong"
    ends = pd.DatetimeIndex(["2026-12-03 10:30", "2026-12-03 11:30", "2026-12-03 12:00",
                             "2026-12-03 14:00", "2026-12-04 10:30"]).tz_localize(tz)
    times = pd.DatetimeIndex(["2026-12-03 10:00",   # inside bar 0
                              "2026-12-03 10:30",   # exactly at bar 1's open
                              "2026-12-03 12:15",   # lunch: next open, bar 3
                              "2026-12-03 20:00",   # evening: next day's open, bar 4
                              "2026-12-03 06:00",   # before the first bar: bar 0
                              "2026-12-04 11:00"]).tz_localize(tz)  # after the last bar
    assert locate_events(ends, times).tolist() == [0, 1, 3, 4, 0, -1]


def test_abnormal_return_uses_market_model_fitted_before_the_event():
    ret, m = _panel(1, n_bars=400, n_sym=1)
    b, h, L = 300, 5, 250
    ret.iloc[b, 0] += 0.5  # a huge move on the event bar must not touch the fit
    ret.iloc[b + 2, 0] -= 0.3
    open_, close, mopen, mclose = _prices(ret, m)
    res = event_study(open_, close, pd.DataFrame({"symbol": ["S0"], "bar": [b]}), h,
                      mopen, mclose, estimation=L)

    y, x = ret.iloc[b - L:b, 0].to_numpy(), m.iloc[b - L:b].to_numpy()
    beta, alpha = np.polyfit(x, y, 1)
    rm_w = m.iloc[b:b + h].sum()
    expected_car = ret.iloc[b:b + h, 0].sum() - h * alpha - beta * rm_w
    assert res.events["car"].iloc[0] == pytest.approx(expected_car, abs=1e-10)

    # Forecast-error variance of the CAR, CLM (1997) eq. 4.4.14 in matrix form:
    # var = s^2 * (h + g' X (X'X)^-1 X' g), with X the window's [1, Rm] rows and g ones.
    resid = y - alpha - beta * x
    s2 = resid @ resid / (L - 2)
    X_est = np.column_stack([np.ones(L), x])
    X_win = np.column_stack([np.ones(h), m.iloc[b:b + h].to_numpy()])
    g = np.ones(h)
    var = s2 * (h + g @ X_win @ np.linalg.inv(X_est.T @ X_est) @ X_win.T @ g)
    assert res.events["sd"].iloc[0] == pytest.approx(np.sqrt(var), rel=1e-8)


def test_constant_mean_model_without_a_market():
    ret, m = _panel(2, n_bars=300, n_sym=1)
    open_, close, _, _ = _prices(ret, m)
    b, h, L = 280, 1, 250
    res = event_study(open_, close, pd.DataFrame({"symbol": ["S0"], "bar": [b]}), h,
                      estimation=L)
    y = ret.iloc[b - L:b, 0]
    assert res.events["car"].iloc[0] == pytest.approx(ret.iloc[b, 0] - y.mean(), abs=1e-10)
    assert res.events["sd"].iloc[0] == pytest.approx(y.std(ddof=1) * np.sqrt(1 + 1 / L), rel=1e-8)


def test_bmp_t_on_hand_numbers():
    # SCARs 1, 2, 3: mean 2, sd 1, N 3, so t = 2 * sqrt(3) / 1.
    assert bmp_t([1.0, 2.0, 3.0]) == pytest.approx(2 * np.sqrt(3))
    assert np.isnan(bmp_t([1.0]))


def test_event_study_t_is_bmp_on_the_scars():
    ret, m = _panel(3)
    open_, close, mopen, mclose = _prices(ret, m)
    ev = _random_events(3, 80, list(ret.columns), 260, 495)
    res = event_study(open_, close, ev, 1, mopen, mclose)
    scar = res.events["car"] / res.events["sd"]
    assert res.t_bmp == pytest.approx(scar.mean() * np.sqrt(len(scar)) / scar.std(ddof=1))
    assert res.t_kp == pytest.approx(res.t_bmp * kolari_pynnonen_factor(res.r, res.n))


def test_kolari_pynnonen_factor_formula():
    # r = 0.1, N = 11: sqrt(0.9 / (1 + 10 * 0.1)) = sqrt(0.45).
    assert kolari_pynnonen_factor(0.1, 11) == pytest.approx(np.sqrt(0.45))
    assert kolari_pynnonen_factor(0.0, 50) == 1.0
    assert kolari_pynnonen_factor(-0.2, 50) == 1.0  # a negative r never raises t


def test_kolari_pynnonen_on_known_correlation():
    # 40 stocks whose abnormal returns correlate at r = 0.3, all with an event on one day.
    r_true = 0.3
    ret, m = _panel(4, n_bars=1500, n_sym=40, rho=r_true)
    open_, close, mopen, mclose = _prices(ret, m)
    ev = pd.DataFrame({"symbol": ret.columns, "bar": 1400})
    res = event_study(open_, close, ev, 1, mopen, mclose)
    assert res.n == 40
    assert res.r == pytest.approx(r_true, abs=0.04)
    assert res.t_kp == pytest.approx(res.t_bmp * np.sqrt((1 - res.r) / (1 + 39 * res.r)))


def test_kolari_pynnonen_keeps_the_false_alarm_rate_under_clustering():
    # Same-day events on correlated stocks: the plain BMP t rejects far too often; the
    # corrected one stays near the nominal 5%.
    plain = corrected = 0
    trials = 200
    for seed in range(trials):
        ret, m = _panel(100 + seed, n_bars=320, n_sym=30, rho=0.3)
        open_, close, mopen, mclose = _prices(ret, m)
        res = event_study(open_, close, pd.DataFrame({"symbol": ret.columns, "bar": 300}), 1,
                          mopen, mclose)
        plain += abs(res.t_bmp) > 1.96
        corrected += abs(res.t_kp) > 1.96
    assert plain / trials > 0.3
    assert corrected / trials < 0.10


def test_overlapping_windows_of_one_symbol_count_as_correlated():
    corr = np.array([[1.0]])
    # Two events of one symbol 2 bars apart, 5-bar windows: they share 3 of 5 bars.
    assert _mean_pair_correlation(np.array([0, 0]), np.array([10, 12]), 5, corr, 30) == \
        pytest.approx(0.6)
    # Windows that do not overlap are independent.
    assert _mean_pair_correlation(np.array([0, 0]), np.array([10, 15]), 5, corr, 30) == 0.0
    # Two symbols on the same day: their residual correlation.
    corr2 = np.array([[1.0, 0.25], [0.25, 1.0]])
    assert _mean_pair_correlation(np.array([0, 1]), np.array([7, 7]), 1, corr2, 30) == \
        pytest.approx(0.25)


def test_events_on_the_same_day_count_once_per_cluster():
    ret, m = _panel(5)
    open_, close, mopen, mclose = _prices(ret, m)
    ev = _random_events(5, 60, list(ret.columns), 260, 495)
    once = event_study(open_, close, ev, 1, mopen, mclose)
    # Three stories per event (same stock, same start bar) are one observation.
    tripled = event_study(open_, close, pd.concat([ev, ev, ev]), 1, mopen, mclose)
    assert tripled.n == once.n == len(ev)
    assert tripled.n_raw == 3 * len(ev)
    assert tripled.t_kp == pytest.approx(once.t_kp)


def test_events_without_a_full_window_or_fit_are_dropped():
    ret, m = _panel(6, n_bars=300)
    open_, close, mopen, mclose = _prices(ret, m)
    ev = pd.DataFrame({"symbol": ["S0", "S1", "S2", "XX"], "bar": [10, 150, 298, 150]})
    res = event_study(open_, close, ev, 5, mopen, mclose)
    # bar 10: too few estimation bars; bar 298: window runs past the end; XX: unknown.
    assert res.events["bar"].tolist() == [150]
    assert res.n_raw == 3


@pytest.mark.parametrize("horizon", [1, 5])
def test_no_effect_rarely_reaches_t_3(horizon):
    small = 0
    for seed in range(100):
        ret, m = _panel(seed, n_bars=500, n_sym=30)
        open_, close, mopen, mclose = _prices(ret, m)
        ev = _random_events(seed, 100, list(ret.columns), 260, 490)
        res = event_study(open_, close, ev, horizon, mopen, mclose)
        small += abs(res.t_kp) < 3
    assert small >= 95


@pytest.mark.parametrize("horizon,n_events", [(1, 200), (5, 800)])
def test_a_planted_one_percent_jump_reaches_t_3(horizon, n_events):
    # A 5-bar window carries five bars of noise, so it needs more events for the same power.
    for seed in range(10):
        ret, m = _panel(seed, n_bars=500, n_sym=60)
        ev = _random_events(seed, n_events, list(ret.columns), 260, 490)
        for sym, bar in ev.itertuples(index=False):
            ret.loc[bar, sym] += 0.01  # the event bar's return jumps by 1%
        open_, close, mopen, mclose = _prices(ret, m)
        res = event_study(open_, close, ev, horizon, mopen, mclose)
        assert res.t_kp > 3, (seed, res.t_kp)


def test_overnight_gap_does_not_bias_the_car():
    # Every bar opens 0.3% above the previous close and drifts down 0.3% in session, so
    # close-to-close returns average zero. The window starts at an open and lacks the start
    # bar's gap; the model adds back the mean gap, so a no-news CAR stays near zero
    # (Task 5.1 review: before the fix each CAR carried minus the mean gap).
    rng = np.random.default_rng(7)
    n, gap, b, h, L = 400, 0.003, 300, 5, 250
    intraday = -gap + rng.normal(0, 0.001, n)
    logc = np.cumsum(gap + intraday)
    close = pd.DataFrame({"S0": np.exp(logc)})
    open_ = pd.DataFrame({"S0": np.exp(np.r_[0.0, logc[:-1]] + gap)})
    res = event_study(open_, close, pd.DataFrame({"symbol": ["S0"], "bar": [b]}), h,
                      estimation=L)
    cc = np.diff(np.r_[0.0, logc])[b - L:b]
    r_w = logc[b + h - 1] - (logc[b - 1] + gap)
    expected = r_w - h * cc.mean() + gap
    assert res.events["car"].iloc[0] == pytest.approx(expected, abs=1e-12)
    assert abs(res.events["car"].iloc[0]) < 0.01  # without the fix: about -gap = -0.003 off
    biased = r_w - h * cc.mean()
    assert abs(expected - biased) == pytest.approx(gap)
