# Announcement dates of S&P 500 changes (round 11 Task 1.3, 2026-12-07)

An index-change test needs the day a change was announced, since most of the price move
comes between the announcement and the effective date. This note says where those dates are,
how long the gap usually is, and what a test from the effective date alone can show.

Marks: **checked** = a page or file was opened, or a command run, in this task and its output
read. **inferred** = from memory, a search snippet, a page summary or reasoning.
No data set was downloaded and no account was created.

## 1. Where announcement dates are published

| Source | Holds the announcement date? | Years | Scripts allowed? |
|---|---|---|---|
| S&P Dow Jones Indices announcements, https://www.spglobal.com/spdji/en/index-announcements/ | yes (inferred: every release we saw carries both dates) | not known | **unclear**: the page, its terms of use and its robots.txt all answered 403 to the fetcher (checked). Treat as **forbidden** until a person reads the terms in a browser. |
| PR Newswire, S&P DJI newsroom, https://www.prnewswire.com/news/s%26p-dow-jones-indices/ | yes. Example: "Rocket Companies Set to Join S&P 500", dateline "NEW YORK, Dec. 1, 2026", effective "prior to the opening of trading on Friday, December 4" (checked, https://www.prnewswire.com/news-releases/rocket-companies-set-to-join-sp-500-302954599.html) | first page Aug–Sep 2026 (checked); older pages exist, not read | **no, forbidden**: the terms of use (https://www.prnewswire.com/terms-of-use/) bar using "any robot, spider, site search/retrieval application, or other manual or automatic device or process to access" the site, and to "scrape" content (inferred: read through a page summary, not verbatim). robots.txt allows release paths (checked), but the terms win. |
| Wikipedia, "Historical components of the S&P 500", https://en.wikipedia.org/wiki/Historical_components_of_the_S%26P_500 | **no**: one "Effective Date" column (checked) | 2016 on is present (checked to Jan 2021, rest summarised) | yes, if not abusive (Wikipedia terms, as in `2026-12-07-past-index-members.md`) |
| Wikipedia rows' citations | indirectly: reference keys such as `sp20240906` (row effective 23 Sep 2024) and `sp20231201` (row effective 18 Dec 2023) look like S&P release dates (checked: keys seen; inferred: that they are the announcement dates, since the reference URLs were not seen) | about 140 rows from Jan 2021 checked; about 90% of 2016–2025 rows cited (inferred, not counted) | the citations point back to S&P DJI or PR Newswire pages, whose rules above apply |
| GitHub `fja05680/sp500`, https://github.com/fja05680/sp500 | **no**: effective-date member lists only; the README says it is updated from Wikipedia (checked) | 1996 on | yes, MIT licence (checked) |
| Siblis Research, Index Constituents & Changes Database, https://siblisresearch.com/data/historical-component-changes/ | yes: "official announcement dates ... for the most widely tracked indices" (checked). Greenwood and Sammon (below) used it for 1990–2020 (checked) | not stated on the page; 1990–2020 at least (checked, via the paper) | **paid**: US$378 once or US$576 a year (checked). Terms (https://siblisresearch.com/terms-of-use/) forbid "systematic scraping, bulk extraction, or republishing" of the site and redistribution of the file (checked); use of a bought file in one's own models is allowed (checked: "in models, reports and client-facing work"). Buying it is a purchase: Brian's call. |
| News store `data/cache/news/news.db` | a few stories only | see below | already stored; reading it is local |

**The news store (checked, read-only query on 2026-12-07).** The store holds 2,217,302 stories
(NYT, Guardian, GDELT, Wikipedia events, RSS, EDGAR, Yahoo). Titles naming the S&P 500 with
"join", "added to", "inclusion", "replace" or "enter" match 14 stories. Of those, 9 are about an
addition; 5 are market-move headlines ("S & P 500 Adds 173"). Summaries and bodies since 2016
with "join the S&P 500" or "added to the S&P 500" match 2 more (both NYT, 2020, Tesla).

