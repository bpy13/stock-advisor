import csv

import pytest

from stock_advisor.bench import ledger
from stock_advisor.bench.config import HOLDOUT_START
from stock_advisor.bench.ledger import COLUMNS, LedgerError


@pytest.fixture
def paths(tmp_path):
    led = tmp_path / "signals.csv"
    led.write_text(",".join(COLUMNS) + "\n", encoding="utf-8")
    tx = tmp_path / "transaction.csv"
    tx.write_text(
        "#date,name,ticker,currency,price,quantity\n"
        "01-02-2024,Acme,ZZZQ,USD,10,5\n"
        "01-02-2024,Tencent,00700,HKD,300,100\n",
        encoding="utf-8",
    )
    return led, tx


def add(paths, **kw):
    led, tx = paths
    args = dict(signal="mom", family="price", variant="v1", horizon="1d", universe="watchlist")
    args.update(kw)
    return ledger.append_planned(path=led, transactions_path=tx, **args)


def test_holdout_constant():
    assert HOLDOUT_START == "2024-12-01"


def test_planned_then_result_leaves_other_rows(paths):
    led, _ = paths
    first = add(paths)
    second = add(paths, signal="rev")
    before = ledger.read_rows(led)[1]
    ledger.update_row(first, path=led, status="failed", gate_reached="2", result="t=1.2")
    rows = ledger.read_rows(led)
    assert rows[0]["status"] == "failed" and rows[0]["result"] == "t=1.2"
    assert rows[1] == before and rows[1]["id"] == second and rows[1]["status"] == "planned"


def test_duplicate_planned_refused_unless_new_variant(paths):
    add(paths)
    with pytest.raises(LedgerError):
        add(paths)
    add(paths, new_variant=True)
    assert len(ledger.read_rows(paths[0])) == 2


def test_counts(paths):
    add(paths, signal="mom", family="price", variant="a")
    add(paths, signal="mom", family="price", variant="b")
    add(paths, signal="mom", family="price", variant="c")
    add(paths, signal="rev", family="price", variant="a")
    add(paths, signal="news", family="event", variant="a")
    add(paths, signal="mom", family="price", variant="a", horizon="5d")  # same pair, other horizon
    led = paths[0]
    ledger.update_row(ledger.append_planned("skip", "price", "a", "5d", "watchlist", path=led,
                                            transactions_path=paths[1]), led, status="skipped")
    # Tries are distinct (signal, variant) pairs, whatever the horizon; skipped rows never ran.
    assert ledger.count_tries(path=led) == 5
    assert ledger.count_families(path=led) == 2
    assert ledger.count_families("price", path=led) == 2
    assert ledger.count_variants("mom", path=paths[0]) == 3
    assert ledger.count_variants("rev", path=paths[0]) == 1


def test_skipped_rows_leave_tries_and_families(paths):
    led = paths[0]
    add(paths, signal="mom", family="price", variant="a")
    # A skipped row of a pair that also ran counts once; a skipped-only family counts never.
    for signal, family in (("mom", "price"), ("ins", "insider")):
        row = ledger.append_planned(signal, family, "a", "5d", "watchlist", path=led,
                                    transactions_path=paths[1])
        ledger.update_row(row, led, status="skipped")
    assert ledger.count_tries(path=led) == 1
    assert ledger.count_families(path=led) == 1

def test_universe_naming_holding_refused(paths):
    for universe in ("watchlist, ZZZQ", "0700.HK", "00700"):
        with pytest.raises(LedgerError):
            add(paths, universe=universe)
    assert ledger.read_rows(paths[0]) == []


def test_header_only_file_has_columns():
    with open(ledger.LEDGER_PATH, encoding="utf-8", newline="") as handle:
        assert next(csv.reader(handle)) == COLUMNS


def test_reopen_skipped_keeps_the_id_and_refuses_a_run_row(paths):
    led, _ = paths
    skipped, failed = add(paths), add(paths, signal="rev")
    ledger.update_row(skipped, path=led, status="skipped", result="no time-series test")
    ledger.update_row(failed, path=led, status="failed", gate_reached="2", result="t=1.2")
    ledger.reopen_skipped(skipped, "first run in round 2", path=led)
    row = ledger.read_rows(led)[0]
    assert row["id"] == skipped and row["status"] == "planned"
    assert row["result"].startswith("skipped before: no time-series test; ")
    assert row["result"].endswith(": first run in round 2")
    with pytest.raises(LedgerError):
        ledger.reopen_skipped(failed, "again", path=led)
    with pytest.raises(LedgerError):
        ledger.reopen_skipped("L9999", "missing", path=led)
