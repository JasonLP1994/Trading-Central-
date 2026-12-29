"""Try to improve Setups A, B, C and D: research only. Nothing in the bot or the demo uses this file.

Jason asked for this on 29 December 2026. Everything here was written BEFORE any result of this file was seen.
The letters are the ones used then: A opening range breakout, B gap or retest, C momentum, D candle range theory. Since
that evening C is called Setup A and D is called Setup B, and the first two are dropped. The entries of C and D come
from demo/setups.py, the bot's own code; the same code for the dropped two was moved from there to this file. Each setup keeps its idea; every mix of a few changes is tried.

A and B (9 versions each)
- Which days: all; "trend", only with the daily trend (yesterday's New York close against the average of the last 20);
  or "narrow", only when the first 15 minutes moved no more than their 14-day average.
- Way out: 2R; "average", no target, out at a half-hourly look when price is beyond the day's average price; or "both".
C (8 versions)
- Which days: all, or with the daily trend. Last entry: 15:30 or 13:00 New York time.
- Way out: the noise area or the day's average price, whichever comes first (as now), or the average price only.
D (8 versions)
- Candle 2: any close back inside, or a "strong" one in the half of candle 2 that the trade points to.
- Hold: 1 hour or 2. Quiet: inside the usual move, or inside three quarters of it.

Stage 1, practice (2018 to 13 November 2026, already seen, so a better number proves nothing). A change is a candidate only
if on 2018 to 2023 AND on 2024 to 2026 it passes the four marks and beats the original in total and without its best 5.
Among candidates: the largest total without the best 5. If there is none, the setup stays as it is.

Stage 2, the exam (November 2010 to 2017), one run. Setups A, B and C have never used these prices. Setup D has, once, so
its exam is weaker and it must also pass with costs at 1.5 times. A change is adopted only if all of these are true:
1. it passes the four marks; 2. it beats the original in total and without the best 5; 3. the whole bot (order B, A, C, D,
3 trades a day, one at a time) does not make less with it than with the original.

RESULT of stage 1: no candidate, so by the rule above every setup stays as it is and there is no exam of single changes.

Second question, written on 29 December 2026 AFTER stage 1 and before any whole-bot result with a filter or any exam result.
Stage 1 suggested it: with the daily trend, A and B made about as much from half the trades. One trade at a time and 3 a
day, so leaving out weak trades can help the others. That cannot be seen in one setup alone.
- Stage 3, practice (--bots): the filter "with the daily trend" on every mix of A, B and C, nothing else changed (7 mixes).
  D is left out: its trades go against the move, and the filter was already tried in crt_improve.py. A mix is a candidate
  only if the whole bot makes more than the original bot, without the best 5 too, in both periods, with no larger worst
  drop in either. Among those: the largest total without the best 5.
- Stage 4, the exam (--exam), one run on 2010 to 2017 with that one mix. Adopted only if the whole bot (1) passes the four
  marks, (2) makes more than the original bot, also without the best 5, (3) has no larger worst drop, and (4) each
  filtered setup alone makes more per trade than its original. Otherwise the originals stay. No other mix may be tried.
The index was far lower then, so costs and the 4 ticks are the same share of the price as at 15,000, as in Setup D's exam.
"""
import argparse
import json
from bisect import bisect_left
from concurrent.futures import ProcessPoolExecutor
from datetime import timedelta
from itertools import product
from statistics import fmean

from bot.config import CONFIG
from bot.futures_data import FuturesData, Label
from bot.market import Market
from bot.sessions import windows
from data_tools import crt_improve, noise_area_test as noise
from data_tools.crt_test import by_day
from data_tools.improve import score
from data_tools.minute_prices import FIVE, fives, read_minutes, whole_days
from data_tools.oanda_backtest import NAME, settings
from data_tools.older_test import UNSURE, marks, use_older_calendar
from data_tools.together_test import pick
from demo import setups

