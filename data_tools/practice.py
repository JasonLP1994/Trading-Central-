"""Make a private practice page from saved OANDA prices. It has no broker connection and places no orders.

    python3 -m data_tools.practice --data data/YOUR-FILE.zip

Judge a setup: every Setup C and Setup B trade from the backtests, in a fixed random order. The chart stops
at the signal and the result is the one the backtest recorded.
Draw Little RZY: 1-hour charts stopped after a strong move and a part-way bounce, chosen only from prices
before the stop. Jason draws the line. Nothing says whether a real pattern is there.

The page holds real prices, so it stays in data/, which is kept off GitHub.
"""
import argparse
import json
import random
import zipfile
from bisect import bisect_right
from datetime import timedelta
from statistics import fmean

from backtesting import futures
from bot.config import ROOT, SafetyError, load_config
from bot.futures_data import FuturesData, Label
from bot.market import Market
from bot.market_data import Bar
from bot.sessions import UK, trade_date
from data_tools import setup_c_test
from data_tools.oanda_backtest import NAME, new_york_spread, read, settings

TEMPLATE, OUTPUT = ROOT / "data_tools" / "practice.html", ROOT / "data" / "practice.html"
PAST, AFTER, HOURS, DAYS = 130, 6, 130, 80      # candles shown before the stop, after an exit, and as background
FUTURE_HOURS, DRAWINGS = 60, 200
HOUR = timedelta(hours=1)


def group(bars, key):
    found = []
    for b in bars:
        k = key(b)
        if found and found[-1][0] == k:
            old = found[-1][1]
            found[-1][1] = Bar(old.time, old.open, max(old.high, b.high), min(old.low, b.low), b.close, old.volume + b.volume)
        else:
            found.append([k, b])
    return [b for _, b in found]


def by_hour(bars):
    return group(bars, lambda b: b.time.replace(minute=0))


def by_day(bars):
    return group(bars, lambda b: trade_date(b.time))


class Charts:
    """Charts that end at a moment. Background charts are built only from 5-minute bars before it."""
    def __init__(self, bars):
        self.bars, self.times = bars, [b.time for b in bars]
        self.hours, self.days = by_hour(bars), by_day(bars)
        self.hour_times, self.day_times = [b.time for b in self.hours], [b.time for b in self.days]

    def background(self, last, whole, times, make, count):
        """The finished candles before the current one, then the current one as far as bar `last`."""
        n = bisect_right(times, self.bars[last].time) - 1
        first = bisect_right(self.times, times[n]) - 1
        return whole[max(0, n - count + 1):n] + make(self.bars[first:last + 1])

    def hourly(self, last):
        return self.background(last, self.hours, self.hour_times, by_hour, HOURS)

    def daily(self, last):
        return self.background(last, self.days, self.day_times, by_day, DAYS)


def pack(bars, base):
    return [round((p - base) * 10) for b in bars for p in (b.open, b.high, b.low, b.close)]


def clock(bars):
    return [f"{b.time.astimezone(UK):%H:%M}" for b in bars]


def setup_round(charts, market, t, name, side):
    entry_at = bisect_right(charts.times, t["entry_time"]) - 1
    exit_at = bisect_right(charts.times, t["exit_time"]) - 1
    if charts.times[entry_at] != t["entry_time"]:
        raise SafetyError("a trade does not start on a price bar")
    last, base = entry_at - 1, charts.bars[entry_at - 1].close
    shown = charts.bars[max(0, entry_at - PAST):exit_at + AFTER + 1]
    levels = market.levels(last) if name == "C" else {}
    return {"id": f"{name}{t['entry_time']:%Y%m%d%H%M}", "setup": name, "side": side, "r": round(t["r"], 3),
            "exit": t["exit_reason"], "date": f"{t['entry_time'].astimezone(UK):%A %d %B %Y, %H:%M} UK",
            "seen": min(entry_at, PAST), "end": min(entry_at, PAST) + exit_at - entry_at,
            "main": pack(shown, base), "clock": clock(shown),
            "hour": pack(charts.hourly(last), base), "day": pack(charts.daily(last), base),
            **{k: round(t[k] - base, 2) for k in ("entry", "stop", "target")},
            "range": [round(levels[f"opening range {k}"][0] - base, 2) for k in ("high", "low")] if levels else None}


