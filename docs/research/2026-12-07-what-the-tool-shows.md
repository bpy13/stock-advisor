# What the tool shows, and how sure it sounds (round 13, Task 1.1, 2026-12-07)

Read-only audit for `docs/plans/2026-12-07-round-13.md`. It lists every recommendation,
forecast or score the tool puts in front of Brian, what each rests on, and whether the reader
is told it is unproven. Nothing was changed. No holding or account detail appears here.

Marks: **checked** means read in the code at the cited line, or run (a test or a script) in
this session. **inferred** means a conclusion from the code that no run confirmed.

Ledger facts used below (checked, `docs/ledger/signals.csv`, 255 rows, status only `failed`
or `skipped`, none passed):

| Ledger family (signal) | Rows | Furthest gate |
| --- | --- | --- |
| valuation_rule (`rule_zscore`, variants `z`, `pct`) | L0001–L0004 | 2 |
| trend (`ma200_rule`, variants `above`, `distance`) | L0013–L0016, L0160–L0161 | 3 |
| anchor (`near_high`) | L0222–L0223 | 2 |
| momentum (`past_year_winners`, 12-1, 6-1, 3-0 months) | 9 rows | 3 |
| links (`peer_lag`, `peer_lag_band`) | 10 rows | 4 |
| news (5 signals: categories, severe, results, deals and ratings, rare) | 160 rows | 2 |

No ledger row tests the news model itself (the similar-events and ridge forecast behind
"add"; checked: no row names it), and no row comes from the ideas command (checked: no row's
`asked_by` names an idea or Task R7).

