"""From a proven signal to a logged recommendation (round 19, Task 1.1), on synthetic data.

A made-up signal is registered with the bench and put in the proven set for each test only;
the real proven set stays empty.
"""
import sqlite3
from datetime import datetime, timezone

import pandas as pd
import pytest

from stock_advisor import proven
from stock_advisor import proven_recommendations as pr
from stock_advisor.bench import signals

SYMBOLS = list("ABCDEFGHIJ")  # ten stocks: a top 20% group holds two, the top half five
DAY1 = datetime(2026, 12, 7, 10, tzinfo=timezone.utc)
DAY2 = datetime(2026, 12, 8, 10, tzinfo=timezone.utc)


def _table(*days: tuple[str, list[str]]) -> pd.DataFrame:
    """One row per stock per session; `order` lists the stocks from best to worst score."""
    rows = []
    for date, order in days:
        for i, symbol in enumerate(order):
            rows.append({"date": pd.Timestamp(date), "symbol": symbol,
                         "market": "HK" if symbol in "ACEGI" else "US", "made_up": float(-i)})
    return pd.DataFrame(rows)


ORDER1 = SYMBOLS  # A and B lead
ORDER2 = list("CDEAFGHBIJ")  # A falls to 4th (inside the top half), B to 8th (outside)


def _entry(**rule) -> proven.ProvenEntry:
    rule = rule or {"top_fraction": 0.2, "exit_mark": 0.5}
    return proven.ProvenEntry(signal="made_up_signal", variant="v1", horizon="5d",
                              ledger_id="L9999", broker="futu", trade_size=10_000, **rule)


@pytest.fixture
def proven_entry(monkeypatch):
    """Registers the made-up signal and makes it the one proven entry; returns a setter."""
    monkeypatch.setitem(signals.REGISTRY, "made_up_signal", signals.Signal(
        name="made_up_signal", family="test", variants={"v1": lambda t, h: t["made_up"]}))

    def use(entry: proven.ProvenEntry):
        monkeypatch.setattr(proven, "PROVEN", (entry,))
        monkeypatch.setattr(proven, "PROVEN_SIGNALS", frozenset({entry.signal}))
    use(_entry())
    return use


def _logged(db) -> list[tuple]:
    with sqlite3.connect(db) as conn:
        return conn.execute("SELECT symbol, action, computed_at, first_tradable_at "
                            "FROM recommendations ORDER BY computed_at, symbol").fetchall()


def _actions(result) -> dict[str, str]:
    return {a["symbol"]: a["action"] for a in result}


def test_names_entering_the_top_group_give_one_buy_each_logged(proven_entry, tmp_path):
    db = tmp_path / "lr.db"
    result = pr.recommend(DAY1.date(), _table(("2026-12-07", ORDER1)), now=DAY1, db_path=db)
    assert _actions(result) == {"A": "BUY", "B": "BUY"}
    assert all(a["signal"] == "made_up_signal" and a["ledger_id"] == "L9999" for a in result)
    logged = _logged(db)
    assert [(s, a) for s, a, _, _ in logged] == [("A", "BUY"), ("B", "BUY")]
    for _, _, computed_at, first_tradable_at in logged:
        assert computed_at == "2026-12-07T10:00:00+00:00"
        assert first_tradable_at is not None and first_tradable_at > computed_at


def test_held_name_holds_and_a_name_below_the_exit_mark_sells(proven_entry, tmp_path):
    db = tmp_path / "lr.db"
    pr.recommend(DAY1.date(), _table(("2026-12-07", ORDER1)), now=DAY1, db_path=db)
    result = pr.recommend(DAY2.date(), _table(("2026-12-07", ORDER1), ("2026-12-08", ORDER2)),
                          now=DAY2, db_path=db)
    assert _actions(result) == {"A": "HOLD", "B": "SELL", "C": "BUY", "D": "BUY"}
    buys_of_a = [row for row in _logged(db) if row[0] == "A" and row[1] == "BUY"]
    assert len(buys_of_a) == 1


