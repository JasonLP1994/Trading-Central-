"""New Setup C, sweep into a zone: a research test. Nothing in the bot or the demo uses this file.

Logic from Tradexsayan's Short "ICT 15 Minute Trading Strategy", which Jason chose for Setup C on 29 December 2026.
Rules written BEFORE any result was seen. Long shown; short is the mirror. All on 15-minute candles.
From the video:
1. Break of structure: a candle closes above the last swing high.
2. Point of interest: the last falling candle at the swing low that started the rise to that swing high. The zone runs
   from the lowest low there up to that candle's high.
3. Liquidity sweep: price falls below the pullback low made between the swing high and the break, into the zone.
4. Entry after the reaction: the first candle to close back above the zone. Enter at the next open.
5. Stop just below the zone (4 ticks). 6. Target: the highest price since the break.
Not in the video, so chosen here:
7. A swing high or low is beyond the 3 candles on each side, and is known only after those 3 have closed.
8. The zone sits below the pullback low, and its swing low is at most 200 candles before the break.
9. The setup ends if price goes below the zone, after 96 candles, or when a newer one forms.
10. The target is at least as far as the stop, and the stop is at least half an average candle (last 14) away.
11. Any hour, but no entry in New York's last hour. Out 5 minutes before New York closes, so never held overnight.
12. One trade at a time. Costs: half the spread (the larger of the average and the one at the fill) plus 0.25 points
    for each fill. If one 5-minute candle reaches both the stop and the target, the stop counts.

To pass, the same four marks as the other setups: 100 trades, a profit after costs, a profit without the best 5
trades, and a profit in at least 2 of the 3 years. Run once, with no other versions.
"""
import argparse
import zipfile
from collections import defaultdict
from datetime import timedelta
from statistics import fmean

from bot.config import SafetyError
from bot.market_data import Bar
from bot.sessions import is_trading_day, trade_date, windows
from data_tools.oanda_backtest import read
from data_tools.setup_a_test import summary
from data_tools.setup_c_test import marks

SWING, OLDEST, WAIT, ATR, TICK = 3, 200, 96, 14, 0.25
FIVE, FIFTEEN = timedelta(minutes=5), timedelta(minutes=15)


def fifteen(bars):
    """Full 15-minute candles only."""
    groups = defaultdict(list)
    for b in bars:
        groups[b.time - timedelta(minutes=b.time.minute % 15)].append(b)
    return [Bar(t, g[0].open, max(b.high for b in g), min(b.low for b in g), g[-1].close, 0)
            for t, g in sorted(groups.items()) if len(g) == 3]


def signals(candles, sign):
    """For shorts (sign -1) the chart is turned upside down, so one set of rules covers both."""
    o, c = [sign * b.open for b in candles], [sign * b.close for b in candles]
    h = [max(sign * b.high, sign * b.low) for b in candles]
    l = [min(sign * b.high, sign * b.low) for b in candles]
    top, lows, live, found = None, [], None, []
    for i in range(2 * SWING, len(candles)):
        j = i - SWING                                                           # rule 7
        if h[j] > max(h[j - SWING:j]) and h[j] >= max(h[j + 1:i + 1]):
            top = j
        if l[j] < min(l[j - SWING:j]) and l[j] <= min(l[j + 1:i + 1]):
            lows.append(j)
        if live:
            live["peak"] = max(live["peak"], h[i])
            if l[i] < live["bottom"] or i - live["broke"] > WAIT:
                live = None
            else:
                live["touched"] = live["touched"] or l[i] <= live["top"]
                if live["touched"] and c[i] > live["top"]:
                    stop, near = live["bottom"] - 4 * TICK, fmean(h[k] - l[k] for k in range(i - ATR + 1, i + 1)) / 2
                    if i >= ATR and c[i] - stop >= near:
                        found.append({"at": candles[i].time + FIFTEEN, "sign": sign, "stop": sign * stop,
                                      "target": sign * live["peak"], **{k: live[k] for k in ("swing", "origin", "broke")},
                                      "zone": (live["bottom"], live["top"]), "pullback": live["pullback"], "i": i})
                    live = None
        if top is not None and c[i] > h[top] >= c[i - 1]:
            pullback = min(l[top + 1:i + 1])
            origin = next((k for k in reversed(lows) if k < top and l[k] < pullback), None)
            swing, top = top, None                                              # each swing high is used once
            if origin is None or i - origin > OLDEST:
                continue
            block = next((k for k in range(origin, max(origin - 10, -1), -1) if c[k] < o[k]), None)
            if block is None or h[block] >= pullback:
                continue
            live = {"swing": swing, "origin": origin, "broke": i, "bottom": min(l[block:origin + 1]), "top": h[block],
                    "pullback": pullback, "peak": h[i], "touched": False}
    return found