def moments(hours):
    """Hours at which a strong move has been followed by a part-way bounce. Uses only earlier candles."""
    found, blocked = [], -1
    for i in range(HOURS, len(hours) - FUTURE_HOURS):
        if i <= blocked:
            continue
        size = fmean(b.high - b.low for b in hours[i - 13:i + 1])
        for sign in (1, -1):
            high = lambda b: b.high if sign == 1 else -b.low
            low = lambda b: b.low if sign == 1 else -b.high
            top = max(range(i - 30, i + 1), key=lambda j: high(hours[j]))
            start = min(low(b) for b in hours[top - 30:top + 1])
            move, back = high(hours[top]) - start, high(hours[top]) - sign * hours[i].close
            if 3 <= i - top <= 15 and move >= 4 * size and 0.25 <= back / move <= 0.65:
                found.append(i)
                blocked = i + 24
                break
    return found


def drawing_round(charts, i):
    hours = charts.hours
    base, shown = hours[i].close, hours[i - HOURS + 1:i + FUTURE_HOURS + 1]
    last = bisect_right(charts.times, hours[i].time + HOUR - timedelta(seconds=1)) - 1
    return {"id": f"D{hours[i].time:%Y%m%d%H%M}", "date": f"{hours[i].time.astimezone(UK):%A %d %B %Y, %H:%M} UK",
            "seen": HOURS, "main": pack(shown, base), "clock": clock(shown), "day": pack(charts.daily(last), base),
            "size": round(fmean(b.high - b.low for b in hours[i - 13:i + 1]), 2)}


def build(bars, spreads, config, drawings=DRAWINGS):
    rules = settings(config, new_york_spread(bars, spreads))
    data = FuturesData(Label(NAME, "OANDA", "CFD", 5, "OANDA practice, mid prices", 0), bars)
    market, charts = Market(data, rules), Charts(bars)
    rounds = [setup_round(charts, market, t, "C", t["side"]) for t in setup_c_test.trades(market)[0]]
    rules["setups"]["trend_pullback_proxy"]["enabled"] = False
    rounds += [setup_round(charts, market, t, "B", t["side"]) for t in futures.run(Market(data, rules))
               if t["status"] == "CLOSED"]
    draw = moments(charts.hours)
    order = random.Random(29122026)
    order.shuffle(rounds)
    order.shuffle(draw)
    return {"setups": rounds, "drawings": [drawing_round(charts, i) for i in draw[:drawings]],
            "cost": round(fmean(spreads[b.time] for b in bars) / 2 + 0.25, 2)}      # points for each market fill


def page(data):
    text = json.dumps(data, separators=(",", ":"), allow_nan=False).replace("<", "\\u003c")
    before, after = TEMPLATE.read_text(encoding="utf-8").split("/*DATA*/null")
    return before + text + after


def main(argv=None):
    parser = argparse.ArgumentParser(description="Make the private practice page")
    parser.add_argument("--data", required=True, help="the zip made by get_oanda_prices.sh")
    args = parser.parse_args(argv)
    try:
        data = build(*read(args.data), load_config())
    except (SafetyError, ValueError, KeyError, TypeError, OSError, zipfile.BadZipFile) as e:
        parser.exit(2, f"STOPPED: {e}\n")
    OUTPUT.write_text(page(data), encoding="utf-8")
    print(f"{len(data['setups'])} setups and {len(data['drawings'])} drawing charts. Open this file: {OUTPUT}")


if __name__ == "__main__":
    main()
