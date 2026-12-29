"""New Setup C, the doji pullback: research only. Nothing in the bot or the demo uses this file.

Logic from Joovier's TikTok video "The 1 minute scalping strategy", which Jason sent for Setup C on 29 December 2026.
Written BEFORE any result was seen. Short shown; long is the mirror. All on 1-minute Heikin Ashi candles, as in the video.
From the video:
1. A 100 EMA. Below it only sells, above it only buys.
2. A pullback: at least 2 clean candles in a row against the trend (rising, with no wick at the bottom).
3. Then a doji with high volume: a very thin body, long wicks on both sides, and larger than the candle before it.
4. Enter when the doji closes. Stop above the doji's high. Target: 1 times the risk, sometimes 2.
Chosen here:
5. Thin body: at most a quarter of the candle. Long wicks: each at least a quarter of it.
6. The doji comes straight after the clean candles, and is wholly below the EMA.
7. New York hours only (his example is the doji of 10:23 on 4 December 2025, which these rules find), no entry in the last 30 minutes, out 5 minutes before the close.
8. One trade at a time and at most 3 a day, as in the bot. Real prices for fills, never Heikin Ashi ones.
9. The stop is 4 ticks above the doji and at least half an average candle (last 14) away.
10. Costs at each market fill: half OANDA's average New York spread plus 0.25 points. The stop counts first in a candle.
Prices: histdata.com, 2018 to 13 November 2026. Days with missing New York candles, and 15 days in 2018, are left out.

MAIN has to pass the four marks twice: on 2018 to 2023, and on 2024 to 2026. 15 other versions: the doji up to 5 candles
after the clean ones, target 2 times the risk, entries only in the first 2 hours, and "room" (the stop at least 20 times
the cost of one fill). One is chosen on 2018 to 2023 only: at least 100 trades, a profit without its best 5 and in more than
half the years, and then the largest total without its best 5. It must then pass all four marks on 2024 to 2026.
"""
import argparse
import zipfile
from collections import defaultdict
from datetime import timedelta
from itertools import product
from statistics import fmean

from bot.config import SafetyError
from bot.sessions import trade_date, windows
from data_tools.improve import follow, score
from data_tools.minute_prices import FIVE, MINUTE, fives, read_minutes, whole_days
from data_tools.older_test import UNSURE, marks, use_older_calendar
from data_tools.oanda_backtest import new_york_spread, read
from data_tools.setup_a_test import summary

TICKS, ATR, LENGTH = 1.0, 14, 100
VERSIONS = list(product((1, 5), ("1R", "2R"), ("all day", "first 2 hours"), (False, True)))
MAIN = VERSIONS[0]


def heikin_ashi(bars):
    """[(open, high, low, close, EMA of the closes)]"""
    out, k, o, c, ema = [], 2 / (LENGTH + 1), None, None, None
    for b in bars:
        o = (b.open + b.close) / 2 if o is None else (o + c) / 2
        c = (b.open + b.high + b.low + b.close) / 4
        ema = c if ema is None else ema + k * (c - ema)
        out.append((o, max(b.high, o, c), min(b.low, o, c), c, ema))
    return out


def signal(ha, i):
    """(1 to buy or -1 to sell, candles since the last clean pair), or None. Uses candle i and earlier only."""
    o, h, l, c, ema = ha[i]
    size = h - l
    if not size or abs(c - o) > size / 4 or min(h - max(o, c), min(o, c) - l) < size / 4 or size <= ha[i - 1][1] - ha[i - 1][2]:
        return None
    way = -1 if h < ema else 1 if l > ema else 0
    if not way:
        return None

    def clean(x):                                   # a candle against the trend, with no wick on its starting side
        a, high, low, b, _ = x
        return b > a and low == a if way == -1 else b < a and high == a

    for back in range(1, 6):
        if clean(ha[i - back]) and clean(ha[i - back - 1]):
            return way, back
    return None


