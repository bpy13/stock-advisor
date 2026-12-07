"""The removed-names probe's parsing, picking and counting, on fake adapter answers (no network)."""
import importlib.util
from pathlib import Path

import pandas as pd

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "probe_removed_names.py"
spec = importlib.util.spec_from_file_location("probe_removed_names", SCRIPT)
probe = importlib.util.module_from_spec(spec)
spec.loader.exec_module(probe)

PAGE = """<table class="wikitable"><tr><th>Effective Date</th><th>Added</th><th>Removed</th>
<th>Reason</th><th>Refs</th></tr><tr><th>Ticker</th><th>Security</th><th>Ticker</th>
<th>Security</th></tr>
<tr><td>March 18, 2019</td><td>AAA</td><td>Aaa Inc</td><td>OLD</td><td>Old Co</td>
<td>Acquired</td><td>[1]</td></tr>
<tr><td>June 1, 2017</td><td>BBB</td><td>Bbb Inc</td><td></td><td></td><td>Added only</td><td>[2]</td></tr>
<tr><td>not a date</td><td>CCC</td><td>C</td><td>XX</td><td>X</td><td>?</td><td>[3]</td></tr>
<tr><td>November 1, 2016</td><td>ARNC</td><td>Arconic</td><td>AA</td><td>Alcoa</td><td>Split</td></tr>
</table>"""


def _bars(start, end):
    idx = pd.bdate_range(start, end)
    return pd.DataFrame({"close": 1.0}, index=idx)


def test_parse_keeps_removals_with_dates_only():
    rows = probe.parse_removals(PAGE)
    assert [(r["removed"], r["ticker"]) for r in rows] == [("2019-03-18", "OLD"), ("2016-11-01", "AA")]
    assert rows[1]["reason"] == "Split"


def test_pick_is_fixed_by_seed_and_capped_per_period():
    removals = [{"removed": f"{y}-06-0{d}", "ticker": f"T{y}{d}", "name": "", "reason": ""}
                for y in range(2014, 2026) for d in range(1, 6)]
    first, again = probe.pick(removals), probe.pick(removals)
    assert first == again
    assert [r["period"] for r in first].count("2016-2018") == 10
    assert len(first) == 30
    assert all(2016 <= int(r["removed"][:4]) <= 2024 for r in first)


def test_describe_reaches_removal_within_ten_sessions():
    near = probe.describe(_bars("2016-01-04", "2019-03-08"), "2019-03-18")  # 6 sessions before
    far = probe.describe(_bars("2016-01-04", "2019-01-02"), "2019-03-18")
    late_start = probe.describe(_bars("2020-01-02", "2024-01-02"), "2019-03-18")  # a reused ticker
    still = probe.describe(_bars("2016-01-04", "2026-12-04"), "2019-03-18")
    assert near["to_removal"] and near["served"] and near["last"] == "2019-03-08"
    assert far["served"] and not far["to_removal"]
    assert late_start["served"] and not late_start["to_removal"]
    assert still["to_removal"]
    assert probe.describe(None, "2019-03-18", "HTTPError 403") == {
        "served": False, "first": "", "last": "", "to_removal": False, "error": "HTTPError 403"}


def test_counts_by_period_on_fake_adapter_answers():
    names = [{"period": "2016-2018", "removed": "2017-03-01", "ticker": "A", "name": "", "reason": ""},
             {"period": "2016-2018", "removed": "2017-03-01", "ticker": "B", "name": "", "reason": ""},
             {"period": "2022-2024", "removed": "2023-05-01", "ticker": "C", "name": "", "reason": ""}]
    alpaca = {"A": _bars("2016-01-04", "2017-02-28"), "B": pd.DataFrame(), "C": _bars("2016-01-04", "2022-01-03")}
    yahoo = {"A": None, "B": None, "C": _bars("2016-01-04", "2026-12-04")}
    rows = probe.probe(names, alpaca_ask=lambda t: (alpaca[t], ""),
                       yahoo_ask=lambda t: (yahoo[t], "" if yahoo[t] is not None else "HTTPError 404"))
    summary = {s["period"]: s for s in probe.summarise(rows)}
    assert summary["2016-2018"] == {"period": "2016-2018", "asked": 2, "alpaca": 1, "yahoo": 0,
                                    "alpaca_to_removal": 1, "yahoo_to_removal": 0,
                                    "either_to_removal": 1}
    assert summary["2022-2024"]["alpaca"] == 1 and summary["2022-2024"]["alpaca_to_removal"] == 0
    assert summary["all"]["either_to_removal"] == 2 and summary["all"]["asked"] == 3
    assert "| 2016-2018 | 2 | 1 | 0 | 1 | 0 | 1 |" in probe.markdown(rows, probe.summarise(rows))
