# Research log

Last updated: 29 December 2026. "Search extract" means a web-search summary of the page, not the page itself.

## Your sources
| Source | Opened? | What we have |
|---|---|---|
| Bollinger reality, youtu.be/AVVM-FyewLg | No | Nothing verified. A search result links this video to a Marci Silfrain interview, so it may be about Little RZY too |
| Trading philosophy, youtu.be/tvERE-Beu2U | No | Nothing |
| Bookmap order flow, youtu.be/3hpEo_n8Ohw | No | Nothing |
| Candace Lau, youtu.be/-kGVL93XfyE | No | Nothing |
| [NQ liquidity sweep playbook](https://www.chartfanatics.com/strategies/nq-liquidity-sweep-reversal-scalping-strategy) | No | Search extract |
| [Little RZY playbook](https://www.chartfanatics.com/strategies/measured-move-trend-strategy) | No | Search extract |
| [Bookmap dot filtering](https://bookmap.com/learning-center/getting-started/volume/volume-dots-filtering) | No | Search extract |

The sites are blocked in the cloud workspace. **Transcripts pasted or saved by Jason are the best fix for the videos.**

### Little RZY (search extract)
- A small pullback inside a trend, after a strong first move. Each one gets its own trendline and measured move.
- Measure vertically from a candle to the trendline. Enter as price rejects the line and the trend resumes.
- Stop beyond the trendline or recent swing. Target: the same distance projected.
- The first and second patterns in a trend are said to be strongest.
- **MISSING:** which points anchor the trendline, which candle is measured, where the projection starts, what counts as rejection, the timeframe, and when a trend is over.

### NQ liquidity sweep (search extract)
- Order: higher-timeframe view, premium or discount, liquidity pool, sweep, IFVG/FVG, displacement, entry. Target: the opposite liquidity.
- The 1-minute chart is described as the main execution chart. **Ours uses 5 minutes, as Jason specified.** This difference needs a decision.
- **MISSING:** exact stop, session times, displacement size, and confirmation that this page is Candace Lau's method.

### Bookmap dot filtering (search extract)
- A slider hides trades below a chosen size. It changes the display, not the data. Dots can also vanish when zooming in.
- **MISSING:** a sensible minimum size for NQ and for MNQ. These will differ.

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
| [Databento](https://databento.com/docs/quickstart) | Official CME history. $125 free credit for new users, lasting 6 months. History since 2010 | Going over the credit costs money: check the price of each request first. Needs an account and key |
| [TradingView export](https://www.tradingview.com/support/folders/43000561757-i-want-to-export-download-chart-data/) | CSV of the bars loaded on the chart | Appears to need a paid plan; the exact plan is unconfirmed |
| [Bookmap free plan](https://bookmap.com/packages) | Futures are delayed. Real-time costs extra for software and exchange fees | Fine for study. Compare using the time on the chart, never the clock |
| Unofficial price downloads | Not used | Licence unclear |

**Best next step for real backtests:** Databento's free credit, with a spending check before any download.

## Limits that apply to all of it
- Delayed data is not real time. The paper engine will not enter a trade before your checks were recorded.
- "Continuous" futures join several contracts together. Price jumps at the joins can create false signals.
- 5-minute bars hide the order of prices inside each bar.
- Old news and Bookmap views cannot be recreated honestly, so backtests leave them out.
- The 2027 holiday dates are provisional: check [CME](https://www.cmegroup.com/trading-hours) and [NYSE](https://www.nyse.com/publicdocs/nyse/ICE_NYSE_2027_Yearly_Trading_Calendar.pdf).