| Story date (UTC) | Source | Addition | Since 2016? |
|---|---|---|---|
| 2000-07-21 | NYT | Palm replaces 3Com | no |
| 2006-03-24 | NYT | Google replaces Burlington Resources | no |
| 2020-11-17 | NYT | Tesla | yes |
| 2020-12-21 | Guardian | Tesla (effective day) | yes |
| 2026-12-02 (2 stories) | Yahoo | Rocket Companies | yes |
| 2026-12-04/05 (4 stories) | Yahoo | Cheniere Energy, Roivant Sciences; one title is the S&P DJI release headline itself | yes |

So the store names 3 distinct additions since 2016 (Tesla, Rocket, Cheniere with Roivant as one
release), not hundreds. The Yahoo feed began on 2026-09-29 (checked), so only new changes will
arrive from now on. The store cannot supply announcement dates for 2016–2025.

## 2. The usual gap between announcement and effective date

**Published study (checked, full text read).** Greenwood and Sammon, "The Disappearing Index
Effect", NBER working paper 30748 (2022), published in the Journal of Finance 80(2), 2025.
Sample: S&P 500 additions and deletions 1980–2020, dates from Siblis Research; 752 of 755
additions matched to CRSP.
- "For additions, the average period between the announcement and the effective date is 4.8
  days; for deletions it is 5.8 days" (page 10–11; trading days, inferred from their CRSP dating).
- Footnote 10: "there are typically over 6 days between the announcement and implementation".
- Tesla had a 32-day gap (footnote 16), the long outlier.
- Table 2, additions, return over the market: total (day before announcement to day after
  effective) 7.6% in 1990–99, 5.2% in 2000–09, 0.8% in 2010–20 (not significant). The
  announcement window alone (day before to day after) gave 5.2%, 4.1% and 1.05%. The effective
  window alone gave 3.7%, 1.3% and 0.2%.
- Section on pre-announcement drift: the return over the 100 trading days before the
  announcement was 6.4% (1990s), 9.1% (2000s) and 11.6% (2010s). By 11 days after the
  announcement every decade reaches 13–14%. In recent years most of the move came **before**
  the announcement.

**S&P's own rule (inferred, not read: the methodology PDF answered 403).** Quarterly
rebalance changes are announced on a Friday after the close and take effect before the open on
the Monday after the third Friday of March, June, September and December, about two weeks
later. Changes forced by a merger or spin-off are announced a few days ahead.

**Hand-matched additions from the news store (checked where marked).** Twenty could not be
matched: the store holds 3 since 2016.
- Tesla: NYT story 2020-11-17; the paper's 32-day gap (checked) puts the effective date on
  2020-12-21, which matches the Guardian story that day (checked).
- Rocket Companies: release dated 2026-12-01, effective 2026-12-04 before the open (checked on
  PR Newswire): 3 trading days. Yahoo stories 2026-12-02 (checked).
- Cheniere Energy and Roivant Sciences: release headline in the store at 2026-12-04 22:59 UTC
  (checked), a Friday, the December quarterly rebalance. Effective date not read; by the rule
  above it is 2026-12-21 (inferred): about 11 trading days.

## 3. What a test from the effective date alone can and cannot show

Can show (inferred, from the paper's numbers):
- Whether buying a new member on or after its effective date earns anything afterwards. The
  paper found little drift after the effective date in the 2010s (Table 2: 0.2% across the
  effective window), so a positive result there would be news.
- Whether removed members recover after they leave (the deletion side, with the bars of
  removed names from Task 1.2).
- Long-horizon effects (months), where a few days' error in the start date matters little.

Cannot show:
- The announcement-day move, the part of the effect a trader could act on. With a gap of about
  5 trading days (often 3 to 11), the effective date falls after it.
- A buy-at-announcement strategy: a test that buys at the effective date pays the run-up that
  happened before it, so it understates that strategy and cannot test it.
- Whether the 2010s effect is near zero because of timing or not at all: the paper's 0.8% total
  already spans both dates, so a test from the effective date only sees the tail.

## 4. Recommendation

Test index changes from the effective date only, with the 2016–2026 Wikipedia list from Task
1.1, and label the result as the post-inclusion drift, not the announcement effect. The
announcement effect needs dates that no free, script-friendly source holds: S&P DJI's own pages
block fetchers, PR Newswire's terms forbid scripts, and Siblis sells them for US$378 (Brian's
call). Since Greenwood and Sammon measured only 0.8% in total for 2010–20, buying the Siblis file
is worth it only if the effective-date test shows something first.
