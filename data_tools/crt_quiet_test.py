"""Setup D, CRT on quiet days only: research only. Nothing in the bot or the demo uses this file.

An attempt to improve data_tools/crt_test.py, which failed. Written on 29 December 2026 AFTER seeing that result, and
BEFORE any result of this file. The idea: a reversal should work while the day is quiet, and fail when New York runs one
way. Setup C already measures that. So a CRT trade is allowed only when price is still inside the noise area of
data_tools/noise_area_test.py at the moment candle 2 closes. Everything else follows data_tools/crt_test.py.

MAIN: 60-minute candles, the stop 4 ticks beyond candle 2, one trade a day, inside the noise area, and "room" (the stop at
least 20 times the cost of one fill), which is now fixed for every version. 15 other versions: 30-minute candles, the
video's 1.5R stop, up to 3 trades a day, and price inside the middle half of the area.
MAIN has to pass the four marks twice, on 2018 to 2023 and on 2024 to 2026. One version is chosen on 2018 to 2023 only and
must then pass all four marks on 2024 to 2026.
The later years are a weak check here: the first CRT test already showed 60-minute candles doing well in them.
"""
import argparse
import zipfile
from itertools import product
from statistics import fmean

from bot.config import SafetyError
from data_tools import crt_test as crt
from data_tools import noise_area_test as noise
from data_tools.doji_test import split
from data_tools.minute_prices import fives, read_minutes, whole_days
from data_tools.older_test import UNSURE, marks, use_older_calendar
from data_tools.oanda_backtest import new_york_spread, read
from data_tools.setup_a_test import summary

VERSIONS = list(product((60, 30), ("swing", "1.5R"), (1, 3), (1.0, 0.5)))
MAIN = VERSIONS[0]


def quiet_times(sessions):
    """{day: {minutes after the open: how far price is from the open, in usual moves}}. 1 is the edge of the noise area."""
    out, history = {}, []
    for day, candles in sessions:
        if len(history) >= noise.LOOKBACK:
            recent, opened = history[-noise.LOOKBACK:], candles[0].open
            out[day] = {}
            for i in range(5, len(candles), 6):
                known = [h[i] for h in recent if i in h]
                if len(known) > noise.LOOKBACK / 2 and fmean(known):
                    out[day][5 * (i + 1)] = abs(candles[i].close / opened - 1) / fmean(known)
        history.append({i: abs(b.close / candles[0].open - 1) for i, b in enumerate(candles)})
    return out


def run(sessions, quiet, version, cost, keep=None):
    size, stop_rule, most, limit = version
    found = []
    for day, length, minutes in sessions:
        taken, free, begin = 0, -1, 30
        while begin < length - 30 and taken < most:
            start = begin - 2 * size
            if begin > free and quiet.get(day, {}).get(begin, 9) <= limit:
                first, second = crt.candle(minutes, start, size), crt.candle(minutes, start + size, size)
                way = crt.setup(first, second)
                t = way and crt.trade(minutes, begin, size, way, first, second, length - 30, length - 5, stop_rule, True, cost)
                if t:
                    found.append((day, t["r"]))
                    taken, free = taken + 1, t["out"]
                    if keep is not None:
                        keep.append({**t, "day": day, "start": start, "size": size})
            begin += size
    return found


def main(argv=None):
    parser = argparse.ArgumentParser(description="CRT on quiet days research test")
    parser.add_argument("--data", required=True, help="the OANDA zip, for the spread")
    parser.add_argument("--minutes", nargs="+", default=["data/histdata-older", "data/histdata"], help="folders of histdata.com zips")
    args = parser.parse_args(argv)
    use_older_calendar()
    try:
        cost = new_york_spread(*read(args.data)) / 2 + 0.25
        bars = [b for folder in args.minutes for b in read_minutes(folder)]
        five = fives(bars)
        days = {d for d in whole_days(five) if not any(a <= d <= z for a, z in UNSURE)}
        sessions, candles = crt.by_day(bars, days), noise.sessions_of(five, days)
    except (SafetyError, ValueError, KeyError, TypeError, OSError, zipfile.BadZipFile) as e:
        parser.exit(2, f"STOPPED: {e}\n")
    quiet = quiet_times(candles)
    results = {v: run(sessions, quiet, v, cost) for v in VERSIONS}
    halves = {v: split(found) for v, found in results.items()}
    print("histdata.com index CFD, not futures. MACRO, news and BOOKMAP not tested. After OANDA's spread and slippage.")
    for name, s in zip(("2018 to 2023", "2024 to 2026"), halves[MAIN]):
        ok = marks(s)
        print(f"MAIN {name}: {'PASS' if all(ok.values()) else 'FAIL'} {ok}")
        print("  worst drop", round(s["drop"], 1), {y: round(v, 1) for y, v in s["years"].items()})
    print(summary([{"r": r, "day": d} for d, r in results[MAIN]]))
    ready = [v for v in VERSIONS if all(marks(halves[v][0]).values())]
    pick = max(ready, key=lambda v: halves[v][0]["without best 5"]) if ready else None
    print(f"\n{len(ready)} of {len(VERSIONS)} versions qualified on 2018 to 2023.")
    if pick:
        print("CHOSEN", pick, "PASS" if all(marks(halves[pick][1]).values()) else "FAIL", "on 2024 to 2026")
    for v in VERSIONS:
        name = f"{v[0]}-minute, {v[1]}, {v[2]} a day, area x{v[3]}"
        print(f"{name:36}" + " | ".join(f"{s['trades']:5} trades {s['winners'] / max(1, s['trades']):4.0%} {s['total']:+7.1f}R no best 5 {s['without best 5']:+7.1f}R drop {s['drop']:5.1f}"
              for s in halves[v]) + (" <- MAIN" if v == MAIN else "") + (" <- CHOSEN" if v == pick else ""))


if __name__ == "__main__":
    main()
