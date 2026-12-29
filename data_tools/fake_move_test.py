"""New Setup C, fake move and gap reversal ("PO3 + IFVG"): research only. Nothing in the bot or demo uses this file.

Logic from a TikTok video Jason sent for Setup C on 29 December 2026. Written BEFORE any result was seen.
The video uses 1-minute candles inside each hour. Our prices are 5-minute, so the MAIN version uses 5-minute candles
inside each 4-hour candle (New York 18:00, 22:00, 02:00 and so on): 48 small candles to one big one, close to the
video's 60. It tests the idea, not the exact method. Long shown; short is the mirror.
From the video:
1. Accumulation: the range of the first quarter of the big candle.
2. Manipulation: price then falls below that range and leaves a gap on the way down: a candle whose high is below the
   low of the candle two before it. The middle candle comes after the accumulation.
3. Entry: a later candle closes above the latest such gap. Enter at the next open, inside the same big candle.
4. Stop: 4 ticks below the gap. 5. Target: the highest price since the big candle opened.
Chosen here: 6. The target is at least as far as the stop, and the stop at least half an average candle (last 14) away.
7. One trade for each big candle and one at a time. No entry in New York's last hour; out 5 minutes before its close.
8. Costs: half the spread (the larger of the average and the one at the fill) plus 0.25 points for each market fill.
   If one candle reaches both the stop and the target, the stop counts.

MAIN has to pass the same four marks as the other setups. The 15 other versions change the big candle (1 hour, with a
15-minute accumulation), the stop (beyond the whole fake move), the hours (New York entries only) or the target (2 times
the risk). They are chosen between by the rule in data_tools/improve.py, and are leads only: the best of 16 looks better
than it is.
"""
import argparse
import zipfile
from collections import defaultdict
from datetime import timedelta
from itertools import product
from statistics import fmean

from bot.config import SafetyError
from bot.sessions import NEW_YORK, is_trading_day, trade_date, windows
from data_tools.improve import best, score
from data_tools.oanda_backtest import read
from data_tools.setup_a_test import summary
from data_tools.setup_c_test import marks

FIVE, TICKS, ATR = timedelta(minutes=5), 1.0, 14
MAIN = (4, "gap", "all hours", "own")
VERSIONS = [MAIN] + [v for v in product((4, 1), ("gap", "whole move"), ("all hours", "New York"), ("own", "2R")) if v != MAIN]