COST, LEVEL = 0.72, 15000
VERSIONS = {"A": list(product(("all", "trend", "narrow"), ("2R", "average", "both"))),
            "C": list(product(("all", "trend"), (360, 210), ("area", "average"))),
            "D": list(product(("any", "strong"), (60, 120), (1, 0.75)))}
VERSIONS["B"] = VERSIONS["A"]
TREND = {"A": ("trend", "2R"), "B": ("trend", "2R"), "C": ("trend", 360, "area")}
MIXES = ("A", "B", "C", "AB", "AC", "BC", "ABC")
CHOSEN = "AB"                                                    # written down after stage 3, before stage 4


class _Until:
    """The market as it was when only the first n candles had closed."""
    def __init__(self, market, n):
        self.bars = _First(market.bars, n)
        self.windows, self.days, self.atr = market.windows, market.days, market.atr
        self.close_time, self.trend_1h, self.levels = market.close_time, market.trend_1h, market.levels


class _First:
    def __init__(self, bars, n):
        self.bars, self.n = bars, n

    def __len__(self):
        return self.n

    def __getitem__(self, i):
        if isinstance(i, int) and i >= self.n:
            raise IndexError(i)
        return self.bars[i]


def _opening(market, first, latest, price):
    """Each finished candle after the first 15 minutes: (number, candle, range high, range low, price of an entry)."""
    bars, (opens, closes) = market.bars, market.windows[market.days[first]]["new_york"]
    last = min(opens + latest, closes - setups.HOUR)
    for i in range(first + 3, len(bars)):
        if market.close_time(i) > last:
            return
        levels = market.levels(i)
        yield (i, bars[i], levels["opening range high"][0], levels["opening range low"][0],
               bars[i + 1].open if i + 1 < len(bars) else price)


def breakout(market, first, price, cost):
    """The day's first valid breakout, if it is the newest candle."""
    bars = market.bars
    for i, b, high, low, entry in _opening(market, first, timedelta(minutes=135), price):
        way, atr = market.trend_1h(i), market.atr[i]
        if not way or atr is None or not ((b.close > high >= bars[i - 1].close) if way == 1
                                          else (b.close < low <= bars[i - 1].close)):
            continue
        stop = (low if way == 1 else high) - way * setups.TICKS
        if (entry + way * cost - stop) * way < atr:
            continue
        return setups.Signal("A", way, market.close_time(i), stop, None,
                      "closed outside the first 15 minutes, with the 1-hour trend") if i == len(bars) - 1 else None
    return None


def gap_or_retest(market, first, price, cost):
    """The day's first valid gap or retest, if it is the newest candle."""
    bars, way, broke = market.bars, 0, None
    for i, b, high, low, entry in _opening(market, first, timedelta(minutes=120), price):
        if way and (b.close - (high if way == 1 else low)) * way <= 0:
            way = 0
        if not way:
            before = bars[i - 1].close
            way = 1 if b.close > high >= before else -1 if b.close < low <= before else 0
            broke = i
        if not way or market.atr[i] is None:
            continue
        line = high if way == 1 else low
        near = (lambda x: x.low) if way == 1 else (lambda x: x.high)
        far = (lambda x: x.high) if way == 1 else (lambda x: x.low)
        if i - broke <= 1 and (near(b) - far(bars[i - 2])) * way > 0:
            kind, base = "gap", near(bars[i - 1])
        elif i > broke and (near(b) - line) * way <= 0 and (b.close - b.open) * way > 0:
            kind, base = "retest", (min if way == 1 else max)(near(x) for x in bars[broke + 1:i + 1])
        else:
            continue
        stop = base - way * setups.TICKS
        if (entry + way * cost - stop) * way < market.atr[i] / 2:
            continue
        return setups.Signal("B", way, market.close_time(i), stop, None,
                      f"broke the first 15 minutes, then a {kind}") if i == len(bars) - 1 else None
    return None


