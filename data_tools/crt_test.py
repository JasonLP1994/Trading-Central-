"""Setup D, candle range theory (CRT): research only. Nothing in the bot or the demo uses this file.

Logic from Nitro Trades' TikTok video "How to trade CRT correctly", which Jason sent for Setup D on 29 December 2026.
Written BEFORE any result was seen. A sell is shown; a buy is the mirror.
From the video:
1. Candle 1 of a 15, 30 or 60-minute chart is the range: mark its high and low.
2. Candle 2 goes above that high and closes back inside the range.
3. During candle 3, sell when price breaks the low of candle 2.
4. Target: the low of candle 1. Stop: placed so that the target is 1.5 times the risk.
5. Best is the first one of the New York session.
Left out: "goes with the bias, like liquidity sweeps or order blocks", because the video does not define it.
Chosen here:
6. Candle 2 closes at least 15 minutes after New York opens. If it breaks both sides of candle 1, there is no setup.
7. MAIN uses the 30-minute chart, as in his entry example, and takes the first setup of the day that triggers.
8. Entry is a stop order, followed on 1-minute candles. In the entry minute the stop counts and the target does not.
9. No entry in the last 30 minutes; out 5 minutes before New York closes.
10. The stop is at least half an average 1-minute candle (last 14) away.
11. Costs at each market fill: half OANDA's average New York spread plus 0.25 points. The target is a limit order.
Prices: histdata.com, 2018 to 13 November 2026, only days with every New York candle, without 15 days in 2018.

MAIN has to pass the four marks twice: on 2018 to 2023, and on 2024 to 2026. 23 other versions: 15 or 60-minute candles; up
to 3 trades a day, one at a time; the stop 4 ticks beyond the furthest point of candle 2, as other CRT traders do; and
"room" (the stop at least 20 times the cost of one fill). One is chosen on 2018 to 2023 only, by the same rule as
data_tools/doji_test.py, and must then pass all four marks on 2024 to 2026.
"""
import argparse
import zipfile
from collections import defaultdict
from datetime import timedelta
from itertools import product
from statistics import fmean

from bot.config import SafetyError
from bot.sessions import windows
from data_tools.doji_test import split
from data_tools.minute_prices import MINUTE, fives, read_minutes, whole_days
from data_tools.older_test import UNSURE, marks, use_older_calendar
from data_tools.oanda_backtest import new_york_spread, read
from data_tools.setup_a_test import summary

TICKS, ATR, REWARD = 1.0, 14, 1.5
VERSIONS = list(product((30, 15, 60), (1, 3), ("1.5R", "swing"), (False, True)))
MAIN = VERSIONS[0]


def candle(minutes, start, size):
    """(high, low, close) of the candle starting at minute number `start`, or None when more than a tenth is missing."""
    part = [minutes[k] for k in range(start, start + size) if k in minutes]
    if len(part) < size * 0.9:
        return None
    return max(b.high for b in part), min(b.low for b in part), part[-1].close


def setup(first, second):
    """-1 to sell, 1 to buy, 0 for none."""
    if first is None or second is None:
        return 0
    up, down = second[0] > first[0], second[1] < first[1]
    if up == down or not first[1] < second[2] < first[0]:
        return 0
    return -1 if up else 1


def trade(minutes, begin, size, way, first, second, last_entry, end, stop_rule, room, cost):
    """The trade during candle 3, or None. `minutes` maps minutes after New York's open to 1-minute candles."""
    trigger, target = (second[1], first[1]) if way == -1 else (second[0], first[0])
    distance = (target - trigger) * way
    if distance <= 0:
        return None
    if stop_rule == "1.5R":
        stop = trigger - way * distance / REWARD
    else:
        stop = second[0] + TICKS if way == -1 else second[1] - TICKS
    recent = [minutes[k] for k in range(begin - ATR, begin) if k in minutes]
    away = (trigger - stop) * way
    if away < fmean(b.high - b.low for b in recent) / 2 or room and away < 20 * cost:
        return None
    for k in range(begin, min(begin + size, last_entry)):
        b = minutes.get(k)
        if b is None or not ((b.low < trigger) if way == -1 else (b.high > trigger)):
            continue
        level = min(b.open, trigger) if way == -1 else max(b.open, trigger)
        if (target - level) * way <= 0:                                     # opened beyond the target
            return None
        price = level + way * cost
        risk = (price - stop) * way + cost
        for j in range(k, max(minutes) + 1):
            x = minutes.get(j)
            if x is None:
                continue
            fill = None
            if j >= end:
                fill, fee = x.open, cost
            elif (x.low <= stop) if way == 1 else (x.high >= stop):
                fill, fee = (stop if j == k else min(x.open, stop) if way == 1 else max(x.open, stop)), cost
            elif j > k and ((x.high > target) if way == 1 else (x.low < target)):
                fill, fee = target, 0
            if fill is not None:
                return {"sign": way, "in": k, "out": j, "level": level, "stop": stop, "target": target, "risk": risk,
                        "r": ((fill - price) * way - fee) / risk}
        return None
    return None


