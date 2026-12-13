# Option-chain probe (round 30 Task 1.2, 2026-12-13)

What Yahoo's option chains hold, read through the installed `yfinance` (1.7.0), before the
nightly store was built. Each claim is marked **checked** (seen in a run or in the library's
code) or **inferred** (reasoned, not seen).

## Runs
- Probe: 5 US stocks, the expiry list and the chains of two expiries each, Sunday 2026-12-13
  12:19 UTC (Hong Kong 20:19). The US market was closed; its last session was Friday 11 Dec.
- By-hand run of the store: the first 10 US watchlist stocks into a scratch folder, 12:23 UTC.
  `option chains: asked=10 answered=10 no_answer=0 rows_added=19 wall=52s`; 19 rows (one stock
  had one expiry serving both the 7-day and 20-day picks). A rerun added 0 rows and skipped 10.

## Fields
- **checked** Each contract row has: `contractSymbol`, `lastTradeDate` (UTC), `strike`,
  `lastPrice`, `bid`, `ask`, `change`, `percentChange`, `volume`, `openInterest`,
  `impliedVolatility`, `inTheMoney`, `contractSize`, `currency`. The answer also carries the
  underlying stock's quote (`regularMarketPrice`, `marketState`, `postMarketPrice`, ...).
- **checked** Expiries: 14 to 25 per stock, weeklies included (AAPL's first is 1 day away).
- **checked** `volume` is empty, never 0, for a contract with no trade: no zero volume in any
  of the 20 chain sides probed, empty values in most of them. The store sums with "all empty
  gives empty".
- **checked** `openInterest` can be empty or 0 (both seen); `contracts` counts only those above 0.

## What the fields hold when the market is closed
- **checked (weekend)** `volume` is the last session's: the newest `lastTradeDate` in every chain
  was Friday 20:5x UTC, and the volume sums were Friday-sized (AAPL nearest weekly: 80,116 calls).
- **inferred (weekday before the open)** The same holds on a weekday morning before 09:30 New
  York: Yahoo shows the previous session's volume until the first trade of the day.
- **inferred** `openInterest` is the clearing house's figure as of the previous close, published
  before the open; Yahoo carries it unchanged through the day. Not checked against the source.
- **checked** `bid` and `ask` keep the last quote of the session while closed: at-the-money
  contracts had normal two-sided quotes on Sunday. Far contracts often have `bid` 0.
- **checked** Implied volatility is usable while closed where a quote exists: at-the-money values
  0.24 to 0.83 on Sunday, call and put close to each other.
- **checked** Implied volatility is 0 exactly where `bid` and `ask` are both empty (4 of the 76
  summarised contracts in the by-hand run, all at the money), and 0.00001 on some far contracts
  with `bid` 0 (up to 19 a chain side in the probe). Both are Yahoo placeholders. The store keeps
  an implied volatility below 0.001 as empty, with the contract's bid, ask and last trade date
  beside it.
- **checked** On Sunday the quote's `marketState` was `CLOSED` and `regularMarketPrice` was
  Friday's close. **inferred** On a weekday before the open it is `PRE` with the same close.
  The store keeps the state in `spot_source`, so each row says whether it was read before or
  after the open.

## When the nightly step reads
- The step runs right after the analyst-rating step, before the price stores (the stock lead,
  2026-12-13). Recorder log of 11 and 12 Dec: the minute bars end 22:01-22:04 and the rate read
  by 22:05 Hong Kong time; the rating step adds a minute or a few. So the option read falls about
  22:05-22:20 Hong Kong time.
- **inferred** In New York winter time (early November to mid March) that is 09:05-09:20 New
  York, before the 09:30 open: full previous-session volume. In New York summer time it is
  10:05-10:20, after the open: volume is a partial day and quotes are live. `marketState` tells
  the two apart (`PRE` against `REGULAR`). The step is not moved (task rule); the stock lead
  decides on summer before 14 March 2027 (`docs/open-items.md`).
- The 22:00 run also runs on Saturday and Sunday nights: those rows repeat Friday's session.

## Connection
- **checked (library code)** `option_chain()` and `.options` go through `yfinance`'s shared
  `YfData` session, the same curl_cffi session the Yahoo price fetch uses. Their request timeout
  is fixed at 30 s (`YfData.get(timeout=30)`); `option_chain()` takes no timeout argument, so
  round 28's 60 s setting cannot be passed.
- **checked** The first request of the probe took 22.8 s (a new connection through the PC's VPN
  tunnel, as round 28 found); later requests took about 0.5 s. The step runs all its requests on
  one thread, so curl_cffi reuses one connection. If a first connection ever passes 30 s, the
  first stock is counted `no_answer` and the next one reuses the connection (inferred).

## Time
- **checked** 10 stocks took 52 s with 0.5 s between requests (3 requests a stock), about 20 s of
  it the first connection.
- **estimated** 101 stocks: about 20 s + 101 x 3.2 s, about 6 minutes, well under the 30-minute
  limit. Both expiries are kept.
