"""Improve Setup D (candle range theory on quiet days): research only. Nothing in the bot or the demo uses this file.

Jason asked for this on 29 December 2026. Two stages, both written BEFORE any result of this file was seen.

Stage 1, practice (2018 to 13 November 2026): prices Setup D has already seen, so a better number here proves nothing.
The start is the quiet-day version of data_tools/crt_quiet_test.py: 60-minute candles, one trade a day, stop 4 ticks beyond
candle 2, inside the noise area, stop at least 20 times the cost of one fill. Four changes, in every mix (24 versions):
- Entry: when candle 3 breaks candle 2, as in the video, or at once when candle 2 closes ("close").
- Out: at the end of the day, or when candle 3 ends ("candle 3"), because the video expects candle 3 to do the whole move.
- The video's advice, "goes with the bias, like liquidity sweeps": none; "bias" (only in the direction of the daily trend:
  yesterday's New York close against the average of the last 20); or "sweep" (candle 2 also breaks the furthest price
  since 3 hours before New York opens).
- Reward: any, or at least half the risk. Wins were much smaller than losses.
The choice: among versions that pass all four marks on both 2018 to 2023 and 2024 to 2026, the largest total without its
best 5. If none does, there is no improvement, and the start version is examined unchanged.

Stage 2, the exam (November 2010 to 2017): prices no setup here has used. One version, one run, the same four marks.
- The clock of those files is New York time. The weeks when Europe and New York change clocks apart are left out.
- The index was 2,000 to 6,500 then, so each day's prices are multiplied to open at 15,000, about the middle of 2018 to
  2026. Costs, ticks and the stop rule are then the same share of the price as in stage 1. Without this step the costs
  would count about four times as heavy as now; that harsher result is printed as information, not as a mark.
"""
import argparse
import zipfile
from datetime import date, datetime
from itertools import product
from statistics import fmean

from bot import sessions as calendar
from bot.config import SafetyError
from bot.market_data import Bar
from bot.sessions import NEW_YORK
from data_tools import crt_test as crt
from data_tools import noise_area_test as noise
from data_tools.crt_quiet_test import quiet_times
from data_tools.doji_test import split
from data_tools.improve import score
from data_tools.minute_prices import LONDON, fives, read_minutes, whole_days
from data_tools.older_test import UNSURE, marks, use_older_calendar
from data_tools.oanda_backtest import new_york_spread, read
from data_tools.setup_a_test import summary

SIZE, LEVEL, DAYS = 60, 15000, 20
VERSIONS = list(product(("break", "close"), ("day", "candle 3"), ("none", "bias", "sweep"), (0, 0.5)))
START = VERSIONS[0]
CHOSEN = ("close", "candle 3", "sweep", 0)                                      # written down after stage 1, before stage 2

HOLIDAYS = """2010-11-25 2010-12-24
2011-01-17 2011-02-21 2011-04-22 2011-05-30 2011-07-04 2011-09-05 2011-11-24 2011-12-26
2012-01-02 2012-01-16 2012-02-20 2012-04-06 2012-05-28 2012-07-04 2012-09-03 2012-10-29 2012-10-30 2012-11-22 2012-12-25
2013-01-01 2013-01-21 2013-02-18 2013-03-29 2013-05-27 2013-07-04 2013-09-02 2013-11-28 2013-12-25
2014-01-01 2014-01-20 2014-02-17 2014-04-18 2014-05-26 2014-07-04 2014-09-01 2014-11-27 2014-12-25
2015-01-01 2015-01-19 2015-02-16 2015-04-03 2015-05-25 2015-07-03 2015-09-07 2015-11-26 2015-12-25
2016-01-01 2016-01-18 2016-02-15 2016-03-25 2016-05-30 2016-07-04 2016-09-05 2016-11-24 2016-12-26
2017-01-02 2017-01-16 2017-02-20 2017-04-14 2017-05-29 2017-07-04 2017-09-04 2017-11-23 2017-12-25""".split()
EARLY = """2010-11-26 2011-11-25 2012-07-03 2012-11-23 2012-12-24 2013-07-03 2013-11-29 2013-12-24 2014-07-03 2014-11-28
2014-12-24 2015-11-27 2015-12-24 2016-11-25 2017-07-03 2017-11-24""".split()


def use_exam_calendar():
    calendar.HOLIDAYS.update(map(date.fromisoformat, HOLIDAYS))
    calendar.EARLY_CLOSES.update(map(date.fromisoformat, EARLY))
    calendar.YEARS.update(range(2010, 2018))


def clocks_apart(day):
    noon = datetime(day.year, day.month, day.day, 12)
    return bool(noon.replace(tzinfo=LONDON).dst()) != bool(noon.replace(tzinfo=NEW_YORK).dst())


def biases(sessions):
    """{day: 1 or -1}, from the closes of the 20 days before it."""
    closes, out = [], {}
    for day, candles in sessions:
        if len(closes) >= DAYS:
            out[day] = 1 if closes[-1] > fmean(closes[-DAYS:]) else -1
        closes.append(candles[-1].close)
    return out


