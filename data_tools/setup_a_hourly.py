"""Setup A on the 1-hour chart: a research test. Nothing in the bot or the demo uses this file.

Rules approved by Jason on 29 December 2026, BEFORE any result was seen. Only the number of patterns had
been counted (about 40). The line, entry, stop, target and "first two patterns" are those of setup_a_test.py.

What changes: the trend is the 4-hour IMBALANCE and the daily trend; entries at any hour; trades may stay
open overnight but close before the weekend; 7% a year holding cost (an estimate); no trade if the stop is
nearer than half an average 1-hour candle.
Our coding choices: stops and targets are followed on 5-minute bars; each fill pays half the spread (the
larger of the average and the one at entry) plus a tick; size is assumed to fit the 0.5% risk limit.

"Worth watching" = a profit after costs, and still a profit without the best 2 trades. It cannot count as
proven, because there are fewer than 100 trades.
"""
import argparse
import copy
import zipfile
from bisect import bisect_left
from collections import Counter, defaultdict
from datetime import timedelta
from statistics import fmean

from bot.config import SafetyError, load_config
from bot.futures_broker import FuturesBroker, Position
from bot.futures_data import FuturesData, Label
from bot.market import Market
from bot.market_data import Bar
from bot.sessions import trade_date
from bot.setups import _View
from data_tools import setup_a_test as five
from data_tools.oanda_backtest import NAME, read, settings

HOUR, WEEKEND = timedelta(hours=1), timedelta(hours=24)
HOLDING, MIN_STOP_ATR, LONGEST_WAIT = 0.07, 0.5, timedelta(minutes=75)


def hourly(bars):
    hours = defaultdict(list)
    for b in bars:
        hours[b.time.replace(minute=0)].append(b)
    return [Bar(t, x[0].open, max(b.high for b in x), min(b.low for b in x), x[-1].close, sum(b.volume for b in x))
            for t, x in sorted(hours.items())]


def hour_market(bars, config):
    m = Market(FuturesData(Label(NAME, "OANDA", "CFD", 60, "OANDA practice, mid prices", 0), hourly(bars)), config)
    m.m15, m.count15 = m._higher(240)            # the regime now reads 4-hour closes
    m.h1, m.count1h = m._higher(1440)            # and the trend reads daily closes
    m.days = [m.days[0]] * len(m.days)           # a pattern may span several days
    return m


def trade(market, bars, spreads, minimum=2.0):
    config, times, average = market.config, [b.time for b in bars], fmean(spreads.values())
    skipped, trades, free, per_day = Counter(), [], None, Counter()
    for p, number in five.signals(market):
        now, sign = market.close_time(p.index), 1 if p.side == "long" else -1
        k = bisect_left(times, now)
        if number > five.PER_TREND:
            skipped["third or later pattern in the trend"] += 1
            continue
        if k >= len(bars) or bars[k].time - now > LONGEST_WAIT or _last_of_week(bars, k):
            skipped["market closing"] += 1
            continue
        day = trade_date(bars[k].time)
        if free and bars[k].time < free:
            skipped["another trade was open"] += 1
            continue
        if per_day[day] >= config["risk"]["max_trades_per_day"]:
            skipped["daily limit"] += 1
            continue
        costs = copy.deepcopy(config)
        tick = costs["instruments"][NAME]["tick"]
        ticks = max(average, spreads[bars[k - 1].time]) / 2 / tick + 1
        costs["execution"].update(slippage_ticks=ticks, target_trade_through_ticks=ticks)
        broker = FuturesBroker(costs, NAME, config["account"]["starting_cash"])
        entry = broker.entry_price(p.side, bars[k].open)
        distance = (entry - p.stop) * sign
        if distance < MIN_STOP_ATR * market.atr[p.index]:
            skipped["stop too near or already passed"] += 1
            continue
        risk = broker.risk_per_contract(entry, p.stop)
        ratio = (p.target - entry) * sign * broker.point_value / risk
        if ratio < minimum:
            skipped["target too close"] += 1
            continue
        broker.open(Position("study", p.side, 1, bars[k].time, entry, p.stop, p.target, risk))
        result = _follow(market, bars, broker, p, k)
        held = (result["exit_time"] - bars[k].time) / timedelta(days=365)
        holding = HOLDING * held * entry * broker.point_value / risk
        result["r"] -= holding
        free = result["exit_time"] + timedelta(minutes=5)
        per_day[day] += 1
        trades.append({**result, "day": day, "side": p.side, "ratio": ratio, "number": number, "entry": entry,
                       "stop": p.stop, "target": p.target, "entry_time": bars[k].time, "holding": holding})
    return trades, dict(skipped)


def _last_of_week(bars, k):
    return k + 1 < len(bars) and bars[k + 1].time - bars[k].time > WEEKEND


def _follow(market, bars, broker, p, k):
    view, hour, leave = _View(market, p.side), p.index + 1, False
    for j in range(k, len(bars)):
        bar = bars[j]
        while hour < len(market.bars) and market.close_time(hour) <= bar.time:
            leave = leave or p.broken(view, hour)
            hour += 1
        if leave or _last_of_week(bars, j):
            return broker.close(bar.open, bar.time, "closed beyond the line" if leave else "before the weekend")
        result = broker.process(bar)
        if result:
            return result
    return broker.close(bars[-1].close, bars[-1].time, "end of data")


def worth_watching(trades):
    r = sorted(t["r"] for t in trades)
    return len(r) > 2 and sum(r) > 0 and sum(r[:-2]) > 0


def main(argv=None):
    parser = argparse.ArgumentParser(description="Setup A on the 1-hour chart")
    parser.add_argument("--data", required=True, help="the zip made by get_oanda_prices.sh")
    args = parser.parse_args(argv)
    try:
        bars, spreads = read(args.data)
        market = hour_market(bars, settings(load_config(), fmean(spreads.values())))
    except (SafetyError, ValueError, KeyError, TypeError, OSError, zipfile.BadZipFile) as e:
        parser.exit(2, f"STOPPED: {e}\n")
    trades, skipped = trade(market, bars, spreads)
    s = five.summary(trades)
    r = sorted((t["r"] for t in trades), reverse=True)
    print("OANDA CFD, not futures. MACRO and BOOKMAP not tested. After spread, slippage and holding cost.")
    print("WORTH WATCHING, not proven" if worth_watching(trades) else "DROP")
    print(s, "\nwithout best 2:", round(sum(r[2:]), 2), " best:", [round(x, 1) for x in r[:5]])
    print("skipped:", skipped, " average spread:", round(fmean(spreads.values()), 2))
    for t in trades:
        print(f"{t['entry_time']:%Y-%m-%d %H:%M} {t['side']:5} {t['entry']:.1f} stop {t['stop']} target {t['target']} "
              f"{t['exit_reason']} {t['exit_time']:%m-%d %H:%M} {t['exit']:.1f} {t['r']:+.2f}R (holding {t['holding']:.2f})")


if __name__ == "__main__":
    main()
