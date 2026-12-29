"""Setup A research test on OANDA prices. Nothing in the bot or the demo uses this file.

Rules approved by Jason on 29 December 2026, BEFORE any result was seen. Long shown; short is the mirror.
SOURCE is Marci Silfrain's Little RZY video and page, or Jason's playbook. OURS is a choice we made.

1. Trend: 15-minute IMBALANCE upwards and the 1-hour trend up (playbook; thresholds OURS).
2. Strong move: first low to the high is at least 3 average candle ranges (OURS).
3. Line: through the last two confirmed swing lows, the second higher, no close below it (two is OURS).
4. Pullback: after the high, price reaches the middle Bollinger Band or lower (SOURCE).
5. Entry: a close back above both the line and the middle band, then the next bar's open (trigger OURS).
6. Stop: 4 ticks below the pullback's low. Also out at the next open after a close below the line (SOURCE).
7. Target: the high plus the height from the line to the high, measured at the high's candle (SOURCE).
8. Only the first two patterns while the 1-hour trend keeps pointing the same way (SOURCE; "same trend" OURS).
9. Jason's limits: 2:1 minimum, New York entry window, one position, 3 trades a day, 0.5% risk.

Comparison fixed in advance: the same rules with a 1:1 minimum.
To pass, the 2:1 version needs 100 trades, a profit after costs, and a profit without its best 5 trades.
"""
import argparse
import random
import zipfile
from collections import defaultdict
from dataclasses import dataclass
from datetime import timedelta
from statistics import fmean

from bot.checklist import entry_window
from bot.config import SafetyError, load_config
from bot.futures_broker import FuturesBroker, Position
from bot.futures_data import FuturesData, Label
from bot.market import Market
from bot.sessions import is_trading_day
from bot.setups import _View
from data_tools.oanda_backtest import NAME, new_york_spread, read, settings

STRONG_ATR, MAX_AGE, STOP_TICKS, PER_TREND = 3.0, 60, 4, 2


@dataclass(frozen=True)
class Pattern:
    side: str
    index: int
    first: int
    second: int
    stop: float
    target: float
    line: tuple              # (index, price as seen by this side, slope per bar)

    def broken(self, view, i):
        start, price, slope = self.line
        return view.close(i) < price + slope * (i - start)


def pattern(market, i, side):
    """The pattern completed by the close of bar i, or None. Uses nothing after bar i."""
    v, tick = _View(market, side), market.config["instruments"][market.label.instrument]["tick"]
    swings = v.swing_lows(i, 2)
    if len(swings) < 2 or market.middle[i] is None:
        return None
    (a, first), (b, second) = swings
    if second <= first or i - a > MAX_AGE or market.days[a] != market.days[i]:
        return None
    slope = (second - first) / (b - a)

    def line(j):
        return first + slope * (j - a)

    def middle(j):
        return v.sign * market.middle[j]
    top = max(range(a, i + 1), key=v.high)
    if top == i or market.atr[top] is None or market.middle[a] is None:
        return None
    if v.high(top) - first < STRONG_ATR * market.atr[top]:
        return None
    if any(v.close(j) < line(j) for j in range(a, i)):
        return None
    after = range(top + 1, i + 1)
    if not any(v.low(j) <= middle(j) for j in after):
        return None
    level = max(line(i), middle(i))
    if not (v.close(i) > level and (v.low(i) <= level or v.close(i - 1) <= middle(i - 1))):
        return None
    low = min(v.low(j) for j in after)
    height = v.high(top) - line(top)
    return Pattern(side, i, a, b, round(v.sign * low / tick) * tick - v.sign * STOP_TICKS * tick,
                   round(v.sign * (v.high(top) + height) / tick) * tick, (a, first, slope))


def signals(market):
    """Every pattern in a trend with its number in that trend, at any time of day."""
    found, count, seen = [], {}, set()
    for i in range(len(market.bars)):
        hour = market.trend_1h(i)
        for side, sign in (("long", 1), ("short", -1)):
            if hour != sign:
                count[side] = 0
                continue
            p = pattern(market, i, side)
            if not p or market.regime(i) != ("IMBALANCE", sign) or (side, p.first, p.second) in seen:
                continue
            seen.add((side, p.first, p.second))
            count[side] = count.get(side, 0) + 1
            found.append((p, count[side]))
    return found


