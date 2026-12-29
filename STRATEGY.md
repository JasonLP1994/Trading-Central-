# Strategy

Everything here is a hypothesis to test, not a proven signal. Exact numbers live in `config/system.json`.
`ASSUMPTION` marks a choice we made because no source gave one.

## Context
| Part | Rule |
|---|---|
| Session | New York, watching the first 15 minutes before any entry. Last entry 60 minutes before the close, flat 5 minutes before it (ASSUMPTION) |
| Levels | Previous futures day, Asian and London high/low, and the New York 15-minute opening range |
| Asian window | Tokyo cash open to London cash open (ASSUMPTION) |
| London window | London cash open to New York cash open (ASSUMPTION) |
| Bollinger Bands | 20-bar simple average of closes, 2 standard deviations. The middle is "reality" |
| VWAP | Resets each futures day at 18:00 New York, using (high + low + close) / 3 |

Time zones and daylight saving are automatic. Holidays and early closes are in `config/calendar.json`.

## Market regime
Measured on the last 20 finished 15-minute moves. **Efficiency** is the net move divided by the total distance travelled. All thresholds are ASSUMPTIONS.

| Regime | Rule |
|---|---|
| IMBALANCE | efficiency 0.35 or more, and the 1-hour trend does not disagree |
| BALANCE | efficiency 0.20 or less |
| TRANSITION | strong movement against the 1-hour trend, or an in-between market losing the trend's momentum |
| UNCLEAR | anything else, or too little data: **no trade** |

## Setup A: Little RZY trend continuation
**Status: partly built.** The basic geometry matches the written playbook, but parts are missing and it has not been checked against real marked charts. See `RESEARCH_LOG.md`.

So the current version is called a stand-in, `trend_pullback_proxy`. It needs an IMBALANCE, a line through the last two swing lows of an up-trend, a touch and rejection of that line, and a target that projects the pullback's height beyond the high. Short trades mirror this. It can be backtested but **cannot** pass the checklist in paper trading.

## Setup B: AMD reality pingback
**Status: our own version, coded and awaiting real data.** It follows Candace Lau's playbook on the sweep, IFVG and stop, but differs on the entry, the chart timeframe and the Bollinger rule. See `RESEARCH_LOG.md`.

1. **Accumulation:** a known session level holds liquidity.
2. **Manipulation:** price trades beyond the level within the last 6 bars and stretches outside the Bollinger Band.
3. **Distribution:** price closes back inside, with a strong candle (body at least 0.6 of the average range) and a close through an opposing fair value gap (IFVG).
4. **Stop:** 4 ticks beyond the furthest point of the sweep.
5. **Target:** the nearest of the Bollinger middle, VWAP or an opposite level that offers at least 2:1 (ASSUMPTION). This can skip a nearer obstacle, so it needs testing.

It is refused against a clear IMBALANCE. A sweep alone is never an entry. A break of the last swing is recorded and tested as an extra filter.

## Seven-point checklist
MACRO, SESSION, DIRECTION, REALITY, SETUP, BOOKMAP, RISK. Any FAIL rejects the trade; any WAIT holds it; all seven must PASS for a paper trade.
In backtests MACRO and BOOKMAP show NOT TESTED, because no honest historical record exists.

| Bookmap | Price response | Reading |
|---|---|---|
| Large green | rises | potential aggressive buying: supports longs |
| Large green | no progress | potential seller absorption: supports shorts |
| Large red | falls | potential aggressive selling: supports shorts |
| Large red | no progress | potential buyer absorption: supports longs |

The contract must match exactly. NQ and MNQ are never mixed.

## Not in the system yet
Seasonality, 1-minute confirmation, daily structure, and Fabio's asymmetric opportunities (no source supplied).
