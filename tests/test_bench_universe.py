"""Universe bars: the download resumes, and the guard keeps a ticker's bars to its membership."""

from datetime import date

import pandas as pd
import requests

from stock_advisor import calendars
from stock_advisor.bench import universe as uv

SESSIONS = calendars.sessions("US", "2016-01-04", "2019-12-31")


def bars_on(days) -> pd.DataFrame:
    days = pd.DatetimeIndex(days)
    return pd.DataFrame({c: 1.0 for c in uv.OHLCV}, index=days)


def spells(*rows) -> pd.DataFrame:
    return pd.DataFrame(rows, columns=["symbol", "member_from", "member_until"])


def test_clean_symbol_kept_whole():
    sp = spells(("AAA", "2016-01-04", ""))
    kept, rows = uv.guard(sp, {"AAA": bars_on(SESSIONS)}, SESSIONS)
    row = rows.iloc[0]
    assert not row["suspect"] and row["reason"] == ""
    assert row["kept"] == len(SESSIONS) == len(kept)
    assert set(kept["symbol"]) == {"AAA"}


def test_reused_ticker_marked_suspect():
    # A member from 2016 whose ticker serves bars only from 2018: another company's bars.
    sp = spells(("OLD", "2016-01-04", "2017-03-20"))
    kept, rows = uv.guard(sp, {"OLD": bars_on(SESSIONS[SESSIONS >= "2018-01-02"])}, SESSIONS)
    assert rows.iloc[0]["suspect"] and rows.iloc[0]["reason"] == "late first bar"
    assert kept.empty


def test_gap_inside_a_spell_marked_suspect():
    # A re-listing: 40 sessions without bars in the middle of the membership.
    days = SESSIONS.delete(slice(300, 340))
    _, rows = uv.guard(spells(("GAP", "2016-01-04", "")), {"GAP": bars_on(days)}, SESSIONS)
    assert rows.iloc[0]["reason"] == "gap of 40 sessions"
    # A short gap stays clean.
    _, rows = uv.guard(spells(("GAP", "2016-01-04", "")),
                       {"GAP": bars_on(SESSIONS.delete(slice(300, 320)))}, SESSIONS)
    assert not rows.iloc[0]["suspect"]


def test_no_bars_marked_suspect():
    _, rows = uv.guard(spells(("NONE", "2016-01-04", "2018-01-02")), {}, SESSIONS)
    assert rows.iloc[0]["reason"] == "no bars"


def test_removed_symbol_cut_260_sessions_after_removal():
    removal = SESSIONS[500]
    sp = spells(("GONE", "2016-01-04", str(removal.date())))
    kept, rows = uv.guard(sp, {"GONE": bars_on(SESSIONS)}, SESSIONS)
    assert not rows.iloc[0]["suspect"]
    assert kept["date"].max() == SESSIONS[500 + 259]  # 260 sessions from the first day out
    assert len(kept) == 500 + 260


def test_later_spell_keeps_30_sessions_before_it():
    sp = spells(("LATE", str(SESSIONS[600].date()), ""))
    kept, rows = uv.guard(sp, {"LATE": bars_on(SESSIONS)}, SESSIONS)
    assert not rows.iloc[0]["suspect"]
    assert kept["date"].min() == SESSIONS[570]


def test_zero_volume_bars_after_delisting_are_dropped():
    # The stock stopped trading at session 490; the source serves flat bars with volume 0 after.
    bars = bars_on(SESSIONS)
    bars.iloc[490:, bars.columns.get_loc("volume")] = 0.0
    sp = spells(("DEAD", "2016-01-04", str(SESSIONS[495].date())))
    kept, rows = uv.guard(sp, {"DEAD": bars}, SESSIONS)
    assert not rows.iloc[0]["suspect"]
    assert kept["date"].max() == SESSIONS[489]
    assert (kept["volume"] > 0).all()


