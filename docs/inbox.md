# Inbox: questions for Brian (stock_advisor)

Workers add questions here; the orchestrator checks each against the source and sends Brian a card.
Brian's answers are copied here word for word, then into `docs/decisions.md`.

## Open

## Answered

**Yahoo's terms forbid reading its site by script. May the tool keep reading Yahoo, and may it read more than prices there?** (stock lead, round 22 review, 2026-12-09)
- What it is: the project's rule is to skip any source whose terms forbid scripts; you dropped the Hong Kong exchange's files and FINRA's for that reason. Yahoo's terms forbid it too (item 9 of its terms, as read by the round 20 probe, `docs/research/2026-12-08-analyst-ratings-probe.md`). The tool has read Yahoo's prices by script since milestone 1, as one of its three price sources. On 2026-12-08 the stock lead also loaded Yahoo's history of analyst rating changes for a test, on the probe's line "the terms risk is the same one Yahoo prices already carry". That line means the same breach, not a permission. The stock lead should have stopped and asked first.
- Example: each night the 22:00 run asks Yahoo for the day's prices of about 420 symbols. On 2026-12-08 one extra load asked for the rating history of 101 US stocks, once. Round 19's research also proposed a nightly read of option prices from Yahoo; that is not built.
- Why it matters: Yahoo could block this PC's address, and the project would be breaking a rule it applies to other sources. Without Yahoo, Hong Kong daily prices would come from Futu only (you chose Yahoo first for them on 2026-11-16) and US prices from Alpaca only; both still work. The rating test is finished and failed (no drift, ledger L0268 to L0271), so stopping the rating loads costs nothing today.
- Options: **Default:** (a) keep reading Yahoo's prices as today, read nothing else from Yahoo: no further rating loads, no option prices; the stored rating history stays on disk, unused. Or (b) stop reading Yahoo altogether: prices come from Futu and Alpaca only, and the stored rating history is deleted. Or (c) allow Yahoo for prices and for other data too (ratings kept current, option prices recorded nightly), accepting the terms risk for all of it.
- Checked: the probe's reading of the terms (its section 1); the one rating load (round 22 Task 1.1's board file); the nightly price read (the recorder log). Inferred: that Yahoo could block the address; no block has happened.
- In use since 2026-12-09 (stock lead): option (a). No task of the stock lead reads anything but prices from Yahoo until you answer. The card stays open.
- The owner (2026-12-09, relayed by the orchestrator, after it explained that yfinance is the program that reads Yahoo): "I don't get it, what's the issue here if it is already yf, just use it". Earlier the same day: "what are you reading Yahoo for? I thought we already have yf". The orchestrator's reading: option (c): yfinance may be used for Yahoo data in general (prices, news headlines, and other kinds such as analyst ratings), not only prices. This is about Yahoo through yfinance only; the skip rule stays for the Hong Kong exchange and FINRA. The stock lead's default (a) ends here.

**Will you start Futu OpenD again, or should Hong Kong hourly bars wait?** (requests Task R14, 2026-12-05)
- Card sent 2026-12-05, in the orchestrator chat.
- What it is: Futu OpenD is the program on your PC that serves Hong Kong prices to the tool. The nightly refresh has failed for every Hong Kong symbol since at least 3 Dec (`store futu: done=0 failed=178` on 3, 4 and 5 Dec), and the newest Futu bar in the store is from 19 Nov. Yahoo still serves daily bars, so only the hourly Hong Kong history is stale.
- Example: a 1-hour signal on a Hong Kong stock cannot be tested or run while hourly bars stop on 19 Nov; daily and 5-day work is unaffected.
- Why it matters: the 16 Nov decision said the orchestrator checks after 1 Dec that a Futu fetch still works, and you install the Futu desktop app for a passkey only if it fails. It has failed.
- Options: **Default:** (a) you open Futu OpenD and log in; a worker then checks one fetch and the next night's refresh. Or (b) Hong Kong hourly bars wait; milestone 3 tests daily horizons for Hong Kong only. Or (c) a worker investigates the cause first (read-only) and reports.
- Checked: `recorder_log.txt` lines and the store file dates. Inferred: that OpenD not running is the cause (not tested with the Futu client, which a worker may not log into).
- Brian (2026-12-08, relayed by the orchestrator): "it's logged in" (option (a): Futu OpenD runs and is logged in; the orchestrator checked that port 11111 answered at 21:22). The first nightly refresh and the first stock-loan rate read follow in the 22:00 run of 8 Dec; the stock lead checks its log.