The news model's own "proven" flag comes from its older walk-forward test, not the five
gates: n ≥ 30, at least 250 trading days, |t| ≥ 2, hit rate above 0.5
(`stock_advisor/news/model.py:767`, `stock_advisor/news_backtest_cli.py:6`; checked). Today
its `results.json` is version 1, generated 2026-10-28, with 0 of 271 rows proven, and
`load_results` treats any version 1 row as unproven (`news_backtest_cli.py:650`). So no
"proven" news text can show today (checked: a script read the file's version and row counts).

## The table

Verdicts: **fact** (a number or label about the past or the present, not a forecast);
**marked unproven** (a forecast the reader is told is unproven); **sounds proven but is
not** (a forecast or advice with no unproven mark, or a mark that rests on a test weaker
than the five gates).

| # | Where it shows | Exact words or label | Computed from | Ledger family, furthest gate | Told unproven? With which words | Verdict |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | Command-line report, column `recommendation` (`stock_advisor/report.py:176`, printed by `report.py:191-209`) | `BUY`, `HOLD`, `SELL` | `rule_zscore`: z-score ≤ −1 or percentile ≤ buy mark gives BUY, the reverse gives SELL (`price_analysis.py:48-49`); then the portfolio limit rules (`recommendation.py:60`, `:65`) | valuation_rule L0001–L0004, gate 2 (failed) | No (checked: `format_report` prints no such words) | sounds proven but is not |
| 2 | Command-line report, rationale line and dashboard caption (`recommendation.py:53`, `:60`, `:65`; `app.py:432`) | "X is trading at a z-score of −1.20 and the 10th percentile of its trailing history." "Signal downgraded from BUY: position already 30% of portfolio (limit 25%)." | Price history; portfolio weights | — (a measurement and a stated limit rule) | Not needed | fact |
| 3 | Command-line report and dashboard Report table, number columns (`report.py:164-178`) | `current_price`, `ma_20`, `ma_50`, `ma_200`, `zscore`, `percentile_rank`, `portfolio_weight` | Price history; portfolio | — | Not needed | fact |
| 4 | Command-line report rationale (`recommendation.py:30`) | "Correlated peers: Y (+0.85)." | Past return correlation (`correlation.py`) | links tests lead-lag, not this number; gate 4 | Not needed: a past correlation, no advice | fact |
| 5 | Command-line report and dashboard Report table, column `news` (`report.py:104`) | "⚠ war_conflict: −2.1% 1d (unproven)" | News model forecast for the strongest recent event (`report.py:61-96`) | Never tested as a model; news categories gate 2 | Yes: "⚠ … (unproven)" (checked: `tests/test_report.py:154`) | marked unproven |
| 6 | Same column when the news test says proven (`report.py:103`), and the step it takes (`report.py:52-55`, `:154-160`) | "war_conflict: +2.1% 1d (proven: add)"; rationale "News: proven add prediction moves HOLD to BUY." | News model plus its |t| ≥ 2 walk-forward test (`news/model.py:767`) | Never tested by the bench | No: the word "proven" stands for a test far weaker than the five gates. Cannot show today (version 1 file, 0 proven; checked) | sounds proven but is not (dormant) |
| 7 | Dashboard, Report tab table (`app.py:411-412`) | Columns `raw_signal` and `recommendation` with `BUY`/`HOLD`/`SELL`, beside `news` | Same as rows 1 and 5 | valuation_rule, gate 2 | No, for the two label columns; the `news` cell keeps its own mark | sounds proven but is not |
| 8 | Dashboard, Report tab, "Price trend" metric card (`app.py:429`) | "Recommendation" with `BUY`, `HOLD` or `SELL` in large type | Same as row 1 | valuation_rule, gate 2 | No | sounds proven but is not |
| 9 | Dashboard, Report tab, "Z-score" and "Percentile" cards (`app.py:430-431`) | "+1.23", "88th" | Price history | — | Not needed | fact |
| 10 | Dashboard, Report tab, "Compare methods", "Current signal per symbol, per method" (`app.py:448-450`, `validation.py:171-195`) | `BUY`/`SELL`/`HOLD` per method: `zscore_252d`, `percentile_rank_252d`, `pct_from_ma_200d`, `rsi_14d`, `bollinger_percent_b_20d`, `momentum_60d`, `distance_from_52w_high` (`validation.py:30-38`) | Seven price rules on today's close | zscore and percentile: valuation_rule gate 2; pct_from_ma_200d: trend `distance` gate 2; distance_from_52w_high: anchor gate 2; rsi_14d, bollinger, momentum_60d: never | No. The caption says the section shows "whether that method has actually predicted forward returns historically" (`app.py:436-437`) | sounds proven but is not |
| 11 | Dashboard, Report tab, "Backtested historical edge" table, column `good_indicator` (`app.py:452-465`, `validation.py:155-168`) | `good_indicator` True or False; caption "|t-stat| >= 2 (a rule-of-thumb bar for \"probably not just noise\")" | Welch t of BUY against SELL forward returns, pooled over symbols and every day (`validation.py:133`) | Not the bench; its own bar is |t| ≥ 2 against the bench's 3 | No. A True reads as an edge. The windows overlap (a 20-day return on every day), which makes the t-stat look larger than it is (inferred, not run) | sounds proven but is not |
| 12 | Dashboard, News tab, "Labelled stories per holding and driver" (`app.py:339-351`) | Event type, "New or repeat", severity 1–3 | Claude labels per story | news (news_severe and others), gate 2 | Not needed: a label, no forecast | fact |
| 13 | Dashboard, News tab, "Similar past events" (`app.py:149-160`) | Date, headline, similarity, each target's 1-day move | Past events and their measured moves | — | Not needed | fact |
| 14 | Dashboard, News tab, "Predicted moves" (`app.py:133-146`, caption `app.py:187`) | Predicted %, "Range (80%)", Action `add`/`hold`, Window "exit within 1–3 days", Status "⚠ unproven" | News model forecast; window from similar events' peaks (`news/window.py:89-95`) | Never tested as a model; news categories gate 2 | Yes: "⚠ unproven" per row and "⚠ unproven: the backtest has not shown this prediction beats chance." | marked unproven |
| 15 | Dashboard, News tab, "Backtest results" (`app.py:190-207`) | Columns `hit_rate`, `t_stat`, `proven` | The news model's own walk-forward test (`results.json`) | Not the bench | Shows `proven` False on every row today (checked: version 1 file) | fact |
| 16 | Dashboard, Portfolio tab, metric cards and value chart (`app.py:246-265`) | "Value today", "Return, no deposit timing", "Return with timing (a year)", "Deepest fall", "Yearly swing", "Three largest holdings", "Effective holdings", "Cash" | Trade files, price store, accounts file (`analyzer.py:74-149`) | — | Not needed; caveat on cash and dividends (`app.py:276`, `analyzer.py:22`) | fact |
| 17 | Dashboard Portfolio tab "Per holding" and "Groups that move together" (`app.py:270-275`); command-line `analyze_cli` (`analyze_cli.py:26-57`) | `weight`, `risk_share`, `group`, `market_beta`, `drivers` such as "oil +0.31 (t 2.4)" | Weekly returns and regressions (`analyzer.py:196-210`) | — (descriptions of past co-movement) | Not needed: no advice is attached | fact |
| 18 | Dashboard Portfolio tab "Cost of a trade" (`app.py:277-285`); `analyze_cli cost` (`analyze_cli.py:84`) | "moomoo: buy 15.20 HKD; round trip 0.25%" | Fee table (`fees.py`) | — | Not needed | fact |
| 19 | Telegram news alert, per-target lines (`news/notify.py:74-78`) | "^HSI: 1d +1.80% (+0.20% to +3.40%) …" then "action: add (unproven); window: exit within 1–3 days" | News model forecast and window | Never tested as a model; news categories gate 2 | Yes: first line "⚠ unproven" (`notify.py:92-93`) whenever any shown forecast is unproven, and "(unproven)" after the action | marked unproven |
| 20 | Telegram news alert, second line (`news/notify.py:94`) | "war_conflict - severe event" | Claude severity label 3 | news_severe, gate 2 | Not needed: a label | fact |
| 21 | Command line `news_cli` (`news_cli.py:62-78`) | "1d +1.80% (80% range …) ⚠ unproven", "action: add ⚠ unproven" | News model | As row 19 | Yes: "⚠ unproven" | marked unproven |
| 22 | Telegram 11:00 digest (`news/digest.py:39-40`, `:73`, `:125-126`) | "Morning news 2026-12-07", then "AAPL: headline" or "Market: headline", and the link | Stored stories; severe events for "Market" lines | — | Not needed: headlines only, no forecast | fact |
| 23 | Ideas command, price-rule verdict, printed and sent by Telegram (`ideas.py:463-467`; `ideas_cli.py:114`, `:117`) | "200-day rule on SPY: beats buy-and-hold (2 of 2 halves); 12 trades, …" | One backtest on one instrument, costs 0.1% | Never (no ledger row) | No. The text gives costs only | sounds proven but is not |
| 24 | Ideas command, layered-vote verdict (`signal_vote.py:83-84`) | "Layered setup (3 analysts, 2-of-3 vote) beats the single trend rule in both halves on 2 of 3 instruments." | One backtest per instrument | Never | No; it says only "A proxy without the LLM" (`signal_vote.py:87`) | sounds proven but is not |
| 25 | Ideas command, review-tone verdict (`review_tone.py:302-304`) | "Review tone leads sales (2 of 2 halves) and does not reliably lead returns (1 of 2 halves)." | Rank correlations, p < 0.05 in both halves | Never | No; the tail explains what "leads" needs (`review_tone.py:306-308`) | sounds proven but is not |
| 26 | Ideas command, draft message (`ideas.py:391-402`) | "Idea 12: …", the test plans and the approve command | Claude's draft of a test plan | — | Not needed: a plan, no claim | fact |

Counts, 26 rows: **fact 13** (rows 2, 3, 4, 9, 12, 13, 15, 16, 17, 18, 20, 22, 26);
**marked unproven 4** (rows 5, 14, 19, 21); **sounds proven but is not 9** (rows 1, 6, 7, 8,
10, 11, 23, 24, 25), of which row 6 cannot show today.

Not in the table, because they show nothing: the portfolio analyzer gives no advice of its
own (checked: `analyzer.py` and `analyze_cli.py` print numbers only); the news model's "add"
reaches Brian through rows 5, 14, 19 and 21; the live record (`live_record.py`) stores the
labels daily but no screen or message reads it (checked: neither `app.py` nor `report.py`
imports it).

### A statement the milestone requires and the tool lacks
Milestone 3 says "every report states that the watchlist holds today's index members only,
which flatters the past". Neither the command-line report (`report.py:191-209`) nor the
dashboard (`app.py:376-467`) says this anywhere (checked: no such text outside
`stock_advisor/bench/`). The default list for the command-line report is a curated list of
today's Hang Seng members (`cli.py:23-25`). Round 11 measured that these survivors
flattered `rule_zscore` (`docs/study-results/2026-12-07-survivor-bias.md`).

## List 1: items that sound proven but are not, most visible first

1. Dashboard "Recommendation" card, large type (row 8, `app.py:429`).
2. Dashboard Report table, `recommendation` and `raw_signal` columns (row 7, `app.py:412`).
3. Command-line report, `recommendation` column (row 1, `report.py:176`).
4. Ideas verdicts, sent to Telegram with a picture: price rule (row 23), layered vote
   (row 24), review tone (row 25). Brian sees them on the phone, but only after he approves
   an idea.
5. Dashboard "Current signal per symbol, per method" (row 10, `app.py:448-450`).
6. Dashboard `good_indicator` column and caption (row 11, `app.py:461-465`).
7. Dormant: "(proven: add)" and the news step that moves HOLD to BUY (row 6,
   `report.py:103`, `:52-55`). It would show only after `news_backtest_cli` rewrites
   `results.json` with a row at |t| ≥ 2.

Also missing: the survivor statement (section above), on both the report and the dashboard.

## List 2: the smallest wording change for each (not made)

1. `app.py:429`: `col1.metric("Recommendation", row["recommendation"])` → label
   `"Price rule (unproven)"`, and add `help="z-score rule; failed its test (ledger L0001–L0004)"`.
2. `app.py:411`: `st.subheader("Report")` → add one caption under it: "BUY, HOLD and SELL come
   from the z-score price rule, which failed its test (ledger L0001–L0004): unproven. The list
   holds today's index members only, which flatters the past." This line also covers the
   survivor statement.
3. `report.py:209`: `return f"{table}\n\nRationale:\n{rationale_lines}"` → put the same two
   sentences between the table and "Rationale:". The column values stay `BUY`/`HOLD`/`SELL`,
   so the live record and tests are unchanged.
4. `ideas.py:465`: `f"{'beats' if beats else 'does not beat'} buy-and-hold "` → `'beat' /
   'did not beat'` plus "in this one backtest"; and `ideas.py:467`: append "Untested by the
   signals bench: unproven." to the final line. Same tail for `signal_vote.py:83`
   ("beats the single trend rule" → "beat the single trend rule in this backtest") and
   `review_tone.py:302-303` ("leads" → "led in this sample").
5. `app.py:448`: `"**Current signal per symbol, per method**"` →
   `"**Current signal per symbol, per method (all unproven)**"`; and `app.py:436-437`, keep the
   sentence and add "No method has passed the five-gate test."
6. `app.py:463-464`: `"|t-stat| >= 2 (a rule-of-thumb bar for \"probably not just noise\")."`
   → `"|t-stat| >= 2 on overlapping windows: a loose screen, not the five-gate test, so True is
   still unproven."`
7. `report.py:103`: `f"{text} (proven: {outlook.action})"` → `f"{text} (news backtest passed:
   {outlook.action}; not the five gates)"`. The step at `report.py:157-159` would then also say
   "news backtest passed" instead of "proven". Whether a news step may move a label at all
   before the five gates is the stock lead's question, not a wording change.

## List 3: items the ledger never tested

1. The news model itself (similar events plus ridge forecast), and so the "add" action and
   every predicted move in rows 5, 6, 14, 19 and 21. The ledger tests news categories by event
   study (160 rows, gate 2), not this model. Brian's 2026-12-06 decision keeps "add"; the
   audit only notes what it rests on.
2. The profitable window, "exit within 1–3 days" (`news/window.py:89-95`), shown in rows 14,
   19 and 21.
3. Three of the seven dashboard methods: `rsi_14d`, `bollinger_percent_b_20d` and
   `momentum_60d` (`validation.py:33-35`). The ledger's momentum rows use 12-1, 6-1 and 3-0
   month lookbacks; none is a 60-day rule (checked).
4. Every ideas-command test: price rules, the layered vote, review tone (rows 23–25).
5. The portfolio limit that turns BUY into HOLD above 25% weight (`recommendation.py:60`):
   a risk rule, not a forecast, so it needs no test; listed for completeness.
