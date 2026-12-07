"""The time-series gate runner for index signals (round 2, Task 1.2) on synthetic data.

No file outside tmp_path, no network. Running this file as a module
(`python -m tests.test_bench_timeseries`) prints the gate tables of the proof cases in the
format of `docs/study-results/bench-proof.md`.
"""

from __future__ import annotations

import sys
from datetime import datetime

import numpy as np
import pandas as pd
import pytest

from stock_advisor.bench import gates, ledger, timeseries
from stock_advisor.bench.config import GATE_T_STAT, HOLDOUT_START, TIMESERIES_START
from stock_advisor.bench.signals import Signal, forward_column
from stock_advisor.bench.table import price_columns

HORIZON = "5d"
START, END = "2001-07-01", "2026-06-30"  # 25 years; the hold-out starts 2024-12-01
INDICES = ("^GSPC", "^NDX", "^HSI")
NOW = datetime(2026, 12, 7, 12, 0)


# --- Synthetic indices ------------------------------------------------------------------------

def index_table(seed: int = 0, symbols=INDICES, regime_len: int = 120, drift: float = 0.0015) -> pd.DataFrame:
    """Daily bars of indices that drift up or down in regimes (mean length `regime_len`
    sessions, daily drift +/- `drift`, 1% noise), market OTHER as the real table marks them,
    with the price columns the real builder writes. Synthetic-only columns `regime` (+1 or -1)
    and `regime_id` let a planted rule know the regime."""
    rng = np.random.default_rng(seed)
    sessions = pd.bdate_range(START, END)
    frames = []
    for symbol in symbols:
        lengths = rng.geometric(1 / regime_len, size=len(sessions))
        regime_id = np.repeat(np.arange(len(lengths)), lengths)[:len(sessions)]
        regime = np.where(regime_id % 2 == 0, 1.0, -1.0) * (1 if rng.random() < 0.5 else -1)
        close = 1000 * np.exp(np.cumsum(regime * drift + rng.normal(0.0, 0.01, len(sessions))))
        open_ = np.r_[close[0], close[:-1]]  # each bar opens at the previous close
        bars = pd.DataFrame({"open": open_, "high": np.maximum(open_, close), "low": np.minimum(open_, close),
                             "close": close, "volume": 1e6}, index=sessions)
        frame = price_columns(bars)
        frame["regime"], frame["regime_id"] = regime, regime_id
        frame.insert(0, "source", "synthetic")
        frame.insert(0, "market", "OTHER")
        frame.insert(0, "symbol", symbol)
        frame.index.name = "date"
        frames.append(frame.reset_index())
    return pd.concat(frames, ignore_index=True)


def random_rule(seed: int):
    def score(table: pd.DataFrame, horizon: str) -> pd.Series:
        return pd.Series(np.random.default_rng([seed, len(table)]).standard_normal(len(table)), index=table.index)
    return score


def planted_rule(hit_rate: float, seed: int):
    """Knows the regime: in during an up regime, out during a down one, except that each
    regime block is read wrong with probability 1 - `hit_rate`."""
    def score(table: pd.DataFrame, horizon: str) -> pd.Series:
        rng = np.random.default_rng([seed, len(table)])
        block = table["symbol"].astype(str) + ":" + table["regime_id"].astype(str)
        right = pd.Series(rng.random(block.nunique()) < hit_rate, index=block.unique())
        flip = np.where(right.reindex(block).to_numpy(), 1.0, -1.0)
        return pd.Series(table["regime"].to_numpy() * flip, index=table.index)
    return score


def timing_signal(name="timing", time_series=True, **variants) -> Signal:
    return Signal(name=name, family="synthetic", variants=variants, time_series=time_series)


RANDOM = timing_signal("random_timing", a=random_rule(0), b=random_rule(1))
PLANTED = timing_signal("planted_timing", a=planted_rule(0.9, 1), b=planted_rule(0.6, 2))
# The same rule on indices whose regimes last about 10 sessions: it is right as often, but
# switches nearly every period and the round trip costs more than the edge.
WEAK = timing_signal("weak_timing", a=planted_rule(0.9, 3))


