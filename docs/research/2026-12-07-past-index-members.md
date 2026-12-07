# Can a universe without survivors be built? (round 9 Task 1.3, 2026-12-07)

Every bench test uses today's watchlist: the Hang Seng Index members and the S&P 100, each read
by hand from English Wikipedia on 2026-11-10 (header of `config/watchlist.csv`; checked). No
code in the project reads Wikipedia for index members; the only Wikipedia adapter is the news
source `stock_advisor/news/sources/wikipedia_events.py` (checked). The task note's "already read
by the project's own adapter" means this one-off hand read.

Marks: **checked** = a page was opened or a command was run in this task and its output read.
**inferred** = from a search snippet, a count by eye, or reasoning. Row counts of web tables are
tallies by a reading helper, estimated to within a few rows.

## 1. Sources of dated additions and removals since 2000

| Index | Source | Holds | From | Rows since 2000 | Scripts allowed |
|---|---|---|---|---|---|
| S&P 500 | Wikipedia "Historical components of the S&P 500", https://en.wikipedia.org/wiki/Historical_components_of_the_S%26P_500 | date, added (ticker, name), removed (ticker, name), reason | 1976 | about 400 | yes, if not abusive (Wikipedia terms below) |
| S&P 500 | GitHub `fja05680/sp500`, https://github.com/fja05680/sp500 | CSV of daily member lists, plus a changes file from 2019 | 1996 | every year | yes: "MIT license" (repo page) |
| S&P 500 | S&P Dow Jones Indices press releases | per-change notices | – | not opened | unclear: terms page answered 403 |
| Nasdaq-100 | Wikipedia "Historical components of the Nasdaq-100", https://en.wikipedia.org/wiki/Historical_components_of_the_Nasdaq-100 | date, added, removed, reason; a few rows one side only | Feb 2007 | about 230 | yes, if not abusive |
| Nasdaq-100 | Nasdaq press releases (GlobeNewswire), cited by Wikipedia | per-change notices | 2007 in the citations | not counted | unclear: nasdaq.com/legal timed out twice |
| Hang Seng | Chinese Wikipedia "恒生指數成份股", https://zh.wikipedia.org/wiki/恒生指數成份股, table "歷來變動" (historical changes) | date, stocks out and in, member count, notes | 1964 | about 67 change dates (about 55 from Aug 2000 to Dec 2022, 12 from 2023 to Sep 2026) | yes, if not abusive |
| Hang Seng | hsi.com.hk quarterly review announcements | per-review notices | – | not reachable | treat as **forbidden**: see below |

All rows checked (pages opened) except where the cell says not opened or unreachable.

**Completeness of the Wikipedia tables:**
- S&P 500: the changes table has moved off "List of S&P 500 companies", which now holds only
  today's members with a "Date added" column (checked). The historical table has **no rows for
  2001–2004 and 1–2 a year for 2005–2006** (checked). At about 20 changes a year that is about
  120 missing changes (inferred). `fja05680/sp500` fills the gap: its early lists come from
  Clenow's book *Trading Evolved* (checked, repo text).
- Nasdaq-100: the table starts in February 2007 (checked). No free dated source for 2000–2006
  was found (checked as far as the search went). The main "Nasdaq-100" article has no changes
  section (checked).
- Hang Seng: the English "Hang Seng Index" article lists only today's members (checked). The
  Chinese table covers 2000 to 2026; in some rows the direction (in or out) shows only through
  the member count or the notes (checked). It counts change dates; one date often moves
  several stocks, so stock-level events are more than 67 (inferred).

