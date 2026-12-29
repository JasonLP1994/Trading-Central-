"""The final exam: Setups A and B on prices from before 2024, which nobody has looked at. Research only.

Written on 29 December 2026, BEFORE the older prices were downloaded. Run once, with no other versions.
- A original:  opening range breakout with the 1-hour trend (old letter C). Target 2 times the risk.
- A improved:  the same, but entries only in the first hour after the range is set, and the stop moves to the entry
               price once a finished candle has gone 1 times the risk in favour. Chosen by data_tools/improve.py.
- B original:  opening range gap or retest (old letter E). No tested change beat it.

To pass, all four: 100 trades, a profit after costs, a profit without the best 5 trades, and a profit in more than half
of the years. The improved A replaces the original only if it passes and has the larger total without its best 5.
If both setups pass, the one with the larger average result goes first when both show up.

Added on 29 December 2026, still BEFORE any older result was seen: the prices may come from histdata.com (--minutes)
instead of OANDA. The versions and marks above are unchanged. Three things differ, because of that source:
- Costs use OANDA's average New York spread of 2024 to 2026, since histdata.com has none.
- It has gaps at night, so only days with every New York candle count. 2023 has many days missing.
- 12 to 23 March and 29 October to 2 November 2018 are left out, because the clock of the file is not certain there.
Costs 1.5 and 2 times as high are printed as information. They are not marks.
"""
import argparse
import zipfile
from datetime import date

from bot import sessions
from bot.config import SafetyError
from data_tools.improve import entries, new_york_spread, read, run, score
from data_tools.minute_prices import fives, read_minutes, whole_days
from data_tools.setup_a_test import summary

# New York Stock Exchange holidays and 13:00 closes. The bot's approved calendar is not changed.
HOLIDAYS = """2018-01-01 2018-01-15 2018-02-19 2018-03-30 2018-05-28 2018-07-04 2018-09-03 2018-11-22 2018-12-05 2018-12-25
2019-01-01 2019-01-21 2019-02-18 2019-04-19 2019-05-27 2019-07-04 2019-09-02 2019-11-28 2019-12-25
2020-01-01 2020-01-20 2020-02-17 2020-04-10 2020-05-25 2020-07-03 2020-09-07 2020-11-26 2020-12-25
2021-01-01 2021-01-18 2021-02-15 2021-04-02 2021-05-31 2021-07-05 2021-09-06 2021-11-25 2021-12-24
2022-01-17 2022-02-21 2022-04-15 2022-05-30 2022-06-20 2022-07-04 2022-09-05 2022-11-24 2022-12-26
2023-01-02 2023-01-16 2023-02-20 2023-04-07 2023-05-29 2023-06-19 2023-07-04 2023-09-04 2023-11-23 2023-12-25""".split()
EARLY = """2018-07-03 2018-11-23 2018-12-24 2019-07-03 2019-11-29 2019-12-24 2020-11-27 2020-12-24 2021-11-26 2022-11-25
2023-07-03 2023-11-24""".split()
UNSURE = [(date(2018, 3, 12), date(2018, 3, 23)), (date(2018, 10, 29), date(2018, 11, 2))]
VERSIONS = (("A original", "A", "all", "2R", False), ("A improved", "A", "first hour", "2R", True),
            ("B original", "B", "all", "2R", False))


def use_older_calendar():
    """For this run only."""
    sessions.HOLIDAYS.update(map(date.fromisoformat, HOLIDAYS))
    sessions.EARLY_CLOSES.update(map(date.fromisoformat, EARLY))
    sessions.YEARS.update(range(2018, 2024))


def marks(s):
    return {"100 trades": s["trades"] >= 100, "profit after costs": s["total"] > 0,
            "profit without best 5": s["without best 5"] > 0,
            "profit in more than half the years": sum(v > 0 for v in s["years"].values()) * 2 > len(s["years"])}


def main(argv=None):
    parser = argparse.ArgumentParser(description="Setups A and B on older prices")
    parser.add_argument("--data", required=True, help="the zip made by: get_oanda_prices.sh older. With --minutes, the usual zip")
    parser.add_argument("--minutes", help="a folder of histdata.com zips to use instead")
    args = parser.parse_args(argv)
    use_older_calendar()
    try:
        bars, spreads = read(args.data)
        days = None
        if args.minutes:
            spread, bars = new_york_spread(bars, spreads), fives(read_minutes(args.minutes))
            spreads = {b.time: spread for b in bars}
            days = {d for d in whole_days(bars) if not any(a <= d <= z for a, z in UNSURE)}
        if bars[-1].time.year > 2023:
            raise SafetyError("this file has prices from 2024 or later, which are not new")
        chosen, spread = entries(bars, spreads, days), new_york_spread(bars, spreads)
    except (SafetyError, ValueError, KeyError, TypeError, OSError, zipfile.BadZipFile) as e:
        parser.exit(2, f"STOPPED: {e}\n")
    print(f"{len(bars)} candles, {bars[0].time:%Y-%m-%d} to {bars[-1].time:%Y-%m-%d}, average New York spread {spread:.2f}")
    if days is not None:
        print("whole New York days:", {y: sum(d.year == y for d in days) for y in range(2018, 2024)})
    print(f"{'histdata.com' if args.minutes else 'OANDA'} CFD, not futures. MACRO, news and BOOKMAP not tested. After spread and slippage.")
    for name, setup, only, target, to_entry in VERSIONS:
        found = run(bars, [e for e in chosen[setup] if only == "all" or e[only]], target, to_entry, spread / 2 + 0.25)
        s = score(found)
        result = marks(s)
        print(f"\n{name}: {'PASS' if all(result.values()) else 'FAIL'} {result}")
        print(" ", summary([{"r": r, "day": d} for d, r in found]) if found else "no trades")
        print(f"  worst drop {s['drop']:.1f}R. " + ", ".join(f"{y}: {v:+.1f}R" for y, v in sorted(s["years"].items())))
        for more in (1.5, 2):
            x = score(run(bars, [e for e in chosen[setup] if only == "all" or e[only]], target, to_entry, more * (spread / 2 + 0.25)))
            print(f"  costs times {more}: {x['total']:+.1f}R, without best 5 {x['without best 5']:+.1f}R")


if __name__ == "__main__":
    main()