def follow(candles, k, sign, stop, way_out, cost):
    """Setups A and B: (r, minute free again). Entered at the open of candle k."""
    price = candles[k].open + sign * cost
    risk = (price - stop) * sign + cost
    goal = None if way_out == "average" else price + sign * 2 * risk
    total = sum((b.high + b.low + b.close) / 3 for b in candles[:k])
    end = len(candles) - 1
    for i in range(k, len(candles)):
        b = candles[i]
        if i == end:
            return ((b.open - price) * sign - cost) / risk, 5 * i + 5
        if (b.low <= stop) if sign == 1 else (b.high >= stop):
            fill = min(stop, b.open) if sign == 1 else max(stop, b.open)
            return ((fill - price) * sign - cost) / risk, 5 * i + 5
        if goal is not None and ((b.high > goal) if sign == 1 else (b.low < goal)):
            return (goal - price) * sign / risk, 5 * i + 5
        total += (b.high + b.low + b.close) / 3
        if way_out != "2R" and (i + 1) % 6 == 0 and (b.close - total / (i + 1)) * sign < 0:
            return ((candles[i + 1].open - price) * sign - cost) / risk, 5 * i + 5


def follow_c(candles, moves, k, sign, stop, way_out, cost):
    price = candles[k].open + sign * cost
    risk = (price - stop) * sign + cost
    total, end, opened = sum((b.high + b.low + b.close) / 3 for b in candles[:k]), len(candles) - 1, candles[0].open
    for i in range(k, len(candles)):
        b = candles[i]
        if i == end:
            return ((b.open - price) * sign - cost) / risk, 5 * i
        if (b.low <= stop) if sign == 1 else (b.high >= stop):
            fill = min(stop, b.open) if sign == 1 else max(stop, b.open)
            return ((fill - price) * sign - cost) / risk, 5 * i + 5
        total += (b.high + b.low + b.close) / 3
        if (i + 1) % 6 or i + 1 >= end or i not in moves:
            continue
        line = total / (i + 1)
        if way_out == "area":
            line = max(line, opened * (1 + moves[i])) if sign == 1 else min(line, opened * (1 - moves[i]))
        if (b.close - line) * sign < 0:
            return ((candles[i + 1].open - price) * sign - cost) / risk, 5 * i + 5


def follow_d(minutes, begin, signal, hold, length, cost):
    k = next((m for m in range(begin, begin + 3) if m in minutes), None)
    sign, stop, target, end = signal.sign, signal.stop, signal.target, min(length - 5, begin + hold)
    price = minutes[k].open + sign * cost
    risk = (price - stop) * sign + cost
    for j in range(k, max(minutes) + 1):
        x = minutes.get(j)
        if x is None:
            continue
        if j >= end:
            return ((x.open - price) * sign - cost) / risk, j + 1
        if (x.low <= stop) if sign == 1 else (x.high >= stop):
            fill = stop if j == k else min(x.open, stop) if sign == 1 else max(x.open, stop)
            return ((fill - price) * sign - cost) / risk, j + 1
        if j > k and ((x.high > target) if sign == 1 else (x.low < target)):
            return (target - price) * sign / risk, j + 1
    return None


