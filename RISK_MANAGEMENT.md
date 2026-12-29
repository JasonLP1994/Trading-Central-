# Risk management

Protecting the simulated account comes first. These are starting values to test, not ideal ones. Change them in `config/system.json`, then approve the change.

| Limit | Value | From |
|---|---|---|
| Simulated account | $50,000 | ASSUMPTION |
| Risk per trade, including costs | 0.5% | ASSUMPTION |
| Stop new trades after a daily loss of | 2% | ASSUMPTION |
| Trades per day | 3 | ASSUMPTION |
| Contracts per trade | 10 at most, whole contracts only | ASSUMPTION |
| Minimum reward-to-risk, after costs | 2:1 (3:1 tested separately) | Jason |
| Break-even stop after 1R | off; tested as an experiment | Jason |

## Always
- Every trade has an entry, structural stop, target, size and maximum planned risk before it starts.
- A stop can only move towards safety. The code refuses to widen one.
- Size and reward-to-risk are checked again at the real simulated entry price.
- If one contract would risk too much, there is no trade.
- One position at a time, closed before the New York close.

## Simulated costs
- Commission per contract, each way: $0.75 micro, $2.50 standard. ASSUMPTION: replace with a real broker's figures.
- One tick of slippage on entries, stops and timed exits.
- Targets fill only if price trades one tick beyond them.
- If price jumps past the stop, the worse price is used.
- If one bar touches both stop and target, the loss is assumed.

A gap can still lose more than 1R.

| Contract | One point | One tick (0.25) |
|---|---|---|
| NQ | $20 | $5.00 |
| MNQ | $2 | $0.50 |
| ES | $50 | $12.50 |
| MES | $5 | $1.25 |

## The OANDA demo bot
The same limits apply, with the demo account's own balance and currency. Setup C can be open next to a trade of A or B, so up to 1% can be at risk at once, and C stays open overnight: OANDA holds its stop, but a gap can lose more than 0.5%. One "contract" is 2 CFD units ($2 a point, like MNQ), so the largest size is 20 units. Sizes go in steps of 1 unit. Costs use the live spread. The daily count and loss include every trade in that demo account. Outside this bot's control: if the Mac sleeps, crashes or loses internet, OANDA still holds the stop (and Setup B's target), but Setup A's half-hourly exit, Setup B's one-hour exit and the end-of-session close will not happen until it runs again.

Because of the 20-unit maximum, a setup with a near stop can risk less than 0.5%.

## The safety locks
1. `mode` accepts only `paper`. The only broker code is `demo/`, which knows OANDA's practice address and no other, and needs Jason's yes for each trade, until he switches it to automatic himself; that choice is remembered. The risk limits apply either way. The demo bot has no news block since 29 December 2026, so spreads and slippage around news can cost more than planned.
2. A changed rule, limit or fill stops the system until it is approved and logged in `config/CHANGELOG.md`.
3. Market story and Bookmap records are written once and time-stamped, and a trade can only start after them.
4. Finished paper trades are never rewritten.
