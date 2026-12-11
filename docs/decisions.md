# Decisions

What was decided, why, when, and whose call it was (Brian / Claude's default / builder check).
Change these only with a reason, and note the change here (mark reversed decisions as reversed
rather than deleting them). Nothing Brian didn't say is recorded as his decision.

## Scope

- 2026-10-27 (Brian): add a news monitoring module. Its purpose is to not lag behind ordinary
  market participants when news breaks.
- 2026-10-27 (Brian): backtest news against past data, and quantify its predictive value with
  a model such as regression.
- 2026-10-27 (Brian): prediction horizons are short: minute, hour and 1-day returns.
- 2026-10-27 (Brian): backtest as far back as the available stock data allows.
- 2026-10-27 (Brian): the news module is separate from the price-vs-own-history modules. It
  deals with market-moving events (new government policies, wars, security vulnerabilities,
  crashes). It finds similar past events, measures how markets reacted, and extrapolates to
  today's decisions to maximize profit or minimize loss. History goes as far back as the event
  and price data allow.
- 2026-10-27 (Brian): the aim is to beat ordinary investors, not professional trading
  algorithms.
- 2026-10-27 (Brian): score headlines with FinBERT.
- 2026-10-27 (Brian, accepted default): a news prediction only shows a warning beside the
  signal until the backtest proves it on held-out data for that horizon; then it may change
  the signal for that horizon.

## Data and secrets

- 2026-10-27 (Brian): include as many free news sources as possible.
- 2026-10-27 (Brian, accepted default): use only official feeds, APIs and filings; skip sites
  whose terms forbid scraping, and skip paywalled articles.
- 2026-10-27 (Brian): SEC EDGAR requests use Brian's personal email as the contact. It lives in
  the gitignored `.env`, never in committed files.

## Behaviour and rules

- 2026-10-27 (Brian): score headlines only; fetch and read the full article only when a
  headline is high impact.

- 2026-10-27 (Claude's default): the live EDGAR feed keeps only allowlisted companies
  (megacaps plus holdings); filings from thousands of small companies would drown the event
  signal.
- 2026-10-27 (Claude's default): items with date-only times (Wikipedia, pre-2000s EDGAR) are
  flagged with `time_precision="day"` and used only for the 1-day horizon, never for minute
  or hour reactions.

- 2026-10-27 (Brian): each suggested action also estimates how long it stays profitable
  (when similar past events' price paths usually peaked and reversed).
- 2026-10-27 (Brian): alerts go to Brian's phone via a Telegram bot.
- 2026-10-27 (Brian, accepted default): alert only on high-impact events that affect a holding,
  the Hang Seng or the S&P 500 with a predicted move of at least 1.5%; no quiet hours (24/7);
  the watcher runs on Brian's PC, started at login by a Windows task (cloud later).

- 2026-10-27 (Claude's default): add a `geopolitical_tension` category (diplomatic disputes,
  sanctions, US–China and cross-strait friction short of war); it counts as macro. Real
  headlines like "China condemns US designation…" fell into "other" without it.

- 2026-10-27 (Claude's default, Brian to confirm): a proven news action moves the price-based
  recommendation one step: "reduce" turns BUY→HOLD or HOLD→SELL; "add" turns SELL→HOLD or
  HOLD→BUY. The rationale gains a note. Unproven predictions never change it.
  (The "reduce" half was removed on 2026-12-05; see below.)

- 2026-12-05 (Brian): the news regression never gives sell advice. It never outputs "reduce",
  never shows an exit window for a predicted drop, and never moves the report's signal toward
  SELL. Sell advice from the price-based signal stays. "add" stays until Brian answers the
  inbox question (requests Task R13). (Brian, 2026-12-05: "I asked before the gap for it to not
  provide sell recommendations based on news regression, tell me about it")

- 2026-10-29 (Brian, accepted recommendation, option A): the backtest saves its fitted news
  models to a file, and the watcher, CLI report and dashboard load that file instead of
  fitting. Fitting on the live store builds the all-pairs analog table (467k events, an
  estimated 30–60 min and several GB) and stopped the watcher's polling meanwhile. Rejected:
  fitting on a side thread (keeps the cost every 6 hours).

- 2026-10-30 (Brian): `period="max"` means as far back as yfinance covers (Task 6.2i). The
  backtest's README tables are replaced by "no valid backtest yet"; the reaction table is
  rebuilt; nothing is proven under 250 distinct trading days; the model fit waits for the
  rebuild.
- 2026-10-30 (Brian): the news module's goal is graded severity and per-stock sensitivity
  leading to quantitative buy/sell suggestions. Write up the "news → factor shock → stock
  sensitivity" design as a proposal for review (docs/proposals/2026-10-30-news-impact-design.md).
- 2026-10-30 (Brian): start with the factors oil, US rates, China/HK tech, US tech, cyber
  security and USD/CNY; add others (e.g. company announcements) only once these prove
  effective.
- 2026-10-30 (Brian): severity scoring may use the Claude API. A cost quote comes before any
  paid run.

## UI

- 2026-10-27 (Brian, Guardian key application): Guardian content is displayed only as the
  headline plus a link back to the Guardian. The stored trailText summary is used for scoring
  only and never shown in the CLI, dashboard or alerts.

- 2026-10-27 (Brian): news output appears in both the CLI report and the Streamlit dashboard.
- 2026-10-28 (Brian): GDELT items drop the sub-hour horizons (1m, 5m, 15m) and keep the hour
  and day horizons, because GDELT stamps articles per crawl batch, not per article.
- 2026-10-28 (Brian, accepted recommendation): keep the 169 GDELT items stored on 2026-10-27;
  no purge. Their 05:15 UTC stamps match GDELT's own batch stamps.

## Repository

- Remote: https://github.com/bpy13/stock-advisor.git (GitHub renamed it from stock_advisor;
  remote updated 2026-10-28).
## Orchestrator answers (2026-11-10)

- 2026-11-10 (Brian): the project needs replanning before a worker starts: "stock needs replanning on how to get better quality data, as well as considering the scope of other quant projects". Stock stays paused in the orchestrator.
- 2026-11-10 (Brian): replaces the 2026-10-27 one-step default above: "the decision should be combined, making use of both data to give best recommendation". How to combine the price and news data is for the replanning.

## Replanning (2026-11-10)

Brian's answers in the replanning session, word for word where quoted. Research behind them:
`docs/research/2026-11-10-quant-landscape.md`.

### Goal and order of work
- 2026-11-10 (Brian): the goal is to "establish portfolio analyzer, watch news and send Telegram
  alert accordingly".
- 2026-11-10 (Brian, accepted default): the portfolio analyzer and the news filter come first.
  The combined model follows as a tested research track, and the best proven model sets the
  BUY/HOLD/SELL label.
- 2026-11-10 (Brian, accepted default): survey open-source quant projects and borrow their data
  sources and methods, but keep this repo.
- 2026-11-10 (Brian, accepted default): close the 2026-10-27 news plan. Carry over the dashboard
  browser check, the scheduled-task check and the Telegram live test. Drop the reaction-table
  rebuild, the backtest rerun and the re-categorizing of old headlines.

### The model
- 2026-11-10 (Brian): whether one combined regression replaces the separate price rule and news
  model "should depends on test performance. In production (when sending alarm to telegram),
  always use the best model, combined or not".
- 2026-11-10 (Brian): "the signal strength and confidence should come from the regression (which
  uses the news as input). Waiting for price to change is already too late, ideally I want to
  catch the signal before that". So no alert rule waits for a price move to confirm the news.
- 2026-11-10 (Brian, accepted default): the 5-trading-day forecast sets the label; the 1-hour
  and 1-day forecasts show beside it.
- 2026-11-10 (Brian): "the hourly definitely need staying. Minute could be useful for future
  quant projects (need research)". The minute recorder keeps running.
- 2026-11-10 (Claude's default, builder check): every backtest measures the return from the
  first price Brian could have traded at after the news (the next bar, or the next market open),
  never from before the news.

### Milestone 3 test rules (2026-11-10, after `docs/research/2026-11-10-strategy-verification.md`)
- 2026-11-10 (Brian): "there are quantitative way to verify the strategies. Please conduct your
  researches properly". He also said finding signals takes "many rounds of testing for various
  strategies". So milestone 3 is a test bench and rounds of candidates, not one regression.
- 2026-11-10 (Brian, "default"): every signal goes through a ledger and five gates: a written
  reason; ranking power; money after costs; robustness; a hold-out opened once. Details in
  `docs/milestones.md`, milestone 3.
- 2026-11-10 (Brian): the pass mark is the strict one, a t-stat of 3: "strict is fine, as we
  don't plan to frequently trade due to trade cost. It should be able to capture news induced
  swing in the market". Claude's reading of the second sentence: news signals are a required
  candidate family and are tested in the first round, with the event study.
- 2026-11-10 (Brian, "similar with 2"): the Telegram alert bar is the strict one too. The past
  hit rate must beat a coin flip with 95% confidence on cases that do not overlap. This replaces
  "right at least 60% of the time in 30 or more past cases" in the entry below; the 2% predicted
  move after costs stays.
- 2026-11-10 (Brian): the past-year-winners signal "should be one of the many". No candidate is
  favoured. Brian's rule "hold last year's best stock" was researched (section 4a of the research
  file); its broad form, ranking every stock by its 12-month return, is the candidate.
- 2026-11-10 (Claude's defaults, Brian may change any): the gate numbers that Brian did not
  discuss one by one: deflated Sharpe ratio of 0.95, probability of backtest overfitting at most
  0.05, false finds capped at 5% per round, a two-year hold-out that must keep half the effect,
  a three-month live record before alerts, and proving the bench on the source papers' numbers.

### Alerts and recommendations
- 2026-11-10 (Brian): "the Telegram alert should only be sent when a clear signal for selling or
  buying certain stock is found, and the recommendation should be given based on the current
  portfolio (considering opportunity costs, risks, available cash, etc.)". News items, unusual
  moves and risk warnings go to the dashboard, not to Telegram (Claude's reading).
- 2026-11-10 (Brian): the alert bar "should take into account the opportunity cost (the trade
  cost). So basically the default". The default: send when the predicted move after Brian's
  trading costs is at least 2%, and forecasts that strong were right at least 60% of the time in
  30 or more past cases of the walk-forward test. Until a model has that record its signals
  show on the dashboard only, marked unproven. Replaces the 2026-10-27 alert rule (predicted
  move of at least 1.5% on high-impact events). The "60% in 30 cases" part was itself replaced
  later on 2026-11-10: see "Milestone 3 test rules" above.
- 2026-11-10 (Claude's default, Brian to confirm): position limits for a recommendation's
  amount: no stock above 25% of the portfolio (the existing rule), no trade under HK$10,000,
  sizes rounded to whole board lots; when cash is short the alert names the weakest holding to
  trim.

### Data
- 2026-11-10 (Brian): "free tier news data is sufficient, what we need is stock data for
  inference".
- 2026-11-10 (Brian, accepted default): a Futu (moomoo) account and a free Alpaca account serve
  as second price sources beside Yahoo. Brian opens the accounts and handles the login and the
  key; workers never see them.
- 2026-11-10 (Brian, accepted default): Claude Haiku classifies news stories (relevant or not,
  event type, new or repeat, severity), replacing FinBERT's tone as the filter, after a
  200-story sample and Brian's go on the measured cost. The API key stays Brian's.
- 2026-11-10 (Brian, "default for now"): the watchlist is the holdings, the Hang Seng Index
  members, the 100 largest US stocks and the main index funds, in a file Brian can edit. Markets:
  Hong Kong and the US only.
- 2026-11-10 (Brian, accepted default): Brian's broker offers no interface the tool could read,
  so Brian keeps the trade file and a cash figure by hand. The tool has a fee table per
  broker.
- 2026-11-10 (research finding, not a decision): HKEX's terms of use forbid scripted access to
  all its websites, so the 2026-10-27 rule (skip sites whose terms forbid it) keeps HKEX
  announcements, directors' dealings and Stock Connect files out.

### Accounts and approval
- 2026-11-10 (Brian): approved the four milestones in `docs/milestones.md` and the position
  limits above with an "ok" (the question said "ok" accepts them). His exact words name
  his accounts, so they are in `docs/private/decisions-private.md`.
- 2026-11-10 (Brian, accepted default): the account for new trades is decided at the start
  of milestone 4.
- Naming: "Futu" is the company, the account and the data interface. Earlier entries say
  "moomoo" for the same thing (moomoo is Futu's app name outside Hong Kong).
- 2026-11-10 (research finding, not a decision): Alpaca may refuse the sign-up (unconfirmed).
  If so, Futu serves the US bars.

### Builder check for milestone 1 (Claude's defaults, 2026-11-10; Brian may change any)
- "The 100 largest US stocks" means the S&P 100 members: a published list, not a ranking that
  changes daily.
- Anything that names a holding (reports, logs, comparison detail) is written under `data/`,
  which git ignores. Tracked files carry totals only. The watchlist file in git never lists
  the holdings; they join at run time.
- The price store appends raw bars and replaces adjusted bars whole on every refresh, because
  an adjusted history changes after each dividend.
- Hourly bars follow the trading session (Hong Kong from 09:30, the US from 09:30 New York
  time), the same for every source, so sources can be compared bar by bar.
- Quality flags: a daily move above 40% or an hourly move above 20% is flagged, not removed.
- The analyzer measures risk on weekly returns, because Hong Kong and US sessions do not
  overlap. Driver proxies are those of `docs/proposals/2026-10-30-news-impact-design.md`.
- The trade file records no cash and no dividends. So portfolio returns cover the invested
  holdings only and count dividends as reinvested; the dashboard says so.
- Accounts, cash and limits live in `data/accounts.json`. Fee tables are code, with the source
  page and date beside each rate.
- The old report and the news module keep reading prices the old way until milestone 3; the
  analyzer reads the new store.

### Brokers and data accounts in milestone 1
- 2026-11-10 (Brian): milestone 1 has fee tables for Hang Seng Bank and Futu, and uses Futu
  and Alpaca as price sources. Interactive Brokers waits for later: no fee table now. His
  exact words are in the private file.
- 2026-11-10 (Brian, by saying "ok" to phases 2, 3 and 4 and settling phase 1 with the line
  above): the milestone 1 plan `docs/plans/2026-11-10-price-data-and-analyzer.md` is approved.
- 2026-11-10 (Brian): "git ignore any private info". Anything that says where Brian's money or
  shares are, which accounts he holds, his cash, his holdings or his personal circumstances
  goes under `docs/private/` or `data/`; git ignores both. Tracked docs keep the tool's design
  only. The repo on GitHub is public.
- 2026-11-10 (Brian): the Alpaca keys are in `.env` (inbox, Task 2.7) (Brian, 2026-11-10: "done").
- 2026-11-11 (Brian): milestone 3's test bench adds a long-short version of gate 3 for pairs
  signals, reported apart from the buy-only results. Short sales go through moomoo (Futu), and
  the cost includes moomoo's interest on borrowed shares (inbox, pairs question) (Brian,
  2026-11-11: "then allow shorting via moomoo, taking the charges interest into account").

### Portfolio report check (2026-11-11)
- The analyzer's report on the real portfolio (plan 2026-11-10, Task 3.5) is accepted as right. (Brian, 2026-11-11: "looks about right")
- Futu: the account application must be redone (HKID rejected); Task 2.8 keeps waiting. (Brian, 2026-11-11: "they rejected my HKID, not sure why, had to redo and wait again")

### News tab speed (2026-11-11, Task 4.2b)
- The News tab as fixed is accepted: 15 to 25 s on the first open after a restart, 4 to 8 s later; no warm-up at start-up and no prediction-model fit for now. (Brian, 2026-11-11: "ok")
- 2026-11-12, Brian (default): Futu OpenD (GUI 10.12.7208) runs on this PC under his Futu 牛牛 login, at 127.0.0.1:11111; Task 2.8 may load Futu prices while it runs. (Brian, 2026-11-12: "logged in")
- 2026-11-16, Brian: the price store prefers a source per market and interval, not per market: Hong Kong daily bars read Yahoo first (it lacks 80 bars against Futu's 961 and starts in 2000 against 2006), Hong Kong hourly bars read Futu first, US stays Alpaca then Yahoo. Sources are never mixed bar by bar inside one history (their adjusted closes differ by over 1% on 273,670 of 339,041 Hong Kong daily bars). Plan Task 2.10. (Brian, 2026-11-16: "b")
- **Futu passkey: not set up for now.** 2026-11-16. Brian has only Futu OpenD on this PC, no desktop or mobile app; a passkey can only be created in one of those apps. OpenD stays as it is; the orchestrator checks after 1 Dec 2026 that a Futu price fetch still works, and Brian installs the desktop app to create a passkey only if it fails. (Brian, 2026-11-16: "I just have Futu OpenD"; "Leave it for now")
- 2026-11-17, Brian: milestone 1 is reached and milestone 2 (news watch that filters) is approved as written in `docs/milestones.md`; the orchestrator drafts its plan and sends it for his approval before any worker builds it. The 200-story sample with its measured cost still needs his approval before any larger paid run. (Brian, 2026-11-17: "yes", to "Approve milestone 2: a news watch that filters stories, with paid Haiku labelling.")
- 2026-11-17, Brian: the milestone 2 plan `docs/plans/2026-11-17-news-watch.md` is approved and registered with the orchestrator; he put his Anthropic API key into `.env` himself. (Brian, 2026-11-17: "approve" to "Stock: approve the news-watch plan?"; "done" to "put your Anthropic API key into stock_advisor\.env")
- 2026-11-17 (worker, Task 6.3; recorded by the orchestrator): short-selling data comes from the SFC weekly short-position files only (its robots.txt allows the listing and CSV paths). FINRA short data is not fetched: its terms of use (restrictions d, e, g) forbid scripted access and building a database; see `docs/known-issues.md`. Brian may change it.
- 2026-11-17 (orchestrator's call; Brian may change it): Task 6.1 adds the column `items.event_items` (JSON, 8-K item numbers) by its own ALTER in `store.py` `_migrate`, beside Task 5.2's migration, because Task 7.2 queries the item numbers.
- 2026-11-17 (research note, worker Task 5.3; recorded by the orchestrator): news labelling price read on 2026-11-17 from the Claude pricing page: Haiku 5.5 US$0.10 per million tokens in, US$0.50 out (batch US$0.05 and US$0.25). Each `labels` row stores its own tokens and cost; the month's spend is their sum; `LABEL_MONTHLY_CEILING_USD` (default 10) stops paid calls. No real call made yet: Task 5.5 is the first live test.
- 2026-11-26 (Brian, defaults): Brian's research-inbox shares tagged `stock` become news source `research_inbox` (Phase 9 of the news-watch plan): read from the local items.jsonl, nothing fetched from any site, so "official feeds only" holds; a share naming no stock is stored `dropped` and kept, not shown; these items never go to Telegram. (Brian, 2026-11-26: "default for all")

### Carried over from the retired pinned session (Task R1 of `docs/plans/requests.md`, 2026-11-26)
Brian's rulings given only in chat, copied from the session transcripts.

- 2026-10-29 (Brian): a memory problem is fixed at its cause, so it does not come back. The watcher held 21 GB because its 6-hourly model refit built the all-pairs table; the fix was to load a saved `fitted.pkl` instead of fitting (see the 2026-10-29 entry above and `docs/known-issues.md`, "Memory guard"). (Brian, 2026-10-29: "please fix the memory leak issue so it doesn't happen again. I don't want to have to keep coming back for the same issue")
- 2026-10-29 (Brian): news events must be tied together by their recurrence, for example the central bank's interest-rate news each quarter, not treated as one-off stories. (Brian, 2026-10-29: "you need to somehow find correlation between events, e.g. news regarding interest rate from the bank in each quarter, etc.")
- 2026-10-29 (Brian): a stock's sensitivity to a news driver is measured only against the news-induced signal, with proper correlation, never as a plain percent change over a period. Anything else is noise. (Brian, 2026-10-29: "that's not sensitivity, that's just noise. The sensitivity should be strictly measured against the news induced signal"; "then you need to capture the correlation properly, not just % change over a period of time")
- 2026-10-29 (Brian): hourly price history older than Yahoo's two years: he asked whether it is free, then let the helper probe Dukascopy. The probe found free Hang Seng hourly bars from about 2011 to 2014, then a 503 rate limit; Futu and Alpaca replaced it on 2026-11-10 to 11-12. No Dukascopy source was built. (Brian, 2026-10-29: "no, I can get it for free?"; "give it a go")
- 2026-11-17 (Brian): strategies should use market position data (who holds or shorts a stock, or where the whole market stands) when they decide. The SFC short positions (Task 6.3) and insider trades (Task 6.2) are the data in hand; which kind to use is still open (inbox, 2026-11-26). (Brian, 2026-11-17: "strategies should include market position data to make decision")
- 2026-11-17 (Brian): the tool should be able to test trading ideas that come from social media. He first proposed a new Instagram account for it. Instagram's terms forbid scripted reading, so the working route became the research-inbox shares (Phase 9 of the news-watch plan, decided 2026-11-26 above). Reddit, a paste box and Instagram DMs through Composio were proposed and not decided. (Brian, 2026-11-17: "I would like to be able to test ideas from social media as well"; 2026-11-18: "for IG consider composio")
- 2026-11-26: "market position" means order book depth, open interest or crowded positioning; which of them can be had, from what source and at what cost, is checked first (requests Task R2). (Brian, 2026-11-26: "I'm thinking of order book depth, open interest, or crowded positioning")
- 2026-11-26: market-position data = HKEX stock-option open interest (daily, per stock) and CFTC Commitments of Traders (weekly, whole market); Futu order book depth is dropped. (Brian, 2026-11-26: "go with the recommended route and discard Futu")
- 2026-11-26 (worker, Task R4; Brian may change it): CFTC Commitments of Traders loads into `cot_positions` (legacy futures-only report, Socrata dataset 6dca-aqww) for four markets tied to watchlist symbols: E-mini S&P 500 (`^GSPC`), Nasdaq-100 mini (`^NDX`), WTI crude (`CL=F`), 10-year Treasury notes (`^TNX`). The HKEX stock-option file is **not** fetched: HKEX's terms of use forbid scripted access; the question is in `docs/inbox.md`.
- 2026-11-26: no HKEX stock-option open interest (HKEX terms forbid scripted access); Hong Kong crowding uses the stored SFC short positions; CFTC positioning stays. (Brian, 2026-11-26: "Skip HKEX")

- 2026-11-29: build automatic testing of stock ideas from shared posts: the Claude API drafts each rule, Brian approves it, then the backtest runs (requests Task R7). (Brian, 2026-11-29: "yes, please build")
- 2026-11-29: Brian approves a drafted idea with `python -m stock_advisor.ideas_cli approve <id> --rule <n>` on the PC; the draft reaches him one-way through the Telegram alert bot (no reading of replies). (Brian, 2026-11-29: "a), decide at orchestrator")
- 2026-11-29 (orchestrator's call; Brian may change it): `ideas_cli` sends each real draft, "not testable" line and verdict to Brian's Telegram chat, one message per idea and step; never a test or debug message.
- 2026-11-29 (worker, Task R7; Brian may change it): drafting uses Claude Sonnet 5.5 at low effort (measured US$0.003 an idea on items 20 and 22). Only two rule kinds are testable: price above its N-day average, or a fast average above a slow one, on one instrument in the price store; anything else is "not testable". Cash earns nothing and each trade costs 0.1 %.
- 2026-12-03: every shared idea is tested; "not testable" is no longer an outcome. When no module covers an idea, one is built (requests Task R7a). (Brian, 2026-12-03: "please fix the stock issue so it tests all ideas. If no existing module deals with it, build one")
- 2026-12-03 (orchestrator's call; Brian may change it): idea 22's review test uses Amazon Reviews 2023 (to Sept 2023), a local DistilBERT tone model on up to 100 reviews per brand-month, SEC EDGAR quarterly revenue and Yahoo prices; it runs as a cpu queue job started by `approve`, which sends the verdict itself. Idea 20's three-layer bot is tested without an LLM, as three price analysts and a 2-of-3 vote against the single trend rule; the verdict says what a real-LLM test would need.
- 2026-12-03 (worker, Task R7a; Brian may change it): an idea needing paid data or more than US$5 of API calls becomes a question in `docs/inbox.md`; one no module covers is drafted as `needs_module` for a worker to build. The draft message shows each module's fixed test, not the model's wording. Approve with `ideas_cli approve <id> --plan <n>` (`--rule` still works).
- 2026-12-05: in the intelligence module, live information comes first, before it drives a significant price change; a price or volume move does not raise a candidate, it may only add weight to the strength of a signal that live information raised. (Brian, 2026-12-05: "it should be the other way round, where the live information (intelligence) would come first before it drives significant price changes. That's the whole point (although you can argue the price change can add weight to the strength of the signal)")
- 2026-12-05: the Haiku labels and their cost are approved (Task 5.5, option a): live labelling goes ahead (about US$0.41 a month) and the history of 137,581 linked stories is labelled as a batch job at about US$6.72. (Brian, 2026-12-05: "stock let's go with the recommended option a")
- 2026-12-05 (Brian): relabel the 764 linked stories the history batch (job 855) left unlabelled: "sure, go ahead and relabel" (requests Task R19; about US$0.04 by the batch's rate).
- 2026-12-05 (Brian): milestone 3 starts now, beside milestone 2: "sure, go ahead and start Milestone 3 now" (inbox question "May milestone 3's test bench, signal table, first round and live record start now", option (a): a plan is written for his approval; per-stock news signals wait for milestone 2).
- 2026-12-05 (Brian): the milestone 3 plan `docs/plans/2026-12-05-signals-bench.md` is approved as written, with its five defaults: "approve stock" (answer to the card "Do you approve the milestone 3 plan, so workers may build it?", option (a)).
- 2026-12-05 (orchestrator's call, 2026-12-05; Brian may change it): signals-bench Task 2.1 stores the SFC short position as shares and value; the share-of-issued column stays empty until a dated issued-shares source exists (today's count on old rows would be lookahead).
- 2026-12-05 (Brian): stop the backfill process stuck since 2026-12-02 (pid 23912): "stop it then". Stopped by the orchestrator the same evening; requests Task R21 cleans up and checks the next 02:00 run.
- 2026-12-05 (Brian): his research-inbox shares tagged `stock` are suggestions for the stock module to test: "it's supposed to learn from the reel as if I am suggesting things for the stock module to test" (requests Task R22; the news-watch path of D2 stays until he says otherwise).
- 2026-12-06 (Brian): milestone 2, the news watch that filters, is reached: "reached" (card option (a): Task 9.3 carries over; the nine judgment calls of the 2026-12-05 review go to milestone 3's backlog).
- 2026-12-06 (Brian): paid web search is allowed: "It's fine to spend money on web search with the monthly API quota from Ultra plan" (inbox option (b): triggered searches only, Claude Haiku 5.5, HKEX domains blocked; ceiling US$10 a month until he names another, the orchestrator's reading of the card's suggested figure). This changes the 27 Oct (official feeds only) and 10 Nov (free-tier news is enough) rules for this one use.
- 2026-12-06 (Brian): the news model keeps its "add" advice: "keep the add advice for when I have cash flow as I decided earlier on".
- 2026-12-06 (Brian), on the Fable managing role: "The Fable session plan to test, that's the whole point." (form still to be confirmed: recurring Fable round review or a standing session).
- 2026-12-06 (Brian), the form of the Fable managing role: "the Fable session should be the main separate long-standing session for the stock module to keep the experiments and researches going, refining the main module over time. It should not need to report to me all the time (perhaps a weekly simple report is fine), and is able to spawn whatever worker with whatever model to do whatever tasks" (inbox option (b), a standing session; requests Task R23). Orchestrator's reading, Brian may change it: it changes the main module on the plan's written gates without a card each time and lists every change in the weekly report; trades, sign-ins, spending above the ceilings in code, and anything published or sent stay Brian's.
- 2026-12-06 (Brian), confirming the reading above: "stock changes to main module shouldn't need my yes, just show in report"
- 2026-12-06 (orchestrator's call; Brian may change it), Task 1.4: the long-short gate assumes a stock-loan rate of 3% a year, marked assumed, since Futu's fee page gives no number ("varies for different stocks"); the report also shows the result at the margin-loan rates 6.8% (HK) / 4.8% (US) as an upper bound.
- 2026-12-06 (orchestrator's call; Brian may change it), Task 3.4 readings of proposal 6.3: a price move adds weight only in the direction of the raising story's tone (no tone: volume only); a filing candidate is confirmed by another EDGAR filing on the same symbol with the same 8-K item; an unlabelled matching story confirms only when the window closes with no labelled story deciding it (marked match_only); a story after the window is logged as a late confirmation and never acts; small additions to news/store.py are in scope.
- 2026-12-06 (orchestrator's call; Brian may change it), Task 4.3a: a news event is measured from the first open after the story, never from the bar that contains it (the tradable price, as milestone 3's gate 3 says); 1-hour rows, which have no data before the hold-out window, are exploratory only and cannot pass or promote.
- 2026-12-07 (Brian), on the Stock lead pausing after round 4 until he answered two cards: "stock lead should never stop for my answer". In use from round 5: the lead proceeds on its own pick for an open card (card 1 luck check, option a; card 2 costs, option a) and the cards stay open for him.
- 2026-12-07 (Brian), on which broker fees the tests assume (lead card 2): Futu fees may be used; he has traded through Hang Seng only so far. His exact words are in the orchestrator's private notes (they include account details, and this repo is public). The lead also reports cost lines for small trade sizes.
- 2026-12-07 (Brian), web search ceiling: asked whether US$10 a month is enough ("could you find out if that's enough?"); measured US$0.20 over 5 to 7 Dec, US$0.11 on the busiest day, about US$3.50 a month; Brian: "then go ahead" -> `SEARCH_MONTHLY_CEILING_USD` stays 10.
- 2026-12-08 (Brian): establish the strategy, test it robustly, and send the recommendation once the signal is legitimate; no three-month live record first. "what's a live record? I don't understand your logic, it's really simple, establish the strategy, test it in a robust manner, deploy the recommendation when the signal is legitimate". The stock lead changes milestone 3's rule to match.
- 2026-12-08 (Brian): the stock-loan rate for short sales is fetched, not assumed. "it should be able to fetch the real rate instead of guessing or have me find out myself at that time". Replaces the assumed 3% a year (2026-12-06, Task 1.4); the stock lead finds the source and builds it.
- 2026-12-08 (Brian): the stock code may read the real stock-loan rate from Futu through his trading connection (read-only, today's rate per stock; `docs/research/2026-12-08-stock-loan-rate.md`). "yes, stock code can read the Futu real Stock-loan rate". No order, unlock or other trading call is covered by this.
- 2026-12-09 (the owner): yfinance is the project's standing way to read Yahoo, for any kind of data it offers (prices, news headlines, analyst ratings, option chains). "I don't get it, what's the issue here if it is already yf, just use it". Yahoo's terms of use are not to be raised with him again: "why are you asking for such problem when there is a trivial solution?". The skip rule for HKEX and FINRA is unchanged.
- 2026-12-09 (the owner): no personal details of his in any file of this public repository: his first name becomes "the owner", and user-folder paths, emails and account details come out. "I mean the main issue is not my name, people see it from my profile anyways. I don't want my name to pollute the content, like when people fork my repo or clone it, I don't want the files to have my personal info, not only because of privacy issue, but because they pollute other people's workflow". Current files only; git history is not rewritten on this word. Round 25 does it, including the name label in the charter, the milestones and this file (label and paths only).
- 2026-12-09 (the owner), correcting the entry above, which read him too widely: "no you've completely misunderstood. It's fine to have my names in places where people expect. I just don't want them to let's say show up in SKILL.md". His name stays in the project's own records (charter, milestones, decisions, inbox, board, plans, study results, credits). It comes out only of files that someone who forks or clones would reuse as working material: skill and assistant-instruction files, agent prompts, templates, code, scripts, config, tests. User-folder paths in code and scripts still come out.
- 2026-12-11 (the owner): the weekly report's main goal is to teach him: "so the main goal is to help me to learn more about the works done, about the stock, about the algorithm, etc." It explains in plain words what was done and why, what it showed about the stocks, and how the algorithm works and changed, defining each term; the old 15-line format gives way to this (`docs/reports/README.md`).
