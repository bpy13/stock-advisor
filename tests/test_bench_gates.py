"""The gate runner on synthetic data (Task 1.4). No file outside tmp_path, no network."""

from datetime import date, datetime

import numpy as np
import pandas as pd
import pytest

from stock_advisor import fees
from stock_advisor.bench import borrow_rates, gates, ledger
from stock_advisor.bench.config import HOLDOUT_START
from stock_advisor.bench.signals import REGISTRY, Signal, _planted, _random, synthetic_table
from stock_advisor.bench_cli import main

HORIZON = "5d"
TODAY = datetime(2026, 12, 8).date()


@pytest.fixture(scope="module")
def table():
    return synthetic_table(n_symbols=30, start="2017-01-01", end="2026-06-30", seed=1)


@pytest.fixture
def led(tmp_path):
    path = tmp_path / "signals.csv"
    path.write_text(",".join(ledger.COLUMNS) + "\n", encoding="utf-8")
    return path


def plan(led, signal, variant="a", horizon=HORIZON, reason="a reason", **kw):
    return ledger.append_planned(signal.name, signal.family, variant, horizon, "watchlist", reason,
                                 path=led, transactions_path=led.parent / "no-transactions.csv", **kw)


def planted(strength=0.8, pairs=False, name="planted"):
    return Signal(name=name, family="synthetic", pairs=pairs,
                  variants={"a": _planted(strength, 1), "b": _planted(strength * 0.9, 2)})


def run(signal, led, table, tmp_path, variant="a", **kw):
    return gates.run_gates(signal, variant, HORIZON, table, led, tmp_path / "out", **kw)


# --- Gate 1 -------------------------------------------------------------------------------------

def test_gate1_refuses_signal_without_planned_row(table, led, tmp_path):
    result = run(planted(), led, table, tmp_path)
    assert result.stopped_at == 1
    assert [r.gate for r in result.rows] == [1]
    assert result.report_path.exists()
    assert "Stopped at gate 1" in result.report_path.read_text(encoding="utf-8")


def test_gate1_refuses_empty_reason(table, led, tmp_path):
    sig = planted()
    plan(led, sig, reason="")
    assert run(sig, led, table, tmp_path).stopped_at == 1


def test_gate1_row_with_other_variant_or_horizon_does_not_count(table, led, tmp_path):
    sig = planted()
    plan(led, sig, variant="b")
    plan(led, sig, horizon="1d")
    assert run(sig, led, table, tmp_path).stopped_at == 1


# --- Gate 2 -------------------------------------------------------------------------------------

def test_non_overlapping_periods_step_by_horizon(table):
    sig = planted()
    insample, _ = gates.split_holdout(table, HORIZON)
    panel = gates.non_overlapping(gates.make_panel(insample, sig.variants["a"](table, HORIZON), HORIZON), HORIZON)
    dates = pd.DatetimeIndex(panel.dates)
    sessions = pd.DatetimeIndex(sorted(insample["date"].unique()))
    positions = sessions.get_indexer(dates)
    assert (np.diff(positions) == 5).all()
    assert len(panel.dates) == len(sessions[::5])


def test_random_signal_fails_gate2_and_report_has_one_row_per_gate(table, led, tmp_path):
    sig = Signal(name="noise", family="synthetic", variants={"a": _random(7)})
    plan(led, sig)
    result = run(sig, led, table, tmp_path)
    assert result.stopped_at == 2
    assert [r.gate for r in result.rows] == [1, 2]
    text = result.report_path.read_text(encoding="utf-8")
    assert "| 2 |" in text and "| 3 |" not in text and "FAIL" in text
    row = ledger.read_rows(led)[0]
    assert row["status"] == "failed" and row["gate_reached"] == "2" and row["report_path"]


# --- Gate 3 -------------------------------------------------------------------------------------

def test_default_cost_is_the_dearer_broker_on_the_smallest_trade():
    for market in ("HK", "US"):
        price, shares = gates.DEFAULT_TRADE[market]
        dearest = max(fees.round_trip_pct(b, market, "stock", price, shares) for b in fees.BROKERS)
        assert gates.default_cost_pct(market, "buy") + gates.default_cost_pct(market, "sell") == pytest.approx(dearest)
    assert gates.DEFAULT_TRADE["HK"][0] * gates.DEFAULT_TRADE["HK"][1] == 10_000


def test_period_returns_buys_top_group_against_universe_minus_turnover_cost():
    # 10 stocks, 2 periods; scores pick the two best forward returns each period.
    fwd = np.array([[0.10, 0.08, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, -0.05, -0.05],
                    [0.10, 0.08, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, -0.05, -0.05]])
    score = np.array([np.arange(10, 0, -1.0), np.r_[np.arange(2, 0, -1.0), 0, 0, 0, 0, 0, 0, 0, 0]])
    score[1, 2] = 5  # period 2: stock 3 replaces stock 2 in the top group
    panel = gates.Panel(np.arange(2), np.array([f"s{i}" for i in range(10)]), np.array(["HK"] * 10), score, fwd)
    net = gates.period_returns(panel, 0.2)
    buy, sell = gates.default_cost_pct("HK", "buy"), gates.default_cost_pct("HK", "sell")
    expected0 = (0.10 + 0.08) / 2 - 0.008 - 2 * buy / 2 / 100  # whole group bought
    expected1 = (0.10 + 0.0) / 2 - 0.008 - (buy + sell) / 2 / 100  # one in, one out
    assert net[0] == pytest.approx(expected0) and net[1] == pytest.approx(expected1)


def test_event_signal_buys_only_the_stocks_it_scored():
    # 200 stocks; each period the signal scores 3 of them 1 and every other stock 0. The top
    # 10% would hold 20 names, 17 of them unscored; an event signal holds the 3 scored ones.
    rng = np.random.default_rng(3)
    n = 200
    fwd = rng.normal(0, 0.02, (3, n))
    score = np.zeros((3, n))
    score[0, [5, 6, 7]] = 1
    score[1, [6, 7, 8]] = 1
    score[2, [6, 7, 8]] = 1
    panel = gates.Panel(np.arange(3), np.array([f"s{i}" for i in range(n)]), np.array(["US"] * n), score, fwd)
    net = gates.period_returns(panel, 0.1, event=True)
    buy, sell = gates.default_cost_pct("US", "buy"), gates.default_cost_pct("US", "sell")
    assert net[0] == pytest.approx(fwd[0, [5, 6, 7]].mean() - fwd[0].mean() - 3 * buy / 3 / 100)
    assert net[1] == pytest.approx(fwd[1, [6, 7, 8]].mean() - fwd[1].mean() - (buy + sell) / 3 / 100)
    assert net[2] == pytest.approx(fwd[2, [6, 7, 8]].mean() - fwd[2].mean())
    # Without the flag the same scores fill the top 10% with 17 unscored names.
    assert gates.period_returns(panel, 0.1)[0] != pytest.approx(net[0])