def test_lost_share_by_year():
    sp = spells(("AAA", "2016-01-04", ""), ("OLD", "2016-01-04", "2017-01-03"))
    _, rows = uv.guard(sp, {"AAA": bars_on(SESSIONS)}, SESSIONS)
    lost = uv.lost_by_year(sp, rows, SESSIONS).set_index("year")
    assert lost.loc[2016, "share_lost"] == 0.5
    assert lost.loc[2017, "lost"] == 0 and lost.loc[2017, "member_sessions"] > 0


def _rate_limit() -> requests.HTTPError:
    resp = requests.Response()
    resp.status_code = 429
    return requests.HTTPError("too many requests", response=resp)


def test_download_resumes_and_sleeps_on_rate_limit(tmp_path):
    asked, slept = [], []
    answers = {"AAA": [_rate_limit(), bars_on(SESSIONS[:5])], "BBB": [pd.DataFrame()],
               "CCC": [requests.HTTPError("forbidden", response=type("R", (), {"status_code": 403})())]}

    def ask(symbol):
        asked.append(symbol)
        answer = answers[symbol].pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer

    counts = uv.download(["AAA", "BBB", "CCC"], ask, tmp_path, sleep=slept.append,
                         today=date(2026, 12, 7), log=lambda _: None)
    assert counts == {"skipped": 0, "served": 1, "empty": 1, "error": 1}
    assert slept == [uv.RATE_LIMIT_WAIT] and asked == ["AAA", "AAA", "BBB", "CCC"]
    status = uv.read_status(tmp_path).set_index("symbol")
    assert status.loc["CCC", "error"] == "HTTPError 403"
    assert len(uv.read_served(tmp_path)["AAA"]) == 5

    # The rerun asks only the symbol that failed.
    asked.clear()
    answers["CCC"] = [bars_on(SESSIONS[:3])]
    counts = uv.download(["AAA", "BBB", "CCC"], ask, tmp_path, sleep=slept.append, log=lambda _: None)
    assert asked == ["CCC"] and counts["skipped"] == 2 and counts["served"] == 1
    assert set(uv.read_served(tmp_path)) == {"AAA", "CCC"}


def test_in_sample_rebuild_reads_no_bar_from_the_cut_and_asks_nothing(tmp_path):
    """Round 12 Task 1.1: `--until` cuts bars and sessions before the guard; `--no-download` asks nothing."""
    import importlib.util
    import json
    from pathlib import Path

    script = Path(__file__).resolve().parent.parent / "scripts" / "load_universe.py"
    spec = importlib.util.spec_from_file_location("load_universe", script)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)

    store = tmp_path / "data" / "cache" / "universe"
    (store / "served").mkdir(parents=True)
    members = tmp_path / "data" / "cache" / "index_changes"
    members.mkdir(parents=True)
    spells(("AAA", "2016-01-04", ""), ("NEW", "2016-01-04", "")).to_parquet(members / "members.parquet")
    # AAA's bars stop for 60 sessions after the cut; only the in-sample guard keeps it.
    after_cut = SESSIONS[SESSIONS >= "2019-06-03"]
    bars_on(SESSIONS.drop(after_cut[:60])).to_parquet(store / "served" / "AAA.parquet")

    def no_ask(_symbol):
        raise AssertionError("nothing may be asked")

    mod.ask_alpaca = no_ask
    assert mod.main(["--root", str(tmp_path), "--no-download"]) == 0
    full = pd.read_csv(store / "symbols.csv").set_index("symbol")
    assert full.loc["AAA", "reason"] == "gap of 60 sessions" and full.loc["NEW", "reason"] == "no bars"

    assert mod.main(["--root", str(tmp_path), "--no-download", "--until", "2019-06-03"]) == 0
    cut = pd.read_csv(store / "symbols.csv").set_index("symbol")
    assert not cut.loc["AAA", "suspect"]
    assert pd.read_parquet(store / "bars.parquet")["date"].max() < pd.Timestamp("2019-06-03")
    report = json.loads((store / "report.json").read_text(encoding="utf-8"))
    assert report["until"] == "2019-06-03" and report["this_run"] == "no download"
    assert report["data_end"] < "2019-06-03"  # the last session read, not the last stored bar
