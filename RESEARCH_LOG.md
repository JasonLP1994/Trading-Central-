# Research log

Last updated: 29 December 2026.

## New names (evening of 29 December 2026)
The names changed twice that day. **This table is the final one.** The sections below and the test files keep the letters used at the time, so old results stay traceable: there, A is the opening range breakout, B the gap or retest, C momentum and D candle range theory. Entries from earlier still use the letters in the "First letter" column.

| Name now | Earlier that day | First letter | Setup | Status |
|---|---|---|---|---|
| **Setup A** | C | (noise area) | Intraday momentum out of the noise area, main version | Passed on 2018 to 2023 and on 2024 to 2026; small profit on 2010 to 2017, but not without its best 5 trades; in the demo bot from rules v7 |
| **Setup B** | D | (CRT) | Candle range theory, improved: 1-hour candles, quiet days, liquidity sweep, out after candle 3 | Passed on practice prices, and narrowly on unseen 2010 to 2017 prices; in the demo bot from rules v7 |
| dropped | A | C | Opening range breakout with the 1-hour trend | Passed on 2018 to 2026, but **lost on 2010 to 2017** |
| dropped | B | E | Opening range gap or retest, 5-minute candles | Passed on 2018 to 2026, but **lost on 2010 to 2017** |
| **Setup C** | | (RSI 2) | S&P 500, daily: buy after RSI(2) closes below 30, sell after it closes above 70, stop 3 average days | Passed on 2004 to 2017 and on 2018 to 2026; in the demo bot from rules v7 |
| dropped | | (DAX London) | DAX: breakout of the range before the London open, with the daily trend | Passed on 2018 to 2023 and 2024 to 2026 where prices existed, then **failed its exam on the missing years: -43.0R** |
| lead | | (Nasdaq range) | Nasdaq: breakout of the 6 hours before the New York open | Passed both periods; competes with A, B and C, so it adds nothing beside them yet |
| dropped | | (was Setup C for a few hours) | 9 a.m. model, entries by 10:00 New York time | Not proven: its 2026 profit came from the last six weeks and did not repeat on a second price source; not in the bot |
| dropped | | (tried as new Setup C) | Doji pullback on 1-minute Heikin Ashi candles | Failed, even before costs |
| dropped | | (tried as new Setup C) | Sweep into a zone | Failed |
| dropped | | (tried as new Setup C) | London breakout | Failed |
| dropped | | (tried as new Setup C) | Fake move and gap reversal (PO3 + IFVG) | First version failed; an improved one is a lead, not a pass |
| dropped | | A | Little RZY | Failed |
| dropped | | B | Sweep and reversal | Too few trades; taken out of the demo bot in rules v7 |
| dropped | | D | Overnight hold | Failed |

## Setup C: RSI(2) mean reversion (29 December 2026)
From a transcript Jason sent. The article behind it (easylanguagemastery.com) could not be opened from here, so its exact rules are not checked. Rules, versions and marks were saved before the only run: `data_tools/rsi_two.py`. Daily SPY prices, after costs and an ASSUMED nightly charge of the US bill rate plus 2.5%.

- **The claim, 2004 to 2017:** 283 trades, 74.9% winners, profit factor 1.84. **Here:** 328 trades, 75.0%, 1.93 (SPY with dividends). On E-mini prices from Yahoo: 321 trades, 74%, 1.75. The number of trades differs; the reason is not known.

| With the stop, after costs | Trades | Winners | Profit | Without best 5 | Worst drop |
|---|---|---|---|---|---|
| 1994 to 2003 (information) | 262 | 68% | +10.3R | +5.1R | 6.7R |
| 2004 to 2017 | 372 | 72% | +29.6R | +23.8R | 4.0R |
| 2018 to 2026, after the published test | 234 | 71% | +14.2R | +8.5R | 4.1R |

- **Passed all marks in both periods.** None of the 23 other versions did better on 2004 to 2017 among those with a stop, so the main version stays.
- Calculated again with separate code: identical. With three times the fill cost: +24.8R and +11.4R.
- **Warnings.** It only buys, so part of the profit is the market going up. Checked AFTER the result: buying on random days with the same stop and holding times beat it in 11% of 400 tries on 2018 to 2026. 2018 lost 3.8R. It makes about 1.6R a year since 2018. The stop costs profit (no stop: +15.6R) and a gap can lose more than 1R.
- It holds about 4 days, so trades stay open overnight and at weekends. Jason allowed this for the demo bot on 29 December 2026.
- **The bot against the test**, day by day on real prices with a pretend OANDA server: 2024, 2025 and 2026 gave the same trades and exits, except one trade in April 2025 that the bot refused because its smallest size risked more than 0.5%, and one January trade in two years because the replay starts with no open trade.
- **What still differs from the test:** the bot buys within about 30 seconds of the open, not at the opening price; OANDA's S&P 500 trades at night, so the stop can be hit then (the futures check uses such day-and-night candles and also made a profit); sizes in whole units use about 82% of the planned risk on a 100,000 account since 2024.

## Trying to improve A, B, C and D (29 December 2026)
Rules, choices and exam were saved before each result: `data_tools/improve_four.py`. After costs. Nothing was adopted.
1. **Single changes, 2018 to 2026 (30 new versions):** none beat its original in both periods.
2. **The whole bot with a daily trend filter:** the filter on A and B did best on practice prices, +217.6R against +166.0R for the originals.
3. **The exam, 2010 to 2017, one run: FAILED.** With the filter the bot made -25.2R. Both filtered setups did worse than their originals.

**The bigger finding: the original four-setup bot also lost on 2010 to 2017.** A, B and C had never been tested on those years.

| | 2010 to 2017 | 2018 to 2023 | 2024 to 2026 | Worst drop in any period |
|---|---|---|---|---|
| A | -9.7R, FAIL | +37.5R | +5.4R | 43.5R |
| B | -18.7R, FAIL | +68.1R | +33.3R | 50.8R |
| C | +16.5R, FAIL (-2.3R without its best 5) | +50.3R | +22.7R | 26.1R |
| D | +17.2R, narrow PASS (seen before) | +51.0R | +46.1R | 16.5R |
| **Bot with A, B, C, D** | **-35.3R, FAIL** | +79.1R | +86.9R | **72.7R** |
| Bot with C and D only | +35.4R | +99.0R | +70.4R | 34.5R |
| Bot with B, C and D | +21.8R | +90.6R | +91.6R | 49.5R |
| Bot with A, C and D | -20.0R | +110.7R | +56.2R | 58.9R |

- The older research code gives -34.5R for the same bot, so this is not a program error. Without any costs it made only +41.9R in those years.
- 2015 and 2016 did the damage. Calmer markets explain only part of it: days after a very calm fortnight (average daily move under 0.8%) lost 32R, but the liveliest days lost 48R too.
- The rows with fewer setups were calculated AFTER seeing the exam. They are hindsight, not a test. C and D made a profit in 15 of 17 years; B, C and D in 13; all four in 13.
- **Jason's choice for the demo bot: C and D only, renamed Setup A and Setup B.** B added no profit beside them and made the worst drop larger.
- All free prices from November 2010 to November 2026 have now been used. A new idea for these setups can only be tested fairly on new prices, such as the demo account.

