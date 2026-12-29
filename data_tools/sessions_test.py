"""One setup for each session and market: research only. Nothing in the bot uses this file.

Jason's idea on 29 December 2026: Asia, London and New York are different markets, so trade setups that suit each one.
Written BEFORE any result was seen. Two well-known ideas around an open, in simple form:
  Break: before the open price rests in a range. The first 5-minute candle that closes outside it is followed.
         Stop: the middle of the range. Out: at 2 times the risk ("2R"), or at the end ("end").
  Fake:  price leaves the range, then a 5-minute candle closes back inside. Trade back into the range.
         Stop: just beyond the furthest price of the fake move. Target: the "middle", or the "far side" of the range.
Range: the 6 hours before the open. Opens: Tokyo 09:00, London 08:00, New York 09:30, each in its own local time.
Entry: only in the first 3 hours after the open, at the next candle's opening price, one trade a day.
Out: 6 hours after the open at the latest. Never held longer.
Filter: "all", or "trend": only in the direction of the last 20 days (the price at yesterday's open against their average).
The stop must be at least 20 times the cost of one fill away. The stop counts first in any candle. A fake move's target
has to be at least as far as the stop.
Markets, prices and costs: data_tools/markets_test.py, without Bitcoin (Jason) and oil (prices missing), and without
silver (its costs were far too high there). Costs other than the Nasdaq's are ASSUMED. Weeks when clocks change apart and
days with over a quarter of the range or a tenth of the session missing are left out (many markets rest an hour before Tokyo).

The choice: for each setup and market, among 3 opens x 4 versions, those passing all four marks on 2018 to 2023; of these
the largest total without its best 5. It must then pass all four marks on 2024 to 2026. As a guard against luck, the
share of all other mixes that pass 2024 to 2026 is printed too.
"""
import argparse
import zipfile
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from datetime import timedelta
from itertools import product
from statistics import fmean

from bot.config import SafetyError
from data_tools.crt_improve import clocks_apart
from data_tools.doji_test import split
from data_tools.markets_test import COSTS, TIMES, YEARS, load
from data_tools.minute_prices import fives
from data_tools.older_test import marks

MARKETS = ("nasdaq", "sp500", "dax", "ftse", "nikkei", "gold", "eurusd", "gbpusd")
BEFORE, LAST, END, DAYS, ROOM = 72, 36, 72, 20, 20                              # in 5-minute candles; days; times the cost
VERSIONS = list(product(("Break",), ("2R", "end"), ("all", "trend"))) + list(product(("Fake",), ("middle", "far side"), ("all", "trend")))


def local_days(bars, zone, opens):
    """{day: {5-minute candle after the open: candle}}, from 6 hours before to 6 hours after."""
    out, hours = defaultdict(dict), {}
    for b in bars:
        key = b.time.replace(minute=0)
        if key not in hours:
            t = key.astimezone(zone)
            hours[key] = t.date(), t.hour * 60
        day, start = hours[key]
        k = (start + b.time.minute - opens) // 5
        for d, n in ((day, k), (day + timedelta(days=1), k - 288)):              # the evening before belongs to the next day
            if -BEFORE <= n <= END:
                out[d][n] = b
    return {d: c for d, c in sorted(out.items()) if d.weekday() < 5}


def whole(candles):
    return sum(k < 0 for k in candles) >= BEFORE * 0.75 and sum(k >= 0 for k in candles) >= END * 0.9 and 0 in candles


