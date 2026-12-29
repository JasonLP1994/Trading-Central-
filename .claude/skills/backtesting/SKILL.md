---
name: backtesting
description: Backtest the futures setups or a new reviewed strategy on past data with realistic costs. Use when the user asks to backtest, test, tune or compare strategies.
---
# Backtesting
1. Confirm the file's label matches the chart: instrument, contract, source, delay and time zone.
2. Run `python3 -m unittest`, then `python3 -m bot.main compare --data <file>`. Each setup is tested alone.
3. Results come as tuning (first 70% of days) and unseen (last 30%). Tune only on the first. Note every look at the unseen part that led to a change.
4. Check several trades by hand using the CSV written beside the report.
5. Say plainly that MACRO and BOOKMAP were not tested, and whether the data was fake.
6. Rule changes need Jason's agreement and `approve-rules`.
7. Use `performance-analysis` to explain the result.

The simple `backtest --strategy` command is the earlier demo for textbook rules.
Limits: one position at a time, 5-minute bars, no partial fills. If one bar touches stop and target, the loss is assumed.
