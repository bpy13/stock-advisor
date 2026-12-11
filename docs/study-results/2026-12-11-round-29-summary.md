# Round 29 summary: do cheap stocks do better? (2026-12-11)

Plan: `docs/plans/2026-12-11-round-29.md`. Source: the owner's shared idea 40 in
`docs/suggestions.json`.

## What value is
"Value" investing buys stocks that are cheap against what the company earns or owns. Two
common measures: earnings yield (a year's profit per share divided by the share price) and
book to price (the company's net assets per share divided by the share price). The idea is
that investors overpay for exciting companies, so dull, cheap ones earn more later.

## What was tested
- Both measures on the 102 US stocks of the watchlist, from 2016 to October 2024. Each
  figure counts only from the day after the company filed it with the SEC.
- Every 20 trading days, the stocks were ranked by each measure. The test asks whether the
  ranking lined up with the next 20 days' returns, period after period.
- The bar to pass is a t-stat of 3: a consistency score where 3 means the link is very
  unlikely to be luck.
- Both tests were written in the ledger (rows L0272 and L0273) before they ran. The last
  two years of data stay unopened.

## The two numbers
- Earnings yield: t -1.66 (-1.58 after a review fix, below). Mean rank correlation -0.03.
- Book to price: t -1.50. Mean rank correlation -0.03.

Both are negative: cheap stocks did slightly worse than expensive ones, in both halves of
the history. Neither is far from zero. Both fail.

## What it teaches
- On these stocks and years, cheapness did not predict the next month. This list holds
  only today's survivors, which usually flatters value, and value still did not rank.
- The rest of idea 40 cannot be tested or failed before: its AI agents and its author's
  reported returns cannot be replayed; its news filter (rounds 2 and 6) and momentum part
  (round 2) did not rank.

## The review
- The reviewer (opus) checked the round's commits. No figure is used before its filing
  date. The run did not touch the last two years. The ledger rows came before the results.
  No private detail is in a tracked file.
- Bug fixed, with a test: when a stock split fell between a company's third-quarter and
  annual filings, the derived fourth quarter mixed old and new share counts. Walmart's
  2024 fourth quarter showed a loss of 1.80 a share. Such quarters are now dropped. The
  corrected earnings-yield t is -1.58; the verdict is the same.
- Judgment calls for the stock lead are in the board file
  (`docs/board/2026-12-11-2.1-round-29.md`).

## What happens next (the plan's rule, fixed before the run)
Neither row passed, so value is closed on this data. A fair list of past index members
would not be expected to rank either. No rerun is planned.