def signals(minutes, wanted, scaled=False, times=1.0):
    """{day: {(setup, version): [(setup, minute in, minute free again, r)]}}"""
    bars = fives(minutes)
    days = {d for d in whole_days(bars) if wanted(d)}
    config = {**json.loads(CONFIG.read_text(encoding="utf-8")), "version": "research"}
    market = Market(FuturesData(Label(NAME, "histdata", "CFD", 5, "index CFD", 0), bars), settings(config, 0.94))
    sessions, starts = noise.sessions_of(bars, days), [b.time for b in bars]
    trend, history, first, out = crt_improve.biases(sessions), [], [], {}
    ones = {day: (length, m) for day, length, m in by_day(minutes, days)}
    for day, candles in sessions:
        found = out[day] = {(s, v): [] for s in "ABCD" for v in VERSIONS[s]}
        share = candles[0].open / LEVEL if scaled else 1
        cost, setups.TICKS = COST * share * times, share
        opening = (max(b.high for b in candles[:3]) - min(b.low for b in candles[:3])) / candles[0].open
        narrow = len(first) >= 14 and opening <= fmean(first[-14:])
        begin = bisect_left(starts, candles[0].time)
        for name, find in (("A", breakout), ("B", gap_or_retest)):
            for k in range(4, 28):
                s = find(_Until(market, begin + k), begin, candles[k].open, cost)
                if s:
                    for v in VERSIONS[name]:
                        if v[0] == "all" or v[0] == "trend" and trend.get(day) == s.sign or v[0] == "narrow" and narrow:
                            r, free = follow(candles, k, s.sign, s.stop, v[1], cost)
                            found[name, v].append((name, 5 * k, free, r))
                    break
        if len(history) == 14:
            closes = windows(day)["new_york"][1]
            length, minute = ones[day]
            moves = {i: m for i in range(5, len(candles), 6) if (m := setups.usual_move(history, i)) is not None}
            for k in range(6, len(candles) - 1, 6):
                s = setups.setup_a(candles[:k], history, closes, candles[k].open, cost)
                for v in VERSIONS["C"] if s else ():
                    if 5 * k <= v[1] and (v[0] == "all" or trend.get(day) == s.sign):
                        r, free = follow_c(candles, moves, k, s.sign, s.stop, v[2], cost)
                        found["C", v].append(("C", 5 * k, free, r))
                now = [minute[m].open for m in range(5 * k, 5 * k + 3) if m in minute]
                if not now or not setups.b_is_due(candles[:k], closes):
                    continue
                s = setups.setup_b(candles[:k], history, {m: b for m, b in minute.items() if m < 5 * k}, now[0], cost)
                if not s:
                    continue
                hour = [minute[m] for m in range(5 * k - 60, 5 * k) if m in minute]
                middle = (max(b.high for b in hour) + min(b.low for b in hour)) / 2
                moved = abs(candles[k - 1].close / candles[0].open - 1) / moves[k - 1]
                for v in VERSIONS["D"]:
                    if (v[0] == "any" or (hour[-1].close - middle) * s.sign > 0) and moved <= v[2]:
                        result = follow_d(minute, 5 * k, s, v[1], length, cost)
                        if result:
                            found["D", v].append(("D", 5 * k, result[1], result[0]))
        history = (history + [{i: abs(b.close / candles[0].open - 1) for i, b in enumerate(candles)}])[-14:]
        first.append(opening)
    setups.TICKS = 1.0
    return out


def bot(days, versions):
    """[(day, r)] of the whole bot, or of one setup alone when `versions` names only one."""
    return [(d, t[3]) for d, s in days.items() for t in pick([x for n, v in versions.items() for x in s[n, v]])]


ORIGINAL = {name: VERSIONS[name][0] for name in "ABCD"}


def load(job):
    folder, exam, only, times = job
    use_older_calendar()
    if exam:
        crt_improve.use_exam_calendar()
        return signals(read_minutes(folder, crt_improve.NEW_YORK, 0, only), lambda d: not crt_improve.clocks_apart(d), True, times)
    return signals(read_minutes(folder, only=only), lambda d: not any(a <= d <= z for a, z in UNSURE), False, times)


def better(new, old):
    return new["total"] > old["total"] and new["without best 5"] > old["without best 5"]


def with_trend(mix):
    return {**ORIGINAL, **{name: TREND[name] for name in mix}}


def mix_is_better(new, old):
    return better(new, old) and new["drop"] <= old["drop"]


def line(name, s):
    return (f"{name:36}{s['trades']:5} trades {s['winners'] / max(1, s['trades']):4.0%} {s['total']:+7.1f}R no best 5 "
            f"{s['without best 5']:+7.1f}R drop {s['drop']:5.1f}")