def trade(market, found, minimum):
    """(closed trades, why the others were skipped)."""
    config, skipped, trades = market.config, defaultdict(int), []
    broker = FuturesBroker(config, market.label.instrument, config["account"]["starting_cash"])
    budget = broker.cash * config["risk"]["risk_per_trade"]
    free, per_day = 0, defaultdict(int)
    for p, number in found:
        i, day = p.index, market.days[p.index]
        start, end = entry_window(market, i)
        now, sign = market.close_time(i), 1 if p.side == "long" else -1
        if not (is_trading_day(day) and market.complete[i] and start <= now < end):
            skipped["outside the New York entry window"] += 1
        elif number > PER_TREND:
            skipped["third or later pattern in the trend"] += 1
        elif i + 1 < free:
            skipped["another trade was open"] += 1
        elif per_day[day] >= config["risk"]["max_trades_per_day"]:
            skipped["daily limit"] += 1
        elif i + 1 >= len(market.bars) or market.bars[i + 1].time != now:
            skipped["missing next bar"] += 1
        else:
            entry = broker.entry_price(p.side, market.bars[i + 1].open)
            risk = broker.risk_per_contract(entry, p.stop)
            ratio = (p.target - entry) * sign * broker.point_value / risk
            if (entry - p.stop) * sign <= 0 or risk > budget:
                skipped["stop too far or already passed"] += 1
            elif ratio < minimum:
                skipped["target too close"] += 1
            else:
                broker.open(Position("study", p.side, 1, market.bars[i + 1].time, entry, p.stop, p.target, risk))
                free, result = _follow(market, broker, p)
                per_day[day] += 1
                trades.append({**result, "day": day, "side": p.side, "ratio": ratio, "number": number, "entry": entry,
                               "stop": p.stop, "target": p.target, "entry_time": market.bars[i + 1].time})
    return trades, dict(skipped)


def _follow(market, broker, p):
    """(first bar index at which a new trade may start, result)"""
    view, day = _View(market, p.side), market.days[p.index]
    limit = market.windows[day]["new_york"][1] - timedelta(
        minutes=market.config["session"]["flatten_minutes_before_close"])
    leave = False
    for j in range(p.index + 1, len(market.bars)):
        bar = market.bars[j]
        if leave or bar.time >= limit:
            return j, broker.close(bar.open, bar.time, "closed beyond the line" if leave else "end of session")
        result = broker.process(bar)
        if result:
            return j + 1, result
        leave = p.broken(view, j)
    return len(market.bars), broker.close(market.bars[-1].close, market.close_time(len(market.bars) - 1), "end of data")


def summary(trades):
    r = [t["r"] for t in trades]
    if not r:
        return {"trades": 0}
    pick, days = random.Random(1), defaultdict(list)
    for t in trades:
        days[t["day"]].append(t["r"])
    groups = list(days.values())
    means = sorted(fmean([x for g in pick.choices(groups, k=len(groups)) for x in g]) for _ in range(2000))
    return {"trades": len(r), "winners": sum(x > 0 for x in r), "average": fmean(r), "low": means[50],
            "high": means[1949], "total": sum(r), "without best 5": sum(sorted(r)[:-5])}


def passed(s):
    return s["trades"] >= 100 and s["average"] > 0 and s["without best 5"] > 0


def main(argv=None):
    parser = argparse.ArgumentParser(description="Setup A research test")
    parser.add_argument("--data", required=True, help="the zip made by get_oanda_prices.sh")
    args = parser.parse_args(argv)
    try:
        bars, spreads = read(args.data)
        market = Market(FuturesData(Label(NAME, "OANDA", "CFD", 5, "OANDA practice, mid prices", 0), bars),
                        settings(load_config(), new_york_spread(bars, spreads)))
    except (SafetyError, ValueError, KeyError, TypeError, OSError, zipfile.BadZipFile) as e:
        parser.exit(2, f"STOPPED: {e}\n")
    found = signals(market)
    print("OANDA CFD, not futures. MACRO and BOOKMAP not tested. After spread and slippage.")
    print(f"{len(found)} patterns, {market.days[0]} to {market.days[-1]}")
    for name, minimum in (("2:1 (the test that counts)", 2.0), ("1:1 (comparison)", 1.0)):
        trades, skipped = trade(market, found, minimum)
        s = summary(trades)
        print(f"\n{name}: {'PASS' if passed(s) else 'FAIL'}\n  " + ", ".join(
            f"{k} {v:.2f}" if isinstance(v, float) else f"{k} {v}" for k, v in s.items()))
        for label, key in (("year", lambda t: t["day"].year), ("side", lambda t: t["side"]),
                           ("exit", lambda t: t["exit_reason"]), ("pattern", lambda t: t["number"])):
            parts = defaultdict(list)
            for t in trades:
                parts[key(t)].append(t["r"])
            print(f"  by {label}: " + ", ".join(f"{k}: {len(v)} trades {sum(v):+.1f}R" for k, v in sorted(parts.items())))
        print("  skipped:", skipped)


if __name__ == "__main__":
    main()
