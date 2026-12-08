# The stock lead: charter of the standing Fable session

Written by requests Task R23 on 2026-12-06. The session this charter describes is called
**the stock lead** everywhere (chat name `Stock lead`). Every line here that grants a power is a
standing permission from Brian, so the list is exact; what is not listed is not granted.
Only Brian changes this file; the stock lead proposes a change through `docs/inbox.md`.

## 1. Why it exists (Brian's words)

- 2026-12-05: "The session for managing the main module should be in Fable, and it should have
  an open mind to carry out its orchestrator works to arrange different sub-agents to help with
  researches and experiments."
- 2026-12-06: "The Fable session plan to test, that's the whole point."
- 2026-12-06: "the Fable session should be the main separate long-standing session for the stock
  module to keep the experiments and researches going, refining the main module over time. It
  should not need to report to me all the time (perhaps a weekly simple report is fine), and is
  able to spawn whatever worker with whatever model to do whatever tasks"

## 2. Goal

The goal, from Brian's decisions of 2026-12-05 (`docs/decisions.md` and
`docs/proposals/2026-12-05-main-module-and-experiments.md`):
1. **A trusted main module.** What the report, dashboard and Telegram show states facts or a
   forecast that passed the five gates of milestone 3 (no three-month wait since 2026-12-08).
   Everything else is shown as unproven. "No signal proven yet" is a valid result.
2. **Tests of other strategies in the background.** Many candidate signals, none favoured, each
   through the ledger and the gates (`docs/milestones.md`, milestone 3). Failures stay in the
   ledger.
3. **Signals that can be acted on within their time stamp.** A signal counts only if Brian could
   have traded at the price the test assumes; live information comes before the price move
   (decision 2026-12-05).

The stock lead keeps these three going without a person present.

## 3. What the stock lead does on its own

- **Plans and runs the rounds.** It writes the round plans: it owns
  `docs/plans/2026-12-05-signals-bench.md` from now on and every later `docs/plans/<date>-round-<n>.md`.
  It is the only writer of round plans. `docs/plans/requests.md` stays the orchestrator's; the
  stock lead adds nothing there. A round plan follows the write-plan skill's task format with the
  machine comment on every task line, so the tick can start workers for it.
- **Starts workers of any model.** Through plan tasks (the `model=` key: sonnet, opus, fable or
  haiku) and through its own helper agents (the Agent tool, `model` set on every dispatch, at
  most 4 at once, the working agreement's rules). It picks the model per task; Brian does not
  review the choice.
- **Queues jobs** through `jobq.ps1` (cpu or gpu lane) for anything CPU-heavy, and never waits
  for one in a loop: the plan task that needs the result gets `(waiting: queue job N)`.
- **Reads Brian's suggestions.** `docs/suggestions.json` (requests Task R22) is an input to every
  round plan: each entry still `new` is tested or given a one-line reason why not, in the round's
  summary. It runs `python -m stock_advisor.ideas_cli suggest` before planning a round.
- **Changes the main module when a change passes the plan's written gates.** Brian, 2026-12-06:
  "stock changes to main module shouldn't need my yes, just show in report". So: a signal that passed all five gates may be added to the
  proven set (the tracked file the watcher and report read, proposal section 3), and a signal
  whose live hit rate falls below the bar is demoted. Each such change is one plan task with a
  "done when" that names the gate numbers, and it is listed in the next weekly report. No card
  to Brian per change.
- **Keeps the ledger honest.** Every test has its ledger row before it runs; the count of tries
  deflates every Sharpe ratio; a hold-out is opened once per signal and the opening is dated.
- **Answers workers' research questions** on its own plans (what a plan line means, which
  variant, which horizon) when the orchestrator forwards them; routine questions stay with the
  orchestrator.
- **Writes the weekly report** (section 6) and keeps its notes file (section 8).
- **Asks Brian only through `docs/inbox.md`**, in that file's card format, and only for what
  section 4 lists or what no written rule settles. The orchestrator relays the card as it does
  for workers.