def test_event_group_is_capped_at_the_top_fraction_and_keeps_the_highest_scores():
    fwd = np.array([np.linspace(0.1, -0.1, 20)])
    score = np.array([np.r_[np.arange(8, 0, -1.0), np.zeros(12)]])  # 8 stocks scored
    panel = gates.Panel(np.arange(1), np.array([f"s{i}" for i in range(20)]), np.array(["HK"] * 20), score, fwd)
    buy = gates.default_cost_pct("HK", "buy")
    net = gates.period_returns(panel, 0.2, event=True)  # cap: 4 names
    assert net[0] == pytest.approx(fwd[0, :4].mean() - fwd[0].mean() - buy / 100)


def test_event_held_then_empty_then_empty_charges_the_exit_once():
    fwd = np.full((3, 10), 0.01)
    fwd[:, 0] = 0.05
    score = np.zeros((3, 10))
    score[0, 0] = 1  # held in period 0, nothing scored afterwards
    panel = gates.Panel(np.arange(3), np.array([f"s{i}" for i in range(10)]), np.array(["HK"] * 10), score, fwd)
    buy, sell = gates.default_cost_pct("HK", "buy"), gates.default_cost_pct("HK", "sell")
    net = gates.period_returns(panel, 0.1, event=True)
    assert net[0] == pytest.approx(0.05 - fwd[0].mean() - buy / 100)
    assert net[1] == pytest.approx(-sell / 100)  # holds nothing; the exit is not free
    assert net[2] == 0.0  # empty after empty: exactly 0


def test_event_long_short_shorts_only_stocks_scored_below_zero():
    fwd = np.array([[0.1, 0.0, 0.0, 0.0, 0.0, -0.1]])
    score = np.array([[1.0, 0, 0, 0, 0, -1.0]])
    panel = gates.Panel(np.arange(1), np.array(list("abcdef")), np.array(["US"] * 6), score, fwd)
    buy, sell = gates.default_cost_pct("US", "buy"), gates.default_cost_pct("US", "sell")
    ls = gates.period_returns(panel, 0.5, long_short=True, event=True)  # cap 3, one name each side
    assert ls[0] == pytest.approx(0.2 - (buy + sell) / 100)
    score[0, 5] = 0.0  # nothing scored below 0: the short side holds nothing
    assert gates.period_returns(panel, 0.5, long_short=True, event=True)[0] == pytest.approx(0.1 - buy / 100)


def test_dense_signal_returns_are_unchanged_by_the_event_rule():
    # Numbers recorded with the code before round 4 Task 1.1 (noise_panel, seed 5).
    panel = noise_panel()
    loan = np.full(20, 0.05)
    for kw, total, seventh in [
        (dict(top_fraction=0.1), -1.1095450345337423, -0.008513696503772957),
        (dict(top_fraction=0.3, cost_multiplier=2.0), -1.9708438018520118, -0.042980152037306714),
        (dict(top_fraction=0.2, long_short=True, borrow=loan), -2.2910756197109965, -0.034593503433588954),
    ]:
        r = gates.period_returns(panel, **kw)
        assert float(np.nansum(r)) == pytest.approx(total, abs=1e-12)
        assert r[7] == pytest.approx(seventh, abs=1e-12)
        # No exit mark (round 6 Task 1.2) gives the same numbers.
        assert np.array_equal(gates.period_returns(panel, exit_mark=None, **kw), r, equal_nan=True)


# --- Banded holding (round 6 Task 1.2) -----------------------------------------------------------

def test_exit_mark_holds_a_slipping_stock_and_sells_one_in_the_bottom_half():
    # 20 stocks, top 10% = 2 names. Period 0 buys stocks 0 and 1. In period 1 stock 0 slips to
    # rank 5 (inside the top 30%) and stock 1 falls to rank 15 (bottom half); 2 and 3 lead.
    n = 20
    fwd = np.random.default_rng(4).normal(0, 0.03, (2, n))
    score = np.array([np.arange(n, 0, -1.0), np.arange(n, 0, -1.0)])
    score[1, [2, 3, 4, 5]] = [100, 99, 98, 97]
    score[1, 0], score[1, 1] = 96.5, -50  # rank 5 of 20, rank 20 of 20
    panel = gates.Panel(np.arange(2), np.array([f"s{i}" for i in range(n)]), np.array(["HK"] * n), score, fwd)
    buy, sell = gates.default_cost_pct("HK", "buy"), gates.default_cost_pct("HK", "sell")
    net = gates.period_returns(panel, 0.1, exit_mark=0.3)
    assert net[0] == pytest.approx(gates.period_returns(panel, 0.1)[0])
    held = [2, 3, 0]  # the new top 2 plus stock 0, still in the top 30%; stock 1 is sold
    assert net[1] == pytest.approx(fwd[1, held].mean() - fwd[1].mean() - (2 * buy / 3 + sell / 2) / 100)
    # With the exit at the top half, stock 0 stays too; with no exit mark it is sold.
    assert gates.period_returns(panel, 0.1, exit_mark=0.5)[1] == pytest.approx(net[1])
    plain = gates.period_returns(panel, 0.1)[1]
    assert plain == pytest.approx(fwd[1, [2, 3]].mean() - fwd[1].mean() - (buy + sell) / 100)


def test_exit_mark_cuts_turnover_on_a_noisy_score():
    rng = np.random.default_rng(11)
    base = rng.standard_normal(40)
    score = base + rng.standard_normal((80, 40))  # a fixed ranking under heavy noise
    panel = gates.Panel(np.arange(80), np.array([f"s{i}" for i in range(40)]), np.array(["US"] * 40),
                        score, rng.normal(0, 0.03, (80, 40)))
    _, plain, _ = gates.cost_facts(panel, 0.1, None)
    _, band30, _ = gates.cost_facts(panel, 0.1, None, exit_mark=0.3)
    _, band50, _ = gates.cost_facts(panel, 0.1, None, exit_mark=0.5)
    assert band50 < band30 < plain


