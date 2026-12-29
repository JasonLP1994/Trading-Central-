"""Intraday momentum out of the noise area: research only. Nothing in the bot or the demo uses this file.

Idea from Zarattini, Aziz and Barbon, "Beat the Market: An Effective Intraday Momentum Strategy for S&P500 ETF (SPY)",
Swiss Finance Institute paper 24-97. The paper itself could not be opened from here, so the rules come from published
summaries of it. Written on 29 December 2026, BEFORE any result was seen. Buys shown; sells are the mirror.
From the summaries:
1. For each time of day, the usual move is the average size of the move from New York's open to that time, over the last
   14 days. The noise area is the open plus and minus that usual move.
2. Look only on the hour and half-hour, from 10:00 to 15:30 New York time. A price above the area buys.
3. At each later look, close the trade if the price is below the top of the area or below the day's average price
   (the paper uses VWAP; our prices have no volume, so this is the plain average since the open).
4. Nothing is held overnight.
Chosen here:
5. The bot needs a fixed stop: the bottom of the area at the entry. It also sets the size of 1R.
6. At most 3 trades a day, out 5 minutes before New York closes. 5-minute candles, filled at the next open.
7. Costs at each market fill: half OANDA's average New York spread plus 0.25 points.
Prices: histdata.com, 2018 to 13 November 2026, only days with every New York candle, without 15 days in 2018.

MAIN has to pass the four marks twice: on 2018 to 2023, and on 2024 to 2026. 15 other versions: the area starts from the
open or yesterday's close, whichever is further out; hold until the end of the day instead of rule 3; the stop at the
middle of the area; one trade a day. One is chosen on 2018 to 2023 only, by the same rule as data_tools/doji_test.py, and
must then pass all four marks on 2024 to 2026.
"""
import argparse
import zipfile
from datetime import timedelta
from itertools import product
from statistics import fmean

from bot.config import SafetyError
from bot.sessions import windows
from data_tools.doji_test import split
from data_tools.minute_prices import FIVE, fives, read_minutes, whole_days
from data_tools.older_test import UNSURE, marks, use_older_calendar
from data_tools.oanda_backtest import new_york_spread, read
from data_tools.setup_a_test import summary

HALF, LOOKBACK = timedelta(minutes=30), 14
VERSIONS = list(product(("open", "open or close"), ("trail", "hold"), ("far side", "middle"), (3, 1)))
MAIN = VERSIONS[0]


