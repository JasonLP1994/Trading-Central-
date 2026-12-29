# Strategy

Based on Jason's illustrated playbook, version 1.0 (December 2026). Everything here is a hypothesis to test, not a proven signal. Exact numbers live in `config/system.json`.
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

The playbook (page 6) also leaves its detection thresholds as a research task. So the current version is called a stand-in, `trend_pullback_proxy`. It needs an IMBALANCE, a line through the last two swing lows of an up-trend, a touch and rejection of that line, and a target that projects the pullback's height beyond the high. Short trades mirror this. It can be backtested but **cannot** pass the checklist in paper trading.

## Setup C: opening range breakout
**Status: OANDA demo only, unproven.** Not from the playbook. On three years of OANDA prices it made 0.035R a trade over 364 trades, which could be luck. See `RESEARCH_LOG.md`.

1. **Range:** the high and low of the first 15 minutes of New York.
2. **Breakout:** the first 5-minute close beyond the range in the direction of the 1-hour trend, up to 2 hours after the range is set. One a day.
3. **Stop:** 4 ticks beyond the other side of the range, and at least one average candle away.
4. **Target:** twice the risk, set from the real entry price. **Exit** before New York closes.
5. **Demo only:** no trade if price moves more than a quarter of the stop distance while waiting for `yes`. REALITY and BOOKMAP are NOT TESTED for this setup; MACRO still applies.

## Setup B: AMD reality pingback
**Status: coded from Jason's playbook (pages 7 and 8), awaiting real data.**

1. **Accumulation:** a known session level holds liquidity.
2. **Manipulation:** price trades beyond the level within the last 6 bars and stretches outside the Bollinger Band. No entry yet.
3. **Distribution:** price closes back inside, with a strong candle (body at least 0.6 of the average range) and a candle-body close through the opposing fair value gap (IFVG).
4. **Retest:** within 12 bars, a later candle dips into the inverted zone and closes back beyond it. A close through the far side, or a new extreme, cancels the setup.
5. **Bookmap:** checked at the retest, not at the first spike.
6. **Stop:** 4 ticks beyond the furthest point of the sweep.
7. **Target:** the next opposite session level. This is fixed before the ratio is worked out. If it offers less than 2:1, there is no trade.

The bar counts, candle size and "newest gap" choice are ASSUMPTIONS. Bollinger middle, VWAP and nearest-reference targets are each tested as separate experiments.
It is refused against a clear IMBALANCE. A structure shift (a close beyond the last swing) is **tested both ways** (Jason's decision, December 2026): `compare` runs `baseline` without it and `add structure shift` with it. Paper trading uses the baseline until real-price results are reviewed.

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
- Playbook pages 3 and 7: automatic drawing of a consolidation range, equal highs/lows and major support/resistance. Only session levels are used today.
- 1-minute entries. The playbook keeps 5 minutes first and tests 1 minute separately later.
- Fabio's volume-profile targets. The playbook keeps these separate from our VWAP and Bollinger references.
- Seasonality and daily structure.
