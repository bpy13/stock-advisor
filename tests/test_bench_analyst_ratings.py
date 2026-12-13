"""Analyst rating store: saved small samples shaped like yfinance's frame, no network."""

from __future__ import annotations

import pandas as pd

from stock_advisor.bench import analyst_ratings as ar


def _answer(rows):
    """rows: (stamp, firm, to, from, action), as yfinance returns them (index GradeDate)."""
    df = pd.DataFrame(rows, columns=["GradeDate", "Firm", "ToGrade", "FromGrade", "Action"])
    df["GradeDate"] = pd.to_datetime(df["GradeDate"])
    df["priceTargetAction"] = "Raises"
    return df.set_index("GradeDate")


FIRST = _answer([
    ("2020-03-02 11:15:00", "Firm A", "Buy", "Hold", "up"),
    ("2019-06-10 12:00:30", "Firm B", "Sell", "Hold", "down"),
    ("2015-04-01 04:00:00", "Firm C", "Buy", "", "init"),
])


def _run(tmp_path, answers, today, symbols=("AAA",)):
    return ar.load(list(symbols), tmp_path, today, fetch_one=lambda s: answers.get(s), sleep=lambda _: None)


def test_first_load_stores_rows_with_read_date_and_time_flag(tmp_path):
    res = _run(tmp_path, {"AAA": FIRST}, "2026-12-08")
    st = res.store.sort_values("stamp").reset_index(drop=True)
    assert len(st) == 3 and res.added == 3
    assert list(st["first_read"].unique()) == ["2026-12-08"]
    assert list(st["gone_on"]) == ["", "", ""]
    assert list(st["has_time"]) == [False, True, True]  # 04:00:00 is a date only
    assert st.loc[2, "stamp"] == "2020-03-02 11:15:00" and st.loc[2, "from_grade"] == "Hold"
    assert (tmp_path / ar.STORE_NAME).exists()


def test_changed_row_keeps_first_copy_and_adds_new_one(tmp_path):
    _run(tmp_path, {"AAA": FIRST}, "2026-12-08")
    changed = FIRST.copy()
    changed.iloc[0, changed.columns.get_loc("ToGrade")] = "Strong Buy"
    res = _run(tmp_path, {"AAA": changed}, "2026-12-09")
    st = res.store
    assert len(st) == 4 and res.added == 1
    old = st[(st["firm"] == "Firm A") & (st["to_grade"] == "Buy")].iloc[0]
    new = st[(st["firm"] == "Firm A") & (st["to_grade"] == "Strong Buy")].iloc[0]
    assert old["first_read"] == "2026-12-08" and old["gone_on"] == "2026-12-09"
    assert new["first_read"] == "2026-12-09" and new["gone_on"] == ""
    # The untouched rows keep their first read date.
    assert set(st[st["firm"] != "Firm A"]["first_read"]) == {"2026-12-08"}


def test_missing_row_is_marked_gone_not_deleted(tmp_path):
    _run(tmp_path, {"AAA": FIRST}, "2026-12-08")
    res = _run(tmp_path, {"AAA": FIRST.iloc[:2]}, "2026-12-10")
    st = pd.read_parquet(tmp_path / ar.STORE_NAME)
    assert len(st) == 3 and res.marked_gone == 1
    gone = st[st["firm"] == "Firm C"].iloc[0]
    assert gone["gone_on"] == "2026-12-10" and gone["first_read"] == "2026-12-08"
    # A later miss does not move the gone date.
    _run(tmp_path, {"AAA": FIRST.iloc[:2]}, "2026-12-11")
    st = pd.read_parquet(tmp_path / ar.STORE_NAME)
    assert st[st["firm"] == "Firm C"].iloc[0]["gone_on"] == "2026-12-10"


def test_stock_with_no_answer_is_counted_and_its_rows_kept(tmp_path):
    _run(tmp_path, {"AAA": FIRST}, "2026-12-08")
    res = _run(tmp_path, {}, "2026-12-09", symbols=("AAA", "BBB"))
    assert res.no_answer == ["AAA", "BBB"] and res.loaded == []
    assert (res.store["gone_on"] == "").all() and len(res.store) == 3


def test_fetch_counts_error_and_empty_as_no_answer():
    class Boom:
        @property
        def upgrades_downgrades(self):
            raise RuntimeError("404")

    class Empty:
        upgrades_downgrades = pd.DataFrame()

    assert ar.fetch("X", ticker=lambda s: Boom()) is None
    assert ar.fetch("X", ticker=lambda s: Empty()) is None


def test_load_resumes_after_stocks_read_the_same_day(tmp_path):
    calls = []

    def fetch_one(symbol):
        calls.append(symbol)
        if symbol == "BBB" and calls.count("BBB") == 1:
            raise KeyboardInterrupt  # the load stops part way
        return FIRST

    try:
        ar.load(["AAA", "BBB"], tmp_path, "2026-12-08", fetch_one=fetch_one, sleep=lambda _: None)
    except KeyboardInterrupt:
        pass
    res = ar.load(["AAA", "BBB"], tmp_path, "2026-12-08", fetch_one=fetch_one, sleep=lambda _: None)
    assert calls == ["AAA", "BBB", "BBB"] and res.skipped_done == 1
    assert sorted(res.store["symbol"].unique()) == ["AAA", "BBB"]
    # A new day reads every stock again.
    ar.load(["AAA", "BBB"], tmp_path, "2026-12-09", fetch_one=fetch_one, sleep=lambda _: None)
    assert calls[-2:] == ["AAA", "BBB"]


def test_summary_counts_window_and_no_time_share(tmp_path):
    res = _run(tmp_path, {"AAA": FIRST}, "2026-12-08")
    s = ar.summary(res.store)
    assert s["stocks"] == 1 and s["rows"] == 3
    assert s["upgrades_in_window"] == 1 and s["downgrades_in_window"] == 1
    assert s["share_no_time"] == round(1 / 3, 4)
    assert s["first_stamp"] == "2015-04-01 04:00:00" and s["last_stamp"] == "2020-03-02 11:15:00"


def test_row_without_a_date_is_left_out_not_a_crash(tmp_path):
    raw = _answer([("2020-03-02 11:15:00", "Firm A", "Buy", "Hold", "up"),
                   (None, "Firm B", "Sell", "Hold", "down")])
    res = _run(tmp_path, {"AAA": raw}, "2026-12-08")
    assert res.added == 1 and list(res.store["firm"]) == ["Firm A"]


def test_store_save_leaves_no_temporary_file(tmp_path):
    _run(tmp_path, {"AAA": FIRST}, "2026-12-08")
    assert sorted(p.name for p in tmp_path.iterdir()) == [ar.PROGRESS_NAME, ar.STORE_NAME]


def test_a_progress_file_cut_off_mid_write_does_not_stop_later_loads(tmp_path):
    # Round 30 review: a nightly step killed while writing the progress file left it empty,
    # and every later night failed on it. An unreadable progress file means "nothing read yet".
    (tmp_path / ar.PROGRESS_NAME).write_text("", encoding="utf-8")
    res = _run(tmp_path, {"AAA": FIRST}, "2026-12-08")
    assert res.added == 3 and res.loaded == ["AAA"]
    assert not (tmp_path / (ar.PROGRESS_NAME + ".tmp")).exists()