def test_exit_mark_is_never_below_the_top_fraction():
    panel = noise_panel()
    plain = gates.period_returns(panel, 0.3)
    assert np.array_equal(gates.period_returns(panel, 0.3, exit_mark=0.1), plain, equal_nan=True)
    assert np.array_equal(gates.period_returns(panel, 0.3, exit_mark=0.3), plain, equal_nan=True)
    assert not np.array_equal(gates.period_returns(panel, 0.1, exit_mark=0.3), gates.period_returns(panel, 0.1),
                              equal_nan=True)


def test_gate3_names_the_exit_mark_of_a_banded_variant(table, led, tmp_path):
    sig = Signal(name="banded", family="synthetic", variants={"a": _planted(0.8, 1)}, exits={"a": 0.5})
    plan(led, sig)
    result = run(sig, led, table, tmp_path)
    row3 = next(r for r in result.rows if r.gate == 3)
    assert "exit when out of the top 50%" in row3.check


def test_purged_splits_do_not_overlap_and_purge_around_test_blocks():
    splits = gates.purged_splits(120)
    assert len(splits) == 15
    for train, test in splits:
        assert not set(train) & set(test)
        for t in test:
            assert t - 1 not in train or t - 1 in test  # the period before a test block is purged
            # the 1% embargo (2 periods) after a test block is purged too
            assert all(p not in train or p in test for p in (t + 1, t + 2)) or t + 1 in test
    # every period is held out in exactly C(5,1) = 5 splits
    counts = np.zeros(120)
    for _, test in splits:
        counts[test] += 1
    assert (counts == 5).all()


def test_gate3_deflates_by_ledger_tries_and_first_tradable_open(table, led, tmp_path):
    sig = planted(0.8)
    plan(led, sig)
    # Other signal and variant pairs already tried (two in one family): the deflation
    # benchmark rises with each pair, not each family.
    for fam, variant in (("price", "v"), ("price", "w"), ("insider", "v")):
        ledger.append_planned(f"{fam}_sig", fam, variant, "1d", "watchlist", "r", path=led,
                              transactions_path=led.parent / "none.csv")
    result = run(sig, led, table, tmp_path)
    row3 = next(r for r in result.rows if r.gate == 3)
    assert "4 tries (distinct signal and variant pairs)" in row3.check
    assert result.details["dsr"] <= 1.0 and result.stopped_at in (None, 4, 5)
    # Forward returns in the table run from the next open (first tradable price).
    one = table[table["symbol"] == table["symbol"].iloc[0]].reset_index(drop=True)
    assert one["fwd_5d"].iloc[0] == pytest.approx(one["open"].iloc[6] / one["open"].iloc[1] - 1)


def test_cost_facts_give_gross_return_turnover_and_break_even(monkeypatch):
    # 10 stocks; each period two names earn 5% and the rest 0, so the top 20% beats the
    # universe by 4% before costs. The group is bought whole in period 0 (half a round trip)
    # and swapped whole every period after (one round trip each).
    n_periods = 4
    fwd = np.zeros((n_periods, 10))
    score = np.zeros((n_periods, 10))
    for i in range(n_periods):
        pair = [0, 1] if i % 2 == 0 else [2, 3]
        fwd[i, pair] = 0.05
        score[i, pair] = 1.0
    panel = gates.Panel(np.arange(n_periods), np.array([f"s{i}" for i in range(10)]), np.array(["HK"] * 10),
                        score, fwd)
    gross, trips, even = gates.cost_facts(panel, 0.2, periods_per_year=50)
    assert gross == pytest.approx(0.04 * 50)
    assert trips == pytest.approx(3.5 / 4 * 50)
    assert even == pytest.approx(100 * 0.16 / 3.5)
    # At the break-even round trip (half on each side) the net mean is zero.
    monkeypatch.setattr(gates, "default_cost_pct", lambda market, side: even / 2)
    assert float(np.nansum(gates.period_returns(panel, 0.2))) == pytest.approx(0, abs=1e-12)
    # No edge before costs: no break-even cost.
    assert gates.cost_facts(gates.Panel(panel.dates, panel.symbols, panel.markets, score, np.zeros_like(fwd)),
                            0.2, periods_per_year=50)[2] is None


def test_gate3_reports_break_even_rows_without_a_mark(table, led, tmp_path):
    sig = planted(0.8, pairs=True)
    plan(led, sig)
    result = run(sig, led, table, tmp_path)
    rows3 = [r for r in result.rows if r.gate == 3]
    facts = rows3[-3:]
    assert ["before costs" in facts[0].check, "turnover" in facts[1].check, "break-even" in facts[2].check] == [True] * 3
    assert all(r.passed is None and r.mark == "none" for r in facts)
    assert facts[0].value.endswith("%/yr") and facts[1].value.endswith("round trips/yr")
    assert facts[2].value.endswith("% a round trip")
    assert all("all in-sample periods)" in r.check for r in facts)  # gate 3 uses purged periods
    text = result.report_path.read_text(encoding="utf-8")
    assert "break-even" in text


def test_deflation_lowers_the_pass_probability():
    rng = np.random.default_rng(0)
    r = rng.normal(0.002, 0.01, 400)
    one, _, _ = gates.deflated_sharpe(r, 1)
    many, _, _ = gates.deflated_sharpe(r, 50)
    assert many < one


def test_pairs_signal_reports_long_short_apart_with_borrow_interest(table, led, tmp_path):
    sig = planted(0.8, pairs=True)
    plan(led, sig)
    result = run(sig, led, table, tmp_path)
    rows3 = [r for r in result.rows if r.gate == 3]
    assert len(rows3) == 6  # buy-only, long-short, its upper bound, three cost facts
    assert "buy-only" in rows3[0].check and "long-short" in rows3[1].check
    assert "3.0%/yr assumed" in rows3[1].check and rows3[2].passed is None and "6.8%" in rows3[2].check
    assert "sharpe_long_short" in result.details
    assert fees.borrow_interest(10_000, 7, "HK") == pytest.approx(10_000 * 0.03 * 7 / 365)
    assert fees.borrow_interest(10_000, 7, "US") == pytest.approx(10_000 * 0.03 * 7 / 360)


