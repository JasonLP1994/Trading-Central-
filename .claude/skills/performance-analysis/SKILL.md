---
name: performance-analysis
description: Explain backtest or paper-trading results in plain English and judge how far to trust them. Use when the user asks how a strategy did or why it is losing.
---
# Performance analysis
1. Read the comparison report and CSV in `reports/`, or the paper journal on the dashboard. Keep separate runs and periods apart.
2. Start with the verdict in one sentence: promising, not working, or not enough evidence.
3. Explain average R, profit factor, biggest drop and number of trades. Win rate alone says little.
4. Compare the tuning and unseen periods. A large fall suggests over-fitting.
5. Under about 100 trades, call the result weak evidence. More trades help but prove nothing on their own.
6. Look for dependence on a few trades, one side, or certain hours. Treat such patterns as ideas to test, not as new rules.
7. Suggest one next step. Never predict profit or recommend risking real money.
