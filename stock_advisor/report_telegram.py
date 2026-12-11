"""Send the "What we tested, and what it taught us" section of each weekly report to Telegram, once.

    python -m stock_advisor.report_telegram [--dry-run] [--only <date>]

Trigger: a step at the end of the nightly 22:00 run (scripts/record_minutes.py) calls
``nightly_line``. It sends every docs/reports/<date>.md not yet in
``data/report_telegram_sent.txt``; a later edit of a sent report sends nothing. The message is
that one section as written (heading and bullets, plain text, no bold) and nothing else (the
owner, 2026-12-11). A report without the section sends nothing and is logged once.
"""

from __future__ import annotations

import argparse
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
REPORTS_DIR = REPO / "docs" / "reports"
SENT_FILE = REPO / "data" / "report_telegram_sent.txt"
SECTION = "what we tested"
TELEGRAM_LIMIT = 4096


def _section_lines(text: str) -> list[str]:
    """Heading and body lines of the section, without the blank lines around it."""
    lines, inside = [], False
    for line in text.splitlines():
        if line.startswith("## "):
            if inside:
                break
            inside = line[3:].strip().lower().startswith(SECTION)
        elif line.strip() == "---" and inside:
            break
        if inside:
            lines.append(line.replace("**", "").replace("`", ""))
    return [ln for ln in lines if ln.strip()]


def build_messages(report_text: str, limit: int = TELEGRAM_LIMIT) -> list[str]:
    """The section as one message, split at a bullet when it passes ``limit``; [] without it."""
    lines = _section_lines(report_text)
    if not lines:
        return []
    heading, bullets = lines[0].lstrip("# ").strip(), lines[1:]
    messages, current = [], heading
    for bullet in bullets:
        if len(current) + 1 + len(bullet) > limit and current != heading:
            messages.append(current)
            current = heading + " (continued)"
        current += "\n" + bullet
    messages.append(current)
    return messages


def _sent_dates(sent_file: Path) -> set[str]:
    return set(sent_file.read_text(encoding="utf-8").split()) if sent_file.exists() else set()


def send_new(send, reports_dir: Path = REPORTS_DIR, sent_file: Path = SENT_FILE,
             only: str | None = None, log=print) -> list[str]:
    """Send each report not yet sent, oldest first; return the dates sent. A report is recorded
    only after every message of it went out, so a failed send is tried again next night. A report
    without the section is logged and recorded, so the log line comes once."""
    done = _sent_dates(sent_file)
    sent = []
    for path in sorted(reports_dir.glob("????-??-??.md")):
        date = path.stem
        if date in done or (only and date != only):
            continue
        messages = build_messages(path.read_text(encoding="utf-8"))
        if not messages:
            log(f"report telegram: {date} has no '{SECTION}' section; nothing sent")
        elif not all(send(m) for m in messages):
            continue
        sent_file.parent.mkdir(parents=True, exist_ok=True)
        with sent_file.open("a", encoding="utf-8") as f:
            f.write(date + "\n")
        if messages:
            sent.append(date)
    return sent


def _telegram_send():
    from .news import settings
    from .news.notify import TelegramClient

    token, chat_id = settings.telegram_bot_token(), settings.telegram_chat_id()
    if not (token and chat_id):
        return None
    client = TelegramClient(token)
    return lambda text: client.send_message(chat_id, text)


def nightly_line() -> str:
    """The nightly step: send the new reports; return one log line. Never raises."""
    try:
        send = _telegram_send()
        if send is None:
            return "report telegram: off (no token or chat id)"
        lines: list[str] = []
        sent = send_new(send, log=lines.append)
        lines.append(f"report telegram: sent {', '.join(sent)}" if sent else "report telegram: nothing new")
        return "; ".join(lines)
    except Exception as exc:
        return f"report telegram: ERROR {type(exc).__name__}"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--dry-run", action="store_true", help="print the unsent messages, send nothing")
    parser.add_argument("--only", help="only the report of this date (yyyy-MM-dd)")
    args = parser.parse_args(argv)
    if args.dry_run:
        send_new(lambda text: print(text, f"\n[{len(text)} characters]\n") or False,
                 only=args.only, sent_file=Path("nonexistent-sent-file"))
        return 0
    send = _telegram_send()
    if send is None:
        print("Set TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID in .env first.")
        return 1
    print("sent:", ", ".join(send_new(send, only=args.only)) or "nothing new")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
