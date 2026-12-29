"""The exam for the DAX setup (candidate for Setup E) on the years it has not seen: research only. Not in the bot.

Written on 29 December 2026 BEFORE any result on these prices was seen. The setup is not changed at all: data_tools/
sessions_test.py, "Break", "2R", "trend", at the London open. One version, one run.
Prices: Dukascopy, 1-minute bids, for 2018 and 2020 to 2023, in which histdata.com has almost no early-morning DAX.
Only days that the first test could not use are examined. That test had 6 usable days in 2018, 115 in 2020 (none after June) and 18 in 2023.
The second half of 2020 was added on 29 December 2026, still before any result, once its gap was noticed.
The daily trend needs 20 earlier days, so each block of years starts with about a month without trades.
Costs: the same assumed share of the price as before. 1.5, 2 and 3 times are printed as information.

To pass, all four marks again: 100 trades, a profit after costs, a profit without the best 5, a profit in more than half
of the years. With 5 years that means at least 3 of them.
Before the exam, --compare checks both sources on 30 days that both have: the clock and the prices have to agree.
"""
import argparse
import zipfile
from datetime import date

from bot.config import SafetyError
from data_tools import dukascopy_dax as dukascopy
from data_tools import sessions_test as s
from data_tools.improve import score
from data_tools.markets_test import load
from data_tools.minute_prices import fives
from data_tools.older_test import marks
from data_tools.setup_a_test import summary

VERSION, OPEN = ("Break", "2R", "trend"), "London"
BLOCKS = ((2018, 2018), (2020, 2023))


def usable(bars):
    return {d: c for d, c in s.local_days(fives(bars), *s.TIMES[OPEN]).items() if s.whole(c)}


def compare():
    for first, last in ((date(2019, 6, 3), date(2019, 6, 21)), (date(2024, 6, 3), date(2024, 6, 21))):
        new = {b.time: b for b in dukascopy.load(first, last)}
        old = {b.time: b for b in load("dax", first.year) if first <= b.time.date() <= last}
        both = sorted(set(new) & set(old))
        far = sorted(abs(new[t].close - old[t].close) / old[t].close for t in both)
        moves = [(new[b].close - new[a].close, old[b].close - old[a].close) for a, b in zip(both, both[1:])]
        same = sum(x * y > 0 for x, y in moves) / max(1, sum(x * y != 0 for x, y in moves))
        print(f"{first.year}: {len(both)} shared minutes, middle gap {far[len(far) // 2]:.4%}, 95 of 100 within {far[len(far) * 95 // 100]:.4%}, same direction {same:.0%}")
        a, b = ({d: s.day_trade(c, ("Break", "2R", "all"), None, s.COSTS["dax"]) for d, c in usable(x.values() if isinstance(x, dict) else x).items()}
                for x in (dict(sorted(new.items())), dict(sorted(old.items()))))
        for d in sorted(set(a) & set(b)):
            print("  ", d, *(f"{t['sign']:+d} in {t['in']} out {t['out']} {t['r']:+.2f}R" if t else "no trade" for t in (a[d], b[d])), sep=" | ")


def main(argv=None):
    parser = argparse.ArgumentParser(description="The DAX setup on unseen years")
    parser.add_argument("--compare", action="store_true")
    args = parser.parse_args(argv)
    try:
        if args.compare:
            return compare()
        found = {q: [] for q in (1, 1.5, 2, 3)}
        for first, last in BLOCKS:
            days = usable(dukascopy.load(date(first, 1, 1), date(last, 12, 31)))
            seen = {d for y in range(first, last + 1) for d in usable([b for b in load("dax", y) if b.time.year == y])}
            print(f"{first} to {last}: {len(days)} usable days, {len(seen & set(days))} already used and left out")
            for q in found:
                found[q] += [(d, r) for d, r in s.run(days, s.COSTS["dax"] * q)[VERSION] if d not in seen]
    except (SafetyError, ValueError, OSError, zipfile.BadZipFile) as e:
        parser.exit(2, f"STOPPED: {e}\n")
    x = score(found[1])
    ok = marks(x)
    print(f"EXAM: {'PASS' if all(ok.values()) else 'FAIL'} {ok}\n  {x['trades']} trades, {x['winners']} winners, {x['total']:+.1f}R, without best 5 "
          f"{x['without best 5']:+.1f}R, worst drop {x['drop']:.1f}, {({y: round(v, 1) for y, v in x['years'].items()})}")
    print(summary([{"r": r, "day": d} for d, r in found[1]]))
    print("Costs 1.5, 2 and 3 times as high:", {q: (len(v), round(sum(r for _, r in v), 1)) for q, v in found.items() if q > 1})


if __name__ == "__main__":
    main()
