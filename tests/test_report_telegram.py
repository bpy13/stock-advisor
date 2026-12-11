from pathlib import Path

from stock_advisor import report_telegram as rt

REPORT = Path(__file__).parent / "fixtures" / "weekly_report_sample.md"


def test_message_holds_the_tested_section_and_no_other():
    msgs = rt.build_messages(REPORT.read_text(encoding="utf-8"))
    assert len(msgs) == 1
    msg = msgs[0]
    assert msg.startswith("What we tested, and what it taught us\n")
    assert msg.count("\n- ") == 7  # the sample section's seven bullets
    assert "Survivor bias." in msg and "**" not in msg
    for other in ("In one line", "How the algorithm works", "Broken now", "Next week", "Sources:"):
        assert other not in msg


def test_a_long_section_splits_at_a_bullet():
    text = "## What we tested, and what it taught us\n" + "".join(f"- {'x' * 40} {i}\n" for i in range(5))
    msgs = rt.build_messages(text, limit=120)
    assert len(msgs) > 1
    assert all(len(m) <= 120 and "\n- " in m for m in msgs)
    assert sum(m.count("\n- ") for m in msgs) == 5


def test_a_report_without_the_section_sends_nothing_and_logs_once(tmp_path):
    (tmp_path / "2026-12-20.md").write_text("## In one line\nHi.\n", encoding="utf-8")
    sent_file, logs = tmp_path / "sent.txt", []
    assert rt.send_new(lambda t: 1 / 0, tmp_path, sent_file, log=logs.append) == []
    assert rt.send_new(lambda t: 1 / 0, tmp_path, sent_file, log=logs.append) == []
    assert len(logs) == 1 and "2026-12-20" in logs[0]


def test_each_report_is_sent_once(tmp_path):
    (tmp_path / "2026-12-13.md").write_text(REPORT.read_text(encoding="utf-8"), encoding="utf-8")
    sent_file, out = tmp_path / "sent.txt", []
    assert rt.send_new(lambda t: out.append(t) or True, tmp_path, sent_file) == ["2026-12-13"]
    (tmp_path / "2026-12-13.md").write_text("## What we tested, and what it taught us\n- Changed\n",
                                            encoding="utf-8")
    assert rt.send_new(lambda t: out.append(t) or True, tmp_path, sent_file) == []
    assert len(out) == 1


def test_a_failed_send_is_tried_again(tmp_path):
    (tmp_path / "2026-12-13.md").write_text(
        "## What we tested, and what it taught us\n- A\n", encoding="utf-8")
    sent_file = tmp_path / "sent.txt"
    assert rt.send_new(lambda t: False, tmp_path, sent_file) == []
    assert rt.send_new(lambda t: True, tmp_path, sent_file) == ["2026-12-13"]
