"""Tests for scripts/study_tries_count.py on synthetic series only."""

import importlib.util
from pathlib import Path

import numpy as np
import pandas as pd

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "study_tries_count.py"
spec = importlib.util.spec_from_file_location("study_tries_count", SCRIPT)
study = importlib.util.module_from_spec(spec)
spec.loader.exec_module(study)

DATES = pd.bdate_range("2015-01-01", periods=500)


def frame(columns: dict) -> pd.DataFrame:
    return pd.DataFrame(columns, index=DATES)


def test_ten_copies_count_as_about_one_try():
    rng = np.random.default_rng(0)
    base = rng.normal(0, 0.01, len(DATES))
    exact = frame({f"c{i}": base for i in range(10)})
    for name, n in study.effective_tries(exact).items():
        assert abs(n - 1.0) < 1e-3, name
    # Near-copies (pairwise correlation about 0.998), as variants of one idea would be.
    near = frame({f"c{i}": base + rng.normal(0, 0.0005, len(DATES)) for i in range(10)})
    est = study.effective_tries(near)
    assert 1.0 <= est["Galwey (2009)"] < 1.5
    # Li and Ji counts the big eigenvalue (about 9.98) as 1 + 0.98, the rest add about 0.02.
    assert 1.0 <= est["Li and Ji (2005)"] <= 2.0 + 1e-6


def test_ten_unrelated_series_count_as_about_ten_tries():
    rng = np.random.default_rng(1)
    unrelated = frame({f"u{i}": rng.normal(0, 0.01, len(DATES)) for i in range(10)})
    for name, n in study.effective_tries(unrelated).items():
        assert 9.0 <= n <= 10.5, name


def test_two_groups_of_copies_count_as_about_two():
    rng = np.random.default_rng(2)
    a, b = rng.normal(0, 0.01, (2, len(DATES)))
    cols = {f"a{i}": a + rng.normal(0, 0.0005, len(DATES)) for i in range(5)}
    cols |= {f"b{i}": b + rng.normal(0, 0.0005, len(DATES)) for i in range(5)}
    est = study.effective_tries(frame(cols))
    assert 1.8 <= est["Galwey (2009)"] <= 2.4
    assert 1.8 <= est["Li and Ji (2005)"] <= 4.0 + 1e-6  # each near-copy cluster counts about 2


def test_galwey_and_li_ji_on_exact_eigen_structures():
    assert abs(study.galwey(np.ones((10, 10))) - 1.0) < 1e-6
    assert abs(study.galwey(np.eye(10)) - 10.0) < 1e-9
    assert abs(study.li_ji(np.eye(10)) - 10.0) < 1e-9
    assert abs(study.li_ji(np.ones((10, 10))) - 1.0) < 1e-9


def test_on_grid_sums_daily_returns_into_five_day_periods():
    daily = pd.Series(1.0, index=DATES[:20])
    weekly = pd.Series(np.arange(4.0), index=DATES[:20:5])
    out = study.on_grid({"d": daily, "w": weekly}, DATES[:20:5].to_numpy())
    assert out["d"].tolist() == [5.0] * 4
    assert out["w"].tolist() == [0.0, 1.0, 2.0, 3.0]


def test_ledger_counts_leave_out_skipped_rows():
    rows = [
        dict(family="f1", signal="s1", variant="v1", horizon="1d", status="failed"),
        dict(family="f1", signal="s1", variant="v1", horizon="5d", status="failed"),
        dict(family="f1", signal="s2", variant="v1", horizon="1d", status="failed"),
        dict(family="f2", signal="s3", variant="v2", horizon="1d", status="skipped"),
    ]
    assert [n for _, n in study.ledger_counts(rows)] == [1, 2, 2, 3, 3]


def test_ledger_sharpe_reads_the_buy_only_line():
    row = {"result": "g3 deflated Sharpe, buy-only: 0.966 (Sharpe 0.055/period, 0.39/yr); g4 ..."}
    assert study.ledger_sharpe(row) == 0.055