def main(argv=None):
    parser = argparse.ArgumentParser(description="Improve Setups A to D")
    parser.add_argument("--exam", action="store_true", help="stage 2, once")
    parser.add_argument("--bots", action="store_true", help="stage 3")
    args = parser.parse_args(argv)
    if not args.exam:
        with ProcessPoolExecutor(2) as pool:
            old, new = pool.map(load, [("data/histdata-older", False, "*.zip", 1), ("data/histdata", False, "*.zip", 1)])
        print("PRACTICE, already seen. Left: 2018 to 2023. Right: 2024 to 2026.")
        if args.bots:
            table = {m: [score(bot(p, with_trend(m))) for p in (old, new)] for m in ("",) + MIXES}
            ready = [m for m in MIXES if all(mix_is_better(s, b) for s, b in zip(table[m], table[""]))]
            print("For the exam:", max(ready, key=lambda m: sum(s["without best 5"] for s in table[m])) if ready else "none")
            for m, two in table.items():
                print(line(f"daily trend on {m or 'nothing'}", two[0]) + " |" + line("", two[1])[36:] + (" *" if m in ready else ""),
                      *({y: round(x, 1) for y, x in s["years"].items()} for s in two))
            return
        for name in "ABCD":
            table = {v: [score(bot(p, {name: v})) for p in (old, new)] for v in VERSIONS[name]}
            base = table[ORIGINAL[name]]
            ready = [v for v in VERSIONS[name][1:] if all(all(marks(s).values()) and better(s, b) for s, b in zip(table[v], base))]
            best = max(ready, key=lambda v: sum(s["without best 5"] for s in table[v])) if ready else None
            print(f"\nSETUP {name}: {len(ready)} candidates. For the exam: {best or 'none, it stays as it is'}")
            for v, two in table.items():
                print(line(str(v), two[0]) + " |" + line("", two[1])[36:] + (" *" if v in ready else "") + (" <- original" if v == ORIGINAL[name] else ""))
        print("\nTHE WHOLE BOT, originals")
        print(line("", score(bot(old, ORIGINAL))) + " |" + line("", score(bot(new, ORIGINAL)))[36:])
        return
    if CHOSEN is None:
        parser.exit(2, "STOPPED: run stage 3 first and write down its choice\n")
    with ProcessPoolExecutor(2) as pool:
        days, twice = pool.map(load, [("data/histdata-exam", True, "*.zip", x) for x in (1, 2)])
    print(f"EXAM, 2010 to 2017, {len(days)} days. The daily trend on {CHOSEN}.")
    years, each = lambda s: {y: round(x, 1) for y, x in s["years"].items()}, {}
    for name in "ABCD":
        for v in (ORIGINAL[name],) + ((TREND[name],) if name in CHOSEN else ()):
            s = each[name, v] = score(bot(days, {name: v}))
            print(line(f"{name} {v}", s), "PASS" if all(marks(s).values()) else "FAIL",
                  f"| costs x2 {score(bot(twice, {name: v}))['total']:+.1f}R", years(s))
    base, new = score(bot(days, ORIGINAL)), score(bot(days, with_trend(CHOSEN)))
    for name, s, v in (("Whole bot, originals", base, ORIGINAL), ("Whole bot, with the daily trend", new, with_trend(CHOSEN))):
        print(line(name, s), "PASS" if all(marks(s).values()) else "FAIL", f"| costs x2 {score(bot(twice, v))['total']:+.1f}R", years(s))
    average = lambda name, v: each[name, v]["total"] / max(1, each[name, v]["trades"])
    checks = {"four marks": all(marks(new).values()), "makes more": better(new, base), "drop not larger": new["drop"] <= base["drop"],
              "more per trade": all(average(n, TREND[n]) > average(n, ORIGINAL[n]) for n in CHOSEN)}
    print("ADOPT" if all(checks.values()) else "KEEP THE ORIGINALS", checks)


if __name__ == "__main__":
    main()