def big_candles(bars, hours):
    """[(trade date, first bar, end)] where every 5-minute bar from the open is present up to `end`."""
    groups = defaultdict(list)
    for i, b in enumerate(bars):
        groups[trade_date(b.time), (b.time.astimezone(NEW_YORK).hour + 6) % 24 // hours].append(i)
    out = []
    for (day, slot), g in groups.items():
        local = bars[g[0]].time.astimezone(NEW_YORK)
        if not is_trading_day(day) or local.minute or (local.hour + 6) % 24 != slot * hours:
            continue
        end = g[0] + 1
        while end <= g[-1] and bars[end].time == bars[end - 1].time + FIVE:
            end += 1
        out.append((day, g[0], end))
    return out


def signals(bars, start, end, hours):
    """Every reversal inside one big candle, in time order. Shorts are the chart turned upside down."""
    quiet, found = start + hours * 3, []
    for sign in (1, -1):
        high = lambda i: max(sign * bars[i].high, sign * bars[i].low)
        low = lambda i: min(sign * bars[i].high, sign * bars[i].low)
        if quiet >= end:
            continue
        floor, bottom, gap = min(map(low, range(start, quiet))), float("inf"), None
        for i in range(quiet, end - 1):
            bottom = min(bottom, low(i))
            if gap and sign * bars[i].close > gap[1]:
                found.append({"i": i, "sign": sign, "gap": gap, "bottom": bottom, "floor": floor,
                              "top": max(map(high, range(start, i + 1)))})
                gap = None
            elif i - 1 >= quiet and bottom < floor and high(i) < low(i - 2):
                gap = (high(i), low(i - 2), i)
    return sorted(found, key=lambda s: s["i"])


def trades(bars, spreads, version):
    hours, stop_at, when, aim = version
    average, found, free = fmean(spreads.values()), [], -1
    cost = lambda i: max(average, spreads[bars[max(i - 1, 0)].time]) / 2 + 0.25
    for day, start, end in big_candles(bars, hours):
        opens, close = windows(day)["new_york"]
        for s in signals(bars, start, end, hours):
            i, sign = s["i"] + 1, s["sign"]
            if i <= free or i < ATR or bars[i].time >= close - timedelta(hours=1) or \
                    when == "New York" and bars[i].time < opens:
                continue
            stop = sign * ((s["gap"][0] if stop_at == "gap" else s["bottom"]) - TICKS)
            entry = bars[i].open + sign * cost(i)
            risk = (entry - stop) * sign + cost(i)
            target = sign * s["top"] if aim == "own" else entry + sign * 2 * risk
            near = fmean(b.high - b.low for b in bars[i - ATR:i]) / 2
            if (bars[i].open - stop) * sign < near or (target - entry) * sign < risk:
                continue
            for j in range(i, len(bars)):
                b = bars[j]
                if b.time >= close - FIVE:
                    price, why = b.open, "end of session"
                    break
                if (b.low <= stop) if sign == 1 else (b.high >= stop):
                    price, why = (min if sign == 1 else max)(stop, b.open), "stop"
                    break
                if (b.high > target) if sign == 1 else (b.low < target):
                    price, why = target, "target"
                    break
            else:
                price, why = bars[-1].close, "end of data"
            paid = 0 if why == "target" else cost(max(j, i))
            found.append({**s, "day": day, "start": start, "from": i, "to": j, "side": "long" if sign == 1 else "short",
                          "entry": entry, "stop": stop, "target": target, "exit_reason": why, "New York": bars[i].time >= opens,
                          "r": ((price - entry) * sign - paid) / risk, "before costs": (price - bars[i].open) * sign / risk})
            free = j
            break
    return found


def main(argv=None):
    parser = argparse.ArgumentParser(description="Fake move and gap reversal research test")
    parser.add_argument("--data", required=True, help="the zip made by get_oanda_prices.sh")
    args = parser.parse_args(argv)
    try:
        bars, spreads = read(args.data)
    except (SafetyError, ValueError, KeyError, TypeError, OSError, zipfile.BadZipFile) as e:
        parser.exit(2, f"STOPPED: {e}\n")
    scores = {}
    for v in VERSIONS:
        found = trades(bars, spreads, v)
        scores[v] = score([(t["day"], t["r"]) for t in found])
        if v == MAIN:
            result = marks(found)
            print("OANDA CFD, not futures. MACRO, news and BOOKMAP not tested. After spread and slippage.")
            print("MAIN", "PASS" if all(result.values()) else "FAIL", result)
            print(summary(found))
            print(f"before costs, information only: {sum(t['before costs'] for t in found):+.1f}R")
            for label in ("side", "New York", "exit_reason"):
                parts = defaultdict(list)
                for t in found:
                    parts[t[label]].append(t["r"])
                print(f"by {label}: " + ", ".join(f"{k}: {len(x)} trades {sum(x):+.1f}R" for k, x in sorted(parts.items())))
            bad = sum(any((b.low <= t["stop"] or b.high > t["target"]) if t["sign"] == 1 else
                          (b.high >= t["stop"] or b.low < t["target"]) for b in bars[t["from"]:t["to"]]) for t in found)
            print(f"replayed from raw prices: {bad} mismatches in {len(found)}\n")
    pick = best(scores)
    for v, s in scores.items():
        print(f"{v[0]}-hour stop {v[1]:10} {v[2]:9} target {v[3]:3} {s['trades']:5} trades {s['winners']:4} winners "
              f"{s['total']:+7.1f}R no best 5 {s['without best 5']:+7.1f}R drop {s['drop']:6.1f}R "
              + " ".join(f"{x:+.1f}" for x in s["years"].values()) + (" <- MAIN" if v == MAIN else "") + (" <- LEAD" if v == pick else ""))


if __name__ == "__main__":
    main()
