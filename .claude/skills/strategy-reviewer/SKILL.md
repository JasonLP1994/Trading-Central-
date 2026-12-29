---
name: strategy-reviewer
description: Check whether a strategy's rules are complete, exact and testable before they are coded. Use when the user asks to review, critique or approve a strategy.
---
# Strategy reviewer
Read `strategies/<name>/strategy.md`, and `rules.py` if it exists. Check:
1. **Exact:** would two people mark the same trades on the same chart? Flag words like "strong" or "clean".
2. **Complete:** market, timeframe, hours, setup, entry, stop, exit and no-trade rules all exist.
3. **No hindsight:** each rule uses only information available at that moment. Swing points are only known after their confirming bars.
4. **Data:** the rules can be tested with the data we have.
5. **Costs:** the typical target is comfortably larger than fees and slippage.
6. **Simple:** every extra filter has a reason other than improving a past result.
7. **Code matches words**, if coded.

List problems in order of importance with a suggested fix. The user decides on rule changes.
Set the status to `reviewed` only when no `MISSING` item remains and the user agrees with every `ASSUMPTION`.