**Terms of use:**
- Wikipedia (https://foundation.wikimedia.org/wiki/Policy:Terms_of_Use, checked): forbids
  "automated uses of the Project Websites that are abusive or disruptive of the services"; API
  use binds the user to the Robot Policy; reuse under CC BY-SA 4.0 with attribution. A polite
  script reading three pages is allowed.
- `fja05680/sp500`: MIT licence (checked).
- S&P DJI (spglobal.com/en/terms-of-use): the page answered 403; a search snippet says use is
  for "personal, internal, non-commercial purposes" (inferred). Not fetched by script.
- Nasdaq.com (nasdaq.com/legal): the page timed out twice; not read. Not fetched by script.
- hsi.com.hk: `/eng/disclaimer` shows only a title, `/eng/terms-of-use` answers 404, so its own
  terms were not read. HKEX's website terms forbid a "'robot', 'bot', 'spider', 'scraper' or
  other automated device" and HKEX says Hang Seng index data is "solely for the internal use
  purpose" (both from search snippets; inferred). **Named as forbidden for scripts here**, as
  the project already treats HKEX option data (CLAUDE.md); not fetched by script.

## 2. Do the allowed price sources serve removed members?

Probe: the project's Yahoo adapter (`stock_advisor/price_sources/yahoo.py`, `fetch(symbol,
"1d")`), read-only, nothing stored, 10 well-known removed names, run 2026-12-07 (checked).

| Group | Tried | Daily history served |
|---|---|---|
| US, delisted or taken over (Lehman, Bear Stearns, Enron, Yahoo, Twitter, Celgene, Activision) | 7 | **0** |
| HK, delisted (Hutchison Whampoa 0013, Li & Fung 0494) | 2 | 1, but the wrong company: 0013.HK starts 2021-06-30, the listing date of HUTCHMED, which now holds the code (inferred from the date) |
| HK, removed from the index but still listed (Cathay Pacific 0293) | 1 | 1, from 2000-01-04 |

- **Yahoo** serves a removed member only while it still trades under the same code. A reused
  Hong Kong code returns the new company's prices under the old name, a silent trap (checked
  for 0013.HK).
- **Alpaca: not tested: no keys in this worktree** (stock lead's answer, 2026-12-07). From the
  docs, not tested: the FAQ (https://docs.alpaca.markets/docs/market-data-faq) says nothing on
  delisted symbols or history depth; for renames the `asof` parameter joins old and new names
  ("is only available on our historical endpoints the day after the rename"); the bars page
  (https://docs.alpaca.markets/us/reference/stockbars) shows old FB bars returned under META.
  From a forum (inferred): data starts 2016-01-04, and users report empty results for inactive
  symbols. A live Alpaca check is one small follow-up task, run from the main checkout by the
  normal route. Note that the adapter's `fetch` returns nothing for any symbol not on the
  watchlist (checked, `alpaca.py` line 133), so a test must call its inner `_daily`.
- **Futu: not testable now** (OpenD is down; inbox card of 2026-12-05). From the docs
  (https://openapi.futunn.com/futu-api-doc/en/quote/request-history-kline.html): bars of 60
  minutes or less only for "the last 8 years"; the daily depth wording was not confirmed; the
  page says nothing on delisted stocks (checked). Its static-info call has a "delisting" field
  (inferred, snippet). The adapter also filters to watchlist symbols (checked, `futu.py`).

## 3. Counts since 2000, from the best allowed source

| Index | Best allowed source | Additions | Removals | Servable by the price sources |
|---|---|---|---|---|
| S&P 500 | Wikipedia historical table, gap 2001–2006 filled from `fja05680/sp500` | about 400 in the table plus about 120 in the gap, so **about 520** (inferred) | the same, about 520 (each change pairs one in, one out) | additions: most, since a stock added is usually still listed for years (inferred). Removals: **0 of 7** delisted US names tried; removals are mostly takeovers and failures, so few (inferred) |
| Nasdaq-100 | Wikipedia historical table | **about 230**, from 2007 only (checked count, estimated) | about 230 | removals: as for the S&P 500, 0 of the 7 tried |
| Hang Seng | Chinese Wikipedia table | **about 67 change dates**; stock-level events not counted (inferred: well over 100 in and out together) | in the same rows | removals: 1 of 3 tried served correctly (still listed); delisted codes either fail or return a newer company |

Against the floor of over 100 usable events per index:
- **S&P 500 and Nasdaq-100: enough events listed; not enough usable.** A test of the
  removal side needs prices of the removed stocks, which Yahoo does not serve and Alpaca is
  unproven for. An addition-only test (buy on announcement) likely clears 100 on the S&P 500
  (inferred, not counted per stock).
- **Hang Seng: likely under 100 usable events** (inferred): about 67 change dates, and the
  removed stocks' prices are missing or wrong when the code is delisted or reused.

## 4. What a survivor-free universe would take

| Task | Hours (estimated) |
|---|---|
| Read the three member histories into one tracked table (date, index, in, out), with the S&P 2001–2006 gap from `fja05680/sp500` and checks against the counts above | 4–6 |
| Live Alpaca check on removed US names (main checkout, normal route); if it serves them from 2016, a price loader for removed names | 2, then 4–6 |
| Code-reuse guard for Hong Kong: drop any history whose first date is after the removal date | 1–2 |
| Bench option: universe = members on each date instead of today's list | 4–8 |

About 15–25 hours in all (estimated). **Still missing after that:** US removed names before
2016 (no allowed free source of their prices; inferred), Nasdaq-100 changes 2000–2006, and
Hong Kong delisted stocks unless Futu serves them (untested). Recent years are the best
covered, the early 2000s the worst.

**How much survivorship may matter here.** Daniel, Sornette and Wohrmann (2008) find that
backtests using today's S&P 500 members overstate returns by "up to 8% annum" (abstract at
https://arxiv.org/abs/0810.1922; checked). For mutual funds, Elton, Gruber and Blake (1996) are
quoted at "0.9% per annum" (via https://en.wikipedia.org/wiki/Survivorship_bias; checked
there; the paper's body not read). No Hong Kong estimate was found. For this bench the effect
is likely largest on past-year winners and return-to-average signals over long holds, and
smaller on 1-day news signals, where the stock is chosen on the day (inferred). The watchlist
holds only large members (S&P 100, Hang Seng), so the long-hold bias is probably nearer the low
end of the range above (inferred, not measured).