def rate_store(tmp_path, rows):
    path = tmp_path / "rates.parquet"
    # The five columns of the store before round 18: an older file must still load.
    pd.DataFrame(rows, columns=["symbol", "rate", "shortable", "read_on", "source"]).to_parquet(path)
    return path


def long_short_row(result):
    return [r for r in result.rows if r.gate == 3][1]


def test_empty_rate_store_keeps_todays_long_short_numbers(table, led, tmp_path):
    # Recorded with the code before round 17 Task 1.2 (3% a year for every stock).
    sig = planted(0.8, pairs=True)
    plan(led, sig)
    result = run(sig, led, table, tmp_path, borrow_store=tmp_path / "none.parquet")
    assert result.details["sharpe_long_short"] == pytest.approx(2.4684120864460968, abs=1e-12)
    check = long_short_row(result).check
    assert "0 short positions at a fetched rate" in check and "3.0%/yr assumed" in check
    assert long_short_row(result).value.startswith("no stored rates; ")


def test_stored_rate_is_charged_on_that_stocks_short_leg(table, tmp_path):
    panel = gates.make_panel(table, pd.Series(0.0, index=table.index), HORIZON)
    first = str(panel.symbols[0])
    store = rate_store(tmp_path, [[first, 0.20, True, TODAY, borrow_rates.SOURCE]])
    loan, shortable, rates = gates.short_side(panel, HORIZON, store, TODAY)
    days, market = gates.holding_days(HORIZON), panel.markets[0]
    assert loan[0] == pytest.approx(gates.borrow_pct(market, days, 0.20))
    assert loan[1] == pytest.approx(gates.borrow_pct(panel.markets[1], days))
    assert shortable.all() and rates.fetched.sum() == 1


def test_report_names_the_oldest_and_newest_rate_dates(table, led, tmp_path):
    # Round 18 review: a market read as suspect keeps its older rows, so the line names both dates.
    sig = planted(0.8, pairs=True)
    plan(led, sig)
    symbols = sorted(table["symbol"].unique())
    old = date(2026, 11, 28)
    store = rate_store(tmp_path, [[symbols[0], 0.20, True, old, borrow_rates.SOURCE],
                                  [symbols[1], 0.20, True, TODAY, borrow_rates.SOURCE]])
    result = run(sig, led, table, tmp_path, borrow_store=store, now=datetime(2026, 12, 8, 18, 0))
    assert "rates read 2026-11-28 to 2026-12-08" in long_short_row(result).check
    assert long_short_row(result).value.startswith("rates of 2026-11-28 to 2026-12-08; ")

def test_stock_with_a_stored_rate_is_counted_and_dated_in_the_report(table, led, tmp_path):
    sig = planted(0.8, pairs=True)
    plan(led, sig)
    symbols = sorted(table["symbol"].unique())
    store = rate_store(tmp_path, [[s, 0.20, True, TODAY, borrow_rates.SOURCE] for s in symbols[:5]])
    result = run(sig, led, table, tmp_path, borrow_store=store, now=datetime(2026, 12, 8, 18, 0))
    check = long_short_row(result).check
    assert "0 short positions at a fetched rate" not in check and "rates read 2026-12-08" in check
    assert "today's rate is applied to the whole history" in check
    assert "today's list of stocks that may be sold short is applied to the whole history" in check
    assert long_short_row(result).value.startswith("rates of 2026-12-08; ")
    report = result.report_path.read_text(encoding="utf-8")
    assert "rates read 2026-12-08" in report and "today's list of stocks that may be sold short" in report
    kept = ledger.read_rows(led)[0]["result"]  # the text the ledger keeps for this test
    assert "deflated Sharpe, long-short: rates of 2026-12-08; " in kept
    assert result.details["sharpe_long_short"] < 2.4684120864460968  # 20% costs more than 3%


def test_stale_stored_rate_falls_back_and_counts_as_assumed(table, led, tmp_path):
    sig = planted(0.8, pairs=True)
    plan(led, sig)
    symbols = sorted(table["symbol"].unique())
    store = rate_store(tmp_path, [[s, 0.20, False, datetime(2026, 10, 1).date(), borrow_rates.SOURCE]
                                  for s in symbols])
    result = run(sig, led, table, tmp_path, borrow_store=store, now=datetime(2026, 12, 8, 18, 0))
    assert result.details["sharpe_long_short"] == pytest.approx(2.4684120864460968, abs=1e-12)
    assert "0 short positions at a fetched rate" in long_short_row(result).check


def test_stock_not_shortable_never_sits_in_the_short_group():
    fwd = np.array([[0.1, 0.0, 0.0, 0.0, -0.1]] * 2)
    score = np.array([[5.0, 4, 3, 2, 1]] * 2)
    panel = gates.Panel(np.arange(2), np.array(list("abcde")), np.array(["US"] * 5), score, fwd)
    shortable = np.array([True, True, True, True, False])
    _, _, bottom = gates._groups(score[0], np.arange(5), 0.2, False, shortable=shortable)
    assert bottom == {3}
    ls = gates.period_returns(panel, 0.2, long_short=True, shortable=shortable)
    buy, sell = gates.default_cost_pct("US", "buy"), gates.default_cost_pct("US", "sell")
    assert ls[0] == pytest.approx(0.1 - (buy + sell) / 100)  # short d (0.0), not e (-0.1)
    assert np.array_equal(gates.period_returns(panel, 0.2, long_short=True, shortable=np.ones(5, bool)),
                          gates.period_returns(panel, 0.2, long_short=True))


def test_a_stock_is_never_both_bought_and_shorted():
    # 10 stocks, top 30%, only the four best may be shorted: before the fix the short group
    # took stocks 1 and 2, which the top group also held.
    score = np.arange(10, 0, -1).astype(float)
    shortable = np.array([True] * 4 + [False] * 6)
    _, top, bottom = gates._groups(score, np.arange(10), 0.3, False, shortable=shortable)
    assert top == {0, 1, 2} and bottom == {3}
    _, top, bottom = gates._groups(score, np.arange(10), 0.3, False, exit_mark=0.5,
                                   held=frozenset({3}), shortable=shortable)
    assert top == {0, 1, 2, 3} and bottom == set()


