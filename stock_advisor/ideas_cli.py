"""Test shared stock ideas: draft, approve, run (requests Tasks R7 and R7a; see `ideas.py`).

    python -m stock_advisor.ideas_cli draft [--items 20 22] [--redo] [--no-send]
    python -m stock_advisor.ideas_cli approve 20 --plan 1 [--no-send]
    python -m stock_advisor.ideas_cli run 22 --plan 1 [--no-send]
    python -m stock_advisor.ideas_cli status
    python -m stock_advisor.ideas_cli suggest

`draft` makes one Claude call (about US$0.003-0.01) per inbox item not drafted yet (`--redo`
drafts the `--items` again) and sends each draft to the owner's Telegram chat. A draft that needs
paid data adds a question to `docs/inbox.md`. `approve` runs a light test at once and sends the
verdict with its picture; a heavy test goes to the job queue, whose job calls `run`. `status`
lists every idea with its state, queue job and cost. `suggest` adds each new share to the
tracked list `docs/suggestions.json` (Task R22; see `suggestions.py`), one Claude Haiku call
(about US$0.001) per share not listed yet. `intake` does the same for one share file at once
and pushes the entry (requests Task R31; the framework's tick runs it with SHARE_FILE set).
"""
from __future__ import annotations

import argparse
import logging
import os
import sys
from pathlib import Path
from typing import Optional, Sequence

from stock_advisor import ideas, suggestions


def main(argv: Optional[Sequence[str]] = None, client=None, post=None, transport=None, loader=None,
         folder: Optional[Path] = None, inbox: Optional[Path] = None, out=print,
         enqueue=None, review_loaders=None, inbox_doc: Optional[Path] = None,
         suggestions_path: Optional[Path] = None, repo: Optional[Path] = None) -> int:
    parser = argparse.ArgumentParser(description="Test stock ideas shared through the inbox.")
    sub = parser.add_subparsers(dest="command", required=True)
    d = sub.add_parser("draft", help="draft a test plan for each new inbox item")
    d.add_argument("--items", type=int, nargs="+", help="only these inbox item ids")
    d.add_argument("--redo", action="store_true", help="draft the --items again")
    a = sub.add_parser("approve", help="run one drafted test plan (or queue a heavy one)")
    r = sub.add_parser("run", help="run one approved plan now (the queue job calls this)")
    for p in (a, r):
        p.add_argument("item", type=int)
        p.add_argument("--plan", "--rule", dest="plan", type=int, default=1,
                       help="plan number in the draft (default 1)")
    for p in (d, a, r):
        p.add_argument("--no-send", action="store_true", help="do not send to Telegram")
    sub.add_parser("status", help="list ideas, state and cost")
    sub.add_parser("suggest", help="add new shares to docs/suggestions.json")
    i = sub.add_parser("intake", help="add one framework share file to docs/suggestions.json "
                                      "on origin/main and push it (the tick sets SHARE_FILE)")
    i.add_argument("--share-file", default=os.environ.get("SHARE_FILE"))
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    if args.command == "draft" and args.redo and not args.items:
        parser.error("--redo needs --items")

    if args.command == "intake":
        if not args.share_file or not Path(args.share_file).is_file():
            out(f"no share file (SHARE_FILE): {args.share_file!r}")
            return 2
        return suggestions.intake(Path(args.share_file), client=client, out=out,
                                  repo=repo or suggestions.ROOT)

    if args.command == "suggest":
        path = suggestions_path or suggestions.LIST_PATH
        entries = suggestions.load(path)
        added, cost = suggestions.add_new(entries, ideas.read_inbox(inbox), client=client)
        if added:
            suggestions.save(entries, path)
        for e in added:
            out(f"{e.share_id} ({e.shared_on}): {e.idea}")
        waiting = sum(e.status == "new" for e in entries)
        out(f"added {len(added)}, {len(entries)} listed, {waiting} new; cost US${cost:.4f}")
        return 0

    folder = folder or ideas.DEFAULT_DIR
    state = ideas.load_state(folder)

    if args.command == "status":
        for idea in state.values():
            job = f", queue job {idea.job}" if idea.job else ""
            out(f"{idea.item_id}: {idea.status}{job}, US${idea.cost_usd:.4f}, sent {idea.sent}"
                f" - {idea.title}")
        out(f"total cost US${sum(i.cost_usd for i in state.values()):.4f}")
        return 0

    tg, chat_id = (None, "") if args.no_send else ideas.telegram(post, transport)
    if not args.no_send and tg is None:
        out("Telegram is not set up (TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID); nothing is sent.")

    if args.command == "draft":
        only = set(args.items) if args.items else None
        new = ideas.draft_new(state, ideas.read_inbox(inbox), client=client, only=only,
                              redo=args.redo)
        ideas.save_state(folder, state)
        for idea in new:
            out(ideas.draft_message(idea))
            out(f"(cost US${idea.cost_usd:.4f} in all, {idea.tokens_in} in / "
                f"{idea.tokens_out} out this draft)\n")
            if idea.status == "needs_paid":
                ideas.add_to_inbox(ideas.inbox_question(idea), inbox_doc or ideas.INBOX_DOC)
                out("A question about the spend was added to docs/inbox.md.")
            if tg is not None and idea.status != "error":
                ideas.send(idea, "draft", tg, chat_id)
        ideas.save_state(folder, state)
        if not new:
            out("No new idea to draft.")
        return 0

    try:
        if args.command == "approve":
            idea = ideas.approve(state, args.item, args.plan, folder,
                                 loader=loader or ideas.load_close,
                                 enqueue=enqueue or ideas.enqueue_with_jobq,
                                 review_loaders=review_loaders)
        else:
            idea = ideas.run_plan(state, args.item, args.plan, folder,
                                  loader=loader or ideas.load_close, review_loaders=review_loaders)
    except ValueError as exc:
        out(str(exc))
        return 1
    ideas.save_state(folder, state)
    if idea.status == "queued":
        out(f"Queued as job {idea.job}; the job sends the verdict when it ends.")
        return 0
    out(idea.verdict)
    out(f"picture: {idea.picture or 'none'}")
    if tg is not None:
        ideas.send(idea, "verdict", tg, chat_id)
        ideas.save_state(folder, state)
    return 0


if __name__ == "__main__":
    sys.exit(main())
