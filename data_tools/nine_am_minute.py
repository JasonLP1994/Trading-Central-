"""The 9 a.m. model with the video's own 1-minute entry: research only. Written BEFORE any 1-minute result was seen.

Rules 1 to 8 are in data_tools/nine_am_test.py. Here the candles are 1-minute, as in the video, so MAIN is now the
video's exact entry: BOTH signs, the close back through the gap (IFVG) and the order block. The video names no last entry
time, so MAIN keeps the 11:00 of the first test. Prices: histdata.com, January 2024 to 13 November 2026. Costs: OANDA's.

31 other versions: order block only, last entry 10:00, target 2 times the risk, stop to the entry after 1 times the risk,
and "room" (the stop at least 20 times the cost of one fill away, which helped in the fake-move test).
One is chosen on 2024 and 2025 only, and must then make a profit in 2026. The 5-minute test has already seen 2026, so this
is a weaker check than a first look. To take Setup C's place, the 1-minute version must pass all four marks and the 2026
check, and beat Setup C (5-minute, entries by 10:00) without the best 5 trades on the same prices and days.
"""
import argparse
import zipfile
from itertools import product

from bot.config import SafetyError
from data_tools import nine_am_test as nine
from data_tools.fake_move_improve import choose
from data_tools.improve import score
from data_tools.minute_prices import MINUTE, fives, read_minutes, spread_for
from data_tools.oanda_backtest import read
from data_tools.setup_a_test import summary
from data_tools.setup_c_test import marks

VERSIONS = list(product(("both signs", "order block"), (11, 10), ("own", "2R"), (False, True), (False, True)))
MAIN, SETUP_C = VERSIONS[0], ("order block", 10, "own", False)


def run(bars, days, version, keep=None):
    if version[4]:
        days = {d: [e for e in g if abs(bars[e["i"]].open - e["stop"]) >= 20 * e["cost"]] for d, g in days.items()}
    return nine.run(bars, days, version[:4], keep)


def main(argv=None):
    parser = argparse.ArgumentParser(description="9 a.m. model with 1-minute entries")
    parser.add_argument("--data", required=True, help="the OANDA zip, for the spreads")
    parser.add_argument("--minutes", default="data/histdata", help="the folder of histdata.com zips")
    args = parser.parse_args(argv)
    try:
        oanda, spreads = read(args.data)
        bars = read_minutes(args.minutes)
        days, skipped = nine.signals(bars, spread_for(bars, spreads), MINUTE)
        five = fives(bars)
        five_days, _ = nine.signals(five, spread_for(five, spreads))
        last_day = bars[-1].time.date()
        own_days = {d: g for d, g in nine.signals(oanda, spreads)[0].items() if d <= last_day}
    except (SafetyError, ValueError, KeyError, TypeError, OSError, zipfile.BadZipFile) as e:
        parser.exit(2, f"STOPPED: {e}\n")
    results = {v: run(bars, days, v) for v in VERSIONS}
    rows = [{"r": r, "day": d} for d, r in results[MAIN]]
    ok = marks(rows)
    print("histdata.com index CFD, not futures. MACRO, news and BOOKMAP not tested. After OANDA's spread and slippage.")
    print("MAIN, the video's exact entry:", "PASS" if all(ok.values()) else "FAIL", ok)
    print(summary(rows))
    print("days without a signal:", skipped)

    def line(name, found):
        s = score(found)
        return (f"{name:46} {s['trades']:4} trades {s['winners']:3} winners {s['total']:+6.1f}R no best 5 "
                f"{s['without best 5']:+6.1f}R drop {s['drop']:5.1f}R " + " ".join(f"{y}:{x:+.1f}" for y, x in s["years"].items()))
    print(line("Setup C now, OANDA prices, same dates", nine.run(oanda, own_days, SETUP_C)))
    print(line("Setup C now, histdata.com prices", nine.run(five, five_days, SETUP_C)))
    pick, ready = choose(results)
    late = {v: sum(r for d, r in found if d.year == 2026) for v, found in results.items()}
    print(f"\n{ready} of {len(VERSIONS)} versions qualified on 2024 and 2025. {sum(x > 0 for x in late.values())} made a profit in 2026.")
    print("CHOSEN", pick, "" if pick is None else "2026 check: " + ("PASS" if late[pick] > 0 else "FAIL"))
    for v in VERSIONS:
        name = f"{v[0]}, by {v[1]}:00, {v[2]}, {'to entry' if v[3] else 'stays'}{', room' if v[4] else ''}"
        print(line(name, results[v]) + (" <- MAIN" if v == MAIN else "") + (" <- CHOSEN" if v == pick else ""))


if __name__ == "__main__":
    main()