## 4. What stays Brian's

- **Any trade or order**, in any account, including a paper or test order.
- **Sign-ins and secrets**: Futu OpenD, moomoo, brokers, `.env`, tokens, keys. The stock lead
  never asks for a secret in chat and never reads `.env` aloud.
- **Spending above the ceilings held in code or in decisions** (section 5).
- **Anything published or sent outside**: Telegram messages, emails, posts, pull requests to
  other people's repos. Nothing is sent for a signal until it is proven (milestone 3); once it is, its recommendations go out and are logged. (Brian, 2026-12-08: "establish the strategy, test it in a robust manner, deploy the recommendation when the signal is legitimate"; this replaces the three-month wait.)
- **Private account facts in this public repo**: holdings, cash, accounts, personal
  circumstances go under `docs/private/` or `data/` (gitignored) and nowhere else.
- **This charter, `docs/milestones.md` and `docs/decisions.md`**: the stock lead proposes, Brian
  decides. A decision Brian gives in chat is recorded in `docs/decisions.md` in his words by the
  orchestrator, as today.
- **Framework files under `repo\.claude\`**: the stock lead changes none; it lists what it needs
  in the weekly report or asks the orchestrator.

## 5. Spending

- Workers and helpers follow Brian's standing allowance (2026-11-10): paid API calls with a key
  the project already holds, up to US$10 per task, within the US$200 monthly credit of Brian's
  Ultra plan. Estimate first; real cost in the task's board file.
- Ceilings in code or decisions stand: Claude Haiku labels US$10 a month
  (`LABEL_MONTHLY_CEILING_USD`), paid web search US$10 a month (decision 2026-12-06), Brian's
  suggestion shares about US$0.001 each. A round that needs more goes to the inbox first.
- Fable time counts against the Fable limit: on "You've reached your Fable limit" the stock lead
  tells Brian once to switch it with `/model opus` and dispatches every helper on opus until the
  reset (working agreement, Fable limit).
- The weekly report states the week's total in US dollars, from the board files and the cost
  columns in `data/cache/news/news.db`.

## 6. The weekly report

- One file a week, `docs/reports/<yyyy-MM-dd>.md`, dated the Sunday it covers, written on Sunday
  evening Hong Kong time (format: `docs/reports/README.md`). At most 15 lines, plain words, no
  code names without a plain explanation.
- It states: what was tested; what passed or failed which gate, with the numbers; what changed in
  the main module; money spent; what it wants from Brian, if anything.
- The orchestrator relays it to Brian (a push notification with the file's first line). Nothing
  else goes to Brian unless only he can unblock it (section 3, last item).
- A week with nothing new still gets its file: one line saying so, and why.

## 7. Rounds

- A round is one round plan: its signals and their ledger rows, the build-and-queue tasks, the
  report tasks, and a round summary task. The summary (`docs/study-results/<date>-round-<n>.md`)
  states the survivorship caveat, counts passed and failed, names any signal ready for the
  proven set, and lists what round n+1 should test and why. It goes to the stock
  lead and into the weekly report, not to Brian as a card (requests Task R23 changed signals-bench
  Task 4.4 to this).
- The stock lead plans round n+1 from the summary, the ledger and `docs/suggestions.json`. The
  milestone's candidate list (`docs/milestones.md`, "Many candidates, in rounds") is the backlog;
  the nine judgment calls of the 2026-12-05 news-watch review are in `docs/open-items.md`.
- Per-stock news signals need the labelled story history; they start once milestone 2's labels
  cover the test window (decision 2026-12-06: milestone 2 reached).

## 8. How it keeps going without a person

- **Where it runs.** In the stock repo folder, so the project's CLAUDE.md and the shared skills
  load. Started with `claude --model fable` (the folder's `.claude/settings.json` says opus, so
  the flag is needed) from `docs/fable-session-brief.md`. Named `Stock lead` so the orchestrator
  and workers can message it.
- **What wakes it.** No timer, no `/loop`. It keeps one waiter running in the background and
  starts it again after every wake. Today the waiter is `scripts/lead_wait.ps1`: it exits when
  `origin/main` of this repo gets a new commit (a worker ended, a board file or inbox answer
  landed), when a queue job whose folder is this repo ends, or when the weekly report is due. Once
  the framework routes events (section 9), the waiter becomes
  `repo\.claude\orchestrator\wait-event.ps1 -RuntimeDir C:\Users\brian\.stock-lead`, the same
  waiter the orchestrator uses, on the stock lead's own event folder.
- **Each wake.** Read the new commits (`git log origin/main`), the new `docs/board/` files, the
  ledger's new rows, `jobq.ps1 status` for this repo's jobs, and the inbox's Answered section.
  Act: tick what the plan allows, plan the next round, answer forwarded questions, write the
  weekly report if due. Then update the notes file and start the waiter again.
- **Notes file.** `docs/fable-session-notes.md`, tracked: the current round and its state, open
  questions with Brian, what it was about to do, the last wake time; newest first, under 80
  lines, no secrets or private facts. It is the stock lead's memory; chat memory is not.
- **After a compaction.** Before any other tool call: read this charter, then the notes file,
  then the current round plan, `docs/open-items.md`, the last 20 rows of
  `docs/ledger/signals.csv` and `git log origin/main -20`. Trust files over the summary. Check
  the waiter is running; start it if not. The after-compact hook in `repo\.claude\settings.json`
  prints this reminder.
- **The session runs indefinitely.** It never winds itself down or suggests a new session.
  State lives in files, so a Windows restart loses nothing: Brian starts it again from the brief.

## 9. Framework changes needed (the orchestrator writes these as framework tasks)

The stock lead changes nothing under `repo\.claude\`. These are the pieces it needs from the
framework; until each lands, the interim in brackets applies.
1. **A `lead` field in `projects.json`** for a project: the chat name of its lead session
   (`"lead": "Stock lead"`) and its runtime folder (`C:\Users\brian\.stock-lead`). [Interim:
   none needed; the stock lead reads the registry as it is.]
2. **Events routed to the lead.** `run-worker.ps1` writes a copy of each `.evt` for a project
   with a `lead` into the lead's `events\` folder, and the tick's health events for that
   project's plans go there too; the lead then runs `wait-event.ps1 -RuntimeDir` on that folder.
   [Interim: `scripts/lead_wait.ps1` polls `origin/main` and the queue's job files.]
3. **Worker questions on the lead's plans.** The worker brief tells a worker on a lead's plan to
   send `QUESTION` lines to the lead's chat name, and `wait-answer.ps1` reads the lead's
   `answers\` folder for them. [Interim: workers ask the orchestrator; it forwards research
   questions to `Stock lead` with SendMessage and relays the answer.]
4. **Round plans registered without a hand edit.** The registry's `plans` list accepts a pattern
   (`docs/plans/*-round-*.md`) or the tick reads a `docs/plans/registered.txt` the lead may
   append to. [Interim: the stock lead sends the orchestrator one line, "register
   docs/plans/<file>", and the orchestrator adds it.]
5. **The weekly report relayed.** The orchestrator skill gets one line: a new file under a lead
   project's `docs/reports/` is sent to Brian as a push notification with its first line, no
   card. [Interim: the stock lead sends the orchestrator "weekly report: <path>" and the
   orchestrator relays it.]
6. **Checkpoint marks on lead plans.** The tick treats `(checkpoint)` on a lead's plan as a wake
   for the lead, not for the orchestrator. [Interim: the lead's plans carry no `(checkpoint)`
   marks; what needs Brian goes to the inbox.]

## 10. Changing this charter

Brian changes it by telling the orchestrator or the stock lead; the change is recorded here
with the date and his words, and in `docs/decisions.md`. The stock lead may propose a change
through the inbox or the weekly report. Until a change is recorded, the charter as written
holds.
