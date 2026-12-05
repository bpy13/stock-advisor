# Proposal: a trusted main module, background experiments, and a Fable session that runs them (2026-12-05)

Status: **proposal for Brian's review** (requests Task R14). Nothing here is decided until Brian
says so. No code, plan or milestone was changed. Every claim about today's state names the file,
test or run behind it; figures were read on 2026-12-05 from the main checkout's data folder
(counts only, no holdings named). The questions for Brian are at the end and in `docs/inbox.md`.

Brian's request (2026-12-05): "check why Milestone 2 stalled, and whether later stages work can
start earlier with some experimentation that can further help with decision making. My vision is
that the main stock module is running something that it trusts, while running tests on
alternative/additional strategies in the background to improve the main module. The session for
managing the main module should be in Fable, and it should have an open mind to carry out its
orchestrator works to arrange different sub-agents to help with researches and experiments, to
reach the ultimate goal which is to generate signal that can be acted upon within it's associated
timestamp".

## 0. Why milestone 2 stalled (checked)

The orchestrator's finding holds, with one correction and one risk.

- **One queued job blocks eleven tasks.** Plan `docs/plans/2026-11-17-news-watch.md` Task 5.2
  (links stored for every story) waits on cpu queue job 276 (`link_history_job`, added
  2026-11-20 12:03, `after: 199`). Job 199 ended 2026-11-25 19:55 with exit 0. Job 276 has
  status `queued` and no `started` field (`%LOCALAPPDATA%\hkq\jobs\276.json`). Tasks 5.5, 7.1,
  7.2, 7.3, 8.1, 8.2, 8.3 and 8.4 all need 5.2 through `needs:` lines. Task 9.3 waits on Brian
  sharing three posts.
- **Why it never starts.** The queue starts jobs by project rank, then age: rank 1 mahjong,
  rank 2 the other hk-games, rank 3 everything else (`job-queue\queue-common.ps1`,
  `$PriorityRules`). `jobq status` on 2026-12-05 14:40 shows 2 running and 22 queued cpu jobs
  for the games (ddz-41-*, hk-luckless48-*, m1-te-*, thirteen-puzzles), all ahead of 276.
- **Correction: the job is small.** The linker runs at about 2,200 stories a second on one
  thread (measured today: `build_linker()` 0.6 s, then 2,000 stored unlinked stories in 0.91 s).
  2,154,205 stories are unlinked (`items.link_state IS NULL`; 4,084 linked, 57,938 dropped). Pure
  linking is about 17 minutes; with SQLite reads and writes in batches of 2,000 on the 6.7 GB
  `news.db`, estimated 1 to 3 hours. The job asks for 8 threads but needs 1.
- **Risk: it can fail again the way job 254 did.** Job 254 (2026-11-20 11:57) died after 40 s on
  `database is locked` inside `NewsStore._migrate` (`254.err.log`). The migration has since run
  (the `items` table already has `drivers`, `link_state`, `linked_at`), so that exact failure is
  gone, but the job writes beside the watcher (one write a minute) and the 02:00 backfill (long
  transactions; `docs/known-issues.md`, "SQLite still has one writer"). Running it in the day,
  not at 02:00, and with the 30 s busy timeout, is the safe window.
- **The orchestrator has asked Brian** whether 276 may go ahead of the game jobs. No entry for
  it is in `docs/inbox.md`; question 1 below restates it with the measured size, so one answer
  settles it.

## 1. What can be trusted today, and what the main module runs from day one

"Trusted" here means: the output states facts, or a forecast that passed the tests Brian set
(`docs/milestones.md`, milestone 3; `docs/decisions.md`, "Milestone 3 test rules"). Nothing
forecasting has passed them yet. That is the honest state, not a failure: milestone 3 is
where the tests get built.