## Demo bot, rules v7: does it do what was tested? (29 December 2026)
This checks the program, not the setups: no rule was chosen or changed because of a result.
- **The choice of trades**, 2,086 days from 2018 to 2026, with only the prices known at each moment: Setups A and B gave the same 1,028 and 1,845 entries as the tests. Setups C and D were the same on every day that has 14 whole days of prices close before it (the free prices have a hole in July 2023), except one D entry that came 2 minutes apart.
- **The whole program** against a pretend OANDA that filled orders minute by minute, 120 random days: 117 days gave exactly the same trades, each within 0.01R. On two days the 0.5% risk limit refused a trade whose stop was too far away. On one day a 1-minute candle was missing and the bot skipped Setup D.
- Two faults were found and fixed this way: a setup was missed when a trade had closed just before the same candle ended, and sizes went in steps of 2 units.
- Not tested: OANDA's real server, slippage and delays. The first weeks on the demo account do that.

## Your sources
| Source | Opened? | What we have |
|---|---|---|
| [Little RZY playbook, Marci Silfrain](https://www.chartfanatics.com/strategies/measured-move-trend-strategy) | **Yes** | Written rules |
| [NQ liquidity sweep playbook, Candace Lau](https://www.chartfanatics.com/strategies/nq-liquidity-sweep-reversal-scalping-strategy) | **Yes** | Written rules |
| [Auction market playbook, Fabio](https://www.chartfanatics.com/strategies/auction-market-strategy) | **Yes** | Written rules |
| [Bookmap dot filtering](https://bookmap.com/learning-center/getting-started/volume/volume-dots-filtering) | Partly | Page text only; the lesson is a video behind a login |
| Little RZY video, Marci Silfrain, youtu.be/AVVM-FyewLg | Transcript only | Pasted by Jason; the charts on screen were not seen |
| Trading philosophy, youtu.be/tvERE-Beu2U | No | Nothing |
| Bookmap order flow, youtu.be/3hpEo_n8Ohw | No | Nothing |
| Candace Lau, youtu.be/-kGVL93XfyE | No | Nothing |

YouTube asks this cloud workspace to sign in, so videos cannot be read from here. **Transcripts supplied by Jason are the best fix.**

### Little RZY: what the playbook says
SOURCE: Chart Fanatics page above, written for swing trading in stocks, futures and crypto.

- **Structure:** a strong move, then a pullback. In a down-trend draw a falling line across the pullback's highs; in an up-trend, across its lows. Each structure has its own line.
- **Measure:** from the structure's lowest low straight up to the line (down-trend), then project that distance below the low. Mirror it for an up-trend.
- **Entry:** when price rejects the line and moves with the trend again, never during the first strong move.
- **Stop:** beyond the line or the recent swing. A close beyond the line invalidates the setup.
- **Bollinger context:** best when early structures form near the upper band in a down-trend, or the lower band in an up-trend. The middle is "normal"; beyond the bands is "out of reality".
- **Exhaustion:** the first one or two structures are strongest. By the fourth or fifth, expect weakness.
- The page says higher timeframes are more reliable, and that patterns are easier to see in hindsight.
- **MISSING:** how strong the first move must be, exactly which highs anchor the line, and what counts as a rejection.

**Our stand-in compared:** the line, measurement, projection and stop follow the page. It does **not** yet require a strong first move, count structures, or use the Bollinger location. Those are the next additions.

### NQ liquidity sweep: what the playbook says
SOURCE: Chart Fanatics page above.

- **Order:** Daily and 1-hour context, premium or discount, liquidity pool, sweep, IFVG, then displacement with speed.
- **Entry:** a candle body closes through the opposing gap, then price **returns into the gap** and the trade is taken there. The 1-minute chart is the main one. Learning order suggested: 5-minute, 1-minute, then seconds.
- **Stop:** beyond the swing or the furthest point of the sweep. Examples given: about 20-25 NQ points in London and 30-40 in New York. These are not fixed rules.
- **Target:** the next logical liquidity, generally at least 2:1.
- **Management:** reduce risk behind new structure. Moving to break-even as soon as there is profit is not required.
- **Session:** built around London, about 02:00-05:00 New York time, and also applied to New York.
- **Other references:** equal highs and lows, daily and 1-hour gaps, midnight open, the regular-hours gap, and whether ES sweeps too.
- **MISSING:** a number for displacement or speed. The page says a finished candle's size alone is not enough, so 5-minute bars can only approximate it.

**Our Setup B compared:**
| Part | Playbook | Ours |
|---|---|---|
| Sweep, gap close, stop beyond the sweep, 2:1 | Yes | Same |
| Entry | Return into the gap | Next bar's open after a retest candle closes |
| Chart | 1-minute | 5-minute (Jason's choice) |
| Bollinger overextension | Not mentioned | Required (Jason's idea) |
| Higher-timeframe gaps, equal highs/lows | Yes | Not yet |

### Fabio auction market: what the playbook says
SOURCE: Chart Fanatics page above.

- **Three things must align:** market state (balance or imbalance), location on the volume profile, and visible aggression in the order flow. If one is missing, no trade.
- **Trend model** (New York): after a strong move out of balance, wait for a return to a low-volume area inside that move, then for aggression with the trend. Target: the previous balance's busiest price (POC).
- **Mean reversion model** (the page says it works best in London): a breakout fails, price reclaims the balance, then pulls back. Skip the first move back. Enter on aggression. Target: the POC, without stretching to the far side.
- **Risk:** 0.25% to 0.5% per trade, stop just beyond the aggressive trade, never widened.
- The page claims markets stay in balance 70% of the time and typical ratios of 1:2.5 to 1:5. **Not verified.**
- **MISSING for us:** volume at each price, which ordinary price bars do not contain, and objective definitions of "low volume" and "aggression".

**What supports Jason's playbook:** wait for the pullback, need order-flow evidence, do not stretch the target.
**Conflict to test:** Fabio exits at the centre of value, while our Setup B aims for the opposite session level.

### Bookmap dot filtering
SOURCE: the page text. You can filter by trade size, aggressor or both. It changes the display, not the data.
**MISSING:** a sensible minimum size for NQ and for MNQ. These will differ.

## Free paper-trading options
| Option | Finding | Fit |
|---|---|---|
| This Trading Lab | Free, follows our exact checklist, works from exported files | Main journal |
| [TradingView Paper Trading](https://www.tradingview.com/support/solutions/43000762709) | Free, supports futures. Free futures data is probably delayed: **check the delay shown on the chart** | Best for learning to read charts |
| [NinjaTrader simulator](https://ninjatrader.com/Platform/Simulation) | A review reports a 14-day live-data trial, then simulation with an approved account | Later option. Opening a brokerage account is Jason's decision |
| [Tradovate demo](https://www.tradovate.com/trial) | Advertised as two weeks | Short trial only |

## Market data
| Source | Finding | Limitation |
|---|---|---|
| [Databento](https://databento.com/docs/quickstart) | Official CME history. $125 free credit for new users, lasting 6 months. History since 2010 | **A payment card is required to sign up** ([why](https://databento.com/blog/why-payment-information-required)), and use beyond the credit is charged to it. Check the price of each request first |
| [TradingView export](https://www.tradingview.com/support/folders/43000561757-i-want-to-export-download-chart-data/) | CSV of the bars loaded on the chart | Appears to need a paid plan; the exact plan is unconfirmed |
| [Bookmap free plan](https://bookmap.com/packages) | Futures are delayed. Real-time costs extra for software and exchange fees | Fine for study. Compare using the time on the chart, never the clock |
| Yahoo Finance and Stooq | Not used | We have not confirmed their terms allow automated futures downloads |
| [FRED](https://fred.stlouisfed.org/docs/api/fred/) | Not used yet. US economic data for the briefing | Needs a free API key |

**Best next step for real backtests:** Databento's free credit, with a spending check before any download.

## Limits that apply to all of it
- Delayed data is not real time. The paper engine will not enter a trade before your checks were recorded.
- "Continuous" futures join several contracts together. Price jumps at the joins can create false signals.
- 5-minute bars hide the order of prices inside each bar.
- Old news and Bookmap views cannot be recreated honestly, so backtests leave them out.
- The 2027 holiday dates are provisional: check [CME](https://www.cmegroup.com/trading-hours) and [NYSE](https://www.nyse.com/publicdocs/nyse/ICE_NYSE_2027_Yearly_Trading_Calendar.pdf).

## Checking the engine for hidden bias
Random prices have no edge, so results on them should average slightly below zero after costs. On 120 random datasets (29 December 2026):

| Setup | Side | Trades | Average R | Uncertainty (1 standard error) |
|---|---|---|---|---|
| Setup B | long | 2,992 | -0.06 | 0.03 |
| Setup B | short | 2,938 | -0.01 | 0.03 |
| Stand-in for A | long | 1,586 | -0.03 | 0.05 |
| Stand-in for A | short | 1,469 | 0.01 | 0.06 |

These figures are from rules v1. Rules v2 was checked on 24 random datasets and also showed no positive edge, but it trades so rarely that the check is weak.

No sign of the engine peeking ahead. An automated test also checks that decisions stay the same when later bars arrive.

## Finding: the playbook rules rarely allow a trade
On random prices (6 datasets of 120 days), Setup B reached its retest about 219 times per dataset, but only about 2 passed every rule. The 2:1 minimum was the main reason: a stop beyond the sweep is far away compared with the target.

This is fake data, so real markets may differ. Do not loosen a rule because of it. Measure it on real prices first, because 100 trades could take years at this rate.

## Structure shift, tested both ways (rules v2, random prices)
48 random datasets of 120 trading days (about six months each), 29 December 2026:

| Version | Retests confirmed per dataset | Trades per dataset | Average R (1 standard error) |
|---|---|---|---|
| Without it (`baseline`) | 229 | 1.6 | -0.26 (0.16) |
| With it (`add structure shift`) | 64 | 0.3 | -0.66 (0.28) |

Random prices cannot show which version is better. They do show that requiring the shift cuts trades by about four fifths. **The real comparison needs real prices.**

## First test on real prices: OANDA CFD, not futures (rules v4, 29 December 2026)
OANDA practice mid prices for NAS100_USD, 5-minute bars, 2 January 2024 to 28 December 2026. Average New York spread (0.94 points) and slippage included. MACRO and BOOKMAP were not tested.

| Version | Trades | Average R | Total R |
|---|---|---|---|
| Setup B `baseline` | 11 | -0.24 (95% range -0.84 to 0.53) | -2.7 |
| Setup B `add structure shift` | 0 | n/a | n/a |
| Stand-in for A | 220 | 0.14 (95% range -0.15 to 0.45) | 31.0 |

- Setup B: no evidence of an edge, and about 4 trades a year is too few to judge it.
- Stand-in for A: not distinguishable from luck. By year: -0.23R, 0.40R, 0.24R. Without its best 5 trades of 220, the total is -10R.

### What the rejected Setup B entries would have done
Research only, on past data that has now been looked at. Each entry is simulated on its own, with the same costs and the same exits. The same moment at several swept levels counts once, so 1,047 confirmed records become 773 moments.

| Group | Entries | Average R, playbook target | 95% range (resampling days) |
|---|---|---|---|
| All confirmed setups | 746 | -0.07 | -0.13 to 0.00 |
| Failed only RISK (target under 2:1) | 184 | -0.14 | -0.26 to -0.02 |
| Failed only REALITY | 29 | -0.41 | -0.78 to 0.05 |
| Failed only DIRECTION | 14 | 0.30 | -0.26 to 0.87 |
| Failed only SESSION | 4 | 0.12 | too few |

A fixed 2R target instead gave -0.06R for all setups and -0.12R for the RISK group.

**Decision:** no rule changes. The 2:1 rule rejected entries that lost on average. DIRECTION has too few cases to judge.

## Setup A (Little RZY) on real prices: failed its test (29 December 2026)
Rules and pass mark are in `data_tools/setup_a_test.py`, saved in commit ea3590b before the result was seen. Same OANDA CFD prices and costs as above. MACRO and BOOKMAP were not tested.

| Version | Trades | Winners | Average R | 95% range | Total R | Without best 5 |
|---|---|---|---|---|---|---|
| 2:1 minimum (the one that counts) | 106 | 27 | 0.31 | -0.31 to 1.26 | 33.2 | -29.6 |
| 1:1 minimum (comparison) | 112 | 31 | 0.33 | -0.26 to 1.22 | 36.9 | -25.9 |

- **Failed:** it had to stay profitable without its best 5 trades.
- One short on 19 August 2025 made 40.9R from a stop only 4.4 points away. Without that single trade the 2:1 total is -7.8R.
- Longest losing run: 11. By year: -8.0R, 38.7R, 2.4R.
- All 106 trades were replayed against the raw prices with no mismatch.

**From the video:** wait for the bounce, a new line for each pattern, take the full measured move, prefer the first one or two patterns, avoid patterns already stretched in the trend's direction. No number is given for the strong move, the line's points or the entry. The trader avoids the New York open and prefers longer charts.

**Decision:** Setup A is not added to the bot. This tests our coded reading on 5-minute bars, not the trader's own judgement. These prices have now been used, so any changed version needs new data to prove itself.

## Setup A on the 1-hour chart: dropped (29 December 2026)
Rules and mark are in `data_tools/setup_a_hourly.py`, saved in commit a1bc519 before the result was seen. Same OANDA CFD prices. Average all-hours spread 2.02 points, slippage and an estimated 7% a year holding cost included.

| Trades | Winners | Average R | 95% range | Total R | Without best 2 |
|---|---|---|---|---|---|
| 27 | 6 | -0.29 | -0.68 to 0.21 | -7.9 | -14.7 |

- It had to make a profit, and still make one without its best 2 trades. It did neither.
- 27 trades cannot prove the idea is bad, but nothing here supports trading it.

**Decision:** stop working on Setup A with these coded rules. No change to the bot.

## Setup C (opening range breakout) on real prices: passed its marks, but the edge is not distinguishable from luck (29 December 2026)
Rules and marks are in `data_tools/setup_c_test.py`, saved in commit c63a1bf before the result was seen. Run once, same OANDA CFD prices and costs. MACRO, news and BOOKMAP were not tested.

| Trades | Winners | Average R | 95% range | Total R | Without best 5 | Longest losing run |
|---|---|---|---|---|---|---|
| 364 | 167 | 0.035 | -0.08 to 0.15 | 12.8 | 2.8 | 6 |

- By year: 5.3R, -7.5R, 15.0R. Longs made 18.7R and shorts lost 5.9R, in a period when the Nasdaq rose strongly.
- 5 days were skipped for gaps and 381 had no breakout with the trend. All 364 trades matched a replay of the raw prices.
- It is the fourth idea tried on these prices, so a narrow pass is weaker evidence than it looks.

**Decision:** Jason chose a demo trial (rules v5), approving each trade. The demo version chose the same trade on 363 of the 364 tested ones. The rules must not be tuned on these prices.

## Setup A again, closer to the video: failed (29 December 2026)
Jason asked for a second test, using the trader's logic rather than his own rules. Rules and marks: `data_tools/setup_a_again.py`. In 67 of the first version's 106 trades the high came after both points of the line. In the video it sits between them.

Main test, daily candles not used before: S&P 500 from 1962 and Nasdaq Composite from 1985, 1:1 minimum, 0.05% cost for each fill.

| Prices | Trades | Winners | Average R | 95% range | Total R | Without best 5 |
|---|---|---|---|---|---|---|
| **Both, daily (counts)** | 595 | 158 | 0.03 | -0.12 to 0.18 | 17.3 | -28.5 |
| S&P 500 | 353 | 89 | -0.02 | -0.20 to 0.16 | -6.0 | -45.1 |
| Nasdaq | 242 | 69 | 0.10 | -0.13 to 0.34 | 23.2 | -20.5 |
| OANDA 1-hour (information) | 334 | 73 | -0.11 | -0.28 to 0.06 | -37.4 | -75.3 |
| OANDA 5-minute (information) | 4290 | 1077 | -0.08 | -0.13 to -0.03 | -336.5 | -422.2 |

- **Failed two of four marks:** no profit without the best 5 trades, and no profit in both markets.
- Daily longs made 58.8R and shorts lost 41.5R, in markets that rose for decades. Keeping only the longs now would be choosing after seeing the answer.
- A 2:1 minimum was no better on any prices.
- **This was the second run.** The first was started before its rules were committed (28b36b0), and a faulty trend count let through 156 shorts and 5 longs. It also failed (-29.7R). Only that count was corrected, in b886252, before this run.
- Every trade agreed with the raw candles. Daily prices came from Yahoo Finance. The two indices often move together, early S&P opening prices mostly repeat the previous close, and daily holding costs and dividends are left out.
- **Drawing faults found afterwards, by looking at the charts:** in 155 of the 595 daily trades the 30-candle limit cut the pattern short. In 139 the line did not start at a turning point, and in 25 the measured candle was not the furthest one (9 had both). The 440 without either fault made -6.1R, and -50.6R without their best 5, so the faults do not explain the failure. This is a split of the same run, not a new test.
- **Why it lost, also seen afterwards:** the typical target was 4 times as far as the stop. 96 of 595 trades reached it, 188 hit the stop and 311 left after a close through the line. Ignoring the line exit, 148 would have reached the target before the stop. That is a clue only, and would need new prices to test.
- Not tested: the trader's eye, news, a longer-chart trend check, or buying a crash low at a falling pattern's target.

**Decision:** not added to the bot.

## Setup D, overnight hold: failed (29 December 2026)
Rules and marks: `data_tools/setup_d_test.py`, committed in e02ef21 before the single run. Buy at the New York close, Monday to Thursday, and sell at the next New York open. OANDA CFD, not futures; MACRO and BOOKMAP not tested.

| Prices | Trades | Winners | Average R | 95% range | Total R | Without best 5 | Before costs |
|---|---|---|---|---|---|---|---|
| **OANDA, 2024 to 2026** | 572 | 304 | 0.001 | -0.036 to 0.037 | 0.8 | -5.7 | 11.6 |
| QQQ, daily, from March 1999 | 5464 | 2863 | 0.010 | -0.002 to 0.021 | 51.9 | 40.8 | 201.5 |

- **Failed one of five marks:** no profit without the best 5 trades. It passed the other four: number of trades, profit after costs, 2 of 3 years (2024 6.5R, 2025 1.0R, 2026 -6.6R) and QQQ.
- **Costs took 10.8R of the 11.6R.** The overnight charge is an estimate (7% a year), not OANDA's published rate for each night.
- OANDA's worst drop was 10.8R. 30 trades hit the stop, and two nights were skipped for missing prices.
- On QQQ, 18.1R of the 51.9R came from March to December 1999. A stop overnight cannot be seen in daily prices, so its trades ran to the open (worst -4.0R). Costs there are estimates, and dividends are left out.
- Both ranges include zero, so neither shows a reliable profit.
- Every OANDA trade agreed with the raw candles.

**Decision:** not added to the bot. Leaving out weak years, days or costs now would be choosing after seeing the answer.

## Setup E, opening range gap or retest: passed, on prices already used (29 December 2026)
Logic from Jdub Trades' video "This 1 Minute Scalping Strategy Works Everyday", from Jason's recording. Rules and marks: `data_tools/setup_e_test.py`, committed in e926a03 before the single run. OANDA CFD, not futures; MACRO, news and BOOKMAP not tested.

| Trades | Winners | Average R | 95% range | Total R | Without best 5 | Worst drop | Longest losing run |
|---|---|---|---|---|---|---|---|
| 655 | 259 | 0.07 | -0.03 to 0.18 | 47.7 | 37.7 | 23.7 | 11 |

- **Passed all four marks.** By year: 17.1R, 27.3R, 3.3R. Longs 20.7R, shorts 27.1R. Gap entries 46.4R (533 trades), retests 1.3R (122).
- **Not proven.** The range includes zero, 2026 was weak, and it is the fifth setup idea tested, so a lucky pass is more likely than for one test alone.
- **These prices were already used for Setup C**, which shares the first two steps. It needs prices from before 2024.
- Not the exact method: the video enters on 1-minute candles, this on 5-minute ones. The reversal entry is left out because it is not exactly defined.
- Checks: every trade agreed with the raw candles; a separate calculation gave 45.1R; twice the spread gave 31.7R (21.7R without the best 5).
- **Overlap with C, seen afterwards:** both traded on 331 of C's 364 days, on the same side 291 times. On those days E made -26.8R, and 74.5R on the rest. Added together they made 60.6R with a worse drop, 31.9R, and the bot's limit of one Nasdaq trade at a time would stop many of the pairs. Choosing days from this now would be choosing after seeing the answer.

**Decision:** candidate only, not added to the bot. Next: the same rules on older prices.

## Sweep into a zone, tried as the new Setup C: failed (29 December 2026)
Logic from Tradexsayan's Short "ICT 15 Minute Trading Strategy", from Jason's recording. Rules and marks: `data_tools/zone_sweep_test.py`, committed in 1b5e78e before the single run. OANDA CFD, not futures; MACRO, news and BOOKMAP not tested.

| Trades | Winners | Average R | 95% range | Total R | Without best 5 | Worst drop |
|---|---|---|---|---|---|---|
| 391 | 126 | -0.03 | -0.18 to 0.13 | -12.2 | -46.9 | 64.9 |

- **Failed two of four marks:** no profit after costs, and none without the best 5. By year: 11.9R, -29.1R, 4.9R. Longs -9.1R, shorts -3.1R.
- Before costs it made about 14R, so there was little to pay costs with.
- The Short is 20 seconds long and gives no hours, swing size or time limit, so rules 7 to 12 are our choices. Another reading of it could give a different result.
- **Drawing check afterwards:** in 83 trades the broken swing was not the furthest point of its move, which is looser than the video. The 308 others made -12.8R, so this does not explain the failure. This is a split of the same run, not a new test.
- New York entries made 2.4R (111 trades), entries before New York -14.6R (280). Keeping only New York now would be choosing after seeing the answer.
- Every trade agreed with the raw candles, and a separate check of each pattern against the rules found no faults.

**Decision:** not added to the bot. Setup C is still open.

## London breakout, tried as the new Setup C: failed (29 December 2026)
Rules and marks: `data_tools/london_test.py`, committed in 60c685d before the single run. OANDA CFD, not futures; MACRO, news and BOOKMAP not tested.

| Trades | Winners | Average R | 95% range | Total R | Without best 5 | Before costs | Worst drop |
|---|---|---|---|---|---|---|---|
| 475 | 218 | -0.06 | -0.13 to 0.01 | -29.3 | -39.3 | -16.2 | 42.2 |

- **Failed three of four marks:** no profit after costs, none without the best 5, and only 1 of 3 years was positive (-23.7R, -11.8R, 6.1R). It lost before costs too.
- Longs -12.9R, shorts -16.4R. Only 18 trades reached the target; 112 hit the stop and 345 ran out of time (47.2R).
- Every trade agreed with the raw candles.

**Decision:** not added to the bot. Setup C is still open.

## Improving the setups, stage 1: Setup A improved on practice prices, not proven (29 December 2026)
Jason asked for the setups to be improved and tested again. The 46 versions and how one is chosen: `data_tools/improve.py`, committed in 4a5202d before the run. It uses 2024 to 2026, which every setup had already seen, so a better number here proves nothing.

| Setup | Versions | Chosen | Total R | Without best 5 | Worst drop | By year |
|---|---|---|---|---|---|---|
| **A** (old C) | 12 | First hour only, stop to entry after 1R, target 2R | 12.8 to **25.4** | 2.8 to **15.4** | 13.4 to 10.7 | 13.8, 3.1, 8.5 |
| **B** (old E) | 18 | The original | 47.8 | 37.8 | 23.7 | 17.1, 27.3, 3.3 |
| Zone sweep | 16 | None qualified: every version lost in 2025 and without its best 5 | | | | |

- Moving the stop to the entry helped A in all six comparisons and lowered B's total in all nine. The first-hour rule did little by itself (13.1R against 12.8R).
- Close second for B: gap entries only, 46.5R with a smaller drop (15.9R). Not chosen, because the rule was fixed beforehand.
- This study uses one average New York spread. That is kind to the zone sweep, which also trades at night: its original shows 0.7R here and -12.2R in its own test.
- The best of many versions usually looks better than it really is.

**Next, stage 2:** `data_tools/older_test.py` runs A original, A improved and B original once on 2018 to 2023. Rules and marks are committed before those prices are downloaded.

## Fake move and gap reversal (PO3 + IFVG), tried as the new Setup C: failed on 5-minute prices (29 December 2026)
Logic from a TikTok video, from Jason's recording. Rules, 16 versions and marks: `data_tools/fake_move_test.py`, committed in c13457a before the single run. OANDA CFD, not futures; MACRO, news and BOOKMAP not tested. The video uses 1-minute candles inside each hour. We have 5-minute prices, so the main version used 5-minute candles inside each 4-hour candle.

| Version | Trades | Winners | Total R | Without best 5 | Worst drop | By year |
|---|---|---|---|---|---|---|
| **Main** | 2511 | 562 | -415.7 | -479.2 | 440.3 | -175.8, -192.2, -47.7 |
| Best of the other 15: New York only, stop beyond the whole move, target 2R | 889 | 349 | 12.8 | 2.8 | 38.6 | 30.0, -2.5, -14.7 |

- **The main version failed three of four marks**, and none of the 16 made a profit in every year. The other 14 all lost.
- Costs did most of the damage: the typical stop was only 14 points away and the average spread is about 2 points. Before costs the main version was close to zero (24.5R over 2511 trades).
- The main version won 22% of its trades. The video claims 88%.
- **Drawing check afterwards:** every trade matched the written rules, but the first hour is often trending, not quiet as in the video. The 914 trades after a quiet first hour (it ended within a third of its range from where it opened) made -117.7R, so this does not explain the failure. This is a split of the same run, not a new test.
- The exact method on 1-minute prices is untested. Its stops would be even smaller, so costs would matter more.

**Decision:** not added to the bot. Setup C is still open.

## Fake move and gap reversal, improved: the check failed, one lead (29 December 2026)
Jason asked for the video's idea to be improved until it works. The 96 versions, the choice and the check: `data_tools/fake_move_improve.py`, committed in 3e09a1e before the single run. The choice used 2024 and 2025 only; 2026 was the check.

| Version | Trades | Winners | Total R | Without best 5 | Worst drop | By year |
|---|---|---|---|---|---|---|
| **Chosen beforehand:** any hour, room, half-height fake move, 3R | 1308 | 383 | 32.4 | 17.4 | 77.4 | 52.8, 32.5, **-52.8** |
| **Lead, seen afterwards:** any hour, room, any fake move, 2R | 2031 | 739 | 51.4 | 41.4 | 49.0 | 19.2, 10.0, 22.2 |

- **The planned check failed:** the chosen version lost 52.8R in 2026. 30 versions qualified on 2024 and 2025, but only 22 of all 96 made a profit in 2026.
- **What helped:** "room" (a stop at least 20 times the cost of one fill away) gave a better total in 44 of 48 pairs. That fits the reason the first version failed.
- **The lead** meets all four usual marks, but it was picked after seeing all three years, one of only 3 in 96 with a profit every year. It is thin: 0.025R a trade (95% range -0.04 to 0.08). With costs 25% higher it made 35.6R, and with 50% higher 13.6R.
- The lead trades day and night, about 13 times a week, so the bot's 3 trades a day, its New York hours and one trade at a time would all matter.

**Decision:** a lead for Setup C, not added to the bot. It needs prices it was not picked from.

## The 9 a.m. model: passed its planned check, now Setup C (29 December 2026)
Logic from MassimoTSR's TikTok video, from Jason's recording. Rules, 16 versions and marks: `data_tools/nine_am_test.py`, committed in 65deec9 before the single run. 5-minute candles, not the video's 1-minute ones. OANDA CFD, not futures; MACRO, news and BOOKMAP not tested. The version was chosen on 2024 and 2025 only, then checked on 2026.

| Version | Trades | Winners | Average R | Total R | Without best 5 | Worst drop | By year |
|---|---|---|---|---|---|---|---|
| Main: entries by 11:00 New York | 518 | 165 | -0.04 | -20.8 | -49.2 | 52.2 | 0.8, -8.6, -13.1 |
| **Chosen: entries by 10:00** | 389 | 135 | 0.09 (95% range -0.07 to 0.25) | 34.0 | 5.6 | 27.8 | 20.8, 5.5, **7.6** |

- **The main version failed three of four marks. The chosen version passed the 2026 check**, and meets all four usual marks over the three years.
- **Weak spots:** it was the only one of the 16 with a profit in 2026, so its neighbours do not support it. Without its best 5 trades only 5.6R is left. Costs 50% higher give 17.0R (-9.9R without the best 5), and double costs 0.7R.
- Sells made 65.2R and buys lost 31.2R. Keeping only the sells now would be choosing after seeing the answer.
- **It differs from A and B:** it traded on 335 of B's days and 158 of A's, but the results hardly move together (correlation about 0.1). Added together, A and B made 73.1R with a worst drop of 31.1R, and all three made 107.1R with 33.4R. That ignores the bot's limits of one trade at a time and 3 a day.
- Checks: every trade matched the rules, and a separate calculation gave 34.0R.
- About half the entries come before New York opens, when the bot does not trade today.

**Decision:** Setup C, for the demo account only. Not in the bot yet.

## The 9 a.m. model with the video's exact 1-minute entry: fail, and Setup C is not proven (29 December 2026)
Rules, 32 versions and marks: `data_tools/nine_am_minute.py`, committed in fce13ea before the single run. Prices: histdata.com 1-minute bid prices, 2 January 2024 to 13 November 2026 (`data_tools/minute_prices.py`; 2024 from the shared folder of the GitHub project philipperemy/FX-1-Minute-Data, the rest from the site). OANDA's spreads. Index CFD, not futures; MACRO, news and BOOKMAP not tested.

| Version, all to 13 November 2026 | Trades | Winners | Total R | Without best 5 | Worst drop | By year |
|---|---|---|---|---|---|---|
| **Exact: 1-minute, both signs, by 11:00** | 628 | 184 | 27.9 (average 0.04, 95% range -0.10 to 0.19) | **-16.1** | 34.5 | 13.2, 24.3, -9.7 |
| Chosen on 2024 and 2025: both signs, by 10:00, 2R, room | 608 | 208 | 15.4 | 5.4 | 28.3 | 22.8, 7.7, **-15.0** |
| Setup C (5-minute), OANDA prices | 374 | 128 | 22.4 | -4.9 | 27.8 | 20.8, 5.5, -3.9 |
| Setup C (5-minute), histdata.com prices | 374 | 128 | 26.3 | -1.8 | 30.6 | 31.5, 3.9, -9.2 |

- **The exact entry passed three of four marks and failed "without the best 5". The chosen version failed 2026.** 12 of 32 versions qualified on 2024 and 2025, but only 1 of 32 made a profit in 2026 (0.9R). It does not replace Setup C.
- Costs: the exact entry made 94.4R before costs and 27.9R after. The middle stop was 22 points.
- **Correction to the entry above:** Setup C's 2026 check passed only because of the 15 trades after 13 November (11.6R). Up to then 2026 was a loss on both price sources. The pass still stands as planned, but it is weak evidence.
- **A and B on the second source:** on the days both sources gave a trade, A made 20.7R with OANDA and 14.2R with histdata.com (205 days), and B 20.5R and 13.2R (422 days). Profitable on both, and a little lower. The second source has summer gaps, so the safety rule refused about a third of the days, and full totals cannot be compared.
- Checks: every exact-entry trade matched the rules, and a separate calculation gave 27.9R. The source's clock was matched to OANDA day by day.
- 2026 has now been used in several tests. It is no longer unseen for the 9 a.m. model.

## Setup B with the video's 1-minute entries: fail, Setup B stays on 5-minute candles (29 December 2026)
Logic from Jdub Trades' video: a 5-minute close outside the 15-minute range, then a 1-minute gap or retest entry. Rules, 32 versions and marks: `data_tools/setup_b_minute.py`, committed in 555ea28 before the single run. Prices: histdata.com 1-minute, 2 January 2024 to 13 November 2026, with OANDA's average New York spread. Index CFD, not futures; MACRO, news and BOOKMAP not tested.

| Version, all to 13 November 2026 | Trades | Winners | Total R | Without best 5 | Worst drop | By year |
|---|---|---|---|---|---|---|
| **1-minute entries, as in the video** | 655 | 207 | **-38.7** (average -0.06, 95% range -0.16 to 0.05) | -48.7 | 58.4 | -5.6, -24.6, -8.5 |
| Setup B now (5-minute), histdata.com prices | 630 | 247 | **34.1** | 24.1 | 20.5 | 12.4, 17.8, 3.9 |
| Setup B now (5-minute), OANDA prices | 637 | 253 | 48.6 | 38.6 | 23.7 | 17.5, 27.3, 3.8 |

- **Failed three of four marks, and none of the 32 versions qualified on 2024 and 2025**, so none was chosen. Only one made a total profit (6.3R, -8.7R without the best 5).
- It also lost before costs (-3.9R), so costs are not the only reason. The middle stop was 25 points, against 62 on 5-minute candles.
- On the 591 days both versions traded, 5-minute entries made 8.4R and 1-minute entries -25.7R.
- **Setup B's 5-minute rules made a profit in every year on a second price source.** It is the same market and the same three years, so this checks the prices, not the future.
- Checks: with 5-minute steps the new code gave the same entry, side and stop as all 655 original Setup B trades (it also trades 5 days the old code skips); every 1-minute trade matched the rules; a separate calculation gave -38.7R.
- The gap must come within 5 minutes of the break, or complete with it. That limit and the 2-hour limit on entries are our reading, and the reversal entry is still untested.

**Decision:** Setup B is unchanged.

## The older-price exam: Setups A and B both passed on 2018 to 2023 (29 December 2026)
Versions and marks: `data_tools/older_test.py`, first locked in 5aa8371, then changed only for the price source and committed in e32044e before the single run. No setup test had used these prices. histdata.com index CFD, not futures; MACRO, news and BOOKMAP not tested. Costs use OANDA's average New York spread of 2024 to 2026 (0.94 points), because this source has none.

| Version | Trades | Winners | Average R (95% range) | Total R | Without best 5 | Worst drop | 2018 to 2023 |
|---|---|---|---|---|---|---|---|
| **A original: PASS** | 675 | 322 | 0.055 (-0.03 to 0.13) | 37.4 | 27.4 | 17.4 | 11.1, 6.9, 8.7, 10.5, -9.5, 9.7 |
| A improved: PASS | 558 | 245 | 0.061 (-0.03 to 0.15) | 34.3 | 24.3 | 20.2 | 11.6, 9.9, 4.4, 17.3, -12.6, 3.6 |
| **B original: PASS** | 1,223 | 474 | 0.056 (-0.02 to 0.13) | 68.1 | 58.1 | 25.8 | -0.7, 5.2, 9.0, 22.8, 33.8, -2.0 |

- **By the rule written beforehand, A keeps its original rules**: the improved version had the smaller total without its best 5. B goes first when both show up, but their averages are almost equal.
- **Costs twice as high:** A original 22.8R, B 24.1R, both still positive without their best 5. The real spread in those years is not known.
- **Nine years together (2018 to 2023 from histdata.com, 2024 to 2026 from OANDA):** A original 1,039 trades, 50.2R, average 0.048 (range -0.02 to 0.11). B 1,878 trades, 115.8R, average 0.062 (range 0.00 to 0.12). The edge is small.
- **They are not two separate bets.** A and B both traded on 622 of A's 675 days, and their results often moved together (correlation 0.6). Added together they made 105.5R with a worst drop of 28.8R and a profit in all six years, but the bot holds one trade at a time, so it would not collect both.
- **A is weaker on the second source in recent years.** To 13 November 2026, A original made 5.4R there against 7.7R with OANDA, and A improved 6.4R against 19.7R. Neither was positive there without its best 5. B made 33.3R against 48.2R.
- Prices left out: days without every New York candle (2023 has only 137 whole days), and 15 days in 2018 when the clock of the files is not certain.
- Checks: all 2,456 trades matched the rules; a separate calculation gave the same totals; following each trade on 1-minute candles changed none, because no 5-minute candle held both a stop and a target.

**Decision:** A original and B are ready for a demo update, which Jason has not approved yet. These prices are now used and cannot be an exam again.

## Doji pullback, tried as the new Setup C: failed (29 December 2026)
Logic from Joovier's TikTok video "The 1 minute scalping strategy", from Jason's recording. Rules, 16 versions and marks: `data_tools/doji_test.py`, committed in 707c0eb before the single run. histdata.com 1-minute prices, 2018 to 13 November 2026; index CFD, not futures; MACRO, news and BOOKMAP not tested.

| Period | Trades | Winners | Total R | Without best 5 |
|---|---|---|---|---|
| 2018 to 2023 | 2,401 | 42% | -367.9 | -372.9 |
| 2024 to 2026 | 1,186 | 46% | -90.0 | -95.0 |

- **It made nothing even with no costs at all** (-12.3R over 3,592 trades), so cheaper trading would not save it. The middle stop was 8 points, so costs then take about a sixth of the risk.
- None of the 16 versions qualified on 2018 to 2023. The best in 2024 to 2026 made 9.7R, and lost without its best 5.
- **The rules found the video's own trade**: the doji of 10:23 New York on 4 December 2025, which won. One winning example does not show the average.
- Checks: every trade matched the rules, and a separate calculation gave -457.9R in total.

**Decision:** not added to the bot.

## Intraday momentum out of the noise area: passed twice (29 December 2026)
Idea from Zarattini, Aziz and Barbon, ["Beat the Market"](https://ideas.repec.org/p/chf/rpseri/rp2497.html), Swiss Finance Institute paper 24-97, written for the S&P 500. **The paper could not be opened from here**, so the rules follow published summaries and may differ in details. Rules, 16 versions and marks: `data_tools/noise_area_test.py`, committed in b23a2b6 before the single run. histdata.com prices with OANDA's spread; index CFD, not futures; MACRO, news and BOOKMAP not tested.

| Main version | Trades | Winners | Total R | Without best 5 | Worst drop | By year |
|---|---|---|---|---|---|---|
| **2018 to 2023: PASS** | 1,677 | 38% | 50.3 | 32.4 | 7.4 | 18.9, 1.2, 7.9, 12.6, 4.8, 5.0 |
| **2024 to 13 November 2026: PASS** | 869 | 38% | 25.2 | 10.0 | 5.5 | 14.5, 7.1, 3.7 |

- **Together:** 75.5R, average 0.030R a trade, 95% range 0.011 to 0.050. It is the first setup here with a range clearly above zero.
- All 16 versions made a profit in both periods, and 14 qualified on 2018 to 2023. The chosen one (hold to the end of the day, stop at the middle of the area) also passed, with more profit (36.8R in 2024 to 2026) but a worst drop of 19.9R and a small loss in 2026. The main version is preferred: it was named first and its drops are much smaller.
- **Costs:** twice as high 46.4R; three times as high 18.2R, and -0.5R without its best 5. It trades often for small gains (average win 0.47R, average loss 0.24R), so costs matter.
- **It leans on big days:** the best 20 trades made 57.2R of the 75.5R.
- **It does not balance A and B.** It trades on 803 of A's days and 1,475 of B's, their results move together (correlation 0.5 and 0.4), and it lost on their losing days. All three gain when New York keeps moving one way.
- Buys 41.2R, sells 34.3R.
- Checks: OANDA prices for 2024 to 29 December 2026 gave 24.6R; a second program on 1-minute candles gave the same 75.5R; giving the same trades a random side 200 times made -31.9R on average and 37.4R at best.
- About ten setup ideas have now been tested on these prices, so some luck in picking the best is still possible.

**Decision:** Jason made the main version Setup C on 29 December 2026, for the demo account only. The bot would need two new parts: the half-hour looks with their moving exit, and up to 3 trades a day from one setup.

## Setup D, candle range theory (CRT): not proven (29 December 2026)
Logic from Nitro Trades' TikTok video "How to trade CRT correctly", from Jason's recording. Jason named it Setup D. histdata.com 1-minute prices, 2018 to 13 November 2026, with OANDA's spread; index CFD, not futures; MACRO, news and BOOKMAP not tested. The video's "goes with the bias" advice was left out, because it is not defined there.

**1. As in the video** (`data_tools/crt_test.py`, committed in 6a397c5 before the single run): 30-minute candles, first setup of the New York session, target 1.5 times the risk.

| Period | Trades | Winners | Total R | Without best 5 | Worst drop |
|---|---|---|---|---|---|
| 2018 to 2023: FAIL | 1,179 | 35% | -255.1 | -262.4 | 255.1 |
| 2024 to 2026: FAIL | 612 | 35% | -103.9 | -111.3 | 113.3 |

- The video's title says 70-80% winners. None of the 24 versions qualified on 2018 to 2023.
- The stop is often tiny (middle 16.5 points), so the order of prices inside the entry minute matters. The test takes the careful answer. **With the kindest answer it still lost 149.3R**, and made 14.9R with no costs at all.

**2. Quiet days only** (`data_tools/crt_quiet_test.py`, committed in 907fe73 before its single run, but written after seeing part 1): 1-hour candles, the stop beyond candle 2, one trade a day, and only while price is still inside Setup C's noise area.

| Period | Trades | Winners | Total R | Without best 5 | Worst drop | By year |
|---|---|---|---|---|---|---|
| 2018 to 2023: FAIL | 654 | 70% | 0.5 | -6.1 | 18.3 | -3.1, -0.6, 10.4, -10.7, -1.8, 6.3 |
| 2024 to 2026: passes the marks | 350 | 73% | 25.8 | 17.9 | 4.6 | 6.4, 4.4, 14.9 |

- Total 26.2R, average 0.026R a trade, 95% range -0.011 to 0.062, so it could still be luck. None of the 16 versions qualified on 2018 to 2023.
- **The later years are weak proof**: part 1 had already shown 1-hour candles doing well in them.
- Average win 0.33R, average loss 0.72R: many small wins, fewer bigger losses. Twice the costs leave 8.5R.
- **It suits the other setups.** On shared days it made 30.2R on Setup A's losing days, 25.4R on Setup B's and 2.4R on Setup C's; correlations -0.17, -0.02 and 0.06.
- Checks: a separate calculation gave the same totals for both versions, with no faults in the setups, entries or quiet rule.

**Decision:** keeps the name Setup D, but stays out of the bot until a version passes on prices it has not seen. A fair next step is the unused 2010 to 2017 prices or new days from now on, without changing the rules first.

## Setup D improved: passed the 2010 to 2017 exam, narrowly (29 December 2026)
Rules, 24 versions, the way to choose and the exam: `data_tools/crt_improve.py`, committed in e81b943 before any result. The chosen version was written down in aa387da before the exam. One exam, one run.

**The rules now.** 1-hour candles, one trade a day. Candle 2 breaks one side of candle 1 and closes back inside. It is also a liquidity sweep: candle 2 goes beyond every price since 3 hours before New York opens. Price is still inside Setup C's noise area. Enter when candle 2 closes; stop 4 ticks beyond candle 2; target the other side of candle 1; out when candle 3 ends.
**What changed:** the entry no longer waits for candle 2 to break, the sweep is required (the video's own advice), and a trade that has not worked by the end of candle 3 is closed.

| Prices | Trades | Winners | Total R | Without best 5 | Worst drop | By year |
|---|---|---|---|---|---|---|
| Practice 2018 to 2023 | 591 | 58% | 49.9 | 31.5 | 16.2 | 17.6, 15.6, 17.2, -11.1, 10.4, 0.2 |
| Practice 2024 to 13 November 2026 | 321 | 57% | 47.9 | 30.0 | 7.8 | 9.1, 12.7, 26.1 |
| **Exam, November 2010 to 2017: PASS** | 710 | 54% | 16.2 | **0.3** | 16.5 | 1.1, -3.1, 3.3, -1.1, 7.3, 4.2, -2.0, 6.6 |

- **It is a narrow pass.** Average 0.023R a trade in the exam, 95% range -0.038 to 0.083, so luck is not ruled out. Expect something nearer the exam than the practice numbers, which helped to choose it.
- The exam multiplies each day's prices to open at 15,000, so costs weigh as in 2018 to 2026. This was decided before the run. With the real, much lower prices of those years it lost 6.1R over 190 trades.
- **Costs matter:** in the exam, 1.5 times the costs leave 3.3R and twice the costs lose 16.2R.
- In the exam, buys lost 1.4R and sells made 17.6R. On practice prices both made a profit.
- 11 of 24 versions passed both practice periods; the start version did not.
- **It suits the others.** On practice prices it made 41.1R on Setup A's losing days, 71.8R on B's and 58.0R on C's. Correlations -0.18, -0.01 and 0.01.
- Checks: a second program written from the rules gave the same result on every trade, in both practice periods and the exam. The clock of the 2010 to 2017 files is New York time, seen from the jump in movement at 09:30 in every season.
- The usual win is below 2 times the risk, which is not the playbook's minimum. Jason asked not to be strict on that while looking for setups that work.
- The 2010 to 2017 prices are now used for Setup D. They are still unseen for A, B and C.

**Decision:** on 29 December 2026 Jason chose to add it to the next demo bot update, last in line (B, A, C, D) and with its own score.

## Setups A, B, C and D in one account (29 December 2026)
`data_tools/together_test.py`, committed in 14100a4 before the run. The bot's limits: one trade at a time, at most 3 a day, order B, A, C, D. 2018 to 13 November 2026, after costs. **These prices were used to build the setups, so the numbers are too kind, most of all for D.**

| Line-up | Trades | Total R | Without best 5 | Worst drop | Years with a profit |
|---|---|---|---|---|---|
| **A, B, C and D** | 3,791 | 166.0 | 144.3 | 20.9 | 9 of 9 |
| A, B and C | 3,343 | 100.4 | 81.1 | 24.4 | 8 of 9 |
| B, C and D | 3,920 | 182.2 | 160.5 | 23.9 | 8 of 9 |
| C and D | 3,347 | 168.2 | 146.5 | 13.0 | 9 of 9 |
| B alone | 1,845 | 101.4 | 91.4 | 25.8 | 7 of 9 |

- The totals of the four setups alone (42.8, 101.4, 73.0 and 95.9R) cannot be added: they compete for one place. Beside A and C, B missed 580 trades worth 68.5R because another trade was open.
- **A, B and C together made no more than B alone.** D is what adds something: 65.6R more, and a smaller worst drop.
- The worst day was -3.0R, inside the 2% daily loss limit.
- All 15 line-ups were compared after the main run, as information. The gaps between the good ones are small and come from used prices, so they are not a reason to change the plan.
- Checks: each setup alone gives the same totals as its own test, and no two trades overlap.

**Decision:** the update keeps all four. Setup A adds least, so its separate score is the one to watch.

## Other markets and times (29 December 2026)
Jason's question: which markets suit the strategies, and what time is best for each? histdata.com 1-minute prices, 2018 to 13 November 2026, and Binance for Bitcoin. **All costs except the Nasdaq's are assumed.** Oil was left out: its free prices miss 2024 to May 2026. Weeks when Europe and New York change clocks apart are left out.

**1. Setups A to D unchanged** (`data_tools/markets_test.py`, committed in 0376b3e before the run) on ten markets at the Tokyo, London and New York opens, 120 mixes.
- **The Nasdaq at New York time is the only place where all four qualified.** At the Tokyo and London opens none did.
- Of 6 other picks from 2018 to 2023, 1 passed 2024 to 2026: Setup B on the S&P 500 at New York (11.1R, then 30.4R). 8 of 108 mixes that had not qualified passed too, so one pass can be luck. It is weak: 0.024R a trade, range -0.040 to 0.087; with 1.5 times the costs 2018 to 2023 becomes -13.1R; and it moves with the Nasdaq's Setup B (correlation 0.51).
- Failed picks: A on the S&P 500, on the DAX at Tokyo time, on the Nikkei at Tokyo (56.0R, then -18.2R) and on Bitcoin; C on the S&P 500 (57.8R, then 9.3R, a loss without its best 5).
- Gold: nothing qualified. With almost no costs A, B and C were mostly positive, so gold's costs matter; real OANDA spreads could change this a little.
- **Setup D qualified on no other market. That is a warning that it may be fitted to the Nasdaq.**
- Bitcoin was dropped by Jason (too volatile), and UK rules ban crypto derivatives for retail customers.

**2. Setups made for each session** (`data_tools/sessions_test.py`, committed in 6989fc6 before the run). A break of the 6-hour range before the open, and a fake break that comes back inside. Eight markets, three opens, 192 mixes. 5 picks from 2018 to 2023, **3 passed** 2024 to 2026; of 182 mixes that had not qualified, 3 passed.

| Pick | 2018 to 2023 | 2024 to 2026 | Without best 5 | Result |
|---|---|---|---|---|
| Nasdaq, New York, break, held to the end | 102.7R, 1,218 trades | 63.0R, 606 trades | 68.6, 29.4 | **PASS** |
| DAX, London, break with the trend, 2R | 33.3R, 133 trades | 25.0R, 322 trades | 23.3, 15.0 | **PASS** |
| DAX, New York, fake break to the middle | 33.0R, 312 trades | 18.9R, 120 trades | 5.9, 1.2 | PASS, narrowly |
| S&P 500, New York, break, held to the end | 68.9R, 1,130 trades | 24.9R, 578 trades | 29.5, -10.1 | FAIL |
| Nasdaq, London, fake break | 63.4R, 399 trades | 11.6R, 163 trades | 33.4, -11.8 | FAIL |

- Checks: a second program following trades on 1-minute candles gave 164.2R, 58.2R and 51.3R, against 165.7R, 58.3R and 52.0R.
- **Nasdaq break:** 0.091R a trade, range 0.020 to 0.162, a profit in all nine years, 120.3R left at three times the costs; worst drop 27.1R. But it is close to A, B and C (correlations 0.65, 0.46 and 0.51), and with one trade at a time it adds nothing beside them: A to D 194.5R, with it 172.9 to 190.8R. (These four-setup totals leave out the clock-change weeks, so they differ from the earlier 166.0R.)
- **DAX London:** 0.128R a trade, range 0.012 to 0.244; worst drop 14.1R; 26.0R left at twice the costs. Correlation with A to D about 0, and it ends before New York opens. **Its weak point is missing prices:** almost all its trades are from 2019, 2020 and 2024 to 2026, because the free files have no early-morning DAX prices in 2018, 2021, 2022 and most of 2023. By year: 23.5, 14.0, -4.3 (2023, 7 trades), 12.2, 13.8, -1.0.
- **DAX fake break:** profit almost gone without its best 5, range includes zero.
- Nothing suited the Tokyo open, gold, the FTSE 100, the Nikkei, EUR/USD or GBP/USD in either test.

**Decision:** nothing added. The DAX setup is the candidate for Setup E. Next: the missing years from another free source, as a fresh exam, and OANDA's real DAX spread.

## The DAX exam on the missing years: failed, dropped (29 December 2026)
Rules, years and marks were saved in 71e7fb9 and 65aeae1 before the only run: `data_tools/dax_exam.py`. Free Dukascopy 1-minute prices for 2018 and 2020 to 2023, only on days the earlier tests could not use. The setup was not changed.

| Trades | Winners | Result | Without best 5 | Worst drop | 2018, 2020, 2021, 2022, 2023 |
|---|---|---|---|---|---|
| 422 | 154 (36%) | **-43.0R** | -53.0R | 51.0R | -1.4, -7.0, -16.2, -3.5, -15.0 |

- **It lost in every one of the 5 years.** About -0.10R a trade, range -0.22 to 0.02. With higher costs it also lost.
- Checks: separate code gave the same result. On the 138 days that both price sources have, the opening prices agree and the trades of 2020 to 2023 are the same (32 trades, +11.4R in both), so the prices are not the reason.
- **Lesson:** the earlier passes rested on the days that happened to have prices. A setup with holes in its prices has to be tested on the holes before it counts.

**Decision:** dropped. There is no candidate for Setup D now.
