"""Setup B with the video's own 1-minute entries: research only. Written BEFORE any 1-minute result was seen.

Logic from Jdub Trades' video "This 1 Minute Scalping Strategy Works Everyday". Long shown; short is the mirror.
From the video:
1. Range: the high and low of the first 15 minutes of New York.
2. Break: a 5-MINUTE candle closes above the range high, and the 5-minute candle before it had not.
3. Then the 1-MINUTE chart. Gap entry: a candle has its low above the high of the candle two before it. Enter as soon as
   it closes, stop below the second of the three candles.
4. No gap: wait for a retest. A 1-minute candle touches the range high and closes above it, higher than it opened. Stop
   below the lowest price since the break.
5. Target: twice the risk. No trend filter.
Chosen here, the same as Setup B's 5-minute test: the gap comes within 5 minutes of the break's close, or completes with
it; a 5-minute close back at or below the range high cancels the break; no entry later than 2 hours after New York opens;
stops 4 ticks beyond the low; the stop at least half an average candle (last 14) away; one trade a day; out 5 minutes
before New York closes; costs at each market fill of half OANDA's average New York spread plus 0.25 points. The reversal
entry is left out, because the video does not define it exactly.

MAIN has to pass the usual four marks. 31 other versions: gap entries only, a gap at any time while the break holds, target
3 times the risk, stop to the entry after 1 times the risk, and "room" (the stop at least 20 times the cost of one fill).
One is chosen on 2024 and 2025 only, and must then make a profit in 2026. The 5-minute test has already seen 2026, so this
is weaker than a first look. To replace Setup B, a 1-minute version must pass the four marks, make a profit in 2026, and
beat the 5-minute Setup B without the best 5 trades on the same prices.
"""
import argparse
import zipfile
from collections import defaultdict
from datetime import timedelta
from itertools import product
from statistics import fmean

from bot.config import SafetyError
from bot.sessions import NEW_YORK, is_trading_day, windows
from data_tools.fake_move_improve import choose
from data_tools.improve import follow, score
from data_tools.minute_prices import FIVE, MINUTE, fives, read_minutes
from data_tools.oanda_backtest import new_york_spread, read
from data_tools.setup_a_test import summary
from data_tools.setup_c_test import marks

TICKS, ATR = 1.0, 14
VERSIONS = list(product(("gap or retest", "gap only"), ("5 minutes", "any time"), ("2R", "3R"), (False, True), (False, True)))
MAIN = VERSIONS[0]


def entries(bars, cost, step):
    """({day: [every entry the rules allow]}, days with missing candles). With 5-minute steps this is today's Setup B."""
    index, out, missing = {b.time: i for i, b in enumerate(bars)}, {}, 0
    for day in sorted({b.time.astimezone(NEW_YORK).date() for b in bars}):
        if not is_trading_day(day):
            continue
        opens, closes = windows(day)["new_york"]
        s, ready = index.get(opens), opens + timedelta(minutes=15)
        if s is None or s < ATR:
            missing += 1
            continue
        found, way, broke, before = [], 0, None, None
        high = low = None
        for i in range(s, len(bars) - 1):
            b, now = bars[i], bars[i].time + step
            if b.time != opens + (i - s) * step:
                missing += 1
                break
            if now <= ready:
                high, low = max(high or b.high, b.high), min(low or b.low, b.low)
                before = b.close
                continue
            if now > min(opens + timedelta(hours=2), closes - FIVE):
                break
            if (now - opens) % FIVE == timedelta(0):                            # a 5-minute candle closes
                if way and (b.close - (high if way == 1 else low)) * way <= 0:
                    way = 0
                if not way:
                    way = 1 if b.close > high >= before else -1 if b.close < low <= before else 0
                    broke = i
                before = b.close
            if not way or bars[i + 1].time != now:
                continue
            line = high if way == 1 else low
            near = (lambda x: x.low) if way == 1 else (lambda x: x.high)
            far = (lambda x: x.high) if way == 1 else (lambda x: x.low)
            if (b.close - line) * way <= 0:
                continue
            age = now - (bars[broke].time + step)
            options = []
            if (near(b) - far(bars[i - 2])) * way > 0:
                options.append(("gap", near(bars[i - 1])))
            if i > broke and (near(b) - line) * way <= 0 and (b.close - b.open) * way > 0:
                options.append(("retest", (min if way == 1 else max)(near(x) for x in bars[broke + 1:i + 1])))
            for kind, base in options:
                stop = base - way * TICKS
                if (bars[i + 1].open + way * cost - stop) * way >= fmean(x.high - x.low for x in bars[i - ATR + 1:i + 1]) / 2:
                    found.append({"i": i + 1, "sign": way, "stop": stop, "own": None, "day": day, "kind": kind,
                                  "late": age > FIVE, "broke": broke, "cost": cost})
        if found:
            out[day] = found
    return out, missing