def test_a_second_run_on_the_same_day_writes_nothing_new(proven_entry, tmp_path):
    db = tmp_path / "lr.db"
    table = _table(("2026-12-07", ORDER1))
    first = pr.recommend(DAY1.date(), table, now=DAY1, db_path=db)
    before = _logged(db)
    later = DAY1.replace(hour=12)
    again = pr.recommend(DAY1.date(), table, now=later, db_path=db)
    assert _logged(db) == before
    assert _actions(again) == _actions(first)


def test_a_failure_part_way_logs_nothing_so_a_rerun_logs_the_whole_day(proven_entry, tmp_path,
                                                                         monkeypatch):
    db = tmp_path / "lr.db"
    table = _table(("2026-12-07", ORDER1))
    real = pr.live_record.tradable_times
    calls = []

    def fail_on_second(market, at):  # the second row of the run fails before any write
        calls.append(market)
        if len(calls) == 2:
            raise RuntimeError("calendar unavailable")
        return real(market, at)
    monkeypatch.setattr(pr.live_record, "tradable_times", fail_on_second)
    with pytest.raises(RuntimeError):
        pr.recommend(DAY1.date(), table, now=DAY1, db_path=db)
    assert not db.exists() or _logged(db) == []
    monkeypatch.setattr(pr.live_record, "tradable_times", real)
    again = pr.recommend(DAY1.date(), table, now=DAY1, db_path=db)
    assert _actions(again) == {"A": "BUY", "B": "BUY"}
    assert [(s, a) for s, a, _, _ in _logged(db)] == [("A", "BUY"), ("B", "BUY")]


def test_two_entries_with_one_signal_raise_before_logging(proven_entry, tmp_path, monkeypatch):
    # The log is keyed by signal: two variants of one signal would read each other's holdings.
    twin = _entry(positions=2)
    monkeypatch.setattr(proven, "PROVEN", (_entry(), twin))
    with pytest.raises(ValueError, match="made_up_signal"):
        pr.recommend(DAY1.date(), _table(("2026-12-07", ORDER1)), now=DAY1, db_path=tmp_path / "lr.db")
    assert not (tmp_path / "lr.db").exists()


def test_basket_rule_keeps_a_holding_inside_the_exit_mark(proven_entry, tmp_path):
    proven_entry(_entry(positions=2, exit_mark=0.5))
    db = tmp_path / "lr.db"
    pr.recommend(DAY1.date(), _table(("2026-12-07", ORDER1)), now=DAY1, db_path=db)
    result = pr.recommend(DAY2.date(), _table(("2026-12-08", ORDER2)), now=DAY2, db_path=db)
    assert _actions(result) == {"A": "HOLD", "B": "SELL", "C": "BUY"}


def test_an_entry_the_bench_does_not_know_raises(proven_entry, tmp_path):
    proven_entry(proven.ProvenEntry(signal="no_such_signal", variant="v1", horizon="5d",
                                    ledger_id="L9998", top_fraction=0.2))
    with pytest.raises(ValueError, match="no_such_signal"):
        pr.recommend(DAY1.date(), _table(("2026-12-07", ORDER1)), now=DAY1, db_path=tmp_path / "lr.db")
    assert not (tmp_path / "lr.db").exists()


def test_section_with_the_empty_set_reads_none_yet_and_loads_nothing():
    def no_table():
        raise AssertionError("the empty set must not load the bench table")

    assert proven.PROVEN == ()
    assert pr.section_lines(load_table=no_table) == [pr.SECTION_TITLE, pr.NONE_YET]
    assert pr.NONE_YET == ("No signal has passed the five gates yet; the labels below come from "
                           "unproven rules.")


def test_section_with_an_entry_lists_todays_actions(proven_entry, tmp_path):
    lines = pr.section_lines(load_table=lambda: _table(("2026-12-07", ORDER1)), now=DAY1,
                             db_path=tmp_path / "lr.db")
    assert lines[0] == pr.SECTION_TITLE
    assert any(line.startswith("BUY A") and "L9999" in line for line in lines[1:])