@pytest.fixture(scope="module")
def table():
    return index_table()


@pytest.fixture(scope="module")
def choppy_table():
    return index_table(seed=2, regime_len=10)


@pytest.fixture
def led(tmp_path):
    path = tmp_path / "signals.csv"
    path.write_text(",".join(ledger.COLUMNS) + "\n", encoding="utf-8")
    return path


def plan(led, signal, variant="a", horizon=HORIZON, reason="a reason"):
    return ledger.append_planned(signal.name, signal.family, variant, horizon, "indices", reason,
                                 path=led, transactions_path=led.parent / "no-transactions.csv")


def run(signal, led, table, tmp_path, variant="a", **kw):
    return timeseries.run_timeseries_gates(signal, variant, HORIZON, table, led, tmp_path / "out", now=NOW, **kw)


# --- Refusals and data --------------------------------------------------------------------------

def test_refuses_a_signal_without_time_series(table, led, tmp_path):
    sig = timing_signal("cross_section", time_series=False, a=random_rule(0))
    plan(led, sig)
    with pytest.raises(gates.GateError, match="not a time-series signal"):
        run(sig, led, table, tmp_path)


def test_gate1_needs_a_planned_row(table, led, tmp_path):
    result = run(RANDOM, led, table, tmp_path)
    assert result.stopped_at == 1 and [r.gate for r in result.rows] == [1]
    assert result.report_path.exists()


def test_covered_indices_are_those_with_a_score(table):
    scores = random_rule(0)(table, HORIZON).where(table["symbol"] != "^HSI")
    panel, _ = timeseries.panels(table, scores, HORIZON)
    assert list(panel.symbols) == ["^GSPC", "^NDX"]
    assert list(panel.markets) == ["US", "US"]


def test_no_in_sample_row_touches_the_holdout(table):
    panel, ho_panel = timeseries.panels(table, random_rule(0)(table, HORIZON), HORIZON)
    sessions = pd.DatetimeIndex(sorted(table["date"].unique()))
    cutoff = sessions[sessions.get_indexer([pd.Timestamp(HOLDOUT_START)], method="bfill")[0]
                      - gates.horizon_steps(HORIZON) - 1]
    assert pd.Timestamp(panel.dates.max()) < cutoff
    assert pd.Timestamp(ho_panel.dates.min()) >= pd.Timestamp(HOLDOUT_START)
    steps = np.diff(np.searchsorted(sessions, panel.dates))
    assert (steps == gates.horizon_steps(HORIZON)).all()


def test_a_cut_without_holdout_rows_gives_an_empty_holdout_panel(table):
    """A dry run drops the hold-out rows; the hold-out panel is then empty, not an error."""
    cut = table[pd.to_datetime(table["date"]) < pd.Timestamp(HOLDOUT_START)]
    panel, ho_panel = timeseries.panels(cut, random_rule(0)(cut, HORIZON), HORIZON)
    assert len(panel.dates) > 0 and len(ho_panel.dates) == 0


def test_each_index_steps_on_its_own_sessions(table):
    """A Hong Kong holiday must not shorten a US period (or the reverse): every index keeps
    every 5th of its own sessions, so its forward windows never overlap."""
    sessions = pd.DatetimeIndex(sorted(table["date"].unique()))
    hk_off = set(sessions[3::7][:200])  # Hang Seng closed on these days, the US open
    mixed = table[~((table["symbol"] == "^HSI") & table["date"].isin(hk_off))]
    panel, _ = timeseries.panels(mixed, random_rule(0)(mixed, HORIZON), HORIZON)
    for j, symbol in enumerate(panel.symbols):
        own = pd.DatetimeIndex(sorted(mixed.loc[mixed["symbol"] == symbol, "date"].unique()))
        used = panel.dates[~np.isnan(panel.fwd[:, j])]
        steps = np.diff(own.get_indexer(pd.DatetimeIndex(used)))
        assert (steps == gates.horizon_steps(HORIZON)).all(), symbol


