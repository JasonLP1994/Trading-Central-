"""RSI(2) mean reversion on daily S&P 500 candles, the candidate for Setup C: research only. The bot does not use this file.

From a transcript Jason sent on 29 December 2026. Everything here was written BEFORE any result was seen.
As described there (it says itself that the timing and "one at a time" are assumptions):
1. After a daily close with RSI(2) below 30 and no open trade, buy at the next day's open. Only buys, one at a time.
2. After a daily close with RSI(2) above 70, sell at the next day's open. No stop.
It claims 283 trades, 74.91% winners, profit factor 1.84 on the S&P 500 E-mini from 2004 to 2017.

Added for the demo account, which needs a stop to size a trade:
3. Stop: 3 average days (ATR 14) below the entry. That distance is 1R in every version, also where no stop is used.
   A gap below the stop fills at the open. A stopped trade can be followed by a new one after the next close below 30.
Prices: SPY, the S&P 500 fund (Yahoo, daily, real 9:30 opens, dividends added to a long trade). The E-mini file of the same
source has missing days and contract changes, so it is only a second check, and QQQ (Nasdaq-100) is a second market.
Costs: 0.01% at each fill, and for every night held the 3-month US bill rate plus 2.5% a year. The 2.5% is an ASSUMPTION
about OANDA's charge. Without that charge is printed too, as futures and the claim do not have it.

Questions, in order:
- The claim: rules 1 and 2 on 2004 to 2017, without the nightly charge.
- MAIN (rules 1 to 3) must pass on 2004 to 2017 AND on 2018 to 2026, years after the published test: at least 100 trades,
  profit after costs, profit without the best 5, profit in more than half the years, and more per day held than just
  holding the market on an average day (otherwise it is only the market going up).
- 23 other versions: stop at 3 or 2 average days or none; every day or only above the 200-day average; buy below 30 or 10;
  sell above 70 or on a close above the 5-day average. The one with the largest total without its best 5 on 2004 to 2017,
  among those with a stop that pass there, must then pass on 2018 to 2026.
2 periods, 5 marks. The unused 1994 to 2003 is printed as information.
"""
import json
from collections import defaultdict
from datetime import datetime, timezone
from itertools import product
from pathlib import Path
from statistics import fmean

from bot.config import ROOT, SafetyError
from bot.market_data import Bar
from bot.sessions import trade_date
from data_tools.older_test import marks

FOLDER, FILL, MARKUP = ROOT / "data" / "daily", 0.0001, 0.025
VERSIONS = list(product((3, 2, None), ("all", "above 200"), (30, 10), ("70", "5 days")))
MAIN, AS_TOLD = VERSIONS[0], (None, "all", 30, "70")
PERIODS = {"1994 to 2003": (1994, 2003), "2004 to 2017": (2004, 2017), "2018 to 2026": (2018, 2026)}


def read(name, folder=FOLDER, strict=True):
    """([Bar] with a date as time, {date: dividend}). Days without prices are left out, never filled. Impossible prices stop
    the test; strict=False leaves those days out too (only for the futures files, which are a second check)."""
    data = json.loads((Path(folder) / f"{name}.json").read_text())["chart"]["result"][0]
    when = lambda t: trade_date(datetime.fromtimestamp(t, timezone.utc))
    q, bars = data["indicators"]["quote"][0], {}
    for t, o, h, l, c in zip(data["timestamp"], q["open"], q["high"], q["low"], q["close"]):
        if None in (o, h, l, c):
            continue
        if not 0 < l - 1e-6 <= min(o, c) <= max(o, c) <= h + 1e-6:
            if strict:
                raise SafetyError(f"{name} {when(t)}: impossible price")
            continue
        bars[when(t)] = Bar(when(t), o, h, l, c, 0)
    paid = {when(int(t)): d["amount"] for t, d in data.get("events", {}).get("dividends", {}).items()}
    return [bars[d] for d in sorted(bars)], paid


def bill_rates(folder=FOLDER):
    """{date: yearly 3-month US bill rate}, from the closes. It was slightly below zero for a few days in 2020."""
    data = json.loads((Path(folder) / "IRX.json").read_text())["chart"]["result"][0]
    closes = data["indicators"]["quote"][0]["close"]
    return {trade_date(datetime.fromtimestamp(t, timezone.utc)): c / 100 for t, c in zip(data["timestamp"], closes) if c is not None}


def rsi(closes, n=2):
    """Wilder's RSI, None until it is known."""
    out, up, down = [None] * len(closes), 0.0, 0.0
    for i in range(1, len(closes)):
        gain, loss = max(0, closes[i] - closes[i - 1]), max(0, closes[i - 1] - closes[i])
        if i <= n:
            up, down = up + gain / n, down + loss / n
        else:
            up, down = (up * (n - 1) + gain) / n, (down * (n - 1) + loss) / n
        if i >= n:
            out[i] = 50.0 if up + down == 0 else 100 * up / (up + down)
    return out


def average(values, n):
    return [None if i + 1 < n else fmean(values[i + 1 - n:i + 1]) for i in range(len(values))]