def entries(bars, days, cost):
    """{day: [every entry the rules allow]}"""
    ha, index, out = heikin_ashi(bars), {b.time: i for i, b in enumerate(bars)}, {}
    for day in sorted(days):
        opens, closes = windows(day)["new_york"]
        first, found = index.get(opens), []
        if first is None or first < LENGTH * 3:
            continue
        for i in range(first, len(bars) - 1):
            now = bars[i].time + MINUTE
            if now > closes - timedelta(minutes=30):
                break
            if bars[i].time - bars[i - 7].time != 7 * MINUTE or bars[i + 1].time != now:
                continue
            s = signal(ha, i)
            if s is None:
                continue
            way, back = s
            stop = (ha[i][1] + TICKS) if way == -1 else (ha[i][2] - TICKS)
            near = (bars[i + 1].open + way * cost - stop) * way
            if near < fmean(b.high - b.low for b in bars[i - ATR + 1:i + 1]) / 2:
                continue
            found.append({"i": i + 1, "sign": way, "stop": stop, "own": None, "day": day, "back": back, "cost": cost,
                          "early": now <= opens + timedelta(hours=2)})
        if found:
            out[day] = found
    return out


def run(bars, days, version, keep=None):
    back, target, hours, room = version
    found = []
    for day, group in days.items():
        free = taken = 0
        for e in group:
            if (taken == 3 or e["i"] <= free or e["back"] > back or hours != "all day" and not e["early"]
                    or room and abs(bars[e["i"]].open - e["stop"]) < 20 * e["cost"]):
                continue
            result = follow(bars, e, target, False, e["cost"])
            if result:
                found.append((day, result[0]))
                free, taken = result[1], taken + 1
                if keep is not None:
                    keep.append({**e, "r": result[0], "to": result[1]})
    return found


def split(found):
    return score([t for t in found if t[0].year < 2024]), score([t for t in found if t[0].year >= 2024])


def main(argv=None):
    parser = argparse.ArgumentParser(description="Doji pullback research test")
    parser.add_argument("--data", required=True, help="the OANDA zip, for the spread")
    parser.add_argument("--minutes", nargs="+", default=["data/histdata-older", "data/histdata"], help="folders of histdata.com zips")
    args = parser.parse_args(argv)
    use_older_calendar()
    try:
        cost = new_york_spread(*read(args.data)) / 2 + 0.25
        bars = [b for folder in args.minutes for b in read_minutes(folder)]
        if any(a.time >= b.time for a, b in zip(bars, bars[1:])):
            raise SafetyError("the price folders overlap or are in the wrong order")
        whole = {d for d in whole_days(fives(bars)) if not any(a <= d <= z for a, z in UNSURE)}
        days = entries(bars, whole, cost)
    except (SafetyError, ValueError, KeyError, TypeError, OSError, zipfile.BadZipFile) as e:
        parser.exit(2, f"STOPPED: {e}\n")
    detail = []
    results = {v: run(bars, days, v, detail if v == MAIN else None) for v in VERSIONS}
    early, late = {}, {}
    for v, found in results.items():
        early[v], late[v] = split(found)
    print("histdata.com index CFD, not futures. MACRO, news and BOOKMAP not tested. After OANDA's spread and slippage.")
    for name, s in (("2018 to 2023", early[MAIN]), ("2024 to 2026", late[MAIN])):
        ok = marks(s)
        print(f"MAIN {name}: {'PASS' if all(ok.values()) else 'FAIL'} {ok}")
    print(summary([{"r": r, "day": d} for d, r in results[MAIN]]), "whole days:", len(whole))
    parts = defaultdict(list)
    for t in detail:
        parts["buys" if t["sign"] == 1 else "sells"].append(t["r"])
    print(", ".join(f"{k}: {len(x)} trades {sum(x):+.1f}R" for k, x in sorted(parts.items())))
    ready = [v for v in VERSIONS if all(marks(early[v]).values())]
    pick = max(ready, key=lambda v: early[v]["without best 5"]) if ready else None
    print(f"\n{len(ready)} of {len(VERSIONS)} versions qualified on 2018 to 2023.")
    print("CHOSEN", pick, "" if pick is None else ("PASS" if all(marks(late[pick]).values()) else "FAIL") + f" on 2024 to 2026 {marks(late[pick])}")
    for v in VERSIONS:
        name = f"doji within {v[0]}, {v[1]}, {v[2]}{', room' if v[3] else ''}"
        print(f"{name:40}" + " | ".join(f"{s['trades']:5} trades {s['winners'] / max(1, s['trades']):4.0%} {s['total']:+7.1f}R no best 5 {s['without best 5']:+7.1f}R"
              for s in (early[v], late[v])) + (" <- MAIN" if v == MAIN else "") + (" <- CHOSEN" if v == pick else ""))


if __name__ == "__main__":
    main()