def test_long_short_charges_both_legs_and_the_loan():
    fwd = np.array([[0.1, 0.0, 0.0, 0.0, -0.1]] * 2)
    score = np.array([[5.0, 4, 3, 2, 1]] * 2)
    panel = gates.Panel(np.arange(2), np.array(list("abcde")), np.array(["US"] * 5), score, fwd)
    loan = np.full(5, 0.05)  # percent per period
    ls = gates.period_returns(panel, 0.2, long_short=True, borrow=loan)
    buy, sell = gates.default_cost_pct("US", "buy"), gates.default_cost_pct("US", "sell")
    assert ls[0] == pytest.approx(0.2 - (buy + sell) / 100 - 0.0005)
    assert ls[1] == pytest.approx(0.2 - 0.0005)  # no turnover, loan still paid


# --- Gate 4 -------------------------------------------------------------------------------------

def test_gate4_checks_halves_markets_double_cost_and_pbo(table, led, tmp_path):
    sig = planted(0.8)
    plan(led, sig)
    result = run(sig, led, table, tmp_path)
    checks = [r.check for r in result.rows if r.gate == 4]
    assert any("first half" in c for c in checks) and any("second half" in c for c in checks)
    assert any("HK only" in c for c in checks) and any("US only" in c for c in checks)
    assert any("double the cost" in c for c in checks)
    assert any("overfitting probability across 2 variants" in c for c in checks)