def run(bars, paid, rates, version, nightly=True):
    """[{day in, day out, r, pct, held (nights), reason}]. rates: {date: yearly rate}; the last known one counts."""
    stop_at, days, below, way_out = version
    closes = [b.close for b in bars]
    strength, long, five = rsi(closes), average(closes, 200), average(closes, 5)
    ranges = [max(b.high, p.close) - min(b.low, p.close) for p, b in zip(bars, bars[1:])]
    atr = [None] + average(ranges, 14)
    known, rate, trades, t = sorted(rates), 0.0, [], None
    k = 0
    for i in range(1, len(bars)):
        b = bars[i]
        if t:
            nights = (b.time - bars[i - 1].time).days
            while k < len(known) and known[k] < b.time:
                rate, k = rates[known[k]], k + 1
            t["cost"] += bars[i - 1].close * (rate + MARKUP) / 365 * nights if nightly else 0
            t["cost"] -= paid.get(b.time, 0)
            t["held"] += 1
        out = None
        if t and t["sell"]:
            out, why = b.open, "signal"
        elif t and t["stop"] and b.low <= t["stop"]:
            out, why = min(b.open, t["stop"]), "stop"
        elif not t and atr[i - 1] and long[i - 1] and strength[i - 1] < below and (days == "all" or closes[i - 1] > long[i - 1]):
            t = {"in": b.time, "price": b.open * (1 + FILL), "size": 3 * atr[i - 1], "cost": 0.0, "held": 0, "sell": False,
                 "stop": b.open - stop_at * atr[i - 1] if stop_at else None}
            if t["stop"] and b.low <= t["stop"]:
                out, why = t["stop"], "stop"
        if out is not None:
            gain = out * (1 - FILL) - t["price"] - t["cost"]
            trades.append({**t, "out": b.time, "r": gain / t["size"], "pct": gain / t["price"] * 100, "reason": why})
            t = None
        if t:
            t["sell"] = strength[i] > 70 if way_out == "70" else closes[i] > five[i]
    return trades


def summary(trades, bars, period):
    first, last = PERIODS[period]
    mine = [t for t in trades if first <= t["in"].year <= last]
    years, r = defaultdict(float), sorted(t["r"] for t in mine)
    for t in mine:
        years[t["in"].year] += t["r"]
    total = peak = drop = 0
    for t in mine:
        total += t["r"]
        peak = max(peak, total)
        drop = max(drop, peak - total)
    inside = [i for i in range(1, len(bars)) if first <= bars[i].time.year <= last]
    lost = -sum(t["pct"] for t in mine if t["pct"] < 0)
    nights = sum(t["held"] for t in mine)
    return {"trades": len(r), "winners": sum(x > 0 for x in r), "total": sum(r), "without best 5": sum(r[:-5]), "drop": drop,
            "years": dict(years), "factor": sum(t["pct"] for t in mine if t["pct"] > 0) / lost if lost else float("inf"),
            "worst": min(r, default=0), "pct": sum(t["pct"] for t in mine), "held": nights / max(1, len(mine)),
            "per day": sum(t["pct"] for t in mine) / max(1, nights),
            "market per day": fmean((bars[i].close / bars[i - 1].close - 1) * 100 for i in inside) if inside else 0,
            "time in": nights / max(1, len(inside))}


def passes(s):
    return {**marks(s), "better than holding": s["per day"] > s["market per day"]}


def line(s):
    return (f"{s['trades']:4} trades {s['winners'] / max(1, s['trades']):4.0%} {s['total']:+6.1f}R no best 5 {s['without best 5']:+6.1f}R "
            f"drop {s['drop']:4.1f} worst {s['worst']:+.1f}R factor {s['factor']:.2f} | {s['pct']:+6.1f}% held {s['held']:.1f} days, "
            f"{s['per day']:+.3f}% a day, market {s['market per day']:+.3f}%")


def main():
    rates = bill_rates()
    bars, paid = read("SPY")
    print(f"SPY, {len(bars)} days, {bars[0].time} to {bars[-1].time}")
    told = summary(run(bars, paid, rates, AS_TOLD, False), bars, "2004 to 2017")
    print(f"THE CLAIM: 283 trades, 74.9%, factor 1.84. HERE: {told['trades']} trades, {told['winners'] / told['trades']:.1%}, factor {told['factor']:.2f}")
    table = {v: {p: summary(run(bars, paid, rates, v), bars, p) for p in PERIODS} for v in VERSIONS}
    ready = [v for v in VERSIONS if v[0] and all(passes(table[v]["2004 to 2017"]).values())]
    pick = max(ready, key=lambda v: table[v]["2004 to 2017"]["without best 5"]) if ready else None
    for name, v in (("MAIN", MAIN), ("CHOSEN", pick)):
        for p in PERIODS if v else ():
            s = table[v][p]
            ok = passes(s)
            print(f"{name} {v} {p}: {'PASS' if all(ok.values()) else 'FAIL ' + ', '.join(k for k, x in ok.items() if not x)}\n   {line(s)}\n   "
                  + str({y: round(x, 1) for y, x in s["years"].items()}))
    print("\nAll versions, 2004 to 2017, then 2018 to 2026")
    for v in VERSIONS:
        print(f"{str(v):36}", *(f"{s['trades']:4} {s['winners'] / max(1, s['trades']):4.0%} {s['total']:+6.1f}R ({s['without best 5']:+6.1f}) drop {s['drop']:4.1f} {s['per day']:+.3f}%/day |"
              for s in (table[v]["2004 to 2017"], table[v]["2018 to 2026"])), "<- MAIN" if v == MAIN else "<- CHOSEN" if v == pick else "")
    print("\nInformation")
    for name in ("SPY", "ESF", "QQQ", "NQF"):
        b, d = read(name) if name[-1] != "F" else (read(name, strict=False)[0], {})
        for v in dict.fromkeys(x for x in (AS_TOLD, MAIN, pick) if x):
            for p in ("2004 to 2017", "2018 to 2026"):
                print(f"{name} without nightly charge {str(v):32} {p}: {line(summary(run(b, d, rates, v, False), b, p))}")


if __name__ == "__main__":
    main()
