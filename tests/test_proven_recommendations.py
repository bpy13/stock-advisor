"""From a proven signal to a logged recommendation (round 19 and round 21, Task 1.1), on
synthetic data.

A made-up signal is registered with the bench and put in the proven set for each test only;
the real proven set stays empty.
"""
import sqlite3
from datetime import date, datetime, timezone

import pandas as pd
import pytest

from stock_advisor import proven, report
from stock_advisor import proven_recommendations as pr
from stock_advisor.bench import signals

SYMBOLS = list("ABCDEFGHIJ")  # ten stocks: a top 20% group holds two, the top half five
HK = set("ACEGI")  # the rest are US
DAY1 = datetime(2026, 12, 7, 23, tzinfo=timezone.utc)
DAY2 = datetime(2026, 12, 8, 23, tzinfo=timezone.utc)


def _rows(day: str, scores: dict[str, float]) -> list[dict]:
    return [{"date": pd.Timestamp(day), "symbol": s, "market": "HK" if s in HK else "US",
             "made_up": float(v)} for s, v in scores.items()]


def _table(*days: tuple[str, list[str]]) -> pd.DataFrame:
    """One row per stock per session; `order` lists the stocks from best to worst score."""
    return pd.DataFrame([r for day, order in days
                         for r in _rows(day, {s: -i for i, s in enumerate(order)})])


ORDER1 = SYMBOLS  # A and B lead
ORDER2 = list("CDEAFGHBIJ")  # A falls to 4th (inside the top half), B to 8th (outside)


def _entry(start=date(2026, 12, 7), horizon="1d", **rule) -> proven.ProvenEntry:
    rule = rule or {"top_fraction": 0.2, "exit_mark": 0.5}
    return proven.ProvenEntry(signal="made_up_signal", variant="v1", horizon=horizon,
                              ledger_id="L9999", start=start, broker="futu", trade_size=10_000,
                              **rule)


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


def _actions(results) -> dict[str, str]:
    return {a["symbol"]: a["action"] for r in results for a in r["actions"]}


def test_names_entering_the_top_group_give_one_buy_each_logged(proven_entry, tmp_path):
    db = tmp_path / "lr.db"
    result = pr.recommend(_table(("2026-12-07", ORDER1)), now=DAY1, db_path=db)
    assert _actions(result) == {"A": "BUY", "B": "BUY"}
    assert result[0]["status"] == "logged" and result[0]["session"] == "2026-12-07"
    assert all(a["signal"] == "made_up_signal" and a["ledger_id"] == "L9999"
               for a in result[0]["actions"])
    logged = _logged(db)
    assert [(s, a) for s, a, _, _ in logged] == [("A", "BUY"), ("B", "BUY")]
    for _, _, computed_at, first_tradable_at in logged:
        assert computed_at == "2026-12-07T23:00:00+00:00"
        assert first_tradable_at is not None and first_tradable_at > computed_at


def test_held_name_holds_and_a_name_below_the_exit_mark_sells(proven_entry, tmp_path):
    db = tmp_path / "lr.db"
    pr.recommend(_table(("2026-12-07", ORDER1)), now=DAY1, db_path=db)
    result = pr.recommend(_table(("2026-12-07", ORDER1), ("2026-12-08", ORDER2)), now=DAY2, db_path=db)
    assert _actions(result) == {"A": "HOLD", "B": "SELL", "C": "BUY", "D": "BUY"}
    buys_of_a = [row for row in _logged(db) if row[0] == "A" and row[1] == "BUY"]
    assert len(buys_of_a) == 1


def test_a_market_a_session_ahead_gives_no_sell_to_the_other_markets_holding(proven_entry, tmp_path):
    # (a) Hong Kong has 2026-12-08, the US still 2026-12-07: B (US) keeps its 12-07 score.
    db = tmp_path / "lr.db"
    day1 = _table(("2026-12-07", ORDER1))
    pr.recommend(day1, now=DAY1, db_path=db)
    hk_ahead = pd.concat([day1, day1[day1["market"] == "HK"].assign(date=pd.Timestamp("2026-12-08"))],
                         ignore_index=True)
    result = pr.recommend(hk_ahead, now=DAY2, db_path=db)
    assert result[0]["status"] == "logged"
    assert _actions(result) == {"A": "HOLD", "B": "HOLD"}