def sessions_of(bars, days):
    """[(day, its New York candles)] in order."""
    index = {b.time: i for i, b in enumerate(bars)}
    out = []
    for day in sorted(days):
        opens, closes = windows(day)["new_york"]
        first = index[opens]
        out.append((day, bars[first:first + (closes - opens) // FIVE]))
    return out


def day_trades(candles, moves, before, version, cost):
    """The trades of one day: [{sign, entry candle, exit candle, stop, r}]. moves: {candle number: usual move}."""
    start, exit_rule, stop_rule, most = version
    opened, total, found, trade = candles[0].open, 0.0, [], None
    high = max(opened, before) if start == "open or close" else opened
    low = min(opened, before) if start == "open or close" else opened
    end = len(candles) - 1                                              # its open is 5 minutes before the close

    def close(price, i, market=True):
        found.append({**trade, "exit": i, "r": ((price - trade["price"]) * trade["sign"] - (cost if market else 0)) / trade["risk"]})

    for i, b in enumerate(candles):
        if trade and i == end:
            close(b.open, i)
            return found
        if trade and ((b.low <= trade["stop"]) if trade["sign"] == 1 else (b.high >= trade["stop"])):
            close(min(b.open, trade["stop"]) if trade["sign"] == 1 else max(b.open, trade["stop"]), i)
            trade = None
        total += (b.high + b.low + b.close) / 3
        if (i + 1) % 6 or i + 1 >= end or i not in moves:               # a look on the hour or half-hour
            continue
        top, bottom, mean = high * (1 + moves[i]), low * (1 - moves[i]), total / (i + 1)
        if trade and exit_rule == "trail":
            if (b.close < max(top, mean)) if trade["sign"] == 1 else (b.close > min(bottom, mean)):
                close(candles[i + 1].open, i + 1)
                trade = None
        way = 1 if b.close > top else -1 if b.close < bottom else 0
        if trade or not way or len(found) >= most or exit_rule == "trail" and (b.close - mean) * way < 0:
            continue
        price = candles[i + 1].open + way * cost
        stop = (bottom if way == 1 else top) if stop_rule == "far side" else (top + bottom) / 2
        risk = (price - stop) * way + cost
        if risk > 2 * cost:
            trade = {"sign": way, "entry": i + 1, "price": price, "stop": stop, "risk": risk}
    return found


def run(sessions, version, cost, keep=None):
    found, history = [], []
    for n, (day, candles) in enumerate(sessions):
        if len(history) >= LOOKBACK:
            recent = history[-LOOKBACK:]
            moves = {i: fmean(h[i] for h in recent if i in h) for i in range(5, len(candles), 6)
                     if sum(i in h for h in recent) > LOOKBACK / 2}
            for t in day_trades(candles, moves, sessions[n - 1][1][-1].close, version, cost):
                found.append((day, t["r"]))
                if keep is not None:
                    keep.append({**t, "day": day, "moves": moves})
        history.append({i: abs(b.close / candles[0].open - 1) for i, b in enumerate(candles)})
    return found


def main(argv=None):
    parser = argparse.ArgumentParser(description="Noise area research test")
    parser.add_argument("--data", required=True, help="the OANDA zip, for the spread")
    parser.add_argument("--minutes", nargs="+", default=["data/histdata-older", "data/histdata"], help="folders of histdata.com zips")
    args = parser.parse_args(argv)
    use_older_calendar()
    try:
        cost = new_york_spread(*read(args.data)) / 2 + 0.25
        bars = fives([b for folder in args.minutes for b in read_minutes(folder)])
        days = {d for d in whole_days(bars) if not any(a <= d <= z for a, z in UNSURE)}
        sessions = sessions_of(bars, days)
    except (SafetyError, ValueError, KeyError, TypeError, OSError, zipfile.BadZipFile) as e:
        parser.exit(2, f"STOPPED: {e}\n")
    results = {v: run(sessions, v, cost) for v in VERSIONS}
    halves = {v: split(found) for v, found in results.items()}
    print("histdata.com index CFD, not futures. MACRO, news and BOOKMAP not tested. After OANDA's spread and slippage.")
    for name, s in zip(("2018 to 2023", "2024 to 2026"), halves[MAIN]):
        ok = marks(s)
        print(f"MAIN {name}: {'PASS' if all(ok.values()) else 'FAIL'} {ok}")
        print("  worst drop", round(s["drop"], 1), {y: round(v, 1) for y, v in s["years"].items()})
    print(summary([{"r": r, "day": d} for d, r in results[MAIN]]))
    ready = [v for v in VERSIONS if all(marks(halves[v][0]).values())]
    pick = max(ready, key=lambda v: halves[v][0]["without best 5"]) if ready else None
    print(f"\n{len(ready)} of {len(VERSIONS)} versions qualified on 2018 to 2023.")
    if pick:
        late = halves[pick][1]
        print("CHOSEN", pick, "PASS" if all(marks(late).values()) else "FAIL", "on 2024 to 2026", marks(late))
        for s in halves[pick]:
            print("  worst drop", round(s["drop"], 1), {y: round(v, 1) for y, v in s["years"].items()})
    for v in VERSIONS:
        name = f"{v[0]}, {v[1]}, stop {v[2]}, {v[3]} a day"
        print(f"{name:42}" + " | ".join(f"{s['trades']:5} trades {s['winners'] / max(1, s['trades']):4.0%} {s['total']:+7.1f}R no best 5 {s['without best 5']:+7.1f}R drop {s['drop']:5.1f}"
              for s in halves[v]) + (" <- MAIN" if v == MAIN else "") + (" <- CHOSEN" if v == pick else ""))


if __name__ == "__main__":
    main()
