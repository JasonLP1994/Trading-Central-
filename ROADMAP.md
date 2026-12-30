# Roadmap

## Architecture
```
price file + label -> data checks -> sessions, indicators, levels -> regime -> setup detection
                                                                                  |
your market story + your Bookmap check -------------------------> seven-point checklist
                                                                                  |
                                               risk and size -> simulated orders -> journal -> results, dashboard

briefing and AI commentary: for reading only, with no path to an order
```

## Works now
- Data checks: exchange, contract, expiry, tick size, time zone, gaps, stale and fake data
- UK session times with daylight saving, holidays and early closes
- Bollinger Bands, session VWAP, liquidity levels, regime
- Seven-point checklist, risk limits, simulated orders, journal of taken and rejected setups
- Backtests of each setup alone, with filter, 3:1 and break-even experiments
- Paper trading from exported files, and a dashboard for Mac and iPad

## Unverified
- **Whether either setup makes money.** Neither has been tested on real prices.
- The Little RZY stand-in against real marked charts, and the four YouTube videos
- Every ASSUMPTION in `STRATEGY.md` and `RISK_MANAGEMENT.md`
- The 2027 holiday calendar

## Next, in order
1. **Sources:** transcripts of the four videos, then settle the MISSING items in `RESEARCH_LOG.md`.
2. **Real history:** one to two years of MNQ or NQ 5-minute bars within a free allowance.
3. **Little RZY:** add the strong first move, structure count and Bollinger location, then check it on marked examples.
4. **Setup B:** measure how often it trades on real prices, compare the target choices, then test 1-minute bars separately.
   Add automatic range drawing (playbook page 7).
5. **OANDA demo bot:** version 7 trades Setup A (momentum), Setup B (candle range theory) and, on the S&P 500, Setup C (RSI(2)) (`demo/setups.py`). Jason approved these rules on his Mac on 30 December 2026. Its results are CFD results, not futures results.
6. **Forward paper trading:** build towards 100 simulated trades per setup, with notes.
7. **Contract rolls:** Databento files leave out the bar where the contract changes, so that day is not traded. Other sources still need this.
8. **Briefing:** automatic economic calendar from an authorised source.
9. **Later:** seasonality study, daily structure, Fabio's ideas, ES/MES, combining setups.

Real-money trading is not on this roadmap.

Small fix for the next rules version (not worth a new approval by itself): `demo/screen.py` starts `looked` and `charted` at 0, so on a computer that started less than a minute ago the charts appear up to a minute late, and `tests/test_screen.py` can fail once. Start them at minus infinity.
