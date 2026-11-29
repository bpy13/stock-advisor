"""Test shared stock ideas: draft, approve, backtest (requests Task R7; see `ideas.py`).

    python -m stock_advisor.ideas_cli draft [--items 20 22] [--no-send]
    python -m stock_advisor.ideas_cli approve 20 --rule 1 [--no-send]
    python -m stock_advisor.ideas_cli status

`draft` makes one Claude call (about US$0.01-0.03) per inbox item not drafted yet and sends
each draft to Brian's Telegram chat. `approve` backtests one rule and sends the verdict with
its equity-curve picture. `status` lists every idea with its state and cost.
"""
from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path
from typing import Optional, Sequence

from stock_advisor import ideas


def main(argv: Optional[Sequence[str]] = None, client=None, post=None, loader=None,
         folder: Optional[Path] = None, inbox: Optional[Path] = None, out=print) -> int:
    parser = argparse.ArgumentParser(description="Test stock ideas shared through the inbox.")
    sub = parser.add_subparsers(dest="command", required=True)
    d = sub.add_parser("draft", help="draft a rule for each new inbox item")
    d.add_argument("--items", type=int, nargs="+", help="only these inbox item ids")
    a = sub.add_parser("approve", help="backtest one drafted rule")
    a.add_argument("item", type=int)
    a.add_argument("--rule", type=int, default=1, help="rule number in the draft (default 1)")
    for p in (d, a):
        p.add_argument("--no-send", action="store_true", help="do not send to Telegram")
    sub.add_parser("status", help="list ideas, state and cost")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")

    folder = folder or ideas.DEFAULT_DIR
    state = ideas.load_state(folder)

    if args.command == "status":
        for idea in state.values():
            out(f"{idea.item_id}: {idea.status}, US${idea.cost_usd:.4f}, sent {idea.sent}"
                f" - {idea.title}")
        out(f"total cost US${sum(i.cost_usd for i in state.values()):.4f}")
        return 0

    tg, chat_id = (None, "") if args.no_send else ideas.telegram(post)
    if not args.no_send and tg is None:
        out("Telegram is not set up (TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID); nothing is sent.")

    if args.command == "draft":
        only = set(args.items) if args.items else None
        new = ideas.draft_new(state, ideas.read_inbox(inbox), client=client, only=only)
        ideas.save_state(folder, state)
        for idea in new:
            out(ideas.draft_message(idea))
            out(f"(cost US${idea.cost_usd:.4f}, {idea.tokens_in} in / {idea.tokens_out} out)\n")
            if tg is not None and idea.status != "error":
                ideas.send(idea, "draft", tg, chat_id)
        ideas.save_state(folder, state)
        if not new:
            out("No new idea to draft.")
        return 0

    try:
        idea = ideas.approve(state, args.item, args.rule, folder,
                             loader=loader or ideas.load_close)
    except ValueError as exc:
        out(str(exc))
        return 1
    ideas.save_state(folder, state)
    out(idea.verdict)
    out(f"picture: {idea.picture}")
    if tg is not None:
        ideas.send(idea, "verdict", tg, chat_id)
        ideas.save_state(folder, state)
    return 0


if __name__ == "__main__":
    sys.exit(main())
