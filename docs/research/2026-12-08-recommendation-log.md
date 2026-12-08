# The recommendation log (round 17, Task 1.3, 2026-12-08)

Question: does the tool keep every recommendation of a proven signal, with the time it was
made and the first price it could be traded at? Does any code wait three months first?
Each claim is marked **checked** (read in the code or run in a test) or **inferred**.

## What is stored today (before this task)
- **checked** `stock_advisor/live_record.py` writes `data/live_record.db`, table `live_record`.
  One row per watchlist symbol per day, key (date, symbol).
- **checked** Each row holds: the price-rule label (BUY, HOLD, SELL from `analyze_valuation`),
  the news model's 1-day forecast and action (empty while `fitted.pkl` is missing),
  `computed_at`, `first_tradable_at` (a time: the next session's open), and the ends of the
  1-day and 5-day horizons. `raised_at` and `confirmed_at` stay empty.
- **checked** The only caller is `scripts/record_minutes.py` (`record_live`, line 135; called
  from `main`, line 175). That is the 22:00 scheduled task `stock_advisor_minute_recorder`.
  A failure there is logged and never fails the run.
- **checked** It stores no signal name and no price. The label comes from the price rule,
  which is not a bench signal and not in the proven set.

## Would a proven recommendation be stored? (before this task: no)
- **checked** `stock_advisor/proven.py`'s `PROVEN_SIGNALS` is empty. It is read only by
  display text (`proven.methods_sentence`, used at `app.py:453`) and by
  `tests/test_honest_labels.py`.
- **checked** No code builds a recommendation from a signal in `PROVEN_SIGNALS`. So no caller
  produces proven recommendations yet, and none could be stored with its signal and price.

## What this task added (`stock_advisor/live_record.py`)
- **checked** A second table, `recommendations`, in the same database: signal, symbol,
  market, action, `computed_at`, `first_tradable_at`, `first_tradable_price`. Key (signal,
  symbol, computed_at). It is created with `CREATE TABLE IF NOT EXISTS`; the `live_record`
  table, its schema and its rows stay untouched (test on a synthetic database shaped like the
  live one).
- **checked** `record_recommendation(signal, symbol, market, action, computed_at)` refuses a
  signal outside `PROVEN_SIGNALS` (ValueError, nothing stored). It writes the row and returns
  it. The caller must call it before the recommendation is shown or sent.
- **checked** `fill_first_prices()` fills `first_tradable_price` once `first_tradable_at`
  has passed: the open of the stored hourly (`60m`) bar that starts at that time; without it,
  the daily open of that session's date; with neither, it stays empty and is retried. A later
  session's bar never stands in. (Corrected by the round 17 review: the first build read a
  `1h` interval the store does not have and raised KeyError on every real call; its test had
  mocked the store. The tests now write a real temporary store.)
- **checked** The nightly recorder writes the fill's line to `recorder_log.txt` after the
  live record's line (`recommendations: N first prices filled`, or `fill ERROR ...`). A
  failed fill is retried the next night and never stops the run.
- **checked** A test puts one made-up signal in the proven set and checks the stored row:
  time made `2026-12-04T14:00:00+00:00` (Friday 22:00 Hong Kong time), first tradable
  `2026-12-07T01:30:00+00:00` (Monday's open), price filled from that bar's open.
- **inferred** The price is known only after the session opens, so it is filled on the
  first nightly run after that open (the same night for a Hong Kong stock at the earliest).
  Hourly Hong Kong bars have stopped since 19 Nov (Futu OpenD not logged in), so Hong Kong
  prices come from the daily open until OpenD runs again (**checked** on the real store,
  8 Dec: `0700.HK` for 1 Dec gave that day's daily open).

## Does any code wait three months?
- **checked** No code waits three months before a proven signal may be shown or sent. No
  date check, counter or setting does this.
- **checked** The only place in code that names the wait is the docstring of
  `stock_advisor/live_record.py`, line 7: "Milestone 3 needs three months of this record
  before any alert may use a signal." This task leaves that sentence as it is; Task 1.4
  corrects it.
- **checked** News alerts (`stock_advisor/news/notify.py`) have no time gate. They mark each
  forecast "unproven" or "news backtest passed; not the five gates".

Nothing was scheduled, started or sent.