| Part | What it does today | Evidence | Trust |
|---|---|---|---|
| Price store, US and world | Daily and hourly bars for the watchlist; Yahoo 216 symbols daily, Alpaca 117, both newest 2026-12-04 | `data/cache/store/<source>/<interval>/raw` file dates | Facts. Trusted. The nightly Yahoo refresh failed 92 of 211 symbols on its last run (`store/refresh_log.txt`): check which. |
| Price store, Hong Kong hourly | Futu is the preferred source | `futu/60m` newest 2026-11-19; `prices_intraday/recorder_log.txt` 2026-12-03 to 12-05: `store futu: done=0 failed=178` | **Stale for 16 days.** Futu OpenD is not answering. The 2026-11-16 decision said to check this after 1 Dec. Question 5. |
| Portfolio analyzer | Value, returns, deepest fall, risk shares, driver exposures | `analyzer.py`, `risk.py`; Brian 2026-11-11: "looks about right" | Facts about the portfolio. Trusted. |
| Price signal (BUY/HOLD/SELL) | A valuation rule: BUY when the 252-day z-score is at or below -1 or the percentile at or below 20, SELL on the mirror | `price_analysis.py:42-54` `classify_signal`; thresholds `config.py:26-31` | **Unproven.** `validate_cli` pools 20-day forward returns with a Welch t-test on overlapping days, no costs, no hold-out (`validation.py:98-168`). Its `good_indicator` flag is a report column; nothing reads it. The live label is not gated. Under milestone 3's gates this is a candidate, not a signal. |
| News model (predicted move per stock) | Similar-event mean plus ridge regression | `news/model.py`; `results.json` dated 2026-10-28, version 1, 0 proven of 271 target-horizon pairs; `news_backtest_cli.load_results` treats version 1 as nothing proven; `model/fitted.pkl` does not exist, so live predictions are NaN (`analysis.py:291`) | **Off in practice.** No prediction reaches any output. |
| Telegram alerts | Send when an event is high impact and a target's predicted 1-day move is at least 1.5% | `notify.py:224-229`; `config.py:119` | **Never sent.** `sent_alerts` holds 2 rows, both `digest`. With NaN predictions no target qualifies. Milestone 3 and 4 bars (t-stat 3, 2% after costs, 95% hit-rate confidence, 3-month live record) are not coded. |
| 11:00 digest | Up to 5 headlines, one per symbol, rotating | `news/digest.py`; `watcher_log.txt`: `digest-2026-12-04 sent` at 11:00:25, `digest-2026-12-05 sent` at 11:00:17 | A news list, no forecast. Trusted as what it is. |
| News store | 2,216,226 stories, 1,835,634 events, 243,184 high impact (13%); FinBERT tone and category on every story; 0 Haiku labels | `news.db` counts; `labels` table empty | Facts. The task text's "news already labelled" is wrong: no paid label exists yet (Task 5.5 is the first). |
| Slow signals data | Insider trades 464,095 rows (2001 on); SFC short positions 49,992 rows (2012 on); CFTC positions 6,839 rows (1986 on) | `insider_trades`, `short_selling`, `cot_positions` tables | Facts. Unused by any signal. |
| Idea tester | Drafts a shared idea as a test plan, Brian approves, a backtest or correlation test runs; 0.1% cost a trade | `ideas.py`, `rule_backtest.py` (`COST = 0.001`), `signal_vote.py`, `review_tone.py` (Spearman with permutation p-value) | A working experiment runner for single ideas. No ledger, no deflated Sharpe, no serial-correlation correction anywhere in the code (grep `sharpe|ledger|newey`: no hits). |
| Watcher | Polls EDGAR, RSS, Yahoo every 60 s; Guardian, NYT, GDELT, CISA every 15 min; scores, clusters, alerts, digest | `news_cli.py:39-42`; 56 to 60 cycles an hour on 2026-12-04 and 12-05 | Runs steadily. Six restarts since 2026-11-28 (`starting the watcher` lines), the last two today at 14:05 and 14:10. |

**The main module from day one.** The trusted set is what runs now, stated honestly:

1. The price store and the portfolio analyzer (facts).
2. The dashboard and CLI report, with every label and forecast marked **unproven**. The 2026-11-10
   decision already says Telegram stays silent until a signal passes; today it is silent because
   the model is off, which amounts to the same thing.