def trades(bars, spreads):
    candles, index = fifteen(bars), {b.time: i for i, b in enumerate(bars)}
    average, found, free = fmean(spreads.values()), [], None

    def cost(i):
        return max(average, spreads[bars[max(i - 1, 0)].time]) / 2 + 0.25
    for s in sorted(signals(candles, 1) + signals(candles, -1), key=lambda s: s["at"]):
        i, day, sign = index.get(s["at"]), trade_date(s["at"]), s["sign"]
        if i is None or free and s["at"] < free or not is_trading_day(day):
            continue
        close = windows(day)["new_york"][1]
        if s["at"] >= close - timedelta(hours=1):
            continue
        entry = bars[i].open + sign * cost(i)
        risk, reward = (entry - s["stop"]) * sign, (s["target"] - entry) * sign
        if risk <= 0 or reward < risk:
            continue
        for j in range(i, len(bars)):
            b = bars[j]
            if b.time >= close - FIVE:
                price, why = b.open, "end of session"
                break
            if (b.low <= s["stop"]) if sign == 1 else (b.high >= s["stop"]):
                price, why = (min if sign == 1 else max)(s["stop"], b.open), "stop"
                break
            if (b.high > s["target"]) if sign == 1 else (b.low < s["target"]):
                price, why = s["target"], "target"
                break
        else:
            price, why = b.close, "end of data"
        paid = 0 if why == "target" else cost(j)                                # a target is a limit order
        found.append({**s, "day": day, "side": "long" if sign == 1 else "short", "entry": entry, "from": i, "to": j,
                      "entry_time": s["at"], "exit_time": b.time, "exit_reason": why, "reward": reward / risk,
                      "r": ((price - entry) * sign - paid) / (risk + cost(i))})
        free = b.time + FIVE
    return found


def session(t):
    start = windows(t["day"])["new_york"][0]
    return "New York" if t["entry_time"] >= start else "before New York"


def main(argv=None):
    parser = argparse.ArgumentParser(description="New Setup C research test")
    parser.add_argument("--data", required=True, help="the zip made by get_oanda_prices.sh")
    args = parser.parse_args(argv)
    try:
        bars, spreads = read(args.data)
    except (SafetyError, ValueError, KeyError, TypeError, OSError, zipfile.BadZipFile) as e:
        parser.exit(2, f"STOPPED: {e}\n")
    found = trades(bars, spreads)
    result = marks(found)
    print("OANDA CFD, not futures. MACRO, news and BOOKMAP not tested. After spread and slippage.")
    print("PASS" if all(result.values()) else "FAIL", result)
    print(summary(found))
    for label, key in (("year", lambda t: t["day"].year), ("side", lambda t: t["side"]), ("time", session),
                       ("exit", lambda t: t["exit_reason"])):
        parts = defaultdict(list)
        for t in found:
            parts[key(t)].append(t["r"])
        print(f"by {label}: " + ", ".join(f"{k}: {len(v)} trades {sum(v):+.1f}R" for k, v in sorted(parts.items())))
    bad = total = peak = drop = 0
    for t in found:                              # replay each trade straight from the raw bars
        up, path = t["sign"] == 1, bars[t["from"]:t["to"]]
        bad += any((b.low <= t["stop"] or b.high > t["target"]) if up else (b.high >= t["stop"] or b.low < t["target"])
                   for b in path)
        total += t["r"]
        peak = max(peak, total)
        drop = max(drop, peak - total)
    print(f"replayed from raw prices: {bad} mismatches in {len(found)}. Worst drop {drop:.1f}R")


if __name__ == "__main__":
    main()