def day_trade(c, version, trend, share):
    """The trade of one day, or None. trend: 1, -1 or None. share: the cost of a fill as a share of the price."""
    kind, goal, only = version
    top, low = max(b.high for k, b in c.items() if k < 0), min(b.low for k, b in c.items() if k < 0)
    middle, cost, high, bottom = (top + low) / 2, share * c[0].open, None, None
    for k in range(LAST):
        b, after = c.get(k), c.get(k + 1)
        if b is None:
            continue
        way = 0
        if kind == "Break":
            way = 1 if b.close > top else -1 if b.close < low else 0
            if way and after is None:
                return None
            stop = middle
        else:
            high = max(high or b.high, b.high) if high or b.high > top else None
            bottom = min(bottom or b.low, b.low) if bottom or b.low < low else None
            if low < b.close < top and (high or bottom):
                if high and bottom:                                             # both sides were left: no clear fake
                    return None
                way, stop = (-1, high + cost) if high else (1, bottom - cost)
        if not way:
            continue
        if after is None or only == "trend" and trend != way:
            return None
        level = after.open
        price = level + way * cost
        risk = (price - stop) * way + cost
        if (level - stop) * way < ROOM * cost:
            return None
        target = {"2R": price + way * 2 * risk, "end": None, "middle": middle, "far side": top if way == 1 else low}[goal]
        if kind == "Fake" and (target - price) * way < risk:
            return None
        for j in range(k + 1, END + 1):
            x = c.get(j)
            if x is None:
                continue
            if j == END:
                return {"sign": way, "in": k + 1, "out": j, "stop": stop, "risk": risk, "r": ((x.open - price) * way - cost) / risk}
            if (x.low <= stop) if way == 1 else (x.high >= stop):
                fill = min(x.open, stop) if way == 1 else max(x.open, stop)
                return {"sign": way, "in": k + 1, "out": j, "stop": stop, "risk": risk, "r": ((fill - price) * way - cost) / risk}
            if target is not None and ((x.high > target) if way == 1 else (x.low < target)):
                return {"sign": way, "in": k + 1, "out": j, "stop": stop, "risk": risk, "r": (target - price) * way / risk}
        x = c[max(c)]
        return {"sign": way, "in": k + 1, "out": max(c), "stop": stop, "risk": risk, "r": ((x.close - price) * way - cost) / risk}
    return None


def run(days, share):
    """{version: [(day, r)]}"""
    out, opens = {v: [] for v in VERSIONS}, []
    for day, c in days.items():
        if not whole(c):
            continue
        trend = None if len(opens) < DAYS else 1 if opens[-1] > fmean(opens[-DAYS:]) else -1
        opens.append(c[0].open)
        if clocks_apart(day):
            continue
        for v in VERSIONS:
            t = day_trade(c, v, trend, share)
            if t:
                out[v].append((day, t["r"]))
    return out


def work(market):
    bars = []
    for year in YEARS:
        bars += [b for b in fives(load(market, year)) if b.time.year == year]
    return market, {t: run(local_days(bars, *TIMES[t]), COSTS[market]) for t in TIMES}


def main(argv=None):
    parser = argparse.ArgumentParser(description="A setup for each session")
    parser.add_argument("markets", nargs="*", default=list(MARKETS))
    args = parser.parse_args(argv)
    try:
        with ProcessPoolExecutor(4) as pool:
            found = dict(pool.map(work, args.markets))
    except (SafetyError, ValueError, OSError, zipfile.BadZipFile) as e:
        parser.exit(2, f"STOPPED: {e}\n")
    table = {(v[0], m, t, v): split(r) for m, times in found.items() for t, vs in times.items() for v, r in vs.items()}
    good = {k: [all(marks(s).values()) for s in v] for k, v in table.items()}
    line = lambda k: " | ".join(f"{s['trades']:4} {s['total']:+6.1f} {s['without best 5']:+6.1f} {s['drop']:5.1f}" for s in table[k])
    chosen = []
    for kind in ("Break", "Fake"):
        print(f"\n{kind}: 2018 to 2023 | 2024 to 2026 (trades, total R, without best 5, worst drop)")
        for m in args.markets:
            for t in TIMES:
                for v in VERSIONS:
                    if v[0] == kind:
                        print(f"  {m:7}{t:9}{v[1]:9}{v[2]:6}" + line((kind, m, t, v)))
            ready = [k for k in table if k[:2] == (kind, m) and good[k][0]]
            if ready:
                chosen.append(max(ready, key=lambda k: table[k][0]["without best 5"]))
    print("\nCHOSEN on 2018 to 2023, then examined on 2024 to 2026:")
    for k in chosen:
        print(f"  {k[1]:7}{k[2]:9}{' '.join(k[3]):22}" + line(k), "PASS" if good[k][1] else "FAIL")
    rest = [k for k in table if not good[k][0]]
    print(f"{sum(good[k][1] for k in chosen)} of {len(chosen)} passed. Of the {len(rest)} mixes that did not qualify, {sum(good[k][1] for k in rest)} pass 2024 to 2026 anyway.")


if __name__ == "__main__":
    main()
