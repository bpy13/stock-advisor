"""scripts/bench_round.py: row selection, the stock and index tables, the round's outcomes, and
one run on synthetic data (Task 3.1a of the round 2 plan)."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from stock_advisor.bench import ledger, signals
from stock_advisor.bench.config import HOLDOUT_START
from stock_advisor.bench.gates import GateResult, GateRow
from stock_advisor.bench.signals import Signal, _planted, synthetic_table

_SPEC = importlib.util.spec_from_file_location(
    "bench_round", Path(__file__).resolve().parent.parent / "scripts" / "bench_round.py")
bench_round = importlib.util.module_from_spec(_SPEC)
sys.modules["bench_round"] = bench_round
_SPEC.loader.exec_module(bench_round)

ASKED = "plan test round"
NO_TX = "no-transactions.csv"


def plan(led: Path, signal: str, family: str, variant: str, horizon: str, asked_by: str = ASKED) -> str:
    return ledger.append_planned(signal, family, variant, horizon, "watchlist", "a reason", asked_by=asked_by,
                                 path=led, transactions_path=led.parent / NO_TX)


@pytest.fixture
def led(tmp_path):
    path = tmp_path / "ledger.csv"
    path.write_text(",".join(ledger.COLUMNS) + "\n", encoding="utf-8")
    return path


@pytest.fixture(scope="module")
def raw_table():
    """Synthetic stocks plus the three indices, stored with market US or HK as the real table does."""
    stocks = synthetic_table(n_symbols=20, start="2014-01-01", end="2026-06-30", seed=3)
    first = stocks["symbol"].iloc[0]
    parts = [stocks]
    for i, (symbol, market) in enumerate((("^GSPC", "US"), ("^NDX", "US"), ("^HSI", "HK"))):
        other = stocks["symbol"].unique()[i + 1]
        rows = stocks[stocks["symbol"] == (other if i else first)].copy()
        rows["symbol"], rows["market"] = symbol, market
        parts.append(rows)
    return pd.concat(parts, ignore_index=True)


# --- Rows ---------------------------------------------------------------------------------------

def test_select_rows_filters_and_runs_longest_horizon_first(led):
    a1 = plan(led, "s", "price", "a", "1d")
    a20 = plan(led, "s", "price", "a", "20d")
    a5 = plan(led, "s", "price", "a", "5d")
    plan(led, "n", "news", "a", "20d")  # left out by family
    plan(led, "s", "price", "b", "5d", asked_by="another round")  # not asked by this round
    old = plan(led, "c", "positioning", "a", "1d", asked_by="round 1")  # brought in by id
    rows = bench_round.select_rows(led, ASKED, {old}, {"news"})
    assert [r["id"] for r in rows] == [a20, a5, a1, old]


# --- Tables -------------------------------------------------------------------------------------

def test_indices_are_kept_apart_from_the_stocks(tmp_path, raw_table):
    path = tmp_path / "table.parquet"
    raw_table.to_parquet(path)
    stocks, indices = bench_round.load_tables(path, None, False, tmp_path / "no-news.db")
    assert not set(stocks["symbol"]) & set(signals.INDEX_SYMBOLS)
    assert set(indices["symbol"]) == set(signals.INDEX_SYMBOLS)
    assert stocks["symbol"].nunique() == 20


def test_cut_keeps_the_indices_and_drops_the_holdout(tmp_path, raw_table):
    path = tmp_path / "table.parquet"
    raw_table.to_parquet(path)
    stocks, indices = bench_round.load_tables(path, 6, True, tmp_path / "no-news.db")
    assert stocks["symbol"].nunique() == 6
    assert set(stocks["market"]) == {"HK", "US"}
    assert set(indices["symbol"]) == set(signals.INDEX_SYMBOLS)
    for t in (stocks, indices):
        assert pd.to_datetime(t["date"]).max() < pd.Timestamp(HOLDOUT_START)


# --- The round's outcomes -----------------------------------------------------------------------

def result(stopped, rows):
    r = GateResult()
    r.stopped_at, r.rows[:] = stopped, rows
    return r


def test_outcome_holdout_already_opened():
    r = result(5, [GateRow(4, "mean return at double the cost (out-of-sample)", "0.1%", "> 0", True),
                   GateRow(5, "hold-out opening", "refused: already opened 2026-12-07T10:00:00 (ledger L0007)",
                           "first opening", False)])
    assert bench_round.round_outcome(r) == "passed gate 4, hold-out already opened (ledger L0007)"


def test_outcome_overfitting_check_only():
    pbo = GateRow(4, "overfitting probability across 2 variants (16 blocks)", "0.412", "<= 0.05", False)
    ok = GateRow(4, "mean return, HK only (out-of-sample)", "0.1%", "> 0", True)
    assert bench_round.round_outcome(result(4, [ok, pbo])) == "failed gate 4: overfitting check only (0.412)"
    other = GateRow(4, "mean return, US only (out-of-sample)", "-0.1%", "> 0", False)
    assert bench_round.round_outcome(result(4, [ok, other, pbo])) is None
    assert bench_round.round_outcome(result(3, [GateRow(3, "deflated Sharpe", "0.2", ">= 0.95", False)])) is None
    # Round 5: the check against noise variants, with the old number beside it (no mark).
    new = GateRow(4, "overfitting probability across this variant and 3 noise variants (16 blocks)",
                  "0.300", "<= 0.05", False)
    old = GateRow(4, "overfitting probability across 2 variants (old check, no pass mark)", "0.5", "none", None)
    assert bench_round.round_outcome(result(4, [ok, new, old])) == "failed gate 4: overfitting check only (0.300)"


def test_outcome_text_keeps_the_last_gate_line_within_500_characters():
    result = "g2 rank t: 4.1; " + "x" * 600 + "; g4 overfitting: 0.412"
    text = bench_round.with_outcome("failed gate 4: overfitting check only (0.412)", result)
    assert len(text) <= 500
    assert text.startswith("failed gate 4") and text.endswith("g4 overfitting: 0.412")
    assert bench_round.with_outcome("o", "short") == "o; short"


def test_prepass_rebuilds_when_the_rows_change(tmp_path, monkeypatch):
    """A resume that adds a row must not reuse the saved pre-pass, or that row skips the cap."""
    monkeypatch.setattr(bench_round, "gate2_tstat", lambda signal, variant, horizon, table, **_: 4.0)
    path = tmp_path / "gate2.json"
    row = {"signal": "past_year_winners", "variant": "12_1", "horizon": "20d"}
    first = bench_round.prepass([{**row, "id": "L0001"}], None, None, path)
    assert set(first) == {"L0001"}
    both = bench_round.prepass([{**row, "id": "L0001"}, {**row, "id": "L0002"}], None, None, path)
    assert set(both) == {"L0001", "L0002"} and both["L0002"]["find"] is True
    assert bench_round.prepass([{**row, "id": "L0001"}, {**row, "id": "L0002"}], None, None, path) == both


def test_prepass_judges_a_rerun_row_with_its_first_jobs_cap(tmp_path, monkeypatch):
    """A bug-fix rerun row joins its first job's row set (the other t-stats reused), not this job's."""
    new_t = {"L0003": 3.2, "L0010": 3.2}  # one-sided p 0.0007
    monkeypatch.setattr(bench_round, "gate2_tstat", lambda signal, variant, horizon, table, **_: new_t[variant])
    # The first job: L0003 (to rerun) beside 30 rows with no effect at all.
    first = {f"L{100 + i:04d}": {"t": 0.0, "p": 0.5, "find": False} for i in range(30)}
    first["L0003"] = {"t": 0.5, "p": 0.3, "find": False}
    cap = tmp_path / "first_gate2.json"
    cap.write_text(__import__("json").dumps(first), encoding="utf-8")
    rows = [{"id": i, "signal": "past_year_winners", "variant": i, "horizon": "20d"} for i in new_t]
    out = bench_round.prepass(rows, None, None, tmp_path / "gate2.json", rerun={"L0003"}, cap_from=cap)
    # Alone with the new row, L0003 would be a find; across its first job's 31 rows it is not.
    assert out["L0003"]["find"] is False and out["L0003"]["cap"] == "first job's 31 rows"
    assert out["L0010"]["find"] is True and out["L0010"]["cap"] == "this job's 1 new rows"


def test_a_row_under_the_period_floor_fails_gate_2_unjudged(tmp_path, raw_table):
    """Round 5 rule: under --min-periods, failed at gate 2 "too few periods", no t, not in the cap."""
    path = tmp_path / "table.parquet"
    raw_table.to_parquet(path)
    led = tmp_path / "ledger.csv"
    led.write_text(",".join(ledger.COLUMNS) + "\n", encoding="utf-8")
    row_id = plan(led, "past_year_winners", "momentum", "12_1", "60d")
    out = tmp_path / "run"
    # About 10 years before the hold-out at 60 sessions is about 40 periods, under 60.
    assert bench_round.main(["--out", str(out), "--table", str(path), "--ledger", str(led),
                             "--news-db", str(tmp_path / "no-news.db"), "--asked-by", ASKED,
                             "--min-periods", "60", "--round", "5"]) == 0
    row = next(r for r in ledger.read_rows(out / "signals.csv") if r["id"] == row_id)
    assert row["status"] == "failed" and row["gate_reached"] == "2"
    assert row["result"].startswith("too few periods:") and "the round needs 60" in row["result"]
    g2 = __import__("json").loads((out / "gate2.json").read_text(encoding="utf-8"))
    assert set(g2[row_id]) == {"too_few"}
    assert "Stopped at gate 2: failed.** too few periods" in next(out.glob("*-past_year_winners.md")).read_text(
        encoding="utf-8")


def test_result_header_counts_this_jobs_rows_only(tmp_path):
    """Rerun rows judged with their first job's cap are not counted in this job's cap (review, round 3)."""
    led = tmp_path / "ledger.csv"
    led.write_text(",".join(ledger.COLUMNS) + "\n", encoding="utf-8")
    g2 = {"L1": {"p": 0.1, "cap": "this job's 1 new rows"},
          "L2": {"p": 0.2, "cap": "first job's 27 rows"}, "L3": {"p": 0.3, "cap": "first job's 27 rows"}}
    meta = {"round": 3, "date": "2026-12-07", "dry_run": False, "table": "t.parquet", "rows": 1,
            "symbols": 1, "index_rows": 0, "indices": 0, "first": "2000-01-03", "last": "2000-01-04",
            "asked_by": "x", "ids": "", "skip": "", "rerun": "L2, L3", "cap_from": "gate2.json", "elapsed": 1.0}
    bench_round.write_result(tmp_path, [], led, g2, meta)
    text = (tmp_path / "result.md").read_text(encoding="utf-8")
    assert "across the 1 rows with a t-stat" in text and "judged across their first job's rows" in text


def test_rerun_rows_run_again_in_the_copy_only(tmp_path, raw_table, monkeypatch):
    path = tmp_path / "table.parquet"
    raw_table.to_parquet(path)
    led = tmp_path / "ledger.csv"
    led.write_text(",".join(ledger.COLUMNS) + "\n", encoding="utf-8")
    trend = plan(led, "index_trend", "index_timing", "ma50", "20d", asked_by="an earlier round")
    ledger.update_row(trend, led, status="failed", gate_reached="2", result="the first result")
    out = tmp_path / "run"
    assert bench_round.main(["--out", str(out), "--table", str(path), "--ledger", str(led),
                             "--news-db", str(tmp_path / "no-news.db"), "--asked-by", "nobody",
                             "--rerun", trend, "--round", "3"]) == 0
    row = next(r for r in ledger.read_rows(out / "signals.csv") if r["id"] == trend)
    assert row["status"] in ("failed", "passed") and row["result"] != "the first result"
    assert ledger.read_rows(led)[0]["result"] == "the first result"  # the tracked ledger keeps it


# --- One run ------------------------------------------------------------------------------------

def test_a_run_routes_rows_and_opens_each_holdout_once(tmp_path, raw_table, monkeypatch):
    # One variant only, so the overfitting check is n/a and the planted signal clears gate 4.
    planted = Signal(name="planted_round", family="synthetic", variants={"a": _planted(0.8, 1)})
    monkeypatch.setitem(signals.REGISTRY, planted.name, planted)
    path = tmp_path / "table.parquet"
    raw_table.to_parquet(path)
    led = tmp_path / "ledger.csv"
    led.write_text(",".join(ledger.COLUMNS) + "\n", encoding="utf-8")
    first = plan(led, planted.name, planted.family, "a", "5d")
    longest = plan(led, planted.name, planted.family, "a", "20d")
    trend = plan(led, "index_trend", "index_timing", "ma50", "20d")
    news = plan(led, "news_severe", "news", "tone", "5d")

    out = tmp_path / "run"
    assert bench_round.main(["--out", str(out), "--table", str(path), "--ledger", str(led),
                             "--news-db", str(tmp_path / "no-news.db"), "--asked-by", ASKED,
                             "--skip-family", "news", "--round", "2"]) == 0

    rows = {r["id"]: r for r in ledger.read_rows(out / "signals.csv")}
    assert rows[longest]["holdout_opened_at"]  # the 20d row ran first and opened the hold-out
    assert not rows[first]["holdout_opened_at"]
    assert rows[first]["status"] == "failed" and rows[first]["gate_reached"] == "4"
    assert rows[first]["result"].startswith(f"passed gate 4, hold-out already opened (ledger {longest})")
    assert rows[news]["status"] == "planned"  # left out
    g2 = __import__("json").loads((out / "gate2.json").read_text(encoding="utf-8"))
    assert set(g2) == {first, longest, trend}
    assert np.isfinite(g2[trend]["t"])  # the index rule got its in-minus-out t-stat
    assert rows[trend]["status"] in ("failed", "passed")
    report = next(out.glob("*-index_trend.md")).read_text(encoding="utf-8")
    assert "in minus out forward return" in report  # the time-series runner judged it
    text = (out / "result.md").read_text(encoding="utf-8")
    assert text.startswith("# Round 2,")
    for row_id in (first, longest, trend):
        assert f"| {row_id} |" in text
    assert f"| {news} |" not in text
    assert ledger.read_rows(led)[0]["status"] == "planned"  # the tracked ledger is never written



def test_the_period_floor_counts_periods_with_a_rank_ic_not_dates():
    """A sparse signal has many dates but few with 5 scored stocks; the floor counts the latter."""
    table = synthetic_table(n_symbols=20, start="2014-01-01", end="2026-06-30", seed=3)
    dense = _planted(0.8, 1)

    def sparse(t: pd.DataFrame, horizon: str) -> pd.Series:
        s = dense(t, horizon)
        # Every date keeps 3 scored stocks (too few for a rank IC); January dates keep all 20.
        few = t["symbol"].isin(t["symbol"].unique()[:3]) | (pd.to_datetime(t["date"]).dt.month == 1)
        return s.where(few)

    signal = Signal(name="sparse", family="synthetic", variants={"a": sparse})
    insample, _ = bench_round.gates.split_holdout(table, "5d")
    panel = bench_round.gates.non_overlapping(
        bench_round.gates.make_panel(insample, sparse(insample, "5d"), "5d"), "5d")
    assert len(panel.dates) >= 100  # the old count, by dates, would clear a floor of 100
    with pytest.raises(bench_round.TooFewPeriods):
        bench_round.gate2_tstat(signal, "a", "5d", table, min_periods=100)
