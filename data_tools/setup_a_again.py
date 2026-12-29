"""Setup A again, closer to Marci Silfrain's video. Research only: nothing in the bot or the demo uses this.

Jason asked for a second test on 29 December 2026. These rules and marks were saved BEFORE any result was seen.
The first version (setup_a_test.py) let the high come after both points of the line. In the video the high
sits between them: the line runs from the start of the move to the pullback itself.

Long shown; short is the mirror. SOURCE is the video. OURS is a choice we made.
1. Strong move: from the lowest low of the 30 candles before the high up to that high, at least 3 average
   candles (sizes OURS).
2. Pullback: a higher low, after the high, that reaches the middle Bollinger Band (SOURCE).
3. Line: from the first low to the pullback's low (SOURCE). No close beyond it (SOURCE).
4. Entry: the first close above the high of the pullback's lowest candle, within 10 candles, then the next
   open (trigger OURS). Not if that close is already outside the upper band (SOURCE).
5. Stop: a tenth of an average candle below the pullback's low (just beyond it is SOURCE, the size OURS).
   Also out at the next open after a close below the line (SOURCE).
6. Target: the high plus the height from the line to the high (SOURCE).
7. Target at least as far as the stop (SOURCE). Stop at least half an average candle away (OURS).
8. Only the first two patterns of a trend (SOURCE). The trend ends once price closes below the pullback's
   low of its latest pattern, because the pattern has then broken (SOURCE; the exact level is OURS).
9. One trade at a time in each market.

MAIN TEST, the one that counts: daily candles never used before. S&P 500 from 1962 and Nasdaq Composite from
1985, the first years with real daily highs and lows. Cost 0.05% of the price for each fill (an estimate).
To pass, all four: 100 trades, a profit after costs, a profit without the best 5 trades, and a profit in both
markets.
INFORMATION ONLY: Jason's OANDA prices, 1-hour and 5-minute, at any hour except the first 30 minutes of New
York (avoiding that open is SOURCE). These prices were used before, so they cannot pass anything.
Each is also shown with a 2:1 minimum, Jason's own rule.

CORRECTION, made after seeing one result: the first run (commit 28b36b0, which was committed after it ran)
ended a trend only when price fell below where its first pattern began. In a long rise that almost never
happens, so it took 156 shorts and 5 longs. That is a fault, not a finding. Only rule 8 changed, for that
reason, and the corrected version is run once.
"""
import argparse
import json
from collections import defaultdict
from datetime import datetime, timedelta
from statistics import fmean

from bot.market_data import Bar
from bot.sessions import trade_date, windows
from data_tools import setup_a_test as first_version
from data_tools.oanda_backtest import read

LEG, STRONG, WAIT, BUFFER, NEAREST, PER_TREND = 30, 3.0, 10, 0.1, 0.5, 2
DAILY_COST, HOLDING = 0.0005, 0.07        # a share of the price for each fill; OANDA holding cost for a year


def daily(path, first_year):
    result = json.load(open(path, encoding="utf-8"))["chart"]["result"][0]
    q, bars = result["indicators"]["quote"][0], []
    for t, *p in zip(result["timestamp"], *(q[k] for k in ("open", "high", "low", "close"))):
        day = datetime(1970, 1, 1) + timedelta(seconds=t)
        if day.year < first_year:
            continue
        if None in p or not 0 < p[2] <= min(p[0], p[3]) <= max(p[0], p[3]) <= p[1] or bars and day <= bars[-1].time:
            raise ValueError(f"{path}: bad price on {day:%Y-%m-%d}")
        bars.append(Bar(day, *p, 0))
    return bars


def hourly(bars):
    hours = defaultdict(list)
    for b in bars:
        hours[b.time.replace(minute=0)].append(b)
    return [Bar(t, x[0].open, max(b.high for b in x), min(b.low for b in x), x[-1].close, 0) for t, x in sorted(hours.items())]