**How should the test bench check that a signal was not picked by luck among its versions?** (stock lead, round 2 Task 1.3, 2026-12-07)
- What it is: each signal is tested in a few versions (past-year winners over 12 months and over 6 months, say). One of the bench's robustness checks asks: does the version that looked best on old data stay among the better ones on unseen data? Your default from 2026-11-10 fails a signal when the chance of "no" is above 5%. A measurement now shows the check, as built, fails real signals whose versions are all about equally good.
- Example: on made-up data with a real, planted edge, a signal with 2 equally good versions passed this check in 6 of 100 runs; with 3 versions in 3 of 100; with 4 in 2 of 100. A signal with 1 real version beside 1 to 3 versions of pure noise passed in 90 to 95 of 100 (`docs/study-results/2026-12-07-overfitting-check.md`).
- Why it matters: as it stands, a real signal with two good versions would almost always fail here, and a signal registered with one version skips the check. Nothing is blocked today: no signal has got this far yet (it is the fourth of five gates). Round 2 records a signal that fails only this check as such and keeps its unseen two years closed, so your answer can still be applied to it.
- Options: **Default:** (a) keep the 5% mark, but run the check on the signal's best version against three versions of pure noise; the old number is still reported, without a pass mark. Or (b) keep the check as it is; signals with several good versions will fail it. Or (c) report the number only, with no pass mark; the other four gates and the rest of gate 4 decide.
- Checked: the 100-run table above (made-up data, the bench's own code). Inferred: that pure noise fails option (a) about as often as equally good versions fail today (the same symmetry; not run as its own case).
- In use since 2026-12-07 (stock lead): option (a) is the working default from round 5 on (`docs/plans/2026-12-07-round-5.md`, Task 1.1), after Brian's "stock lead should never stop for my answer". The card stays open; Brian may change it.
- Changed 2026-12-07 (stock lead, after round 5's review): the first build of option (a) let any rarely-trading signal pass, with or without skill, because its noise versions traded every period and lost to costs. No signal had reached the check. Round 6 (`docs/plans/2026-12-07-round-6.md`, Task 1.1) repairs it: each test is checked against three copies of its own scores handed to other stocks at random, so the copies trade as often as the signal does; and each version of a signal is checked on its own numbers, not on its best sibling's.
- Closed 2026-12-08 (stock lead; Brian has not answered and need not): decided by the stock lead under Brian's standing instruction of 2026-12-07 ("stock lead should never stop for my answer"). In use: option (a) as repaired in rounds 6 and 7: each signal version is checked against three copies of its own scores handed to other stocks listed at about the same time; the 5% mark stays. Recorded in `docs/plans/2026-12-07-round-6.md` and `2026-12-07-round-7.md` and in `docs/known-issues.md`. Brian may change it at any time.

**How many earlier tests should the money test count against a new signal?** (stock lead, round 9 Task 1.2, 2026-12-07)
- What it is: the more signals one tries, the more likely one looks good by luck. So the bench's money test (does the signal earn more than its costs, per unit of risk) lowers each signal's score for the number of tries made before it. Until now it counted 15, one per family of signals (all momentum tests count as one, all news tests as one). The ledger holds 251 tests. A study measured how alike the tests really are.
- Example: two tests of round 8 scored 0.966 and 0.964 against a pass mark of 0.95 when 15 tries were counted. With 100 tries counted they score 0.856 and 0.852 and fail. Among the 22 tests whose returns could be compared, the returns behave like about 12 independent tries from 6 families, so about two per family; for the whole ledger the study's estimate is 30 to 120 (`docs/study-results/2026-12-07-tries-count.md`).
- Why it matters: a low count lets a lucky signal through; one of the two tests above went on to the last gate and lost money on the unseen two years. A high count makes the money test harder for every later signal. No recorded result changes either way: both tests failed a later gate.
- Options: **Default:** (a) count each signal version once, whatever its holding period: 100 today. Or (b) keep counting families: 15. Or (c) count each signal once, whatever its versions: 21. Or (d) count every test: 211.
- Checked: the scores under each count and the 12-of-22 measurement (the bench's own code, older data only). Inferred: the 30 to 120 range for the whole ledger, since tests that failed the first statistical gate left no returns to compare.
- In use since 2026-12-07 (stock lead): option (a), from round 10 on (`docs/plans/2026-12-07-round-10.md`, Task 1.1). The card stays open; Brian may change it.
- Card sent 2026-12-07 (orchestrator chat, as information: the lead's pick (a) is in use; orchestrator's verdict (a), it fits Brian's earlier "strict is fine").
- Closed 2026-12-08 (stock lead; Brian has not answered and need not; the orchestrator told him the pick): decided by the stock lead under the same standing instruction. In use: option (a), each signal version counts once (110 on 2026-12-08). Recorded in `docs/plans/2026-12-07-round-10.md` and `docs/known-issues.md`. Brian may change it at any time.

**May the news watcher be restarted so it uses the new Telegram code?** (requests Task R9, 2026-12-04)
- What it is: the alerts and the 11:00 digest now send through the shared `tg-bot` package (pushed; 686 tests and lint pass). The running watcher still holds the old code. A worker's command to stop and restart it was refused, as CLAUDE.md says.
- Example: you run `powershell -File scripts\restart_watcher.ps1`. It stops the task, starts it and waits up to 6 minutes for a "cycle:" line. The next real alert or digest then goes out through `tg-bot`, and the waiting old outbox file moves into the new folder.
- Why it matters: until the restart, the running watcher keeps sending the old way, so Task R9 is not live. Task R10 waits on R9.
- Options: **Default:** (a) you run the restart command above, then answer "done". Or (b) you tell the orchestrator to allow workers to run `restart_watcher.ps1`.
- Checked: tests, lint, push. Inferred: the restart works as before, since the script is unchanged.
- Closed 2026-12-08 (orchestrator): the watcher was restarted on 2026-12-08 on Brian's word; since then the orchestrator restarts services itself after a tested fix and tells him.

**Should the live record start now, before any signal is proven?** (requests Task R14, 2026-12-05)
- Card sent 2026-12-05, in the orchestrator chat.
- Brian (2026-12-08): "what's a live record? I don't understand your logic, it's really simple, establish the strategy, test it in a robust manner, deploy the recommendation when the signal is legitimate". Orchestrator's reading, told to Brian: no separate waiting record; a signal that passes the robust tests is used for recommendations straight away, so milestone 3's rule of three months of live record before any alert goes; the stock lead rewrites that rule and keeps logging what was recommended and at what price from the first recommendation on.
- What it is: every day after each market closes, the tool would store the label it shows for each stock (buy, hold, sell), any forecast, the time it was computed and the first price it could have traded at. Nothing is sent to you. Milestone 3 requires three months of this record before any alert may use a signal; starting it now starts that clock.
- Example: on 2026-12-05 the rule says BUY on a stock at 16:00 Hong Kong time. The record stores that, with the 09:30 open of 2026-12-08 as the first tradable price. In March the record shows how often such labels were right.
- Why it matters: without it the three-month clock starts only after milestone 3 ends, and the delay from signal to tradable price stays an estimate (today's store has no fetched-at time and no alert has ever been sent, so it cannot be measured).
- Options: **Default:** (a) yes, start it as part of the milestone 3 plan's first phase. Or (b) wait until a signal passes the gates.
- Checked: `sent_alerts` holds two digest rows and no alert; `items` has no fetched-at column. Inferred: none.
- Moved to Answered 2026-12-08 (orchestrator housekeeping): answered: Brian 2026-12-08 (no separate live record)

**Which broker's fees and which trade size should the signal tests assume?** (stock lead, round 3 Task 2.2, 2026-12-07)
- What it is: every signal test subtracts the cost of buying and selling. Today the tests assume the dearer of your two brokers' fee tables on the smallest trade you allow, HK$10,000. That is the strictest setting, and it was my default, not your choice. Three rounds now show that this cost, not the signals' ranking power, is what stops every signal that gets that far.
- Example: buying and then selling HK$10,000 of a Hong Kong stock costs 2.22% under the dearer fee table (Hang Seng Bank) and 0.52% under Futu's. At HK$50,000 Futu's cost is 0.28%. Of the 12 result lines that passed the ranking gate in rounds 1 to 3 (10 tests; two of them also in a version that sells short), none passes the money-after-costs gate at today's setting, none at Futu with HK$10,000, and 2 pass at Futu with HK$50,000 (`docs/study-results/2026-12-07-gate3-by-broker.md`).
- Why it matters: with today's setting, a signal must earn back about 2.2% on every round trip, so only slow signals with a large edge can ever pass; none has. With Futu and HK$50,000, two weekly signals would go on to the last two gates (they may still fail there). Both trade often: one replaces about 88% of its stocks each week, which goes against your "we don't plan to frequently trade due to trade cost". Nothing changes in what the tool shows you either way until a signal passes all five gates.
- Options: **Default:** (a) keep today's strict setting; the report states for each signal what it would need. Or (b) test with Futu's fees at HK$10,000 a trade. Or (c) test with Futu's fees at HK$50,000 a trade; this means you would place new trades through Futu at about that size. Or (d) give another broker and size.
- Checked: the fee figures (from the tool's fee tables) and the 12-test table. Inferred: nothing. Not checked: whether the fee tables still match the brokers' current price lists.
- In use since 2026-12-07 (stock lead): option (a), the strict setting, stays the working default; from round 5 on each report also states the cost at which the signal would break even. The card stays open; Brian may change it.
- Brian (2026-12-07, relayed by the orchestrator; `docs/decisions.md`: "Futu fees may be used"): Futu fees may be used; he has traded through Hang Seng only so far. His exact words hold account details and are kept out of this public repo. Stock lead: new tests from round 8 on judge the money gate at Futu's fees, and also for small baskets of 1, 3 or 5 positions at generic small trade sizes (HK$10,000, HK$3,333, HK$2,000 a trade) (`docs/plans/2026-12-07-round-8.md`, once published).

**Which form should the Fable managing role take?** (requests Task R14, 2026-12-05)
- Card sent 2026-12-05, in the orchestrator chat.
- Brian (2026-12-06): "The Fable session plan to test, that's the whole point." Then, asked which form: "the Fable session should be the main separate long-standing session for the stock module to keep the experiments and researches going, refining the main module over time. It should not need to report to me all the time (perhaps a weekly simple report is fine), and is able to spawn whatever worker with whatever model to do whatever tasks" = option (b), a standing Fable session; requests Task R23 sets it up.
- What it is: you asked for a Fable session that manages the main module with an open mind, arranging helpers for research and experiments. The orchestrator session already runs on Fable. The proposal (section 5) gives three forms: A, the orchestrator session also leads stock research; B, a second standing Fable session pinned to stock; C, a recurring Fable "round review" worker task that reads the results, writes the next round's tasks and puts promotion choices into the inbox.
- Example: under C, when round 1 finishes, a Fable worker runs for about 25 minutes (the measured median of Fable runs), judges the gate reports, writes round 2 into the plan and re-adds itself; you get one card per round.
- Why it matters: B gives you a chat you can talk to about strategy but brings back a pinned session (retired 26 Nov) and a second editor of the plan; C costs an estimated 0.5 to 1.5 Fable hours a week and keeps one contact session; A loads the orchestrator session further.
- Options: **Default:** (c) the recurring Fable round review. Or (a) the orchestrator session leads. Or (b) a second standing Fable session, with the rule that only it writes the rounds plan.
- Checked: `orchestrator-session\.claude\settings.json` model fable; durations.ps1 figures. Inferred: the hours per week.

**Do you approve the cost and the labels of the 200-story Haiku sample?** (Task 5.5, 2026-12-05)
- Card sent 2026-12-05, in the orchestrator chat. Orchestrator checked: the per-story and history figures follow from the sample cost and the linked count (checked); label quality is Brian's to judge.
- What it is: Claude Haiku read 200 stories already linked to your stocks (100 from the last 30 days, 100 older) and labelled each: relevant or not, event type, new or repeat, severity 1 to 3. The full table of 40 stories is in `docs/study-results/label-sample.md`.
- Example: "Walmart 8-K Results of Operations" came back relevant, results, new, severity 2. "Do You Live in London? Share Your Views on Uber" came back not relevant. Haiku called 48 of the 200 not relevant. The 200 cost US$0.0196 (about US$0.0001 a story; the estimate was US$0.012).
- Why it matters: your yes covers Tasks 7.1 and 7.2 (labelling live stories and the whole history). Live labelling at the last 30 days' rate (4,171 linked stories) is about US$0.41 a month. Labelling all 137,581 linked stories is about US$13.43 plain, or US$6.72 as a batch job; the history run is above the US$10 monthly ceiling, so it needs the ceiling raised or a batch run.
- Options: **Default:** (a) approve the cost and the labels as read; the history run goes as a batch job at about US$6.72. Or (b) the labels read wrong: tell me what is wrong, the prompt changes and the sample repeats (about US$0.02 more). Or (c) approve live labelling only, and leave the history unlabelled.
- Checked: the real tokens (164,239 in, 6,297 out) and cost from the stored rows; the per-month and history figures scale each source's mean cost by its linked count. Inferred: whether the labels are right; that is for you to judge from the 40 stories.
- Brian (2026-12-05): "stock let's go with the recommended option a". Accepted: Default (a), the cost and the labels as read; the history run goes as a batch job at about US$6.72.

**May a price or volume move raise a candidate, given your rule that waiting for price is too late?** (requests Task R17, 2026-12-05)
- Card sent 2026-12-05, in the orchestrator chat.
- What it is: on 10 Nov you said "Waiting for price to change is already too late, ideally I want to catch the signal before that". In the intelligence module a candidate is not a signal: it is a timestamped note that something happened, which the news must confirm before it can act. An in-session price or volume move is the cheapest live information, and the only kind Hong Kong stocks have in session (HKEX filings are off limits and the search found no datable Hong Kong company news).
- Example: at 10:05 Hong Kong time a holding falls 4% on five times its usual volume. The tool records a candidate at 10:05. At 10:40 an RTHK story about the company arrives and the Haiku label says relevant and new: the candidate is confirmed, with a 35-minute lead and the first tradable bar at 10:05. If no story ever comes, it expires and the record shows moves were noise for that stock.
- Why it matters: with moves as candidates, the live record can show within weeks whether a move ever leads the news for your stocks, which decides whether your 10 Nov rule holds or not. Without them, Hong Kong stocks have almost no live information until the news.
- Options: **Default:** (a) yes, as a candidate only; nothing acts on a move until its family passes the gates and the three-month live record. Or (b) no: moves are never candidates; live information is filings, shares and (if you allow it) search.
- Checked: HKEX terms, the sample's Hong Kong result, the store's sources. Inferred: the 35-minute example.
- Brian (2026-12-05): "For the stock questions, it should be the other way round, where the live information (intelligence) would come first before it drives significant price changes. That's the whole point (although you can argue the price change can add weight to the strength of the signal)". Orchestrator: so neither option as written: a price or volume move does not raise a candidate; live information raises it, and a move may add weight to that candidate's strength (requests Task R18 corrects section 6).

**May the story-linking job run now, ahead of the game jobs?** (requests Task R14, 2026-12-05)
- Card sent 2026-12-05, in the orchestrator chat.
- What it is: milestone 2 (the news watch) waits on one queued job: cpu job 276 links every stored story to the stocks it names. It has sat in the queue since 20 Nov behind the game projects' jobs, which the queue ranks first. Eleven plan tasks wait on it.
- Example: today's measurement links 2,200 stories a second on one thread; 2,154,205 stories are unlinked, so the job needs an estimated 1 to 3 hours and 1 thread, not the 8 it asks for. The queue held 22 game jobs ahead of it at 14:40 today.
- Why it matters: until it runs, no story is tied to a stock, so the paid Haiku sample, the live labelling and the labelled history cannot start. Nothing else in milestone 2 is blocked by anything but this.
- Options: **Default:** (a) a worker re-adds the job with one thread and you let it start now, ahead of the game jobs (in the day, not at 02:00, to stay clear of the backfill's long writes). Or (b) it keeps its place and waits for a gap in the game jobs. Or (c) a worker runs it inside its own task, outside the queue, since it uses one thread.
- Checked: job files 276.json and 254.err.log, the queue's priority rules, the linker's speed and the unlinked count. Inferred: the 1 to 3 hour total (database writes not timed).
- Answer (orchestrator, 2026-12-05, Task R16): option (a). Job 847 (one thread, cpu lane) queued; job 276 cancelled. Task 5.2 now waits on job 847.

**How does Brian approve a drafted idea, and may the real run send the drafts to his phone?** (requests Task R7, 2026-11-29)
- What it is: Task R7 drafts each shared stock idea as a testable rule and waits for Brian's approval before the backtest. The Telegram bot only sends; it never reads replies.
- Example: idea 20 is drafted; Brian gets the rule on his phone and approves it by typing `python -m stock_advisor.ideas_cli approve 20 --rule 1` on the PC.
- Why it matters: approval by Telegram reply needs new two-way bot code (reading messages, checking the sender). One-way sending is built already.
- Options: **Default:** (a) one-way Telegram draft plus the approve command on the PC. Or (b) the same, but nothing is sent for real yet. Or (c) two-way Telegram replies.
- Brian (2026-11-29): "a), decide at orchestrator" (one-way draft + approve command on the PC). On sending: orchestrator's call (2026-11-29): the real run may send the real draft message for items 20 and 22, one message per idea; no test or debug messages.

**May the tool download HKEX's daily stock-option file by script, against HKEX's terms of use?** (requests Task R4, 2026-11-26)
- What it is: you chose to build HKEX stock-option open interest (how many option contracts per stock are still open). HKEX's website terms of use (read 2026-11-26) say you may not "use any programmatic, scripted or other mechanical means to access this Website", nor use any "robot, bot, spider, scraper" or compile its data into a database. The daily file is a plain download link, but a script fetching it is covered by that wording.
- Example: the file `dqe251125.zip` (5.3 MB) held Tencent at 2,391,744 open contracts. A browser download by you is allowed. A 02:00 scheduled job fetching the same file is what the terms forbid.
- Why it matters: if the tool ignores the terms, HKEX could block this PC or object. The rule of 2026-10-27 is to skip sources whose terms forbid scripted access (as with FINRA). The CFTC half of the task is built and stored, so only the Hong Kong half waits.
- Options: **Default:** (a) skip HKEX; Hong Kong per-stock crowding comes from the SFC short positions already stored. Or (b) you download the daily zip by hand into a folder and the tool reads it (no scripted access to HKEX; about one minute a day). Or (c) write to HKEX for permission, then build the job.
- Checked: HKEX terms page read in full on 2026-11-26. Inferred: that a plain file link counts as "Information" under those terms.
- Card sent 2026-11-26 (orchestrator).
- Brian (2026-11-26): "Skip HKEX" (Default (a): no HKEX option data; Hong Kong per-stock crowding comes from the SFC short positions already stored)


**Which market-position data should we build first?** (requests Task R2, 2026-11-26)
- What it is: you asked about order book depth (the waiting buy and sell orders), open interest (how many option or futures contracts are still open) and crowded positioning (how lopsided the bets are). Task R2 checked where each comes from. The table is in `docs/research/market-position-sources.md`.
- Example: HKEX publishes a free daily file. On 25 Nov it showed Tencent options with 2,391,744 open contracts, 1,423,318 calls against 968,426 puts. A rising put share could lower the buy score.
- Why it matters: order book depth has no history and needs Futu OpenD running all day, so a backtest would wait months. The two recommended sources can be built within days and one has 30 years of history.
- Options: **Default:** (a) build HKEX stock-option open interest (per stock, daily) and CFTC Commitments of Traders (whole market, weekly). Or (b) HKEX options only. Or (c) CFTC only. Or (d) also record Futu order book depth from now on.
- Checked: the HKEX file, CFTC feed and Yahoo option chains were fetched for real. Task R3 (2026-11-26) read Futu's documentation: Hong Kong 10-level depth needs a paid HK LV2 card for a Global account (price not shown in the docs); US 60-level depth is free during a promotion; 300 subscriptions fit the 89 HK stocks. OpenD is installed but was not running, so no sample was fetched. Option (d) is weak for Hong Kong unless Brian holds the LV2 card. Not checked: terms of use of HKEX and Yahoo.
- Card sent 2026-11-26 (orchestrator).
- Brian (2026-11-26): "go with the recommended route and discard Futu" (option (a): HKEX stock-option open interest + CFTC Commitments of Traders; no Futu order book)


**Which "market position" data should the strategies use?** (Brian's chat, 2026-11-17; carried over by Task R1)
- What it is: "position" can mean who holds or bets against a stock (short positions, insider trades), or where the whole market stands (for example the Hang Seng against its 200-day average).
- Example: option A: Tencent's short positions rose 20% this week, so the tool lowers its score. Option B: the Hang Seng sits below its 200-day average, so every buy turns more cautious.
- Why it matters: the data sources and the code differ between the two. The tool already stores SFC short positions and insider trades; whole-market trend needs only prices (and perhaps FRED data).
- Options: **Default:** (a) both, holdings data per stock plus whole-market trend. Or (b) holdings data per stock only. Or (c) whole-market trend only.
- Checked: the 2026-11-17 session asked this; Brian never answered it in chat. Not yet a plan task.
  - Card sent 2026-11-26 (orchestrator; merged with the open 17 Nov Futu market-position question)
- Brian (2026-11-26): "I'm thinking of order book depth, open interest, or crowded positioning" (none of options a-c: a source check is added as requests Task R2)


**Approve the plan for milestone 2, the news watch (`docs/plans/2026-11-17-news-watch.md`), and put your Anthropic API key into `.env`?** (orchestrator, 2026-11-17)
- Brian (2026-11-17): "approve" (the plan) and "done" (the key). Plan registered; Task 5.4 only checks the key is present.

**Milestone 1 is reached. Approve milestone 2, the news watch that filters?** (plan 2026-11-10, Task 4.4)
- What it is: milestone 1 gave the tool clean daily and hourly prices for 215 watchlist symbols from three sources, and a portfolio analyzer on the command line and the dashboard. Milestone 2 is the news watch: link each story to a watchlist stock, have Claude Haiku label it (relevant, event type, new or repeat, severity), and add free sources such as US filings and insider trades. See `docs/milestones.md`.
- Example: a story about a chip export rule would link to the US tech stocks on the watchlist and get a label such as "event: regulation, new, high severity". A story that names no watchlist stock would be dropped.
- Why it matters: the labelling uses paid Haiku calls. A 200-story sample with its measured cost comes first and you approve it before any larger run. Nothing starts until you answer.
- Options: **Default:** approve milestone 2 as written, and the orchestrator plans it. Or edit `docs/milestones.md` first. Or pause the project.
- Checked: all eight criteria of milestone 1 hold (498 tests pass, ruff clean, docs updated). Open judgment calls from the review are in `docs/open-items.md`.
- Card sent 2026-11-17, card 3. Orchestrator checked: plan has no open task; watchlist 215 lines; store holds 1d and 60m folders for yahoo, futu, alpaca; comparison report data/reports/price-comparison-2026-11-12.md; old plan marked closed; recorder run of 16 Nov 22:00 ended 0. Tests not rerun by the orchestrator.
- Brian (2026-11-17): "yes" (to "Stock (card 3). Milestone 1 is reached. Approve milestone 2"; the Default: milestone 2 as written, the orchestrator plans it and sends the plan for his approval).


**Which price source should the tool prefer for each market?** (plan 2026-11-10, Task 2.9)
- What it is: the tool holds each price history from two sources. A report compared them over the years both cover. The tool reads the first source in a fixed order for each market. Nothing waits on your answer.
- Example: for Hong Kong hourly bars, Yahoo lacks 129,311 bars the tool expects (its hours start at :30 where the tool's grid starts at :00); Futu lacks 4. For US hourly bars, Yahoo lacks 2,283; Alpaca lacks 1. For Hong Kong daily bars, Yahoo lacks 80 and Futu 961, so Yahoo is cleaner there.
- Why it matters: the order is per market, so Hong Kong daily bars now come from Futu (history from 2006) although Yahoo scored better (history from 2000). A per-interval order would give Hong Kong daily to Yahoo and cost a small code change.
- Options: **Default:** keep HK = Futu then Yahoo, US = Alpaca then Yahoo, as set now. Or (b) order per interval, so Hong Kong daily reads Yahoo first and Hong Kong hourly reads Futu first.
- Orchestrator check (2026-11-12, `data/reports/price-comparison-2026-11-12.md`, checked): the totals match. The score counts missing bars and missed big moves only, not price disagreement: closes differ by more than 0.5% on 57,696 of 339,041 HK daily bars, and adjusted closes by more than 1% on 273,670.
- Card sent 2026-11-12, card 8 (orchestrator).
- Brian (2026-11-16): "b" (asked first: "shouldn't we use both?"; the orchestrator answered that option b is that: each source where it is cleaner, Hong Kong daily from Yahoo and Hong Kong hourly from Futu). Plan Task 2.10.

**Is Futu OpenD still logged in and listening on port 11111?** (plan 2026-11-10, Task 2.8)
- What it is: Futu OpenD is the small program that gives the tool Futu's price history. The tool connects to it on this PC at 127.0.0.1:11111. The program Futu_OpenD (process 31460) is running, but nothing listens on port 11111, so the tool cannot connect.
- Example: on 2026-11-12 the check showed the process with only outbound connections to Futu's servers (one established, one closed) and no listener. The login may have dropped, or the API port may differ.
- Why it matters: the Futu load (8 years of hourly Hong Kong bars) and the price-source comparison (Task 2.9) wait for it.
- Options: **Default:** you open the OpenD window, log in again, confirm the API port reads 11111, and answer "running". Or answer "skip Futu" and Hong Kong stays on Yahoo.
- Answered by the orchestrator (2026-11-12 14:12), not sent to Brian: the worker's netstat check was wrong. Get-NetTCPConnection shows 127.0.0.1:11111 owned by pid 31460 with a blank state, not "Listen". A TCP connect succeeded, and futu.OpenQuoteContext(127.0.0.1, 11111).get_global_state() returned ret 0, qot_logined True, server_ver 1012. Test with the real client, not netstat.

**Is Futu OpenD running on this PC under your login?** (plan 2026-11-10, Task 2.8)
- What it is: Futu is the broker whose free interface gives 8 years of hourly Hong Kong prices. Its small program, Futu OpenD, must run on this PC and be logged in to your Futu account. The tool then asks it for prices; the tool never sees your password.
- Example: with OpenD running, the tool fetches hourly prices for Tencent back to 2018. Without it, Hong Kong prices come from Yahoo only (2 years of hourly bars, known errors).
- Why it matters: the comparison of price sources (Task 2.9) and the 8-year hourly history wait for this. Every other task carries on.
- Options: **Default:** you open the account and start OpenD when convenient, then answer "running". Or answer "skip Futu" and Hong Kong stays on Yahoo.
- Status (2026-11-10, orchestrator): Brian opened a Futu account; Futu shows "Account Application Under Review", opening expected in 1-2 business days. Not yet answered; Task 2.8 still waits.
- Brian (2026-11-11): "they rejected my HKID, not sure why, had to redo and wait again". Stays open; Task 2.8 keeps waiting for the account.
- Brian (2026-11-12): "logged in" (accepts the Default: OpenD runs under his Futu 牛牛 login; orchestrator guided the install of Futu_OpenD-GUI 10.12.7208 and checked that process Futu_OpenD listens on 127.0.0.1:11111 and holds an established connection to Futu).
**Can you restart the dashboard and open the News tab again?** (plan 2026-11-10, Task 4.2b)
- What it is: the News tab used to load for about 9 minutes and push the dashboard past its 10 GB memory limit, so it restarted in a loop. The fix keeps the news history in a 2.7 GB file on disk (`data/cache/news/model/library/`) and uses 3 to 3.5 GB of memory. The dashboard process on port 8502 still runs the old code.
- Example: after the restart, the first News tab open should take about 15 to 25 seconds (measured on this busy PC). Every later open should take 4 to 8 seconds. Before the fix it never finished.
- Why it matters: the first open is still over the 10-second goal. If 20 seconds on first open is too slow, say so and the next step is to warm the tab when the dashboard starts. Predictions on the tab stay empty until someone runs `news_backtest_cli --fit-only` (30 to 60 minutes, several GB of memory); that run was not started.
- Options: **Default:** restart the dashboard (`Stop-Process -Id (Get-NetTCPConnection -LocalPort 8502 -State Listen).OwningProcess`; the restart script starts it again), open the News tab, answer "ok" or the time you saw. Or answer "warm it" to have the tab prepared at start-up. Or answer "fit" to also run the 30 to 60 minute model fit.
- Brian (2026-11-11): "ok" (accepts the Default: the speed is fine; no warm-up, no model fit).
- Orchestrator checked: the dashboard restarted 19:37:46 (new process, 4.7 GB after the News tab opened, under the 10 GB guard); the orchestrator's own timing on the new code: refresh 2.7 s, analyze_recent 5.1 s.

**Do the numbers in your saved portfolio report look right?** (plan 2026-11-10, Task 3.5)
- What it is: the analyzer ran on your real trades and wrote a report to `data/reports/portfolio-2026-11-11.md` (not in git). It shows value, return, deepest fall, yearly swing, each holding's share of risk, groups and concentration. 19 of 22 holdings have prices; 3 have none and count at cost.
- Example: if the report shows a return of +40% but your own statement says +15%, tell us which number is wrong.
- Why it matters: only you know your true holdings and returns. The automatic checks (weights sum to 1, no empty values) cannot catch a wrong trade record or a wrong price. Nothing waits on your answer.
- Options: **Default:** "ok" (nothing looks wrong). Or name the number that looks wrong.
- Brian (2026-11-11): "looks about right" (accepts the Default "ok").

**Can you restart the dashboard and look at its Portfolio and News tabs?** (plan 2026-11-10, Task 4.2)
- What it is: the dashboard is the web page at http://localhost:8502. The copy now running started on 2026-10-31, so it lacks the new Portfolio tab. A restart loads the new code. The system refused the worker's attempt to stop that process.
- Example: in PowerShell, run `Stop-Process -Id (Get-NetTCPConnection -LocalPort 8502 -State Listen).OwningProcess`. The restart script starts the dashboard again within about 30 seconds. Then open http://localhost:8502 and click the Portfolio and News tabs.
- Why it matters: automatic tests passed, but nobody has seen the tabs in a real browser. The docs task (Task 4.4) waits for this.
- Options: **Default:** you restart it, look at both tabs and answer "ok" or name what looks wrong. Or answer "skip" and the task closes without a browser check.
- Brian (2026-11-11): "they look ok, but the news tab loads forever"
- Orchestrator measured 2026-11-11 (a script running the News tab's `_news_analyses` steps, 24 holdings): `analyzer.refresh()` 182 s, `analyze_recent(24 h, 50)` 340 s, about 9 minutes in all. It also logged "No fitted models at data/cache/news/model/fitted.pkl; run news_backtest_cli (or --fit-only) first". Task 4.2b fixes it.


**Should milestone 3's test bench also test pairs trades, which buy one stock and sell its partner short?** (Brian's chat, 2026-11-11; `docs/milestones.md`, milestone 3)
- What it is: pairs trading watches two stocks that usually move together. When they drift apart, it buys the one that fell behind and sells the other short. Statistical arbitrage does the same across many stocks at once. Milestone 3's money test (gate 3) checks buying only: the top-ranked stocks against the whole watchlist. A short sale never enters it.
- Example: HSBC and Standard Chartered usually move together. One month HSBC falls 6% while Standard Chartered stays flat. A pairs trade buys HSBC and sells Standard Chartered short; it profits if the gap closes. The buy-only bench can test only "buy HSBC", which also carries the whole market's fall.
- Why it matters: every pairs study found tests both sides together; none tests buying only (`docs/research/2026-11-10-strategy-verification.md`, line 249). So a buy-only test may reject an idea that works as a pair. The same studies show profits after costs mostly shrank to 0.05% to 0.36% a month since the 2000s. Adding short sales means a cost of borrowing stock, and your brokers may not allow it (not checked).
- Options: **Default:** keep the bench buy-only; "links between stocks" and "return to the average" enter as buy-only signals, as written now. Or (b) add a long-short version of gate 3 for pairs signals only, with borrowing costs, reported apart from the buy-only results. Or (c) leave pairs to a later project and drop them from milestone 3.
- Brian (2026-11-11): "then allow shorting via moomoo, taking the charges interest into account" (option b, a long-short version of gate 3, with moomoo's interest on borrowed shares as the cost).

**Are the two Alpaca keys in `.env`?** (plan 2026-11-10, Task 2.7)
- What it is: Alpaca is a US broker whose free account gives 7 years of hourly US prices. It issues two keys. They go in the file `.env` as `ALPACA_API_KEY` and `ALPACA_API_SECRET`. Workers never open that file.
- Example: with the keys, the tool fetches hourly prices for Apple back to 2019. Without them, US prices come from Yahoo only.
- Why it matters: the US half of the source comparison waits for this. Alpaca may refuse the sign-up (not confirmed); then Futu serves the US prices instead.
- Options: **Default:** create the free account, add the keys, answer "done". Or answer "Alpaca refused" and the worker switches the US prices to Futu.
- Brian (2026-11-10): "done" (the Default: free account created, keys added to `.env`).

**Should a proven news prediction move the buy/sell/hold signal by one step?** (from docs, `docs/decisions.md` 2026-10-27 "Brian to confirm", plan Task 5.2)
- What it is: the report starts from a price-based signal (BUY, HOLD or SELL). Claude chose a default rule: when the news model has proven itself on held-out data for that horizon, a "reduce" prediction moves BUY to HOLD or HOLD to SELL, and an "add" prediction moves SELL to HOLD or HOLD to BUY. Unproven predictions never change the signal and only show a warning.
- Example: the price signal says BUY for a holding, and the news model predicts -2% over 1 day with a proven record. The report then shows HOLD with a note. Without the rule it would still show BUY.
- Why it matters: this decides how far the news model may override the price signal. A bigger or smaller step changes real recommendations once any prediction is proven.
- Options: **Default:** keep the one-step rule as written. Or change the step size, or let news only add a warning and never change the signal.
- Card sent 2026-11-10, card 11
- Brian (2026-11-10): "the decision should be combined, making use of both data to give best recommendation". Not the Default (one-step rule): the replanning designs a combined recommendation.

**Approve stock's milestones, and start its worker?** (orchestrator, 2026-11-10)
- What it is: docs/milestones.md (draft) sets 3 goals: 1. news module finished and honestly backtested (what the open plan finishes); 2. graded severity and per-stock sensitivity (inferred); 3. proven predictions change the signal (inferred).
- Example: once approved, a worker builds the open plan tasks (9 unticked), starting by checking Tasks 6.2g, 6.2h and 6.2i, whose code is already committed.
- Why it matters: the project stays paused in the orchestrator until Brian approves. Task 5.4b (Telegram token) stays with Brian: workers never handle secrets.
- Options: **Default:** approve milestone 1 as written and unpause; milestones 2 and 3 stay drafts. Or edit the file first.
- Card sent 2026-11-10, card 10
- Brian (2026-11-10): "stock needs replanning on how to get better quality data, as well as considering the scope of other quant projects". Not the Default: stock stays paused; milestones get redrafted after the replanning.

- 2026-12-04: Brian, 2026-12-04: "for the stock module, where it fetch news, and does it fetch every day" / "could it provide a summary in the morning and send to Telegram" / "then send at 11am. Same goes to career search, the routine should push later" (his first message after waking is usually around 11:00).

- 2026-12-04: Brian: "for career, telegram does not need to show details, just say there are N openings today, as simple as possible. for stock news, pick a few highlights, each with a 1 sentence summary, and a link associated"

- 2026-12-04: Brian, on the 11:00 digest line (headline vs written one-sentence summary): "headline" -> keep the headline as the one sentence (R8b as built).
- 2026-12-05: Brian, 2026-12-05, asked "may workers restart the stock watcher and 8020 now?": "restart them now if you can". -> Task R9 unblocked (worker restarts the watcher), R10 follows.
- 2026-12-05: Brian: "Stock CI failed, please check. Also I asked before the gap for it to not provide sell recommendations based on news regression, tell me about it" -> Tasks R12 (CI), R13 (no news-based sell).

**How should GitHub's CI get the `tg-bot` package, which lives in a private repo?** (requests Task R12, 2026-12-05)
- What it is: CI installs `tg-bot` from `bpy13/claude-workflow` (tag `tg-bot-v0.2.0`). That repo is private, so GitHub's machine cannot read it without a secret. `requirements.txt` also points at a path that exists only on your PC, which is why every CI run since 4 Dec fails in 10 seconds.
- Example: CI runs `pip install git+https://github.com/bpy13/claude-workflow.git@tg-bot-v0.2.0#subdirectory=packages/tg-bot`. GitHub answers "repository not found" because the run has no login.
- Why it matters: CI stays red until you choose. This repo is public, so the package cannot be copied in without publishing its code.
- Options: **Default:** (a) you create a read-only deploy token for `claude-workflow` and add it as a GitHub Actions secret `FRAMEWORK_TOKEN`; the worker then makes CI install through https with it (you add the secret yourself; workers never handle secrets). Or (b) make `claude-workflow` public. Or (c) copy `tg-bot` into this public repo (publishes its code). Or (d) CI skips the tests that import `tg-bot` (not recommended).
- Checked: the repo is private (`gh repo view`); the tag exists. Inferred: the https install works once a token exists.
- 2026-12-05: Brian on the R12 CI question (how CI gets tg-bot): "Probably a, Sunday evening". Not final; R12 keeps waiting until he adds the FRAMEWORK_TOKEN secret or says otherwise.
- 2026-12-07: Brian: "FRAMEWORK_TOKEN set" -> option (a); R12 released.
- 2026-12-05: Brian: "For stock, can you then check why Milestone 2 stalled, and whether later stages work can start earlier with some experimentation that can further help with decision making? My vision is that the main stock module is running something that it trusts, while running tests on alternative/additional strategies in the background to improve the main module. The session for managing the main module should be in Fable, and it should have an open mind to carry out its orchestrator works to arrange different sub-agents to help with researches and experiments, to reach the ultimate goal which is to generate signal that can be acted upon within it's associated timestamp" -> requests Task R14 (proposal).
- 2026-12-05: Brian on R14: "It may even overwrite my initial plan to look at price fluctuations combining with news regression, although I assume news to play a big part".
- 2026-12-05: Brian on R13 "add" question: "a. It should keep add when I have cashflow" -> Task R15.
- 2026-12-05: Brian corrected his answer on the R13 "add" question: "For when I have*", so it reads "a. It should keep add for when I have cashflow" = option (a), keep "add" as it is. Task R15 dropped. The next stock worker moves the question to Answered.
- 2026-12-05: Brian: "In a way the stock should have an intelligence module collecting live information, and news would be the verification. So it should search live information" -> requests Task R17 (addition to the R14 proposal).

**Which cut of the news history should Claude Haiku label (Task 7.3), at what price?** (stock Task 7.2, 2026-12-05)
- What it is: the news store holds 137,582 stories linked to your stocks or drivers, from 1990 to now (NYT 1990 on, Guardian 1999 on, EDGAR filings 1994 on, GDELT only 2017 and 2026, Yahoo and RSS 2026 only). A Haiku label (relevant or not, event type, new or repeat, severity) per story is what the regression will learn from. The price uses the 200-story sample's measured 821 tokens in and 32 out per story.
- Example: all 137,582 stories cost US$6.72 as a batch job (half price, US$13.43 plain). The last 8 years only (22,783 stories) cost US$1.11. One story per event group, last 8 years (18,484 stories) cost US$0.90. One story per event group over everything saves little (US$5.97), because only recent stories sit in groups.
- Why it matters: the batch is under the US$10 monthly ceiling, so any cut fits. The full history gives the regression 30 years of training stories; the 8-year cut drops older years (about 83% of the stories). The batch API returns within 24 hours (inferred, not measured).
- Options: (a) **Default:** all linked stories, batch, US$6.72. (b) last 8 years only, batch, US$1.11. (c) one story per event group, last 8 years, batch, US$0.90. Reply with the letter to approve that price; nothing paid runs before.
- Checked: counts from the store and the sample's token counts. Inferred: the batch half price and the 24-hour return. Report: `docs/study-results/label-history-quote.md`.
- Orchestrator (2026-12-05): already answered in decisions.md: option (a), all linked stories as a batch job at US$6.72. Brian approved exactly this on the Task 5.5 card an hour earlier (2026-12-05: "stock let's go with the recommended option a", whose option (a) reads "the history run goes as a batch job at about US$6.72"). No new card; Brian was told the two cheaper cuts exist and may change it before the batch is sent.

**May milestone 3's test bench, signal table, first round and live record start now, beside milestone 2?** (requests Task R14, 2026-12-05)
- Card sent 2026-12-05, in the orchestrator chat.
- What it is: milestone 3 builds the tests that decide whether a trading signal is real (the five gates you approved on 10 Nov) and runs candidate signals through them. Most of it needs only price data and the insider, short-position and CFTC tables already stored. Only per-stock news signals need milestone 2's labelled history. Your rule today is that workers build only toward the current milestone.
- Example: the price rule the dashboard shows today (buy when a stock is in its cheapest fifth of the past year) has never been tested after costs or on held-out years. Round 1 would put it through the gates with the other price and slow signals; a fail means the dashboard keeps marking it unproven.
- Why it matters: the proposal (`docs/proposals/2026-12-05-main-module-and-experiments.md`, section 2) estimates that most of milestone 3 can be built while milestone 2 waits, so the two no longer run one after the other. The alternative is weeks of idle time for stock.
- Options: **Default:** (a) yes: a plan for the bench, the table, round 1 (price and slow signals, plus a market-level news event study), the live record and the candidate table of the proposal's section 6 (live information raises a candidate, news confirms it; US$0) is written for your approval; per-stock news signals wait for milestone 2. Or (b) no: milestone 3 starts after milestone 2 is reached. Or (c) only the bench, the live record and the candidate table now, no round 1.
- Checked: the code has no ledger, no deflated Sharpe ratio and no serial-correlation correction yet; the validate command uses a plain t-test on overlapping days and no costs. Inferred: the effort estimates in the proposal.
- Brian (2026-12-05): "sure, go ahead and start Milestone 3 now" (option (a), the Default: a plan is written for his approval; orchestrator's note).

**Do you approve the milestone 3 plan, so workers may build it?** (requests Task R20, 2026-12-05)
- Card sent 2026-12-05, in the orchestrator chat.
- What it is: the plan `docs/plans/2026-12-05-signals-bench.md` builds the part of milestone 3 you said may start now. It has 19 worker tasks in five phases:
  1. Ledger and test bench: a file records every test before it runs; one command takes a signal through the five gates and writes a report.
  2. The bench is proven first: each statistic must reproduce its source paper's numbers; a random signal must fail and a planted one pass.
  3. Signal table: one row per stock per day and per hour, with price inputs, insider buying, SFC short positions and CFTC positioning.
  4. Live record: each night at 22:00 the tool stores today's BUY, HOLD or SELL per stock with the first time it could be traded. Nothing is sent.
  5. Candidates: a filing, an official feed item or your share raises a candidate; news later confirms or rejects it. A price move only adds weight, or marks it late.
  6. Round 1: the current BUY/SELL rule, past-year winners, return to the average, the 200-day rule, insider buying, short positions, CFTC positioning, 8-K filings.
  7. Round 1 also runs a news event study on the Hang Seng and S&P 500 indexes, by news category, tone and source count.
  8. Round 1 ends with one card to you: what passed, what failed, what round 2 should test.
  9. A review by the pre-release reviewer closes the plan.
  10. Not in it: per-stock news signals, the regression, web search, dashboard changes. It assumes no answer to your open questions (Fable role, web search, Futu, the news model's "add").
- Example: the current rule says BUY when a stock is far below its one-year average. Round 1 tests it from 2000 to November 2024, after the dearer broker's fees. If its rank power reaches a t-stat of 3 and it still makes money at double the cost, the 2024–2026 hold-out is opened once to confirm it. Otherwise the dashboard keeps showing it as unproven.
- Why it matters: until you approve, no worker builds any of it, and the three-month live-record clock does not start. The plan also sets five defaults you may change: hold-out from 2024-12-01; costs from the dearer of Hang Seng Bank and Futu on a HK$10,000 trade; buying at the next open; today's watchlist as the universe; the live record at 22:00.
- Time: about 5.5 hours of worker time; about a day in all if the queue jobs start the same day. Queue waits behind the game jobs come on top (worker medians from `durations.ps1`; job lengths estimated from timed pieces).
- Options: **Default:** (a) approve as written, with its five defaults. Or (b) approve, with changes to named defaults. Or (c) hold it until milestone 2 is done.
- Checked: the measured run times and timings in the plan's "Time estimate". Inferred: the event study's length (30 to 60 minutes, not measured).
- Brian (2026-12-05): "approve stock" (option (a), the Default: approved as written, with its five defaults; orchestrator's note).

**Is milestone 2, the news watch that filters, reached?** (news-watch plan, Task 8.4, 2026-12-05)
- Card sent 2026-12-05, in the orchestrator chat.
- What it is: the end-of-run review (`docs/reviews/2026-12-05-news-watch.md`) checked the milestone's six lines against the live store. Five are met in code and data; the sixth (your research-inbox shares feeding the watch) is built and guarded but its live check, Task 9.3, waits for you to share three posts tagged `stock`. Four plain bugs found by the review are fixed; nine judgment calls sit in `docs/open-items.md`.
- Example: of 2.22 million stored stories, 137,654 are linked to a stock or driver and the rest dropped; 137,615 linked stories carry a Claude Haiku label (US$7.12 in total this month, US$7.04 of it the approved history run). The News tab shows them per target with severity, event type and new-or-repeat. Your 5 earlier shares sit in the store as `research_inbox`, 2 linked and 3 dropped.
- Why it matters: when you say the milestone is reached, workers move to milestone 3 (signals and their honest test) and stop building toward this one. If you want any judgment call fixed first (the two largest: Yahoo search stories count as linked even when no company name appears in them, and duplicate headlines show several times in the News tab), say which, and it becomes a task before the milestone closes.
- Options: **Default:** (a) reached; Task 9.3's live check stays open as a carry-over and the judgment calls go to milestone 3's backlog. Or (b) reached once Task 9.3 passes. Or (c) not yet: name the open-items entries to fix first.
- Checked: the store counts, the watcher log, the code paths and the tests (the test job result is in the Task 8.4 board file). Inferred: nothing.
- Brian (2026-12-06): "reached" (option (a): Task 9.3's live check carries over and the judgment calls go to milestone 3's backlog; he was told his five shares of 28-29 Nov are in the store, 2 linked and 3 dropped, none sent to Telegram; orchestrator's note).

**May the tool search the web through Claude's web search tool, as paid live information under a monthly ceiling?** (requests Task R17, 2026-12-05)
- Card sent 2026-12-05, in the orchestrator chat.
- What it is: your idea of 5 Dec, an intelligence module that collects live information first and uses news as the verification, is written up as section 6 of `docs/proposals/2026-12-05-main-module-and-experiments.md`. One kind of live information is a Claude agent that searches the web when live information arrives (a filing, an official feed item, your share, a high-severity story); a price move never triggers it. Anthropic runs the search and returns cited snippets; this PC fetches no page. Your rules of 27 Oct (official feeds only, headlines only) and 10 Nov (free-tier news is enough) would both change.
- Example: on 24 Nov the store's first story on Nvidia's 5% drop was the Guardian live blog at 15:36 UTC. A search today found a Yahoo Finance live-blog entry stamped 14:37 UTC, 59 minutes earlier. The sample of 4 questions cost US$0.54 on Sonnet 5.5 (14 to 26 seconds each); on Haiku 5.5 the same would be an estimated US$0.015 to 0.06 a question, so 5 to 20 triggered questions a day is about US$5 to 18 a month. A sweep of every holding every 15 minutes would be about US$30 a day.
- Why it matters: without search, live information is filings, official feeds and your shares (all US$0); price moves only add weight to a candidate. For Hong Kong stocks in session that leaves only the HKMA, SFC, news.gov.hk and RTHK feeds and your shares. With it, the tool can reach company releases and finance live blogs the feeds miss, at the cost above and with sites the project does not choose (HKEX pages would be blocked by default). Three of the four sample answers could not state a page's publication time, so a search candidate is timestamped by the tool's own clock.
- Options: **Default:** (a) not yet: build the candidate table and verifier first at US$0 (section 6.4, option 1), and the search caller behind a setting that stays off until you say so. Or (b) yes, triggered searches only, Haiku 5.5, HKEX domains blocked, under a monthly ceiling you name (US$10 suggested). Or (c) yes, restricted to the official domains already in the feeds (keeps the 27 Oct rule; loses most of the lead). Or (d) no search at all.
- Checked: the sample's four calls, token counts and cost; the price page (US$10 per 1,000 searches plus tokens); the store's first-story times. Inferred: Haiku costs, triggers per day, the 59-minute lead holding on other days.
- Brian (2026-12-06): "It's fine to spend money on web search with the monthly API quota from Ultra plan" (option (b): triggered searches only, Haiku 5.5, HKEX domains blocked; ceiling US$10 a month, the card's suggested figure, until he names another; orchestrator's note).

**Should the news model also stop suggesting "add" (buy more), now that it no longer suggests selling?** (requests Task R13, 2026-12-05)
- Card sent 2026-12-05, in the orchestrator chat.
- What it is: the news model predicts each stock's move over the next day from similar past news. Since today it never says "reduce" (sell). When it predicts a rise of 1.5% or more, it still says "add". Once the backtest proves the model for that stock, "add" also moves the report's signal one step up (SELL to HOLD, HOLD to BUY).
- Example: a story about a chip export deal makes the model predict +2.0% for 0700.HK tomorrow. The alert and dashboard say "action: add" with "exit within 1–3 days". If the model were proven for 0700.HK, the report's HOLD would become BUY.
- Why it matters: if you want no trading advice from news at all, "add" is the same kind of advice in the other direction. If you only distrust the sell side, keeping "add" leaves the buy hints you get today.
- Options: **Default:** (a) keep "add" as it is. Or (b) remove "add" too, so news only shows the predicted move, with no action and no signal change.
- Checked: the code paths (alerts, report, dashboard, news CLI) and tests. Inferred: nothing else reads the action.
- Brian (2026-12-06): "keep the add advice for when I have cash flow as I decided earlier on" (option (a), the Default).
