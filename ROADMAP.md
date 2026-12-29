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
- Little RZY geometry, and how closely Setup B follows Candace Lau
- Every ASSUMPTION in `STRATEGY.md` and `RISK_MANAGEMENT.md`
- The 2027 holiday calendar

## Next, in order
1. **Sources:** transcripts of the four videos, then settle the MISSING items in `RESEARCH_LOG.md`.
2. **Real history:** one to two years of MNQ or NQ 5-minute bars within a free allowance.
3. **Little RZY:** agree marked examples, then build the real detector.
4. **Setup B:** decide 1-minute or 5-minute entries, then retest.
5. **Forward paper trading:** build towards 100 simulated trades per setup, with notes.
6. **Contract rolls:** detect joins in continuous data.
7. **Briefing:** automatic economic calendar from an authorised source.
8. **Later:** seasonality study, daily structure, Fabio's ideas, ES/MES, combining setups.

Real-money trading is not on this roadmap.
