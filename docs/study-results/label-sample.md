# Label sample, 2026-12-05 (Task 5.5)

Model claude-haiku-5-5, prompt v1. 200 stories labelled (200 ok, 0 error).

## Cost (measured)
- Real cost: US$0.0196; tokens in 164239, out 6297.
- Cost per story: US$0.000098.
- Live labelling for a month at the last 30 days' rate (4171 linked stories): US$0.41 (inferred: that rate and this sample's per-source cost).
- Whole linked history (137581 stories): US$13.43 plain, US$6.72 as a batch job (batch is half price).

## Labels
- relevant: 0 48, 1 152
- event_type: capital 1, deal 9, legal 10, macro 37, management 22, other 65, product 13, rating 10, regulation 20, results 13
- novelty: new 134, repeat 66
- severity: 1 116, 2 64, 3 20
- Called not relevant: 48 of 200.

## Sources in the sample
edgar 29, gdelt 29, guardian 28, nyt 28, research_inbox 2, rss 28, wikipedia_events 28, yahoo 28

## 40 stories to read
| source | when | title | linked | relevant | type | novelty | sev |
|---|---|---|---|---|---|---|---|
| nyt | 2026-11-26 | After Cyberattacks and Bomb Threats Hit Europe, Survivalism Goes Mainstream | cyber_security | no | other | new | 1 |
| gdelt | 2026-11-06 | As $2. 5 trillion wiped off Nasdaq in one day, Nvidia and other technology companies that were the biggest los | NVDA, us_tech | yes | macro | new | 3 |
| gdelt | 2017-02-10 | Long positions in Asia FX increase, yuan bets marginally bullish as dollar falters: Reuters poll | usd_cny | yes | macro | new | 1 |
| nyt | 2017-09-22 | Do You Live in London? Share Your Views on Uber | UBER | no | other | repeat | 1 |
| research_inbox | 2026-11-29 | How to predict a company's death using AI review sentiment | AMZN | no | other | new | 1 |
| guardian | 2026-11-30 | Nvidia’s Jensen Huang to face House questioning after affair with alleged Chinese spy | NVDA | yes | legal | new | 2 |
| guardian | 2006-05-11 | GM seeks to cut 1,000 jobs at Ellesmere Port | GM | yes | management | new | 2 |
| gdelt | 2026-11-06 | Wall Street bloodbath: $2. 5 trillion wiped out as Nasdaq suffers worst crash in 18 months | us_tech | yes | macro | new | 3 |
| edgar | 2026-11-19 | Walmart Inc.: 8-K Results of Operations and Financial Condition; Financial Statements and Exhibits | WMT | yes | results | new | 2 |
| edgar | 2005-02-11 | UNITEDHEALTH GROUP INC: 8-K Regulation FD Disclosure | UNH | yes | other | new | 2 |
| wikipedia_events | 2026-11-11 | The Brazilian Superior Electoral Court fines Meta Platforms R$7.5 million (US$1.34 million) for failing to com | META | yes | legal | new | 1 |
| gdelt | 2017-02-16 | Five Cool Finds From Google Arts & Culture President Day Collection | GOOG, GOOGL | no | other | new | 1 |
| nyt | 2026-11-27 | How to Live Calmly, Despite Stock Market Whiplash | NVDA | yes | other | repeat | 1 |
| gdelt | 2026-11-26 | Oil prices rise on supply concerns as Iran claims mine strikes on ships | oil | yes | macro | new | 2 |
| yahoo | 2026-11-27 | Sector Update: Consumer Stocks Advance Friday Afternoon | TSLA | no | other | repeat | 1 |
| rss | 2026-11-03 | Amgen third quarter sales rise 8%, led by cholesterol, cancer drugs | AMGN | yes | results | new | 2 |
| edgar | 2000-07-28 | AMAZON COM INC: 8-K ITEM INFORMATION: | AMZN | yes | other | new | 1 |
| gdelt | 2026-11-06 | Wall Street selloff: AI stocks tumble, Nasdaq 100 plunges over 6 % | ^NDX | yes | macro | new | 3 |
| nyt | 2026-12-02 | A Case for Impeaching Trump | NVDA | no | other | repeat | 1 |
| edgar | 2026-12-04 | AMAZON COM INC: 8-K Other Events; Financial Statements and Exhibits | AMZN | yes | other | new | 1 |
| yahoo | 2026-10-27 | Tech Stocks Power Higher, Oil Cools | CRWV | yes | macro | repeat | 1 |
| gdelt | 2017-03-06 | Netflix plays big on India, offers OTT via top d2h, mobile platforms | NFLX | yes | deal | new | 1 |
| yahoo | 2026-11-25 | Sector Update: Energy | XLE | no | other | repeat | 1 |
| guardian | 2020-12-11 | Pfizer/BioNTech Covid vaccine approved by panel clearing way for FDA authorization for emergency use – as it h | PFE | yes | regulation | new | 3 |
| gdelt | 2026-11-30 | Wall Street climbs in positive start to week, Nasdaq 350 gains | us_tech | yes | macro | repeat | 1 |
| yahoo | 2026-12-04 | Crude Oil Prices Today: What’s Driving WTI and What Investors Should Watch Next | XLE, oil | yes | macro | repeat | 1 |
| wikipedia_events | 2020-01-22 | Eight people are shot, one fatally, following a dispute outside a McDonald's in downtown Seattle, Washington. | MCD | no | other | new | 1 |
| rss | 2026-11-02 | Xiaomi shares climb as October EV deliveries top 50,000 | 1810.HK | yes | results | new | 2 |
| yahoo | 2026-10-26 | Quantum Computing Inc. to Host Third Quarter 2026 Financial Results and Company Update Call on Monday, Novembe | QUBT | yes | results | new | 1 |
| edgar | 2007-06-07 | J P MORGAN CHASE & CO: 8-K Financial Statements and Exhibits | JPM | no | other | repeat | 1 |
| wikipedia_events | 2010-09-29 | United States District Court for the Northern District of California judge Jeremy D. Fogel stays the execution | GOOG, GOOGL | no | other | new | 1 |
| gdelt | 2017-03-15 | US charges Russian officials, hackers in mass Yahoo breach | cyber_security | yes | legal | new | 2 |
| yahoo | 2026-10-27 | The Santa Rally Ramps Up Today—If These 3 Things Don’t Ruin It | ^GSPC, NVDA | no | macro | repeat | 1 |
| rss | 2026-10-31 | Can battery swapping and energy storage power CATL’s next phase of growth? | 1211.HK | yes | other | repeat | 1 |
| wikipedia_events | 2026-11-11 | Cybersecurity firm CloudSek reports that the Kazakhstan-linked hacker group Silent Lynx used an autonomous age | CSCO, cyber_security | yes | other | new | 1 |
| nyt | 2026-12-04 | Silicon Valley’s spying problem goes beyond Nvidia. | NVDA | yes | regulation | repeat | 1 |
| edgar | 2007-10-17 | J P MORGAN CHASE & CO: 8-K Results of Operations and Financial Condition; Financial Statements and Exhibits | JPM | yes | results | new | 2 |
| rss | 2026-11-25 | 台股終場重挫1926點史上第6大跌點 台積電下跌80元 | NVDA | yes | macro | new | 3 |
| guardian | 2026-11-30 | Congress returns ahead of Nvidia hearings and Democrats’ vote for Senate leader – US politics live | NVDA | yes | regulation | new | 2 |
| yahoo | 2026-10-27 | Tesla Future-Proofs Cybercab With LFP Battery Design as Shares Jump 4% | TSLA | yes | product | new | 2 |
