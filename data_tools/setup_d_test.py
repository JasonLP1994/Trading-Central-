"""Setup D, the overnight hold: a research test. Nothing in the bot or the demo uses this file.

Rules approved by Jason on 29 December 2026, BEFORE any result was seen. The idea is from Marci Silfrain's video.
1. Buy when New York closes, Monday to Thursday. 2. Sell when New York next opens.
3. Only when the next calendar day is a trading day, so no weekends or holidays.
4. Stop: one average day's range below the entry (the last 14 days, up to the entry). 5. No target. 6. Buys only.
7. Costs: half the spread plus 0.25 points for each fill, and 7% a year for each night (an estimate).

To pass, all five: 100 trades, a profit after costs, a profit without the best 5 trades, a profit in at least
2 of the 3 years, and a profit on QQQ since 1999, prices not used before. Run once, with no other versions.

Coding choices, also made before the result: the spread is the larger of the average and the one at the fill.
A night is skipped if its first or last 5-minute bar is missing, or if it has fewer than 180 of about 198 bars.
QQQ has daily prices only, so a stop overnight cannot be seen: the trade leaves at the open either way. Each QQQ
fill costs 0.01% (an estimate), and dividends are left out. The result before costs is shown for information only.
"""
import argparse
import json
import zipfile
from collections import Counter, defaultdict
from datetime import datetime, timedelta
from statistics import fmean

from bot.config import SafetyError
from bot.market_data import Bar
from bot.sessions import is_trading_day, trade_date, windows
from data_tools.oanda_backtest import read
from data_tools.setup_a_test import summary

DAYS, HOLDING, QQQ_COST, NEEDED = 14, 0.07 / 365, 0.0001, 180
ONE_DAY = timedelta(days=1)


def can_hold(day):
    return day.weekday() <= 3 and is_trading_day(day) and is_trading_day(day + ONE_DAY)


def result(day, entry_price, exit_price, stop, enter_cost, exit_cost, why):
    entry = entry_price + enter_cost
    risk = entry - stop
    paid = exit_cost + HOLDING * entry_price
    return {"day": day, "entry": entry_price, "stop": stop, "exit": exit_price, "exit_reason": why,
            "r": (exit_price - entry - paid) / risk, "before costs": (exit_price - entry_price) / risk}


def overnight(bars, spreads):
    index = {b.time: i for i, b in enumerate(bars)}
    average, found, skipped = fmean(spreads.values()), [], Counter()
    ranges = {}
    for b in bars:
        day = trade_date(b.time)
        if b.time < windows(day)["new_york"][1]:                      # the part of each day known at its close
            high, low = ranges.get(day, (b.high, b.low))
            ranges[day] = max(high, b.high), min(low, b.low)
    days = sorted(d for d in ranges if is_trading_day(d))

    def cost(i):
        return max(average, spreads[bars[i - 1].time]) / 2 + 0.25
    for n, day in enumerate(days):
        if not can_hold(day):
            skipped["Friday, or a holiday next"] += 1
            continue
        start, end = index.get(windows(day)["new_york"][1]), index.get(windows(day + ONE_DAY)["new_york"][0])
        if n + 1 < DAYS:
            skipped["not enough days for the average range"] += 1
        elif not start or not end or end - start < NEEDED:
            skipped["prices missing overnight"] += 1
        else:
            entry = bars[start].open
            stop = entry - fmean(ranges[d][0] - ranges[d][1] for d in days[n + 1 - DAYS:n + 1])
            price, at, why = bars[end].open, end, "New York open"
            for i in range(start, end):
                if bars[i].low <= stop:
                    price, at, why = min(stop, bars[i].open), i, "stop"
                    break
            found.append({**result(day, entry, price, stop, cost(start), cost(at) if at > start else cost(start), why),
                          "from": start, "to": at})
    return found, dict(skipped)