def test_two_runs_for_one_session_log_once_also_across_midnight_utc(proven_entry, tmp_path):
    # (d) The first run at 23:50 UTC, the second at 00:10 UTC the next day, same table.
    db = tmp_path / "lr.db"
    table = _table(("2026-12-07", ORDER1))
    pr.recommend(table, now=datetime(2026, 12, 7, 23, 50, tzinfo=timezone.utc), db_path=db)
    before = _logged(db)
    again = pr.recommend(table, now=datetime(2026, 12, 8, 0, 10, tzinfo=timezone.utc), db_path=db)
    assert _logged(db) == before
    assert again[0]["status"] == "already logged" and again[0]["actions"] == []


def _sessions(n: int) -> list[str]:
    return [d.date().isoformat() for d in pd.bdate_range("2026-11-02", periods=n)]


def test_a_5_session_basket_changes_only_every_fifth_session_from_its_start(proven_entry, tmp_path):
    # (e) Eleven sessions from the start date, the leader changing every session: the
    # basket changes on sessions 1, 6 and 11 only.
    days = _sessions(11)
    proven_entry(_entry(start=date.fromisoformat(days[0]), horizon="5d", positions=1))
    db = tmp_path / "lr.db"
    rows, statuses = [], []
    for i, day in enumerate(days):
        leader = SYMBOLS[i % len(SYMBOLS)]
        rows += _rows(day, {s: (10 if s == leader else 0) - SYMBOLS.index(s) * 0.01 for s in SYMBOLS})
        now = datetime.fromisoformat(day).replace(hour=23, tzinfo=timezone.utc)
        statuses.append(pr.recommend(pd.DataFrame(rows), now=now, db_path=db)[0]["status"])
    assert [i for i, s in enumerate(statuses) if s == "logged"] == [0, 5, 10]
    assert set(statuses) == {"logged", "off schedule"}
    assert [(s, a) for s, a, _, _ in _logged(db)] == [
        ("A", "BUY"), ("A", "SELL"), ("F", "BUY"), ("A", "BUY"), ("F", "SELL")]


def test_a_tie_goes_to_the_score_at_the_previous_change_then_the_symbol(proven_entry, tmp_path):
    days = _sessions(6)
    proven_entry(_entry(start=date.fromisoformat(days[0]), horizon="5d", positions=2))
    db = tmp_path / "lr.db"
    # Session 1: A and B lead; E scored above D. Session 6: D, E, F, G tie at the top;
    # E had the higher score at the previous change, and F beats G on the symbol.
    first = {"A": 9, "B": 8, "E": 5, "D": 4, "C": 0, "F": 0, "G": 0, "H": 0, "I": 0, "J": 0}
    rows = _rows(days[0], first)
    for day in days[1:]:
        rows += _rows(day, {s: (7 if s in "DEFG" else 0) for s in SYMBOLS})
    pr.recommend(pd.DataFrame(rows)[lambda t: t["date"] == days[0]], now=DAY1, db_path=db)
    result = pr.recommend(pd.DataFrame(rows), now=DAY2, db_path=db)
    assert _actions(result) == {"A": "SELL", "B": "SELL", "E": "BUY", "D": "BUY"}
    # With no score at the previous change to tell them apart, the symbol decides.
    tied = pd.DataFrame(_rows(days[0], {s: (7 if s in "FG" else 0) for s in SYMBOLS}))
    proven_entry(_entry(start=date.fromisoformat(days[0]), horizon="5d", positions=1))
    assert _actions(pr.recommend(tied, now=DAY1, db_path=tmp_path / "other.db")) == {"F": "BUY"}