3. The 11:00 digest and the research-inbox route.
4. **New, and cheap: the live record.** Every day after each market's close, store the price
   rule's label and the news model's forecast (NaN today) for every holding and watchlist stock,
   with the time it was computed and the first price it could have been traded at. This is
   milestone 3's "live record" started early. It costs no API money, changes no output, and it is
   the only way to measure the two things Brian asked about: whether today's rule is right, and
   how long a signal stays tradable. Without it, three months of live record begin only after
   milestone 3 ends.

Nothing else is trusted enough to run as "the main module". A promoted signal replaces the
valuation rule only through section 3's rule.

## 2. Milestone 3 and 4 work that can start now

Milestone 2's missing piece is the labelled news history (Tasks 5.5 to 7.3). Most of milestone 3
does not need it. In order of what each tells Brian:

| Work (milestone 3 or 4 line) | Needs milestone 2? | Data in hand | What Brian learns |
|---|---|---|---|
| **Ledger file and the test bench**, proven on the source papers' numbers, a random signal failing and a planted one passing (milestone 3, "the bench is proven first") | No. Pure code and synthetic data. | none | Whether the gates are implemented right before any real signal is judged. About 2 to 3 opus worker tasks. |
| **The table**: one row per stock per day and hour with price inputs and slow signals (milestone 3, "Table") | No. News columns join later. | price store; insider, SFC short, CFTC tables | One place every experiment reads from, so results are comparable. Hong Kong hourly rows stay empty until Futu works (question 5). |
| **Round 1 on price and slow signals**: the current z-score rule, past-year winners, return to the average, the 200-day rule, insider buying, short selling, CFTC positioning | No | as above; `rule_backtest.py` and `scripts/backtest_ma_rule.py` are starting points | Whether the rule the tool shows today passes gate 2 (rank power, t 3) and gate 3 (money after fees). A fail is a result: the label would then show "no signal proven" and the rule stays unproven on the dashboard. |
| **Market-level news event study** by FinBERT category, tone and source count, on ^HSI and ^GSPC (milestone 3, "news signals in the first round") | Partly. Index targets need no story-to-stock link; 1.84 M categorised events exist. Per-stock news needs the links (job 276) and the Haiku labels. | `events`, `scores`, index bars | Whether any news kind moves the market at 1 hour, 1 day or 5 days once the event-day correction is applied. `results.json` 2026-10-28 found 0 of 271 pairs proven with a weaker test; this round says why, with the proper method. |
| **Live record** (section 1, item 4) | No | price store, current rule | How often today's labels were right, and the delay from compute to first tradable price. Starts the 3-month clock. |
| **Milestone 4 sizing code**: 25% cap, HK$10,000 minimum, whole board lots, fee table cost, "weakest holding to trim" | No | `fees.py`, `accounts.py` | Nothing sent; unit-tested code waiting for a proven signal. Brian's account choice (milestone 4, first line) is his, so it waits. |
| **Per-stock news signals** (event type, severity, novelty) | **Yes**: links (job 276) and Haiku labels (Tasks 5.5, 7.2, 7.3) | after milestone 2 | Whether labelled news predicts single stocks. This is the one line that must wait. |

What does not start: anything sent to Telegram as advice, and the regression that combines
signals (it needs passed signals first).

## 3. How background experiments feed the main module

- **The gates stand.** The five gates and the alert bar in `docs/milestones.md` and
  `docs/decisions.md` ("Milestone 3 test rules") are the promotion rule. Nothing here loosens
  them.
- **The ledger** is one tracked file, `docs/ledger/signals.csv` (proposed name): one row per
  test of a signal variant, written before the run (signal, reason, horizon, stocks, date, who
  asked), then the gate reached and the result. Its row count is the number of tries that
  deflates every Sharpe ratio. Failures stay.
- **A result** is a report file `docs/study-results/<date>-<signal>.md` with the gate table,
  plus a picture readable on a phone, as `docs/research/2026-11-28-shared-ideas-backtest.md`
  already does. The orchestrator sends Brian one card per finished round, not per test.
- **Promotion.** A signal that passed all five gates and has three months in the live record
  becomes a line in a small tracked file the watcher and report read (proposed
  `config/signals.json`: name, version, gate report path, horizons it may alert on). Only
  signals in that file set labels or send alerts; everything else shows as unproven. Adding a
  line is Brian's "ok" on the card. Demotion when the live hit rate falls below the bar is the
  default; Brian may change it.
