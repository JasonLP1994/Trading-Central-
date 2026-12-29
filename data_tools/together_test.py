"""Setups A, B, C and D in one account, with the bot's limits: research only. Nothing in the bot or the demo uses this file.

Written on 29 December 2026 BEFORE any result was seen. It chooses nothing: it shows what the planned bot would have done.
- One trade at a time, at most 3 trades a day for the whole bot, the same risk for each (0.5% of the account).
- When two setups show up together the order is B, A, C, D. A later signal is lost while a trade is open.
- The 2% daily loss limit cannot be reached: 3 losses are about 1.5%.
Each setup keeps its own rules: A and B from data_tools/improve.py (original versions), C from noise_area_test.MAIN, D from
crt_improve.CHOSEN (one trade a day). Every result is after OANDA's average spread and slippage.
Printed: all four, the same without D, and each setup alone. These prices were used to build the setups, so the numbers are
too kind, most of all for D. Each folder of prices starts with 14 days that C and D need to learn the usual moves.
"""
import argparse
import zipfile
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor

from bot.config import SafetyError
from bot.sessions import windows
from data_tools import crt_improve as crt
from data_tools import improve, noise_area_test as noise
from data_tools.crt_quiet_test import quiet_times
from data_tools.crt_test import by_day, candle, setup
from data_tools.minute_prices import MINUTE, fives, read_minutes, whole_days
from data_tools.older_test import UNSURE, use_older_calendar
from data_tools.oanda_backtest import new_york_spread, read
from statistics import fmean

ORDER, MOST = "BACD", 3


def pick(signals, order=ORDER, most=MOST):
    """One day. signals: [(setup, minute in, minute free again, r)]. Returns the trades the bot takes."""
    taken, free = [], -1
    for s in sorted((s for s in signals if s[0] in order), key=lambda s: (s[1], order.index(s[0]))):
        if s[1] >= free and len(taken) < most and not (s[0] == "D" and any(t[0] == "D" for t in taken)):
            taken.append(s)
            free = s[2]
    return taken


def c_signals(candles, moves, before, cost):
    """Every look at which Setup C could enter, each followed on its own."""
    out = []
    for k in sorted(moves):
        later = {i: m for i, m in moves.items() if i >= k}
        t = next(iter(noise.day_trades(candles, later, before, noise.MAIN, cost)), None)
        if t and t["entry"] == k + 1:
            left = t["price"] + t["sign"] * (t["r"] * t["risk"] + cost)
            at_open = abs(left - candles[t["exit"]].open) < 1e-6
            out.append(("C", 5 * t["entry"], 5 * t["exit"] + (0 if at_open else 5), t["r"]))
    return out


def signals(folder, cost):
    """{day: [signal]} for the four setups."""
    use_older_calendar()
    return signals_from(read_minutes(folder), cost, lambda d: not any(a <= d <= z for a, z in UNSURE))


def signals_from(minutes, cost, wanted):
    """The same from 1-minute candles. wanted(day) says whether a day may be used."""
    bars = fives(minutes)
    days = {d for d in whole_days(bars) if wanted(d)}
    out = {d: [] for d in sorted(days)}
    found = improve.entries(bars, {b.time: 2 * (cost - 0.25) for b in bars}, days, sweep=False)
    for name in "AB":
        for e in found[name]:
            result = improve.follow(bars, e, "2R", False, cost)
            if result:
                opens = windows(e["day"])["new_york"][0]
                out[e["day"]].append((name, (bars[e["i"]].time - opens) // MINUTE, (bars[result[1]].time - opens) // MINUTE + 5, result[0]))
    sessions = noise.sessions_of(bars, days)
    history = []
    for n, (day, candles) in enumerate(sessions):
        if len(history) >= noise.LOOKBACK:
            recent = history[-noise.LOOKBACK:]
            moves = {i: fmean(h[i] for h in recent if i in h) for i in range(5, len(candles), 6)
                     if sum(i in h for h in recent) > noise.LOOKBACK / 2}
            out[day] += c_signals(candles, moves, sessions[n - 1][1][-1].close, cost)
        history.append({i: abs(b.close / candles[0].open - 1) for i, b in enumerate(candles)})
    quiet = quiet_times(sessions)
    for day, length, one in by_day(minutes, days):
        for begin in range(30, length - 30, crt.SIZE):
            if quiet.get(day, {}).get(begin, 9) > 1:
                continue
            first, second = candle(one, begin - 2 * crt.SIZE, crt.SIZE), candle(one, begin - crt.SIZE, crt.SIZE)
            way = setup(first, second)
            t = way and crt.trade(one, begin, way, first, second, length, crt.CHOSEN, cost)
            if t:
                out[day].append(("D", t["in"], t["out"] + 1, t["r"]))
    return out


def report(name, days, order=ORDER, most=MOST):
    taken = {d: pick(s, order, most) for d, s in days.items()}
    flat = [(d, t[3]) for d, ts in taken.items() for t in ts]
    s = improve.score(flat)
    each, daily = defaultdict(list), [sum(t[3] for t in ts) for ts in taken.values() if ts]
    for ts in taken.values():
        for t in ts:
            each[t[0]].append(t[3])
    print(f"{name}: {s['trades']} trades, {s['winners'] / s['trades']:.0%} winners, {s['total']:+.1f}R, without best 5 "
          f"{s['without best 5']:+.1f}R, worst drop {s['drop']:.1f}R, worst day {min(daily):+.1f}R, losing days {sum(x < 0 for x in daily) / len(daily):.0%}")
    print("   by year", {y: round(v, 1) for y, v in s["years"].items()}, "| by setup",
          {k: (len(v), round(sum(v), 1)) for k, v in sorted(each.items())})


def main(argv=None):
    parser = argparse.ArgumentParser(description="Setups A, B, C and D together")
    parser.add_argument("--data", required=True, help="the OANDA zip, for the spread")
    parser.add_argument("--minutes", nargs="+", default=["data/histdata-older", "data/histdata"], help="folders of histdata.com zips")
    args = parser.parse_args(argv)
    try:
        cost = new_york_spread(*read(args.data)) / 2 + 0.25
        with ProcessPoolExecutor(2) as pool:
            parts = list(pool.map(signals, args.minutes, [cost] * len(args.minutes)))
    except (SafetyError, ValueError, KeyError, TypeError, OSError, zipfile.BadZipFile) as e:
        parser.exit(2, f"STOPPED: {e}\n")
    days = {d: s for part in parts for d, s in part.items()}
    print(f"{len(days)} days. Index CFD, not futures. MACRO, news and BOOKMAP not tested. The setups were built on these prices.")
    report("A, B, C and D", days)
    report("A, B and C", days, "BAC")
    for name in "ABCD":
        report(f"{name} alone", days, name, 99 if name in "AB" else MOST)


if __name__ == "__main__":
    main()
