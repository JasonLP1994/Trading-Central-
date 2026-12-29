---
name: macro-briefing
description: Prepare the daily macroeconomic briefing with sourced news, event times in UK time and three scenarios. Use before a trading session or when asked what is happening today.
---
# Macro briefing
1. Run `python3 -m bot.main brief` (add `--data` if there is a price file). It calculates session times and levels.
2. Fill each NOT PROVIDED section from primary sources where possible: BLS, BEA, Federal Reserve, US Treasury, CME.
3. Give each item its link and publication time. Convert event times to UK time for that date; US and UK clocks change on different weeks.
4. Leave a section NOT PROVIDED if no reliable source opens.
5. Seasonality needs the years covered, the number of cases and the source. It is history, not a forecast.
6. Finish with bullish, bearish and neutral scenarios, each with what would prove it wrong.

The briefing is commentary. It never changes a rule or approves a trade. Jason writes the market story on the dashboard.