class Side:
    """The bars as one side sees them: a short is a long on an upside-down chart."""
    def __init__(self, bars, sign):
        self.sign = sign
        self.open, self.close = [sign * b.open for b in bars], [sign * b.close for b in bars]
        self.high = [b.high if sign == 1 else -b.low for b in bars]
        self.low = [b.low if sign == 1 else -b.high for b in bars]
        self.atr, self.middle, self.upper = [None] * len(bars), [None] * len(bars), [None] * len(bars)
        for i in range(20, len(bars)):
            closes = self.close[i - 19:i + 1]
            self.atr[i] = sum(self.high[j] - self.low[j] for j in range(i - 13, i + 1)) / 14
            self.middle[i] = middle = sum(closes) / 20
            self.upper[i] = middle + 2 * (sum((c - middle) ** 2 for c in closes) / 20) ** 0.5


def pattern(v, i):
    """The pattern whose entry signal is the close of bar i, or None. Uses nothing after bar i."""
    if i < 2 * LEG + 20 or v.close[i] <= v.high[i - 1]:
        return None
    top = max(range(i - LEG, i + 1), key=lambda j: v.high[j])
    if top >= i - 1:
        return None
    a = min(range(top - LEG, top), key=lambda j: v.low[j])
    b = min(range(top + 1, i + 1), key=lambda j: v.low[j])
    if not 0 < i - b <= WAIT or v.low[b] <= v.low[a] or v.high[top] - v.low[a] < STRONG * v.atr[top]:
        return None
    if v.low[b] > v.middle[b] or v.close[i] <= v.high[b] or any(v.close[j] > v.high[b] for j in range(b + 1, i)):
        return None
    slope = (v.low[b] - v.low[a]) / (b - a)

    def line(j):
        return v.low[a] + slope * (j - a)
    if v.close[i] > v.upper[i] or any(v.close[j] < line(j) for j in range(a, i + 1)):
        return None
    return {"i": i, "a": a, "top": top, "b": b, "line": line, "stop": v.low[b] - BUFFER * v.atr[i],
            "target": 2 * v.high[top] - line(top), "atr": v.atr[i]}


def signals(v):
    found, tops, count, floor = [], set(), 0, None
    for i in range(len(v.close)):
        if count and v.close[i] < floor:
            count = 0
        p = pattern(v, i)
        if p and p["top"] not in tops:
            tops.add(p["top"])
            floor = v.low[p["b"]]
            count += 1
            found.append({**p, "number": count, "v": v})
    return found


def trades(bars, cost, minimum=1.0, holding=0.0, allowed=lambda t: True):
    """cost(price) is the points paid at each market fill."""
    both = sorted((p for s in (1, -1) for p in signals(Side(bars, s))), key=lambda p: p["i"])
    result, free = [], 0
    for p in both:
        v, n = p["v"], p["i"] + 1
        if p["number"] > PER_TREND or n < free or n >= len(bars) or not allowed(bars[n].time):
            continue
        entry = v.open[n] + cost(abs(v.open[n]))
        risk = entry - p["stop"]
        if risk < NEAREST * p["atr"] or p["target"] - entry < minimum * risk:
            continue
        price, j, why = _follow(v, p, n, cost)
        years = (bars[j].time - bars[n].time).total_seconds() / (365 * 86400)
        result.append({"r": (price - entry - holding * years * abs(entry)) / risk, "day": bars[n].time.date(),
                       "side": "long" if v.sign == 1 else "short", "exit_reason": why, "n": n, "j": j,
                       "entry": entry, "stop": p["stop"], "target": p["target"], "sign": v.sign})
        free = j + 1
    return result