def trade(minutes, begin, way, first, second, length, version, cost):
    """The trade after candle 2 closed at `begin`, or None."""
    entry, hold, filters, least = version
    trigger, target = (second[1], first[1]) if way == -1 else (second[0], first[0])
    stop = second[0] + crt.TICKS if way == -1 else second[1] - crt.TICKS
    if entry == "close":
        trigger = second[2]
    away, distance = (trigger - stop) * way, (target - trigger) * way
    recent = [minutes[k] for k in range(begin - crt.ATR, begin) if k in minutes]
    if distance <= 0 or away < max(fmean(b.high - b.low for b in recent) / 2, 20 * cost) or distance < least * away:
        return None
    if filters == "sweep":
        before = [b for k, b in minutes.items() if k < begin - SIZE]
        if not (second[0] > max(b.high for b in before) if way == -1 else second[1] < min(b.low for b in before)):
            return None
    end = min(length - 5, begin + SIZE) if hold == "candle 3" else length - 5
    for k in range(begin, min(begin + (3 if entry == "close" else SIZE), length - 30)):
        b = minutes.get(k)
        if b is None:
            continue
        if entry == "close":
            level = b.open
            if (level - stop) * way <= 0:
                return None
        elif (b.low < trigger) if way == -1 else (b.high > trigger):
            level = min(b.open, trigger) if way == -1 else max(b.open, trigger)
        else:
            continue
        if (target - level) * way <= 0:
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
                        "begin": begin, "r": ((fill - price) * way - fee) / risk}
        return None
    return None


def run(sessions, quiet, bias, version, cost, keep=None):
    found = []
    for day, length, minutes in sessions:
        for begin in range(30, length - 30, SIZE):
            if quiet.get(day, {}).get(begin, 9) > 1:
                continue
            first, second = crt.candle(minutes, begin - 2 * SIZE, SIZE), crt.candle(minutes, begin - SIZE, SIZE)
            way = crt.setup(first, second)
            if not way or version[2] == "bias" and bias.get(day) != way:
                continue
            t = trade(minutes, begin, way, first, second, length, version, cost)
            if t:
                found.append((day, t["r"]))
                if keep is not None:
                    keep.append({**t, "day": day})
                break
    return found


def levelled(sessions):
    """Each day's prices multiplied so that New York opens at LEVEL."""
    out = []
    for day, length, minutes in sessions:
        f = LEVEL / minutes[0].open if 0 in minutes else LEVEL / minutes[min(k for k in minutes if k > 0)].open
        out.append((day, length, {k: Bar(b.time, b.open * f, b.high * f, b.low * f, b.close * f, 0) for k, b in minutes.items()}))
    return out


def show(name, s):
    ok = marks(s)
    print(f"{name}: {'PASS' if all(ok.values()) else 'FAIL'} {ok}\n  {s['trades']} trades, {s['winners']} winners, {s['total']:+.1f}R, "
          f"without best 5 {s['without best 5']:+.1f}R, worst drop {s['drop']:.1f}, " + str({y: round(v, 1) for y, v in s["years"].items()}))


def load(folders, exam):
    bars = [b for f in folders for b in (read_minutes(f, NEW_YORK, 0) if exam else read_minutes(f))]
    five = fives(bars)
    out = (lambda d: clocks_apart(d)) if exam else (lambda d: any(a <= d <= z for a, z in UNSURE))
    days = {d for d in whole_days(five) if not out(d)}
    return crt.by_day(bars, days), noise.sessions_of(five, days)


def main(argv=None):
    parser = argparse.ArgumentParser(description="Improve Setup D")
    parser.add_argument("--data", required=True, help="the OANDA zip, for the spread")
    parser.add_argument("--minutes", nargs="+", default=["data/histdata-older", "data/histdata"], help="folders of histdata.com zips")
    parser.add_argument("--exam", help="stage 2: the folder with the 2010 to 2017 zips")
    args = parser.parse_args(argv)
    use_older_calendar()
    if args.exam:
        use_exam_calendar()
    try:
        if args.exam and CHOSEN is None:
            raise SafetyError("run stage 1 first and write down its choice")
        cost = new_york_spread(*read(args.data)) / 2 + 0.25
        sessions, candles = load([args.exam] if args.exam else args.minutes, bool(args.exam))
        if args.exam and sessions[-1][0].year > 2017:
            raise SafetyError("the exam folder has prices from 2018 or later, which are not new")
    except (SafetyError, ValueError, KeyError, TypeError, OSError, zipfile.BadZipFile) as e:
        parser.exit(2, f"STOPPED: {e}\n")
    quiet, bias = quiet_times(candles), biases(candles)
    print(f"{len(sessions)} days, {sessions[0][0]} to {sessions[-1][0]}. Index CFD, not futures. MACRO, news and BOOKMAP not tested.")
    if args.exam:
        found = run(levelled(sessions), quiet, bias, CHOSEN, cost)
        show(f"EXAM {CHOSEN}", score(found))
        print(summary([{"r": r, "day": d} for d, r in found]))
        show("Information, prices not multiplied", score(run(sessions, quiet, bias, CHOSEN, cost)))
        return
    halves = {v: split(run(sessions, quiet, bias, v, cost)) for v in VERSIONS}
    ready = [v for v in VERSIONS if all(all(marks(s).values()) for s in halves[v])]
    pick = max(ready, key=lambda v: sum(s["without best 5"] for s in halves[v])) if ready else START
    print(f"PRACTICE. {len(ready)} of {len(VERSIONS)} versions passed both periods. For the exam: {pick}")
    for s in halves[pick]:
        show(f"  {pick}", s)
    for v in VERSIONS:
        print(f"{str(v):36}" + " | ".join(f"{s['trades']:4} trades {s['winners'] / max(1, s['trades']):4.0%} {s['total']:+6.1f}R no best 5 {s['without best 5']:+6.1f}R drop {s['drop']:4.1f}"
              for s in halves[v]) + (" *" if v in ready else "") + (" <- EXAM" if v == pick else ""))


if __name__ == "__main__":
    main()