def day_trades(minutes, length, version, cost):
    """length: minutes from New York's open to its close."""
    size, most, stop_rule, room = version
    found, free = [], -1
    start = -size if size < 60 else -30 - size                              # 60-minute candles start on the hour
    while start + 2 * size < length - 30 and len(found) < most:
        begin = start + 2 * size
        if begin >= 15 and begin > free:
            first, second = candle(minutes, start, size), candle(minutes, start + size, size)
            way = setup(first, second)
            if way:
                t = trade(minutes, begin, size, way, first, second, length - 30, length - 5, stop_rule, room, cost)
                if t:
                    found.append({**t, "start": start, "size": size})
                    free = t["out"]
        start += size
    return found


def by_day(bars, days):
    """[(day, session length in minutes, {minutes after New York's open: candle})], from 3 hours before the open."""
    index, out = {b.time: i for i, b in enumerate(bars)}, []
    for day in sorted(days):
        opens, closes = windows(day)["new_york"]
        length, begin = (closes - opens) // MINUTE, opens - timedelta(hours=3)
        i = next((index[begin + k * MINUTE] for k in range(180) if begin + k * MINUTE in index), index.get(opens))
        minutes = {}
        while i is not None and i < len(bars) and bars[i].time < closes:
            minutes[(bars[i].time - opens) // MINUTE] = bars[i]
            i += 1
        out.append((day, length, minutes))
    return out


def run(sessions, version, cost, keep=None):
    found = []
    for day, length, minutes in sessions:
        for t in day_trades(minutes, length, version, cost):
            found.append((day, t["r"]))
            if keep is not None:
                keep.append({**t, "day": day})
    return found


def main(argv=None):
    parser = argparse.ArgumentParser(description="CRT research test")
    parser.add_argument("--data", required=True, help="the OANDA zip, for the spread")
    parser.add_argument("--minutes", nargs="+", default=["data/histdata-older", "data/histdata"], help="folders of histdata.com zips")
    args = parser.parse_args(argv)
    use_older_calendar()
    try:
        cost = new_york_spread(*read(args.data)) / 2 + 0.25
        bars = [b for folder in args.minutes for b in read_minutes(folder)]
        days = {d for d in whole_days(fives(bars)) if not any(a <= d <= z for a, z in UNSURE)}
        sessions = by_day(bars, days)
    except (SafetyError, ValueError, KeyError, TypeError, OSError, zipfile.BadZipFile) as e:
        parser.exit(2, f"STOPPED: {e}\n")
    detail = []
    results = {v: run(sessions, v, cost, detail if v == MAIN else None) for v in VERSIONS}
    halves = {v: split(found) for v, found in results.items()}
    print("histdata.com index CFD, not futures. MACRO, news and BOOKMAP not tested. After OANDA's spread and slippage.")
    for name, s in zip(("2018 to 2023", "2024 to 2026"), halves[MAIN]):
        ok = marks(s)
        print(f"MAIN {name}: {'PASS' if all(ok.values()) else 'FAIL'} {ok}")
        print("  worst drop", round(s["drop"], 1), {y: round(v, 1) for y, v in s["years"].items()})
    print(summary([{"r": r, "day": d} for d, r in results[MAIN]]))
    parts = defaultdict(list)
    for t in detail:
        parts["buys" if t["sign"] == 1 else "sells"].append(t["r"])
    print(", ".join(f"{k}: {len(x)} trades {sum(x):+.1f}R" for k, x in sorted(parts.items())))
    ready = [v for v in VERSIONS if all(marks(halves[v][0]).values())]
    pick = max(ready, key=lambda v: halves[v][0]["without best 5"]) if ready else None
    print(f"\n{len(ready)} of {len(VERSIONS)} versions qualified on 2018 to 2023.")
    if pick:
        late = halves[pick][1]
        print("CHOSEN", pick, "PASS" if all(marks(late).values()) else "FAIL", "on 2024 to 2026", marks(late))
        for s in halves[pick]:
            print("  worst drop", round(s["drop"], 1), {y: round(v, 1) for y, v in s["years"].items()})
    for v in VERSIONS:
        name = f"{v[0]}-minute, {v[1]} a day, stop {v[2]}{', room' if v[3] else ''}"
        print(f"{name:38}" + " | ".join(f"{s['trades']:5} trades {s['winners'] / max(1, s['trades']):4.0%} {s['total']:+7.1f}R no best 5 {s['without best 5']:+7.1f}R drop {s['drop']:5.1f}"
              for s in halves[v]) + (" <- MAIN" if v == MAIN else "") + (" <- CHOSEN" if v == pick else ""))


if __name__ == "__main__":
    main()
