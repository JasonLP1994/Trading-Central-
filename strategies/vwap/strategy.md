# VWAP reclaim

Status: draft
Source: ASSUMPTION. A textbook starter written to exercise the lab, not taken from a trader.

VWAP is the day's average price, weighted by volume.

- **Setup:** at least 12 bars into the day, with real volume in the data.
- **Long:** the previous close was below VWAP and this close is above it.
- **Short:** the mirror image.
- **Stop:** the lowest low (long) or highest high (short) of the last 6 bars today.
- **Target:** 2 times the stop distance.

## Open questions
- Which market and timeframe?
- When does the day start? ASSUMPTION: midnight in the data's own time. For stocks or futures this should be the session open.