def test_rows_logged_before_the_start_date_are_not_holdings(proven_entry, tmp_path):
    # (f) An older entry of the same signal bought A and B on 2026-12-01; it was removed and
    # added again from 2026-12-07. Its old holdings neither HOLD nor SELL.
    db = tmp_path / "lr.db"
    proven_entry(_entry(start=date(2026, 12, 1)))
    pr.recommend(_table(("2026-12-01", ORDER1)), now=datetime(2026, 12, 1, 23, tzinfo=timezone.utc),
                 db_path=db)
    proven_entry(_entry(start=date(2026, 12, 7)))
    result = pr.recommend(_table(("2026-12-01", ORDER1), ("2026-12-07", ORDER2)), now=DAY1, db_path=db)
    assert _actions(result) == {"C": "BUY", "D": "BUY"}


def test_a_session_before_the_start_date_logs_nothing(proven_entry, tmp_path):
    proven_entry(_entry(start=date(2026, 12, 8)))
    result = pr.recommend(_table(("2026-12-07", ORDER1)), now=DAY1, db_path=tmp_path / "lr.db")
    assert result[0]["status"] == "not started"
    assert not (tmp_path / "lr.db").exists()


def test_a_failure_part_way_logs_nothing_so_a_rerun_logs_the_whole_session(proven_entry, tmp_path,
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
        pr.recommend(table, now=DAY1, db_path=db)
    assert not db.exists() or _logged(db) == []
    monkeypatch.setattr(pr.live_record, "tradable_times", real)
    again = pr.recommend(table, now=DAY1, db_path=db)
    assert _actions(again) == {"A": "BUY", "B": "BUY"}
    assert [(s, a) for s, a, _, _ in _logged(db)] == [("A", "BUY"), ("B", "BUY")]


def test_two_entries_with_one_signal_raise_before_logging(proven_entry, tmp_path, monkeypatch):
    # The log is keyed by signal: two variants of one signal would read each other's holdings.
    twin = _entry(positions=2)
    monkeypatch.setattr(proven, "PROVEN", (_entry(), twin))
    with pytest.raises(ValueError, match="made_up_signal"):
        pr.recommend(_table(("2026-12-07", ORDER1)), now=DAY1, db_path=tmp_path / "lr.db")
    assert not (tmp_path / "lr.db").exists()


def test_basket_rule_keeps_a_holding_inside_the_exit_mark(proven_entry, tmp_path):
    proven_entry(_entry(positions=2, exit_mark=0.5))
    db = tmp_path / "lr.db"
    pr.recommend(_table(("2026-12-07", ORDER1)), now=DAY1, db_path=db)
    result = pr.recommend(_table(("2026-12-08", ORDER2)), now=DAY2, db_path=db)
    assert _actions(result) == {"A": "HOLD", "B": "SELL", "C": "BUY"}


def test_an_entry_the_bench_does_not_know_raises(proven_entry, tmp_path):
    proven_entry(proven.ProvenEntry(signal="no_such_signal", variant="v1", horizon="5d",
                                    ledger_id="L9998", start=date(2026, 12, 7), top_fraction=0.2))
    with pytest.raises(ValueError, match="no_such_signal"):
        pr.recommend(_table(("2026-12-07", ORDER1)), now=DAY1, db_path=tmp_path / "lr.db")
    assert not (tmp_path / "lr.db").exists()


def _refuse_table(monkeypatch):
    """Any load of the bench table fails the test."""
    def refuse(*a, **k):
        raise AssertionError("the bench table must not be loaded here")
    monkeypatch.setattr(pr, "_load_bench_table", refuse)
    monkeypatch.setattr(pr.pd, "read_parquet", refuse)
    monkeypatch.setattr(signals, "stock_table", refuse)


@pytest.fixture
def no_table(monkeypatch):
    _refuse_table(monkeypatch)


def test_section_with_the_empty_set_reads_none_yet_and_loads_nothing(no_table):
    assert proven.PROVEN == ()
    assert pr.section_lines() == [pr.SECTION_TITLE, pr.NONE_YET]
    assert report.format_proven_section() == f"{pr.SECTION_TITLE}\n{pr.NONE_YET}"
    assert pr.NONE_YET == ("No signal has passed the five gates yet; the labels below come from "
                           "unproven rules.")


def test_section_reads_the_log_and_never_loads_the_bench_table(proven_entry, tmp_path, monkeypatch):
    # (b) The nightly run logged the session; the section and the report only read that log.
    db = tmp_path / "lr.db"
    pr.recommend(_table(("2026-12-07", ORDER1)), now=DAY1, db_path=db)
    pr.recommend(_table(("2026-12-07", ORDER1), ("2026-12-08", ORDER2)), now=DAY2, db_path=db)
    _refuse_table(monkeypatch)
    lines = pr.section_lines(db_path=db)
    assert lines[0] == pr.SECTION_TITLE
    assert sorted(line.split(" (")[0] for line in lines[1:]) == ["BUY C", "BUY D", "HOLD A", "SELL B"]
    assert all("L9999" in line and "2026-12-08T23:00:00" in line for line in lines[1:])
    monkeypatch.setattr(pr.live_record, "DB_PATH", db)
    assert report.format_proven_section().split("\n") == lines


def test_section_before_the_first_nightly_run_says_so(proven_entry, tmp_path):
    assert pr.section_lines(db_path=tmp_path / "lr.db") == [
        pr.SECTION_TITLE, "made_up_signal v1: no recommendation logged yet."]


def test_a_failed_import_of_the_section_shows_one_line(monkeypatch):
    # (g) The report's other parts print; test_honest_labels checks the CLI prints its table.
    monkeypatch.setitem(__import__("sys").modules, "stock_advisor.proven_recommendations", None)
    text = report.format_proven_section()
    assert "\n" not in text and text.startswith("Proven signals: error ModuleNotFoundError")


# --- The nightly step (c) ---------------------------------------------------------------------

def test_nightly_with_the_empty_set_is_one_check_and_one_line(no_table, tmp_path):
    assert pr.nightly_lines(db_path=tmp_path / "lr.db") == [
        "proven recommendations: the proven set is empty; nothing computed"]
    assert not (tmp_path / "lr.db").exists()


def test_nightly_computes_once_and_logs(proven_entry, tmp_path):
    loads = []

    def load():
        loads.append(1)
        return _table(("2026-12-07", ORDER1))
    lines = pr.nightly_lines(load_table=load, latest_stored=lambda t: {"HK": pd.Timestamp("2026-12-07"),
                                                                        "US": pd.Timestamp("2026-12-07")},
                             now=DAY1, db_path=tmp_path / "lr.db")
    assert loads == [1]
    assert lines == ["proven recommendations: made_up_signal session 2026-12-07: logged "
                     "(2 BUY, 0 HOLD, 0 SELL)"]


def test_nightly_refuses_a_table_older_than_the_store_with_one_line(proven_entry, tmp_path):
    lines = pr.nightly_lines(load_table=lambda: _table(("2026-12-07", ORDER1)),
                             latest_stored=lambda t: {"HK": pd.Timestamp("2026-12-08"),
                                                      "US": pd.Timestamp("2026-12-07")},
                             now=DAY2, db_path=tmp_path / "lr.db")
    assert len(lines) == 1
    assert lines[0].startswith("proven recommendations: SKIPPED") and "HK table 2026-12-07 < store 2026-12-08" in lines[0]
    assert not (tmp_path / "lr.db").exists()


def test_a_market_catching_up_on_a_change_session_does_not_change_the_basket_twice(proven_entry, tmp_path):
    # Night 1: Hong Kong has 12-08, the US still 12-07 (the usual state at 22:00); the basket
    # changes. Night 2: a Hong Kong holiday, the US adds 12-08. No new pooled session, so the
    # change already made on 12-08 must not be made again.
    db = tmp_path / "lr.db"
    day1 = _table(("2026-12-07", ORDER1))
    night1 = pd.concat([day1, _table(("2026-12-08", ORDER2)).query("market == 'HK'")], ignore_index=True)
    assert pr.recommend(night1, now=DAY1, db_path=db)[0]["status"] == "logged"
    before = _logged(db)
    night2 = pd.concat([day1, _table(("2026-12-08", ORDER2))], ignore_index=True)
    again = pr.recommend(night2, now=DAY2, db_path=db)
    assert again[0]["status"] == "already logged" and again[0]["actions"] == []
    assert _logged(db) == before