def test_index_rows_before_the_series_start_are_dropped(table):
    """Before 1987 the S&P 500 stood alone and its early opens may repeat the close."""
    early = table.assign(date=table["date"] - pd.DateOffset(years=20))  # 1981 to 2006
    scores = random_rule(0)(early, HORIZON)
    rows = timeseries.covered(early, scores)
    assert TIMESERIES_START == "1987-01-01"
    assert pd.to_datetime(rows["date"]).min() >= pd.Timestamp(TIMESERIES_START)
    panel, _ = timeseries.panels(early, scores, HORIZON, holdout_start="2004-12-01")
    assert pd.Timestamp(panel.dates.min()) >= pd.Timestamp(TIMESERIES_START)


# --- The rule and its costs -------------------------------------------------------------------

def test_switch_costs_charge_sell_on_exit_and_buy_on_re_entry():
    panel = gates.Panel(np.arange(5), np.array(["^GSPC"]), np.array(["US"]),
                        np.array([[1.0], [-1.0], [np.nan], [1.0], [1.0]]), np.full((5, 1), 0.01))
    cost = timeseries.switch_costs(panel)[:, 0] * 100
    sell, buy = gates.default_cost_pct("US", "sell"), gates.default_cost_pct("US", "buy")
    assert cost == pytest.approx([0.0, sell, 0.0, buy, 0.0])
    rule, hold = timeseries.rule_returns(panel)
    assert hold[:2] == pytest.approx([0.01, 0.01]) and np.isnan(rule[2])
    assert rule[0] == pytest.approx(0.01) and rule[1] == pytest.approx(-sell / 100)


def test_worst_fall():
    assert timeseries.worst_fall(np.array([0.1, -0.5, 0.2])) == pytest.approx(-0.5)
    assert timeseries.worst_fall(np.array([0.1, 0.1])) == 0.0


# --- Gate 2 -------------------------------------------------------------------------------------

def gate2_t(table, signal, variant="a"):
    panel, _ = timeseries.panels(table, signal.variants[variant](table, HORIZON), HORIZON)
    return timeseries.timing_tstat(panel)[1]


def test_random_rule_fails_gate2_in_95_of_100_seeds(table):
    fails = sum(abs(gate2_t(table, timing_signal(a=random_rule(seed)))) < GATE_T_STAT for seed in range(100))
    assert fails >= 95, fails


def test_random_rule_stops_at_gate2(table, led, tmp_path):
    plan(led, RANDOM)
    result = run(RANDOM, led, table, tmp_path)
    assert result.stopped_at == 2
    assert ledger.read_rows(led)[0]["status"] == "failed"


def test_a_reopened_row_keeps_its_note_after_the_run(table, led, tmp_path):
    row_id = plan(led, RANDOM)
    ledger.update_row(row_id, path=led, status="skipped", result="no time-series test")
    ledger.reopen_skipped(row_id, "first run in round 2", path=led)
    run(RANDOM, led, table, tmp_path)
    result = ledger.read_rows(led)[0]["result"]
    assert result.startswith("g1 ")
    assert "; before this run: skipped before: no time-series test; " in result
    assert result.endswith(": first run in round 2")


def calendar_rule(table: pd.DataFrame, horizon: str) -> pd.Series:
    """Right before the 19th of a month, wrong after: a fixed hit rate near 0.6, no randomness."""
    fwd = table[forward_column(horizon)]
    sign = np.where(fwd > 0, 1.0, -1.0) * np.where(pd.to_datetime(table["date"]).dt.day <= 18, 1.0, -1.0)
    return pd.Series(sign, index=table.index).where(fwd.notna())


def test_date_clusters_make_duplicate_indices_add_nothing():
    one = index_table(symbols=("^GSPC",))
    three = pd.concat([one.assign(symbol=s) for s in INDICES], ignore_index=True)
    t_one = gate2_t(one, timing_signal(a=calendar_rule))
    t_three = gate2_t(three, timing_signal(a=calendar_rule))
    assert t_one > GATE_T_STAT
    assert t_three == pytest.approx(t_one, rel=1e-6)


# --- Gates 3 to 5 -------------------------------------------------------------------------------