def run(bars, days, version, keep=None):
    kinds, when, target, to_entry, room = version
    found = []
    for day, group in days.items():
        for e in group:
            if (e["kind"] == "gap" and e["late"] and when == "5 minutes" or e["kind"] == "retest" and kinds == "gap only"
                    or room and abs(bars[e["i"]].open - e["stop"]) < 20 * e["cost"]):
                continue
            result = follow(bars, e, target, to_entry, e["cost"])
            if result:
                found.append((day, result[0]))
                if keep is not None:
                    keep.append({**e, "r": result[0], "to": result[1]})
                break
    return found


def main(argv=None):
    parser = argparse.ArgumentParser(description="Setup B with 1-minute entries")
    parser.add_argument("--data", required=True, help="the OANDA zip, for the spreads")
    parser.add_argument("--minutes", default="data/histdata", help="the folder of histdata.com zips")
    args = parser.parse_args(argv)
    try:
        oanda, spreads = read(args.data)
        bars = read_minutes(args.minutes)
        cost = new_york_spread(oanda, spreads) / 2 + 0.25
        days, missing = entries(bars, cost, MINUTE)
        five, last = fives(bars), bars[-1].time.date()
        old = run(five, entries(five, cost, FIVE)[0], MAIN)
        old_oanda = [t for t in run(oanda, entries(oanda, cost, FIVE)[0], MAIN) if t[0] <= last]
    except (SafetyError, ValueError, KeyError, TypeError, OSError, zipfile.BadZipFile) as e:
        parser.exit(2, f"STOPPED: {e}\n")
    detail = []
    results = {v: run(bars, days, v, detail if v == MAIN else None) for v in VERSIONS}
    rows = [{"r": r, "day": d} for d, r in results[MAIN]]
    ok = marks(rows)
    print("histdata.com index CFD, not futures. MACRO, news and BOOKMAP not tested. After OANDA's spread and slippage.")
    print("MAIN, 1-minute entries:", "PASS" if all(ok.values()) else "FAIL", ok)
    print(summary(rows), "days with missing candles:", missing)
    for label, key in (("side", lambda t: "long" if t["sign"] == 1 else "short"), ("entry", lambda t: t["kind"])):
        parts = defaultdict(list)
        for t in detail:
            parts[key(t)].append(t["r"])
        print(f"by {label}: " + ", ".join(f"{k}: {len(x)} trades {sum(x):+.1f}R" for k, x in sorted(parts.items())))

    def line(name, found):
        s = score(found)
        return (f"{name:46} {s['trades']:4} trades {s['winners']:3} winners {s['total']:+6.1f}R no best 5 "
                f"{s['without best 5']:+6.1f}R drop {s['drop']:5.1f}R " + " ".join(f"{y}:{x:+.1f}" for y, x in s["years"].items()))
    print(line("Setup B now, 5-minute, histdata.com prices", old))
    print(line("Setup B now, 5-minute, OANDA, same dates", old_oanda))
    pick, ready = choose(results)
    late = {v: sum(r for d, r in found if d.year == 2026) for v, found in results.items()}
    print(f"\n{ready} of {len(VERSIONS)} versions qualified on 2024 and 2025. {sum(x > 0 for x in late.values())} made a profit in 2026.")
    print("CHOSEN", pick, "" if pick is None else "2026 check: " + ("PASS" if late[pick] > 0 else "FAIL"))
    for v in VERSIONS:
        name = f"{v[0]}, {v[1]}, {v[2]}{', to entry' if v[3] else ''}{', room' if v[4] else ''}"
        print(line(name, results[v]) + (" <- MAIN" if v == MAIN else "") + (" <- CHOSEN" if v == pick else ""))


if __name__ == "__main__":
    main()