def load_daily(path):
    data = json.load(open(path, encoding="utf-8"))["chart"]["result"][0]
    q, bars = data["indicators"]["quote"][0], []
    for t, *p in zip(data["timestamp"], *(q[k] for k in ("open", "high", "low", "close"))):
        day = datetime(1970, 1, 1) + timedelta(seconds=t)
        if None in p or not 0 < p[2] <= min(p[0], p[3]) + 1e-6 or max(p[0], p[3]) > p[1] + 1e-6 or \
                bars and day.date() <= bars[-1].time.date():
            raise ValueError(f"{path}: bad price on {day:%Y-%m-%d}")
        bars.append(Bar(day, *p, 0))
    return bars


def daily_nights(bars):
    """Monday to Thursday, when the very next day also traded."""
    found = []
    for i in range(DAYS - 1, len(bars) - 1):
        now, later = bars[i], bars[i + 1]
        if now.time.weekday() > 3 or later.time.date() - now.time.date() != ONE_DAY:
            continue
        stop = now.close - fmean(b.high - b.low for b in bars[i + 1 - DAYS:i + 1])
        found.append(result(now.time.date(), now.close, later.open, stop, QQQ_COST * now.close, QQQ_COST * later.open,
                            "New York open"))
    return found


def marks(found, older):
    years = defaultdict(float)
    for t in found:
        years[t["day"].year] += t["r"]
    r = sorted(t["r"] for t in found)
    return {"100 trades": len(r) >= 100, "profit after costs": sum(r) > 0, "profit without best 5": sum(r[:-5]) > 0,
            "profit in 2 of 3 years": sum(v > 0 for v in years.values()) >= 2,
            "profit on QQQ since 1999": sum(t["r"] for t in older) > 0}


def show(name, found, decade):
    s = summary(found)
    print(f"{name}: {s['trades']} trades, {s['winners']} winners, {s['total']:+.1f}R, average {s['average']:+.4f}R "
          f"(95% range {s['low']:+.3f} to {s['high']:+.3f}), without best 5 {s['without best 5']:+.1f}R")
    print(f"  before costs, information only: {sum(t['before costs'] for t in found):+.1f}R")
    total = peak = drop = 0
    for t in found:
        total += t["r"]
        peak = max(peak, total)
        drop = max(drop, peak - total)
    print(f"  worst drop {drop:.1f}R, worst trade {min(t['r'] for t in found):+.2f}R")
    for label, key in (("years", lambda t: t["day"].year // decade * decade), ("exit", lambda t: t["exit_reason"])):
        parts = defaultdict(list)
        for t in found:
            parts[key(t)].append(t["r"])
        print(f"  by {label}: " + ", ".join(f"{k}: {len(v)} trades {sum(v):+.1f}R" for k, v in sorted(parts.items())))


def main(argv=None):
    parser = argparse.ArgumentParser(description="Setup D research test")
    parser.add_argument("--data", required=True, help="the zip made by get_oanda_prices.sh")
    parser.add_argument("--qqq", required=True, help="daily QQQ prices")
    args = parser.parse_args(argv)
    try:
        bars, spreads = read(args.data)
        found, skipped = overnight(bars, spreads)
        older = daily_nights(load_daily(args.qqq))
    except (SafetyError, ValueError, KeyError, TypeError, OSError, zipfile.BadZipFile) as e:
        parser.exit(2, f"STOPPED: {e}\n")
    result_marks = marks(found, older)
    print("PASS" if all(result_marks.values()) else "FAIL", result_marks)
    show("OANDA Nasdaq CFD", found, 1)
    print("  nights skipped:", skipped)
    bad = sum((min(b.low for b in bars[t["from"]:t["to"]]) <= t["stop"] if t["to"] > t["from"] else False) or
              (t["exit_reason"] == "stop" and bars[t["to"]].low > t["stop"]) for t in found)
    print("  trades that disagree with the raw prices:", bad)
    show("QQQ", older, 5)


if __name__ == "__main__":
    main()
