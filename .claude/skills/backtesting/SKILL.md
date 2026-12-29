---
name: backtesting
description: Code and test a reviewed strategy on past price data with realistic costs. Use when the user asks to backtest, test or compare strategies.
---
# Backtesting
1. Check that the status is `reviewed`. If it is not, say so; a draft may only be run as a code check.
2. Confirm the data source, market, timeframe, time zone and date range. Never present `sample-data` results as evidence.
3. Check that `Costs` in `bot/execution.py` suits this market and broker.
4. Run `python -m unittest`, then `python -m bot.main backtest --strategy <name> --data <file>`.
5. Tune only on the first 70%. Every look at the last 30% followed by a change makes it less "unseen", so note each one in the change log.
6. Check several trades by hand against the bars.
7. Record the run in the strategy's change log. Use `performance-analysis` to explain it.

Known limits: one position at a time, bar data only, no overnight funding, no partial fills. If one bar touches both stop and target, the stop is assumed.