def test_planted_rule_passes_all_five_gates_and_opens_holdout_once(table, led, tmp_path, caplog):
    plan(led, PLANTED)
    result = run(PLANTED, led, table, tmp_path)
    assert result.passed, [(r.gate, r.check, r.value) for r in result.rows if r.passed is False]
    assert {r.gate for r in result.rows} == {1, 2, 3, 4, 5}
    checks = [r.check for r in result.rows]
    assert any("the rule: Sharpe and worst fall" in c for c in checks)
    assert any("buy-and-hold: Sharpe and worst fall" in c for c in checks)
    assert any("^HSI only" in c for c in checks) and any("double the cost" in c for c in checks)
    assert any("overfitting probability across 2 variants" in c for c in checks)
    row = ledger.read_rows(led)[0]
    assert row["status"] == "passed" and row["holdout_opened_at"]
    text = result.report_path.read_text(encoding="utf-8")
    assert "All five gates passed" in text and "| Gate | Check | Value | Pass mark | Result |" in text
    # A second run of the same variant is refused at gate 5.
    plan(led, PLANTED, horizon="1d")
    table_1d = table.copy()
    again = timeseries.run_timeseries_gates(PLANTED, "a", "1d", table_1d, led, tmp_path / "out2", now=NOW)
    assert again.stopped_at == 5 and "refused" in again.rows[-1].value
    assert "already opened" in caplog.text


def test_edge_below_switching_cost_fails_gate3(choppy_table, led, tmp_path):
    plan(led, WEAK)
    result = run(WEAK, led, choppy_table, tmp_path)
    assert result.rows[1].passed, result.rows[1].value  # gate 2 sees the edge
    assert result.stopped_at == 3
    assert result.details["dsr"] < 0.95 and result.details["sharpe"] < 0


def test_gate3_deflates_by_ledger_tries(table, led, tmp_path):
    plan(led, PLANTED)
    for i in range(30):
        ledger.append_planned(f"other{i}", f"fam{i}", "a", HORIZON, "indices", "r", path=led,
                              transactions_path=led.parent / "none.csv")
    result = run(PLANTED, led, table, tmp_path)
    assert "31 tries (distinct signal and variant pairs)" in result.rows[1 + 1].check


# --- Proof tables -------------------------------------------------------------------------------

def proof_cases(tab, choppy):
    return [("Random timing rule (noise)", RANDOM, tab, "stops at gate 2"),
            ("Planted regime rule, hit rate 0.9 (variant a; b is 0.6)", PLANTED, tab, "passes all five gates"),
            ("Same rule on 10-session regimes (edge below the switch cost)", WEAK, choppy, "stops at gate 3")]


def gate_table(result) -> str:
    lines = ["| Gate | Check | Value | Pass mark | Result |", "|---|---|---|---|---|"]
    for r in result.rows:
        verdict = "pass" if r.passed else "FAIL" if r.passed is False else "reported, no mark"
        lines.append(f"| {r.gate} | {r.check} | {r.value} | {r.mark} | {verdict} |")
    return "\n".join(lines)


if __name__ == "__main__":
    import tempfile
    from pathlib import Path

    tmp = Path(tempfile.mkdtemp())
    tab = index_table()
    fails = sum(abs(gate2_t(tab, timing_signal(a=random_rule(seed)))) < GATE_T_STAT for seed in range(100))
    print(f"Random timing rule, 100 seeds (gate 2 statistic): fails in {fails}\n")
    for i, (name, sig, data, expected) in enumerate(proof_cases(tab, index_table(seed=2, regime_len=10))):
        led_path = tmp / f"ledger{i}.csv"
        led_path.write_text(",".join(ledger.COLUMNS) + "\n", encoding="utf-8")
        plan(led_path, sig)
        res = timeseries.run_timeseries_gates(sig, "a", HORIZON, data, led_path, tmp / f"out{i}", now=NOW)
        outcome = "all five gates passed" if res.passed else f"stopped at gate {res.stopped_at}"
        print(f"## {name}\n\nExpected: {expected}. Result: {outcome}.\n\n{gate_table(res)}\n")
    sys.exit(0)
