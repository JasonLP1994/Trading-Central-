"""Setup C, the opening range breakout: a research test. Nothing in the bot or the demo uses this file.

Rules approved by Jason on 29 December 2026, BEFORE any result was seen. Long shown; short is the mirror.
1. Range: the high and low of the first 15 minutes of New York.
2. The 1-hour trend points up.
3. A 5-minute candle closes above the range high, and the candle before it had not.
4. Entry at the next candle's open.
5. No entry later than 2 hours after the range is set.
6. Stop 4 ticks below the range low.
7. Target: twice the risk, costs included.
8. The stop is at least one average 5-minute candle away.
9. One trade a day: the first valid breakout.
10. Out before New York closes, by the bot's usual rule.

To pass, all four: 100 trades, a profit after costs, a profit without the best 5 trades, and a profit in at
least 2 of the 3 years. Run once, with no other versions. Size is assumed to fit the 0.5% risk limit.
"""
import argparse
import zipfile
from collections import Counter, defaultdict
from datetime import timedelta

from bot.checklist import entry_window
from bot.config import SafetyError, load_config
from bot.futures_broker import FuturesBroker, Position
from bot.futures_data import FuturesData, Label
from bot.market import Market
from bot.sessions import is_trading_day
from data_tools.oanda_backtest import NAME, new_york_spread, read, settings
from data_tools.setup_a_test import summary

LATEST, REWARD, STOP_TICKS = timedelta(hours=2), 2.0, 4


def trades(market):
    config, bars, found, skipped = market.config, market.bars, [], Counter()
    days = defaultdict(list)
    for i, day in enumerate(market.days):
        if is_trading_day(day) and bars[i].time >= market.windows[day]["new_york"][0]:
            days[day].append(i)
    for day, index in days.items():
        reason, result = _day(market, config, day, index)
        if result:
            found.append(result)
        else:
            skipped[reason] += 1
    return found, dict(skipped)


def _day(market, config, day, index):
    bars, reason = market.bars, "no breakout with the trend"
    set_at, end = entry_window(market, index[0])
    for i in index:
        now = market.close_time(i)
        if now <= set_at:
            continue
        if not market.complete[i]:
            return "price data has a gap", None
        if now > min(set_at + LATEST, end) or i + 1 >= len(bars) or bars[i + 1].time != now:
            break
        levels, trend = market.levels(i), market.trend_1h(i)
        if not trend or market.atr[i] is None:
            continue
        high, low = levels["opening range high"][0], levels["opening range low"][0]
        close, before = bars[i].close, bars[i - 1].close
        if not ((close > high >= before) if trend == 1 else (close < low <= before)):
            continue
        broker = FuturesBroker(config, market.label.instrument, config["account"]["starting_cash"])
        side = "long" if trend == 1 else "short"
        stop = (low if trend == 1 else high) - trend * STOP_TICKS * broker.tick
        entry = broker.entry_price(side, bars[i + 1].open)
        if (entry - stop) * trend < market.atr[i]:
            reason = "stop too near"
            continue
        risk = broker.risk_per_contract(entry, stop)
        target = round((entry + trend * REWARD * risk / broker.point_value) / broker.tick) * broker.tick
        broker.open(Position("study", side, 1, now, entry, stop, target, risk))
        return None, {**_follow(market, broker, i + 1, day), "day": day, "side": side, "entry": entry, "stop": stop,
                      "target": target, "entry_time": now}
    return reason, None


def _follow(market, broker, start, day):
    limit = market.windows[day]["new_york"][1] - timedelta(
        minutes=market.config["session"]["flatten_minutes_before_close"])
    for bar in market.bars[start:]:
        if bar.time >= limit:
            return broker.close(bar.open, bar.time, "end of session")
        result = broker.process(bar)
        if result:
            return result
    return broker.close(market.bars[-1].close, market.close_time(len(market.bars) - 1), "end of data")


def marks(found):
    years = defaultdict(float)
    for t in found:
        years[t["day"].year] += t["r"]
    r = sorted(t["r"] for t in found)
    return {"100 trades": len(r) >= 100, "profit after costs": sum(r) > 0,
            "profit without best 5": sum(r[:-5]) > 0, "profit in 2 of 3 years": sum(v > 0 for v in years.values()) >= 2}


def main(argv=None):
    parser = argparse.ArgumentParser(description="Setup C research test")
    parser.add_argument("--data", required=True, help="the zip made by get_oanda_prices.sh")
    args = parser.parse_args(argv)
    try:
        bars, spreads = read(args.data)
        market = Market(FuturesData(Label(NAME, "OANDA", "CFD", 5, "OANDA practice, mid prices", 0), bars),
                        settings(load_config(), new_york_spread(bars, spreads)))
    except (SafetyError, ValueError, KeyError, TypeError, OSError, zipfile.BadZipFile) as e:
        parser.exit(2, f"STOPPED: {e}\n")
    found, skipped = trades(market)
    result = marks(found)
    print("OANDA CFD, not futures. MACRO, news and BOOKMAP not tested. After spread and slippage.")
    print("PASS" if all(result.values()) else "FAIL", result)
    print(summary(found))
    for label, key in (("year", lambda t: t["day"].year), ("side", lambda t: t["side"]), ("exit", lambda t: t["exit_reason"])):
        parts = defaultdict(list)
        for t in found:
            parts[key(t)].append(t["r"])
        print(f"by {label}: " + ", ".join(f"{k}: {len(v)} trades {sum(v):+.1f}R" for k, v in sorted(parts.items())))
    print("days without a trade:", skipped)
    index, bad = {b.time: i for i, b in enumerate(bars)}, 0
    for t in found:                              # replay each trade straight from the raw bars
        i, j, up = index[t["entry_time"]], index[t["exit_time"]], t["side"] == "long"
        safe = all((b.low > t["stop"]) if up else (b.high < t["stop"]) for b in bars[i:j])
        last = bars[j]
        hit = {"stop": last.low <= t["stop"] if up else last.high >= t["stop"],
               "target": last.high >= t["target"] if up else last.low <= t["target"]}.get(t["exit_reason"], True)
        bad += not (safe and hit)
    print(f"replayed from raw prices: {bad} mismatches in {len(found)}")
    run = worst = 0
    for t in found:
        run = run + 1 if t["r"] <= 0 else 0
        worst = max(worst, run)
    print("longest losing run:", worst)


if __name__ == "__main__":
    main()