def _follow(v, p, n, cost):
    """If one candle touches both the stop and the target, the stop counts."""
    for j in range(n, len(v.close)):
        if j > n and v.close[j - 1] < p["line"](j - 1):
            return v.open[j] - cost(abs(v.open[j])), j, "closed beyond the line"
        if v.low[j] <= p["stop"]:
            price = min(p["stop"], v.open[j])
            return price - cost(abs(price)), j, "stop"
        if v.high[j] >= p["target"] + cost(abs(p["target"])):
            return p["target"], j, "target"
    return v.close[-1] - cost(abs(v.close[-1])), len(v.close) - 1, "end of data"


def marks(by_market):
    r = sorted(t["r"] for found in by_market.values() for t in found)
    return {"100 trades": len(r) >= 100, "profit after costs": sum(r) > 0, "profit without best 5": sum(r[:-5]) > 0,
            "profit in both markets": all(sum(t["r"] for t in found) > 0 for found in by_market.values())}


def replay(bars, found):
    """How many trades do not agree with the raw candles."""
    bad = 0
    for t in found:
        s = t["sign"]
        worst = [s * (b.low if s == 1 else b.high) for b in bars[t["n"]:t["j"] + 1]]
        best = [s * (b.high if s == 1 else b.low) for b in bars[t["n"]:t["j"] + 1]]
        bad += any(x <= t["stop"] for x in worst[:-1]) or (t["exit_reason"] == "stop") != (worst[-1] <= t["stop"]) and \
            t["exit_reason"] != "closed beyond the line" or t["exit_reason"] == "target" and best[-1] < t["target"]
    return bad


def show(name, found):
    s = first_version.summary(found)
    if not found:
        return print(f"{name}: no trades")
    print(f"{name}: {s['trades']} trades, {s['winners']} winners, {s['total']:+.1f}R, average {s['average']:+.3f}R "
          f"(95% range {s['low']:+.2f} to {s['high']:+.2f}), without best 5 {s['without best 5']:+.1f}R, "
          f"best trade {max(t['r'] for t in found):+.1f}R")
    for label, key in (("side", lambda t: t["side"]), ("exit", lambda t: t["exit_reason"]),
                       ("years", lambda t: t["day"].year if t["day"].year > 2023 and "OANDA" in name else f"{t['day'].year // 10 * 10}s")):
        parts = defaultdict(list)
        for t in found:
            parts[key(t)].append(t["r"])
        print(f"  by {label}: " + ", ".join(f"{k}: {len(x)} trades {sum(x):+.1f}R" for k, x in sorted(parts.items())))


def quiet_hours(time):
    start = windows(trade_date(time))["new_york"][0]
    return not start <= time < start + timedelta(minutes=30)


def main(argv=None):
    parser = argparse.ArgumentParser(description="Setup A again, closer to the video")
    parser.add_argument("--sp500")
    parser.add_argument("--nasdaq")
    parser.add_argument("--oanda", help="the zip made by get_oanda_prices.sh")
    parser.add_argument("--candles", choices=["hour", "5min"], default="hour")
    args = parser.parse_args(argv)
    if args.oanda:
        bars, spreads = read(args.oanda)
        points = fmean(spreads.values()) / 2 + 0.25
        bars = hourly(bars) if args.candles == "hour" else bars
        for least in (1.0, 2.0):
            found = trades(bars, lambda price: points, least, HOLDING, quiet_hours)
            show(f"OANDA {args.candles}, {least:g}:1 minimum (information only)", found)
            print("  trades that disagree with the raw prices:", replay(bars, found))
        return
    markets = {"S&P 500": daily(args.sp500, 1962), "Nasdaq": daily(args.nasdaq, 1985)}
    for least in (1.0, 2.0):
        by_market = {k: trades(b, lambda price: DAILY_COST * price, least) for k, b in markets.items()}
        if least == 1:
            result = marks(by_market)
            print("PASS" if all(result.values()) else "FAIL", result)
        show(f"Daily, both markets, {least:g}:1 minimum", [t for f in by_market.values() for t in f])
        for k, found in by_market.items():
            show(k, found)
            print("  trades that disagree with the raw prices:", replay(markets[k], found))


if __name__ == "__main__":
    main()