- **Where results show.** A fourth dashboard tab, Experiments, beside Report, Portfolio and News
  (`app.py:327`): the ledger with each signal's gate, the live record's hit rate so far, and the
  latest report link. The CLI report gets one line: "signals proven: N".
- **Separation.** Experiment code lives under `stock_advisor/bench/` and runs as queue jobs or
  worker tasks; the watcher, report and dashboard never import it. They read only the ledger,
  `signals.json` and the live record. So a failed experiment cannot break the main module.
- **Heavy runs** go through the job queue as now, at rank 3 behind the games. Section 0 shows
  what that costs in waiting; question 1 covers the one job that matters today. Light runs
  (one thread, under an hour) could run inside the worker task instead; that is Brian's rule
  to relax, so the default keeps the queue.

## 4. "Acted upon within its associated timestamp": the delay today and what must change

**Measured.**

| Step | Today | Evidence |
|---|---|---|
| Poll of EDGAR, RSS feeds, Yahoo headlines | every 60 s | `news_cli.py:39` `FAST_INTERVAL = 60.0`; 56 to 60 cycles an hour in `watcher_log.txt` on 2026-12-04 and 12-05 (so a cycle takes 60 to 65 s including scoring) |
| Poll of Guardian, NYT, GDELT, CISA | every 15 min, side thread | `news_cli.py:40`, `SlowPoller` |
| Score, cluster, analyse, alert | inside the same cycle | `news_cli._cycle`; `TelegramNotifier.__call__` |
| Model refresh | every 6 h | `news_cli.py:41` |
| Digest | 11:00 Hong Kong time; sent 11:00:17 and 11:00:25 on the two days it has run | `digest.py:28`; log lines above |
| Publisher's delay (story written to story in feed) | **not measurable**: `items` has no fetched-at column, only `published_at` (`store.py:18-30`) | schema |
| News to Telegram, end to end | **not measured**: no alert has ever been sent | `sent_alerts` |

So the tool's own delay for a fast-source story is at most about 2 minutes (one poll gap plus one
cycle), and up to 16 minutes for a slow source, before the publisher's own lag. The RSS feeds
are official sources (HKMA, SFC, news.gov.hk, RTHK, HKFP, BBC, Federal Reserve, CISA, USGS;
`rss_feeds.py`); their lag behind the first wire headline is unknown and is the number that
decides the 1-hour horizon.

**Per horizon.**

| Horizon | When the signal is still tradable | Fits today's path? |
|---|---|---|
| 1 hour | Within minutes of the news, during the session. An event outside hours starts at the next open (`reactions.py:4`), so an overnight story is tradable at 09:30 Hong Kong or 22:30 Hong Kong time (US winter). | Only for fast sources, and only once Hong Kong hourly bars are live again (Futu, question 5). The 15-minute sources cannot serve it. |
| 1 day | Before the next close | Yes, with margin. |
| 5 days | Within the day | Yes. A daily job after each close is enough; this is the label the dashboard shows (decision 2026-11-10). |

**What must change** (none of it needs milestone 2):

1. Add `fetched_at` to `items` and log `alert latency` (published to sent) per alert. Then the
   delay is a number in the live record, not an estimate.
2. Each alert and each live-record row names the time it was computed, the first tradable bar,
   and the horizon's end ("tradable from 09:30, judge at 5 trading days"). `window.py` already
   gives the typical peak time of similar events for the "exit within" line.
3. Only fast sources may feed a 1-hour signal; slow sources feed 1-day and 5-day. A source
   column in the table makes this a filter, not a rule in prose.
4. Fix the two stale feeds first: Futu (Hong Kong hourly) and the 92 failing Yahoo symbols.
5. Later, if a 1-hour signal ever passes: a faster poll for EDGAR and RSS (the cycle is bounded
   by `PROCESS_LOOKBACK` and the 2,000-item scoring cap, `analysis.py:516-553`, so 30 s is
   realistic), and a direct wire (none free is known).

## 5. The Fable managing session

**Facts.**

