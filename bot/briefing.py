"""Daily briefing: calculated facts, plus clearly marked gaps for sourced news."""
from bot.sessions import EARLY_CLOSES, UK, is_trading_day, windows

GAP = "_NOT PROVIDED. Add with a source link and the time it was published._"


def _uk(moment):
    return f"{moment.astimezone(UK):%a %H:%M}"


def build(day, market=None):
    if not is_trading_day(day):
        return f"# Briefing for {day}\n\nUS markets are closed. No trading.\n"
    w = windows(day)
    out = [f"# Briefing for {day}", "", "All times are UK time.", "",
           "| Session | Starts | Ends |", "|---|---|---|"]
    out += [f"| {name} | {_uk(w[key][0])} | {_uk(w[key][1])} |" for name, key in
            (("Futures day", "futures_day"), ("Asian", "asian"), ("London (until New York opens)", "london"),
             ("New York cash", "new_york"))]
    if day in EARLY_CLOSES:
        out += ["", "**New York closes early today.**"]
    out += ["", "## Levels (calculated)", ""]
    levels = {}
    if market and market.days[-1] == day:
        i = len(market.bars) - 1
        levels = {k: p for k, (p, _) in market.levels(i).items()}
        regime, direction = market.regime(i)
        out += [f"Data: {market.label.contract}, {market.label.source}, finished bars to "
                f"{_uk(market.close_time(i))}, delay {market.label.delay_minutes} min"]
        if market.label.fake:
            out += ["", "**FAKE RANDOM DATA**"]
        out += ["", f"Regime: **{regime}**" + (f" ({'up' if direction > 0 else 'down'})" if direction else ""), ""]
        out += [f"- {k}: {p:.2f}" for k, p in levels.items()] or ["No complete session levels in the data yet."]
    else:
        out += ["_No price data for this day was supplied._"]
    high = max((p for k, p in levels.items() if k.endswith("high")), default=None)
    low = min((p for k, p in levels.items() if k.endswith("low")), default=None)
    out += ["", "## Scenarios (mechanical, not predictions)", ""]
    if high is not None and low is not None:
        out += [f"- **Bullish:** price accepts above {high:.2f}, or sweeps a low and closes back inside.",
                f"- **Bearish:** price accepts below {low:.2f}, or sweeps a high and closes back inside.",
                f"- **Neutral:** price stays between {low:.2f} and {high:.2f} without direction."]
    else:
        out += ["_Needs price levels._"]
    for title in ("Economic calendar (with UK times)", "Major economic news", "Inflation, rates and the Federal Reserve",
                  "Employment", "Market sentiment", "Geopolitics", "Seasonality (history, not a prediction)"):
        out += ["", f"## {title}", "", GAP]
    return "\n".join(out) + "\n"