def noise_panel(n_periods=60, n_symbols=20, seed=5):
    rng = np.random.default_rng(seed)
    markets = np.array(["HK", "US"] * (n_symbols // 2))
    return gates.Panel(np.arange(n_periods), np.array([f"s{i}" for i in range(n_symbols)]), markets,
                       rng.standard_normal((n_periods, n_symbols)), rng.normal(0, 0.03, (n_periods, n_symbols)))


def test_gate4_rows_use_purged_out_of_sample_series():
    # On noise the best top fraction changes from split to split, so the in-sample shortcut
    # (one fraction on every period) and the purged series give different numbers.
    panel = noise_panel()
    fit = gates.purged_portfolio(panel)
    assert len(set(fit.fractions)) > 1
    rows = {r.check: r.value for r in gates.robustness_rows(panel, fit)}

    def value(series):
        return f"{float(np.nanmean(series)) * 100:.3f}%/period"

    half = len(fit.oos) // 2
    assert rows["mean return, first half of the history (out-of-sample)"] == value(fit.oos[:half])
    assert rows["mean return, second half of the history (out-of-sample)"] == value(fit.oos[half:])
    differs = []  # does the old shortcut give another number? (it must for at least one row)
    for market in ("HK", "US"):
        part = gates.restrict(panel, panel.markets == market)
        expected = value(gates.purged_portfolio(part).oos)
        assert rows[f"mean return, {market} only (out-of-sample)"] == expected
        differs.append(expected != value(gates.period_returns(part, fit.fraction)))
    double = value(gates.purged_portfolio(panel, cost_multiplier=2.0).oos)
    assert rows["mean return at double the cost (out-of-sample)"] == double
    differs.append(double != value(gates.period_returns(panel, fit.fraction, cost_multiplier=2.0)))
    assert any(differs)


def test_gate4_fails_when_edge_is_below_double_cost(table, led, tmp_path):
    sig = planted(0.45)
    plan(led, sig)
    result = run(sig, led, table, tmp_path)
    assert result.stopped_at == 4
    failed = [r for r in result.rows if r.passed is False]
    assert failed and "double the cost" in failed[0].check


def test_one_variant_signal_gets_the_overfitting_check(table, led, tmp_path):
    sig = Signal(name="single", family="synthetic", variants={"a": _planted(0.8, 1)})
    plan(led, sig)
    result = run(sig, led, table, tmp_path)
    pbo = [r for r in result.rows if "overfitting" in r.check]
    assert len(pbo) == 1  # no old-check row with one variant
    assert pbo[0].check.startswith("overfitting probability across this variant and 3 noise variants")
    assert pbo[0].passed is True and float(pbo[0].value) <= 0.05


def test_old_overfitting_number_is_reported_without_a_mark(table, led, tmp_path):
    sig = planted(0.8)
    plan(led, sig)
    result = run(sig, led, table, tmp_path)
    new, old = [r for r in result.rows if "overfitting" in r.check]
    assert new.passed is not None and "noise variants" in new.check
    assert old.check == "overfitting probability across 2 variants (old check, no pass mark)"
    assert old.passed is None


def test_noise_panels_reorder_stock_columns_within_each_market():
    # One fixed reordering of the stocks per noise variant, inside each market: the signal's
    # trading pattern stays, its link to each stock's returns goes (round 6 Task 1.1).
    panel = noise_panel()
    panel.score[0, :3] = np.nan
    noise = gates.noise_panels(panel)
    assert len(noise) == gates.N_NOISE_VARIANTS
    def key(score, j):
        return tuple(np.nan_to_num(score[:, j], nan=-999.0))

    columns = {key(panel.score, j): j for j in range(panel.score.shape[1])}
    for p in noise:
        assert p.fwd is panel.fwd and np.array_equal(p.symbols, panel.symbols)
        order = [columns[key(p.score, j)] for j in range(p.score.shape[1])]
        assert sorted(order) == list(range(len(order)))  # each stock's whole column, moved
        assert all(panel.markets[i] == panel.markets[j] for j, i in enumerate(order))
        assert order != list(range(len(order)))
    again = gates.noise_panels(panel)  # fixed seeds
    assert all(np.array_equal(a.score, b.score, equal_nan=True) for a, b in zip(noise, again))


def test_noise_copies_keep_each_periods_stock_count_when_half_start_late():
    # Round 7 Task 1.4: a copy that hands an early stock's scores to a late-listed one loses
    # both in the early periods. Copies now permute only among stocks that start together.
    panel = noise_panel(n_periods=80, n_symbols=40)
    late = np.arange(40) % 4 >= 2  # half of each market, listed at period 30
    panel.score[:30, late] = np.nan
    panel.fwd[:30, late] = np.nan
    usable = ~(np.isnan(panel.score) | np.isnan(panel.fwd))  # what period_returns can use
    for p in gates.noise_panels(panel):
        counts = (~(np.isnan(p.score) | np.isnan(p.fwd))).sum(axis=1)
        assert np.all(np.abs(counts - usable.sum(axis=1)) <= 0.1 * usable.sum(axis=1))
        assert not np.array_equal(p.score, panel.score, equal_nan=True)


def test_noise_copy_blocks_hold_ten_stocks_and_never_leave_one_alone():
    # 21 stocks in one market, listed one period apart, sort into blocks of 10 and 11 (a last
    # block of 1 joins the block before it); a market with one stock keeps it.
    n = 22
    starts = np.r_[np.arange(21)[::-1], 0]  # column order is not listing order
    score = np.where(np.arange(30)[:, None] >= starts[None, :], 1.0, np.nan) * np.arange(1, n + 1)
    markets = np.array(["US"] * 21 + ["HK"])
    panel = gates.Panel(np.arange(30), np.array([f"s{i}" for i in range(n)]), markets, score,
                        np.zeros((30, n)))
    for p in gates.noise_panels(panel, n=20):
        moved_to = {int(np.nanmax(p.score[:, j])) - 1: j for j in range(n)}  # source -> column
        assert moved_to[21] == 21  # the lone HK stock
        first_ten = set(range(11, 21))  # the ten earliest listings
        assert {moved_to[i] for i in first_ten} == first_ten
        assert {moved_to[i] for i in range(11)} == set(range(11))


def slow_panel(seed, skill=0.0, n_periods=240, n_symbols=40):
    """Scores that change slowly (a random walk per stock); `skill` > 0 plants a drift that
    follows the score, so the signal knows something."""
    rng = np.random.default_rng(seed)
    score = np.cumsum(rng.standard_normal((n_periods, n_symbols)), axis=0)
    z = (score - score.mean(axis=1, keepdims=True)) / score.std(axis=1, keepdims=True)
    fwd = rng.normal(0, 0.03, (n_periods, n_symbols)) + skill * 0.03 * z
    markets = np.array(["HK", "US"] * (n_symbols // 2))
    return gates.Panel(np.arange(n_periods), np.array([f"s{i}" for i in range(n_symbols)]), markets, score, fwd)


def test_no_skill_slow_signal_fails_the_overfitting_check():
    # Round 5's noise redrew scores every period and lost to costs, so this passed 20 of 20.
    rows = [gates.noise_check(slow_panel(seed), 0.2) for seed in range(5)]
    assert sum(r.passed is True for r in rows) <= 1


def test_slow_signal_with_skill_passes_the_overfitting_check():
    rows = [gates.noise_check(slow_panel(seed, skill=0.3), 0.2) for seed in range(5)]
    assert all(r.passed is True for r in rows)


def test_overfitting_check_runs_on_the_rows_own_variant(table):
    # A row is judged on its own scores, never on a better sibling's (round 6 Task 1.1).
    sig = planted(0.8)
    insample, _ = gates.split_holdout(table, HORIZON)
    own = gates.non_overlapping(gates.make_panel(insample, _random(7)(insample, HORIZON), HORIZON), HORIZON)
    rows = gates._pbo_rows(sig, HORIZON, insample, 0.2, own)
    assert rows[0] == gates.noise_check(own, 0.2)
    assert rows[0].check.startswith("overfitting probability across this variant and 3 noise variants")
    assert rows[1].check == "overfitting probability across 2 variants (old check, no pass mark)"


def test_two_equally_good_variants_pass_against_noise(table, led, tmp_path):
    # Two equally good variants scored about 0.5 under the old check; the new check passes.
    sig = Signal(name="twins", family="synthetic",
                 variants={"a": _planted(0.8, 1), "b": _planted(0.8, 2)})
    plan(led, sig)
    result = run(sig, led, table, tmp_path)
    new = next(r for r in result.rows if "noise variants" in r.check)
    assert new.passed is True


# --- Gate 5 -------------------------------------------------------------------------------------

def test_holdout_split_leaks_nothing_either_way(table):
    insample, holdout = gates.split_holdout(table, HORIZON)
    start = pd.Timestamp(HOLDOUT_START)
    assert (pd.to_datetime(holdout["date"]) >= start).all()
    # The in-sample forward window (open at t+1 to open at t+6) ends before the hold-out.
    for symbol, group in table.groupby("symbol"):
        group = group.reset_index(drop=True)
        last = insample[insample["symbol"] == symbol]["date"].max()
        pos = group.index[group["date"] == last][0]
        assert group["date"].iloc[pos + 6] < start
        assert group["date"].iloc[pos + 7] >= start


def test_planted_signal_passes_all_gates_and_opens_holdout_once(table, led, tmp_path, caplog):
    sig = planted(0.9)
    row_id = plan(led, sig)
    result = run(sig, led, table, tmp_path)
    assert result.stopped_at is None, [(r.check, r.value) for r in result.rows]
    assert [r.gate for r in result.rows][-1] == 5
    row = ledger.read_rows(led)[0]
    assert row["status"] == "passed" and row["gate_reached"] == "5" and row["holdout_opened_at"]
    text = result.report_path.read_text(encoding="utf-8")
    assert "All five gates passed" in text and "flatters the past" in text

    # A second test of the same variant (new row, same variant text) may not open it again.
    second = plan(led, sig, new_variant=True)
    assert second != row_id
    result2 = run(sig, led, table, tmp_path, now=datetime(2026, 12, 7, 9, 0))
    assert result2.stopped_at == 5
    last = result2.rows[-1]
    assert last.passed is False and "already opened" in last.value
    assert "already opened" in caplog.text
    assert ledger.read_rows(led)[1]["holdout_opened_at"] == ""


def test_bench_proof_holds_at_the_real_ledgers_count_of_tries(table, led, tmp_path):
    # Round 10: the count is distinct signal and variant pairs (100 on 2026-12-07, not 15).
    n_real = ledger.count_tries()
    for i in range(n_real):
        ledger.append_planned(f"earlier{i}", "other", "a", "1d", "watchlist", "r", path=led,
                              transactions_path=led.parent / "none.csv")
    planted_sig, random_sig = REGISTRY["synthetic_planted"], REGISTRY["synthetic_random"]
    plan(led, planted_sig, variant="ic90")
    passed = run(planted_sig, led, table, tmp_path, variant="ic90")
    assert passed.stopped_at is None, [(r.check, r.value) for r in passed.rows]
    assert f"{n_real + 1} tries" in next(r for r in passed.rows if r.gate == 3).check
    plan(led, random_sig, variant="seed0")
    assert run(random_sig, led, table, tmp_path, variant="seed0").stopped_at == 2


def test_ledger_result_keeps_the_last_gate_whole_when_cut(table, led, tmp_path):
    # Round 8 review: a 500-character cut dropped L0245's gate 5 value from the ledger.
    sig = planted(0.9)
    plan(led, sig)
    result = run(sig, led, table, tmp_path)
    text = ledger.read_rows(led)[0]["result"]
    assert len(text) <= 500
    last = result.rows[-1]
    assert f"g5 {last.check.split(' (')[0]}: {last.value}" in text


def test_resumed_row_does_not_open_its_holdout_again(table, led, tmp_path):
    # A job stopped after gate 5 opened the hold-out; the resume sets the row back to planned.
    sig = planted(0.9)
    row_id = plan(led, sig)
    run(sig, led, table, tmp_path)
    first = ledger.read_rows(led)[0]["holdout_opened_at"]
    ledger.update_row(row_id, led, status="planned")
    again = run(sig, led, table, tmp_path, now=datetime(2026, 12, 7, 9, 0))
    assert again.stopped_at == 5 and "already opened" in again.rows[-1].value
    assert ledger.read_rows(led)[0]["holdout_opened_at"] == first


# --- CLI ------------------------------------------------------------------------------------------

def test_cli_dry_run_writes_report_and_stops_at_first_fail(tmp_path, capsys):
    code = main(["run", "--signal", "synthetic_random", "--dry-run", "--out", str(tmp_path)])
    out = capsys.readouterr().out
    assert code == 1 and "stopped at gate 2" in out
    report = next(tmp_path.glob("*-synthetic_random.md"))
    text = report.read_text(encoding="utf-8")
    assert text.count("\n| 1 |") == 1 and text.count("\n| 2 |") == 1 and "| 3 |" not in text
    assert "dry run" in text and "| Pass mark |" in text


def test_cli_plan_writes_ledger_row(tmp_path, capsys, monkeypatch):
    monkeypatch.setattr(ledger, "DATA_TRANSACTIONS_PATH", tmp_path / "none.csv")
    led = tmp_path / "signals.csv"
    led.write_text(",".join(ledger.COLUMNS) + "\n", encoding="utf-8")
    code = main(["plan", "--signal", "synthetic_planted", "--variant", "ic80", "--reason", "proof",
                 "--ledger", str(led)])
    assert code == 0 and ledger.read_rows(led)[0]["status"] == "planned"
    assert main(["plan", "--signal", "synthetic_planted", "--variant", "ic80", "--reason", "proof",
                 "--ledger", str(led)]) == 2


def test_cli_real_run_drops_index_rows_and_frees_row_on_error(tmp_path, capsys, monkeypatch):
    # The real table holds index rows (market OTHER), which have no fee table (Task 5.1 review).
    monkeypatch.setattr(ledger, "DATA_TRANSACTIONS_PATH", tmp_path / "none.csv")
    table = synthetic_table()
    index_rows = table[table["symbol"] == table["symbol"].iloc[0]].assign(symbol="^HSI", market="OTHER")
    path = tmp_path / "table.parquet"
    pd.concat([table, index_rows]).to_parquet(path)
    led = tmp_path / "signals.csv"
    led.write_text(",".join(ledger.COLUMNS) + "\n", encoding="utf-8")
    common = ["--signal", "synthetic_planted", "--variant", "ic80", "--horizon", "5d"]
    assert main(["plan", *common, "--reason", "proof", "--ledger", str(led)]) == 0
    args = ["run", *common, "--table", str(path), "--ledger", str(led), "--out", str(tmp_path),
            "--news-db", str(tmp_path / "no.db")]
    assert main(args) in (0, 1)
    assert "gate 3" in capsys.readouterr().out

    # A run that cannot proceed sets its row back to planned instead of leaving it running.
    assert main(["plan", *common[:2], "--variant", "ic70", "--horizon", "5d", "--reason", "proof",
                 "--ledger", str(led)]) == 0

    def boom(*a, **k):
        ledger.update_row(ledger.read_rows(led)[-1]["id"], led, status="running")
        raise gates.GateError("no data")

    monkeypatch.setattr("stock_advisor.bench_cli.run_gates", boom)
    assert main([*args[:4], "ic70", *args[5:]]) == 2
    assert ledger.read_rows(led)[-1]["status"] == "planned"


def test_registry_holds_the_synthetic_signals():
    synthetic = {n for n, s in REGISTRY.items() if s.family == "synthetic"}
    assert synthetic == {"synthetic_random", "synthetic_planted", "synthetic_planted_pairs"}
    assert REGISTRY["synthetic_planted_pairs"].pairs


# --- Broker, trade size and a fixed number of positions (round 8 Task 1.2) ----------------------

def test_variant_cost_is_that_brokers_round_trip_at_that_trade_size():
    us_per_hkd = 1_300 / 10_000  # the bench's US trade is US$1,300 for HK$10,000
    for size in (10_000, 3_333, 2_000):
        for market, price in (("HK", 50.0), ("US", 100.0)):
            shares = (size if market == "HK" else size * us_per_hkd) / price
            expected = fees.round_trip_pct("futu", market, "stock", price, shares)
            got = gates.cost_pct(market, "buy", ("futu", size)) + gates.cost_pct(market, "sell", ("futu", size))
            assert got == pytest.approx(expected)
    for side in ("buy", "sell"):
        assert gates.cost_pct("HK", side) == gates.default_cost_pct("HK", side)
    assert gates.cost_pct("HK", "buy", ("futu", 2_000)) > gates.cost_pct("HK", "buy", ("futu", 10_000))


def test_period_returns_charge_the_variants_cost():
    fwd = np.array([[0.10, 0.08, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, -0.05, -0.05]] * 2)
    score = np.array([np.arange(10, 0, -1.0), np.r_[np.arange(2, 0, -1.0), 0, 0, 0, 0, 0, 0, 0, 0]])
    score[1, 2] = 5
    panel = gates.Panel(np.arange(2), np.array([f"s{i}" for i in range(10)]), np.array(["HK"] * 10), score, fwd)
    cost = ("futu", 10_000)
    net = gates.period_returns(panel, 0.2, cost=cost)
    buy, sell = gates.cost_pct("HK", "buy", cost), gates.cost_pct("HK", "sell", cost)
    assert buy < gates.default_cost_pct("HK", "buy")
    assert net[0] == pytest.approx((0.10 + 0.08) / 2 - 0.008 - 2 * buy / 2 / 100)
    assert net[1] == pytest.approx((0.10 + 0.0) / 2 - 0.008 - (buy + sell) / 2 / 100)
    # Double the cost doubles the variant's own cost.
    assert gates.period_returns(panel, 0.2, cost_multiplier=2.0, cost=cost)[1] == pytest.approx(
        0.05 - 0.008 - (buy + sell) / 100)


def test_dense_signal_returns_are_unchanged_without_cost_or_positions():
    # The recorded numbers of test_dense_signal_returns_are_unchanged_by_the_event_rule.
    panel = noise_panel()
    r = gates.period_returns(panel, 0.1, cost=None, positions=None)
    assert float(np.nansum(r)) == pytest.approx(-1.1095450345337423, abs=1e-12)
    assert r[7] == pytest.approx(-0.008513696503772957, abs=1e-12)


def test_basket_of_three_keeps_top_half_and_refills_with_the_best_not_held():
    rng = np.random.default_rng(21)
    n, periods = 20, 60
    score = rng.standard_normal(n) + rng.standard_normal((periods, n))
    panel = gates.Panel(np.arange(periods), np.array([f"s{i:02d}" for i in range(n)]),
                        np.array(["HK"] * 10 + ["US"] * 10), score, rng.normal(0, 0.03, (periods, n)))
    held = gates.basket_holdings(panel, 3, exit_mark=0.5)
    assert all(len(h) == 3 for h in held)
    changed = 0
    for i in range(1, periods):
        rank = np.empty(n, int)
        rank[np.argsort(-score[i], kind="stable")] = np.arange(n)
        before, now = held[i - 1], held[i]
        assert {j for j in before if rank[j] < 10} <= now  # a holding in the top half stays
        assert not {j for j in before if rank[j] >= 10} & now  # one below it is sold
        new = now - before
        best_free = sorted((j for j in range(n) if j not in now - new), key=lambda j: rank[j])[:len(new)]
        assert new == set(best_free)  # each free slot takes the top-scored stock not held
        changed += bool(new)
    assert changed > 0


def test_basket_returns_weigh_each_slot_one_kth_and_charge_entries_and_exits():
    # 10 HK stocks, 3 slots, exit at the top half. Period 0 buys 0, 1, 2. In period 1 stock 2
    # falls to rank 9 (sold), stock 1 slips to rank 4 (kept) and stock 5 leads (bought).
    fwd = np.random.default_rng(3).normal(0, 0.03, (2, 10))
    score = np.array([np.arange(10, 0, -1.0), np.arange(10, 0, -1.0)])
    score[1, 5], score[1, 1], score[1, 2] = 20, 6.5, -1
    panel = gates.Panel(np.arange(2), np.array([f"s{i}" for i in range(10)]), np.array(["HK"] * 10), score, fwd)
    cost = ("futu", 3_333)
    buy, sell = gates.cost_pct("HK", "buy", cost), gates.cost_pct("HK", "sell", cost)
    assert gates.basket_holdings(panel, 3, exit_mark=0.5) == [frozenset({0, 1, 2}), frozenset({0, 1, 5})]
    net = gates.period_returns(panel, 0.1, exit_mark=0.5, cost=cost, positions=3)
    assert net[0] == pytest.approx(fwd[0, [0, 1, 2]].sum() / 3 - fwd[0].mean() - 3 * buy / 3 / 100)
    assert net[1] == pytest.approx(fwd[1, [0, 1, 5]].sum() / 3 - fwd[1].mean() - (buy + sell) / 3 / 100)
    # The top fraction does not apply to a basket.
    assert np.array_equal(net, gates.period_returns(panel, 0.3, exit_mark=0.5, cost=cost, positions=3))


def test_basket_ties_break_on_the_previous_score_then_the_symbol():
    n = 6
    score = np.array([[1.0, 2, 3, 4, 5, 6], [5.0, 5, 1, 1, 1, 1], [5.0, 5, 1, 1, 1, 1]])
    fwd = np.zeros((3, n))
    for symbols in (["a", "b", "c", "d", "e", "f"], ["b", "a", "c", "d", "e", "f"]):
        panel = gates.Panel(np.arange(3), np.array(symbols), np.array(["US"] * n), score, fwd)
        held = gates.basket_holdings(panel, 1)
        assert held[0] == frozenset({5})
        # Period 1: stocks 0 and 1 tie at 5; stock 1 scored higher in period 0 (2 > 1), whatever
        # the symbols.
        assert held[1] == frozenset({1})
        # Period 2: the scores and the previous scores tie; the symbol decides.
        assert held[2] == frozenset({0 if symbols[0] == "a" else 1})


def test_basket_break_even_matches_turnover_times_cost(monkeypatch):
    rng = np.random.default_rng(8)
    score = rng.standard_normal(12) + rng.standard_normal((40, 12))
    fwd = 0.01 * score + rng.normal(0, 0.01, (40, 12))
    panel = gates.Panel(np.arange(40), np.array([f"s{i}" for i in range(12)]), np.array(["HK"] * 12), score, fwd)
    gross, trips, even = gates.cost_facts(panel, 0.1, None, exit_mark=0.5, positions=3)
    assert even is not None
    monkeypatch.setattr(gates, "default_cost_pct", lambda market, side: even / 2)
    net = gates.period_returns(panel, 0.1, exit_mark=0.5, positions=3)
    assert float(np.nanmean(net)) == pytest.approx(0, abs=1e-12)


def test_gate3_runs_a_basket_variant_with_its_broker_and_size(table, led, tmp_path):
    sig = Signal(name="basket", family="synthetic", variants={"a": _planted(0.8, 1)}, exits={"a": 0.5},
                 costs={"a": ("futu", 2_000)}, positions={"a": 5})
    plan(led, sig)
    result = run(sig, led, table, tmp_path)
    row3 = next(r for r in result.rows if r.gate == 3)
    assert "5 positions" in row3.check and "futu at HK$2,000" in row3.check
    hk = gates.cost_pct("HK", "buy", ("futu", 2_000)) + gates.cost_pct("HK", "sell", ("futu", 2_000))
    assert f"HK {hk:.2f}%" in row3.check


def test_register_checks_costs_and_positions():
    from stock_advisor.bench.signals import register
    with pytest.raises(ValueError):
        register(Signal(name="bad1", family="x", variants={"a": _random(1)}, costs={"a": ("ib", 10_000)}))
    with pytest.raises(ValueError):
        register(Signal(name="bad2", family="x", variants={"a": _random(1)}, positions={"a": 0}))
    with pytest.raises(ValueError):
        register(Signal(name="bad3", family="x", variants={"a": _random(1)}, positions={"b": 3}))