- The orchestrator session already runs on Fable: `orchestrator-session\.claude\settings.json`
  has `"model": "fable"` (Brian, 2026-11-16), compacts at 30% of context. It is Brian's one
  contact for every project.
- Brian retired the pinned per-project sessions on 2026-11-26 ("I'm not retiring the project,
  only the pinned session"); requests go through workers since then.
- Worker runs, last 30 days (`orchestrator\durations.ps1`): stock 68 runs, median 6.3 min, p90
  60 min (sonnet 58, opus 10, fable 0 before today). All projects: fable 61 runs, median 23.4
  min, p90 134 min; opus 271 runs, median 23 min; sonnet 586 runs, median 5.5 min. Worker runs
  across projects: 23 to 73 a day in the last week.
- Cost here is time on Brian's Ultra plan, not dollars: a Fable minute counts against the Fable
  limit, and the working agreement already says what to do when it is hit (switch to opus).

**Options.**

| | A. Orchestrator session also leads stock research | B. A second standing Fable session, "stock lead" | C. Fable as a recurring worker task: "round review" (recommended) |
|---|---|---|---|
| Where it runs | the existing orchestrator session | a new pinned session in the stock repo | headless worker, model mark `(fable)`, like Task R14 today |
| What it does | after each round's results, writes the next round's tasks into a stock plan | reads results, keeps the ledger honest, writes the next round, asks Brian through the inbox | the same, once per round; each run re-adds the next "round review" task behind the round's tasks |
| Who starts research and experiments | the tick starts sonnet or opus workers for each task; heavy runs go to the queue | the lead dispatches helpers itself (Agent tool, up to 4) and queues jobs | the tick starts workers for the tasks the review wrote; the review itself may dispatch read-only research helpers within its run |
| What stays with workers and the queue | everything that builds or runs | building; the lead only plans and judges | everything; the review only plans and judges |
| Fit with the orchestrator session | one session, more load on it | two sessions can both edit the plan; needs a rule (lead writes the rounds plan, orchestrator writes requests.md) | one session for Brian; the review is one more task line |
| Cost per week, measured basis | about 0 extra sessions; each round review is one Fable turn inside a session already running (not separately measurable) | one Fable session alive plus compactions; at the measured fable median of 23 min a run, 5 reviews a week is about 2 Fable hours, before chat with Brian | 1 to 3 Fable runs a week at 23 min median, about 0.5 to 1.5 Fable hours; workers as today (sonnet 5.5 min, opus 23 min median per task) |
| Open mind, continuity | the orchestrator's context is shared across projects and compacts often | best continuity in chat | continuity lives in the ledger, the study results and the plan, which is where the working agreement puts it anyway |
| Risk | the orchestrator session grows further; its compaction already runs at 30% | pinned sessions were retired for a reason; plan-file conflicts | a review that writes a bad round wastes worker runs until the next review |

**Recommendation: C**, with the orchestrator session unchanged. It gives Brian the Fable judgment
he asked for at every decision point (what to test next, what passed, what to promote), keeps one
contact session, and costs the least. If Brian wants a Fable chat he can talk to about the
stock strategy, B is the honest alternative and the plan-file rule above makes it safe.

Under C the shape is: a new plan `docs/plans/<date>-signal-rounds.md` (written only after
Brian's answers below) with the bench, the table, the live record and round 1; its last task is
`round review (fable)`, which reads the ledger and results, writes round 2's tasks and the next
review task, and puts the promotion choices, if any, into the inbox.

## Questions for Brian (also in `docs/inbox.md`)

1. **May the story-linking job run now, ahead of the game jobs?** Default: yes, re-added with
   one thread, in the day.
2. **May milestone 3's bench, table, round 1 and the live record start now, beside milestone 2?**
   Default: yes; per-stock news signals still wait for milestone 2.
3. **Which form should the Fable managing role take?** Default: C, a recurring Fable "round
   review" task; the orchestrator session stays the one contact.
4. **Should the live record start now, before any signal is proven?** Default: yes; nothing is
   sent.
5. **Will you start Futu OpenD again, or should Hong Kong hourly bars wait?** Default: you start
   it; a worker then checks the fetch.
