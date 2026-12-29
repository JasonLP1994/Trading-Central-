# Bollinger mean reversion

Status: draft
Source: ASSUMPTION. A textbook starter written to exercise the lab, not taken from a trader.

- **Setup:** 20-bar average, with bands 2 standard deviations away.
- **Long:** the previous close was below the lower band and this close is back inside.
- **Short:** the mirror image at the upper band.
- **Stop:** 1 standard deviation beyond the closing price.
- **Target:** the 20-bar average.

## Open questions
- Which market, timeframe and hours?
- Should it stay out of strong trends?
