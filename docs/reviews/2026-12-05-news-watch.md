# End-of-run review: news watch that filters (2026-12-05)

Plan: `docs/plans/2026-11-17-news-watch.md` (milestone 2), Phases 5 to 9. Commit range
9f70c35 (plan approved, 2026-11-17) to c7b48d2 (Task 8.3 docs). The range also holds the
requests plan's Tasks R7a to R18; this review covers the news-watch work only.
Reviewers: pre-release-reviewer on Opus (correctness, main paths, live figures) and a Sonnet
helper (ops, scripts, docs, secrets), both read-only; the Fable worker of Task 8.4 verified each
finding, fixed the plain bugs and wrote this file.

## Milestone lines, checked one by one against the live store (read-only, 2026-12-05 21:40 HKT)

| Milestone line | Evidence | Met |
|---|---|---|
| Each story linked or dropped | `items.link_state`: linked 137,654, dropped 2,078,820, NULL 0 | yes |
| Haiku labels each linked story; 200-story sample approved first | `labels`: 137,615 rows, all status `ok`, prompt v1, US$7.12 in total; 39 linked stories from today are not yet labelled (the watcher labels after each slow poll; the log shows batches at 19:56, 20:27, 20:53, 21:33). Sample: Task 5.5, US$0.0196, Brian approved option (a) on 2026-12-05 | yes |
| Labelled history, cost quoted and approved before the run | Task 7.2 quote US$6.72 approved; Task 7.3 job 855 labelled 136,818 stories for US$7.04 | yes |
| New free sources feed the watch | `edgar` 3,598 items (8-K by item number); `insider_trades` 464,095 rows to 2026-11-13; `short_selling` sfc_short 49,992 rows to 2026-11-20 (the SFC publishes about a week late; the loader listed 742 files on 2 Dec and found no newer file); `cot_positions` 6,839 rows to 2026-11-24; `rss` 11,524 items (news.gov.hk, SFC, CNA). US short-selling files (FINRA) are not loaded: terms forbid scraping (known-issues) | yes, with FINRA out on terms |
| News tab shows labelled stories per holding; high impact gone | `app.py` `_render_news_tab` groups labelled stories per target with severity, event type and novelty; `git grep high_impact` finds only the store's retired-column note and the docs that say so | yes |
| D2: research-inbox shares feed the watch, stored once, never Telegram | `items` source `research_inbox`: 5 rows (2 linked, 3 dropped); Task 9.2 keeps the source out of scoring, clustering, digest and alerts; Task 9.3 (Brian shares three posts) still waits on Brian | code yes; Brian's live check waits |

## Findings

### Plain bugs, fixed in this task
1. `scripts/label_history_job.ps1` ran `label_history.py` from the worker worktree
   `.worktrees\stock-2` (branch worker/2), not from the main checkout. A rerun after that
   worktree moves on would run stale code or fail. Fixed: the script uses the project path.
   Verified with the PowerShell parser (0 errors); the script is a one-time job and was not
   rerun (it would call the paid batch API; nothing is left to label).
2. `docs/open-items.md` held items that this plan settled: the "19% high impact" note and the
   `market_moving` hook, `fetch_high_impact_bodies`, the FinBERT scoring speed note,
   `update_scores` resetting `high_impact`, and "market position data has no plan task" (the
   tables exist). Fixed in place.
3. Brian's shares (`research_inbox`) were scored and clustered by the 02:00 backfill. Task 9.2
   added the skip only in the watcher's query (`analysis._recent_unscored`); the backfill's
   `store.unscored_items` had no source filter. Live: all 5 shares had a tone, a category and an
   event of their own. A share labelled relevant with severity 3 would have made its event
   severe, and the notifier has no source filter, so it could have reached Telegram (none did:
   `sent_alerts` holds no alert; both labelled shares are "not relevant"). Fixed: the backfill's
   unscored query and count skip the source, and both severe-event queries (`SEVERE_EVENT_SQL`,
   `severe_event_ids`) ignore labels on `research_inbox` stories, so a share can never make an
   event severe. New test in `tests/news/test_store.py`. The 5 old score rows keep their
   `event_id` until the backfill run from 2 Dec ends (it would re-cluster them; see below).
4. The live labeller selected stories by `published_at` within 3 days, so a linked story stored
   late (a backfill, a watcher outage like the 6 days in November) was never labelled and never
   severe. Fixed: `linked_unlabelled` selects by `linked_at` (the time the story was stored),
   falling back to `published_at`. New test in `tests/test_news_label.py`.
5. One API error inside `label_items` ended the whole batch, and the next run started at the
   same story, so one story that always fails (a 400) blocked labelling for up to 3 days.
   Fixed: the error is logged per story, the story is skipped for this run (nothing stored, so
   the next run tries it again) and the rest of the batch is labelled. New test.
6. Dead code from the `high_impact` removal: `ClusterItem.tone` and the `s.tone` column in
   the event member query (nothing read them), and a docstring in `news_backtest_cli.py` that
   still named "events.py's hook". Removed. `RETIRED_COLUMN` stays: a migration test uses it.

### Found during the review, not from the reviewers
- The 02:00 backfill process started on 2026-12-02 (pid 23912) still runs the code from before
  Task 8.2: its status file reports `high_impact_events` and it scores with FinBERT. The 02:00
  task on 3, 4 and 5 Dec was refused (result 2147946720) because that run holds
  `backfill.lock`. Harmless to the data (the column is retired and unread) but the restart of
  Task 8.2 covered the watcher and dashboard only. Recorded in open-items for the orchestrator.

### Judgment calls, recorded in `docs/open-items.md`
- Task 9.3 waits on Brian's three shares; no open item named it before.
- README has no run commands for the one-time history scripts.
- `docs/board.md` carries a holdings count ("22 holdings"), a count only, in a public repo.
- CI cannot install `tg-bot` from a local `git+file:///C:/Users/brian/...` URL (requests Task
  R12, waiting on the inbox); the line also puts a personal path in two tracked files.
- `scripts/label_history_job.ps1` sets no thread count or CPU affinity itself: the labelling job
  is API-bound and the queue's prelude applies the rules, so no change.

## Clean areas
- Lint: `ruff check .` passes. Tests: see the test job result below.
- README commands: every documented CLI and script answers `--help` with the documented flags.
- Docs against code: 8 architecture claims spot-checked (linker kinds, model id and prompt
  version, lookback and batch size, event thresholds, analog count, table names, article
  paywall list, retired column) all match.
- Secrets: no key, token or e-mail in tracked files; `.env.example` lists every variable the
  new code reads (`ANTHROPIC_API_KEY`, `LABEL_MONTHLY_CEILING_USD`, `RESEARCH_INBOX_ITEMS`,
  `SEC_CONTACT_EMAIL` among them).
- PowerShell scripts: all five in `scripts\` parse without error.
- CI: `-m "not slow"`, torch stripped, no new test imports torch outside the deselected
  category tests, no network or `data\` reads found in the new tests (grep, not a full read).
- Tracked docs: no holdings, cash or account details in `docs/study-results` or `docs/board`.

## Verification by the Task 8.4 worker
- Affected test files inline after the fixes: 85 passed (store, events, labeller, dashboard News
  tab, news CLI); `ruff check .` clean.
- Full suite as a queue test job after merging `origin/main`: result in
  `docs/board/2026-12-05-8.4.md`.
- Live checks: the watcher log shows labelling batches after the Task 7.1 restart; no process
  was stopped or restarted by this task (the backfill note above is for the orchestrator).

