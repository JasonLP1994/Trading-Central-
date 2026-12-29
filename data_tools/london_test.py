"""New Setup C, London breakout: a research test. Nothing in the bot or the demo uses this file.

Rules approved by Jason on 29 December 2026, BEFORE any result was seen. Long shown; short is the mirror.
1. Range: the high and low from midnight to 08:00 UK time.
2. A 5-minute candle closes above the range high, and the candle before it had not. Enter at the next open.
3. Entries only from 08:00 to 10:00 UK. 4. Stop just below the range low (4 ticks). 5. Target: twice the risk, costs
included. 6. Out 5 minutes before New York opens (normally 14:25 UK). 7. One trade a day: the first breakout.
8. Costs: half the spread (the larger of the average and the one at the fill) plus 0.25 points for each fill.

To pass, the same four marks as the other setups: 100 trades, a profit after costs, a profit without the best 5
trades, and a profit in at least 2 of the 3 years. Run once, with no other versions.

Coding choices, also made before the result: New York trading days only. A day is skipped if any 5-minute candle is
missing from the range or before the entry. If one candle reaches both the stop and the target, the stop counts.
The target must be passed, not just touched. A target is a limit order, so it pays no closing cost.
"""
import argparse
import zipfile
from collections import Counter, defaultdict
from datetime import datetime, time, timedelta
from statistics import fmean
from zoneinfo import ZoneInfo

from bot.config import SafetyError
from bot.sessions import is_trading_day, windows
from data_tools.oanda_backtest import read
from data_tools.setup_a_test import summary
from data_tools.setup_c_test import marks

UK, FIVE, TICK, REWARD = ZoneInfo("Europe/London"), timedelta(minutes=5), 0.25, 2


def uk(day, hour):
    return datetime.combine(day, time(hour), UK).astimezone(ZoneInfo("UTC"))


def trades(bars, spreads):
    index, found, skipped = {b.time: i for i, b in enumerate(bars)}, [], Counter()
    average = fmean(spreads.values())

    def cost(i):
        return max(average, spreads[bars[i - 1].time]) / 2 + 0.25
    for day in sorted({b.time.astimezone(UK).date() for b in bars}):
        if not is_trading_day(day):
            continue
        reason, trade = _day(bars, index, cost, day)
        if trade:
            found.append(trade)
        else:
            skipped[reason] += 1
    return found, dict(skipped)


def _day(bars, index, cost, day):
    start, opens, last = uk(day, 0), uk(day, 8), uk(day, 10)
    first, i = index.get(start), index.get(opens)
    if first is None or i is None or i - first != (opens - start) // FIVE:
        return "candles missing from the range", None
    high, low = max(b.high for b in bars[first:i]), min(b.low for b in bars[first:i])
    end = windows(day)["new_york"][0] - FIVE
    while True:
        if i + 1 >= len(bars) or bars[i + 1].time != bars[i].time + FIVE:
            return "candles missing before an entry", None
        if bars[i + 1].time > last:
            return "no breakout by 10:00", None
        close, before = bars[i].close, bars[i - 1].close
        sign = 1 if close > high >= before else -1 if close < low <= before else 0
        i += 1
        if sign:
            break
    stop = low - 4 * TICK if sign == 1 else high + 4 * TICK
    entry = bars[i].open + sign * cost(i)
    risk = (entry - stop) * sign + cost(i)
    if (bars[i].open - stop) * sign <= 0:
        return "opened beyond the stop", None
    target = entry + sign * REWARD * risk
    for j in range(i, len(bars)):
        b = bars[j]
        if b.time >= end:
            price, why = b.open, "New York next"
            break
        if (b.low <= stop) if sign == 1 else (b.high >= stop):
            price, why = (min if sign == 1 else max)(stop, b.open), "stop"
            break
        if (b.high > target) if sign == 1 else (b.low < target):
            price, why = target, "target"
            break
    else:
        price, why = b.close, "end of data"
    paid = 0 if why == "target" else cost(j) if j > i else cost(i)
    return None, {"day": day, "side": "long" if sign == 1 else "short", "sign": sign, "entry": entry, "stop": stop,
                  "target": target, "from": i, "to": j, "entry_time": bars[i].time, "exit_time": b.time,
                  "exit_reason": why, "range": (low, high), "r": ((price - entry) * sign - paid) / risk,
                  "before costs": (price - bars[i].open) * sign / risk}


def main(argv=None):
    parser = argparse.ArgumentParser(description="London breakout research test")
    parser.add_argument("--data", required=True, help="the zip made by get_oanda_prices.sh")
    args = parser.parse_args(argv)
    try:
        bars, spreads = read(args.data)
    except (SafetyError, ValueError, KeyError, TypeError, OSError, zipfile.BadZipFile) as e:
        parser.exit(2, f"STOPPED: {e}\n")
    found, skipped = trades(bars, spreads)
    result = marks(found)
    print("OANDA CFD, not futures. MACRO, news and BOOKMAP not tested. After spread and slippage.")
    print("PASS" if all(result.values()) else "FAIL", result)
    print(summary(found))
    print(f"before costs, information only: {sum(t['before costs'] for t in found):+.1f}R")
    for label, key in (("year", lambda t: t["day"].year), ("side", lambda t: t["side"]), ("exit", lambda t: t["exit_reason"])):
        parts = defaultdict(list)
        for t in found:
            parts[key(t)].append(t["r"])
        print(f"by {label}: " + ", ".join(f"{k}: {len(v)} trades {sum(v):+.1f}R" for k, v in sorted(parts.items())))
    print("days without a trade:", skipped)
    bad = total = peak = drop = 0
    for t in found:                              # replay each trade straight from the raw bars
        up, end = t["sign"] == 1, bars[t["to"]]
        bad += any((b.low <= t["stop"] or b.high > t["target"]) if up else (b.high >= t["stop"] or b.low < t["target"])
                   for b in bars[t["from"]:t["to"]])
        bad += t["exit_reason"] == "stop" and not (end.low <= t["stop"] <= end.high or
                                                   (end.open - t["stop"]) * t["sign"] < 0)
        total += t["r"]
        peak = max(peak, total)
        drop = max(drop, peak - total)
    print(f"replayed from raw prices: {bad} mismatches in {len(found)}. Worst drop {drop:.1f}R")


if __name__ == "__main__":
    main()
