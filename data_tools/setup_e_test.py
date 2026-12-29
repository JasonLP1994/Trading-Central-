"""Setup E, opening range gap or retest: a research test. Nothing in the bot or the demo uses this file.

Logic from Jdub Trades' video, which Jason asked to try on 29 December 2026. Rules written BEFORE any result was
seen. The video enters on 1-minute candles. This version uses 5-minute candles for every step, because those are
the prices we have, so it tests the idea and not the exact method. Long shown; short is the mirror.
1. Range: the high and low of the first 15 minutes of New York.
2. Break: a 5-minute candle closes above the range high, and the candle before it had not.
3. Gap entry: the break candle, or the next one, has its low above the high of the candle two before it.
   Enter at the next open. Stop 4 ticks below the low of the middle candle.
4. No gap: wait for a retest. A later candle touches the range high, closes above it and closes higher than it
   opened. Enter at the next open. Stop 4 ticks below the lowest low since the break candle.
5. A close back at or below the range high cancels the break. A new break, either way, may follow.
6. No entry later than 2 hours after New York opens. 7. Target: twice the risk, costs included.
8. The stop is at least half an average 5-minute candle away. 9. One trade a day. 10. Out before New York closes.
No trend filter, as in the video. The video's third entry, the reversal, is left out: it is not exactly defined.

To pass, the same four marks as Setup C: 100 trades, a profit after costs, a profit without the best 5 trades, and
a profit in at least 2 of the 3 years. Run once, with no other versions. These prices were already used for Setup C,
which shares the first two steps, so a pass here would need new prices too.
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
from data_tools.setup_c_test import _follow, marks

LATEST, REWARD, STOP_TICKS, NEAREST = timedelta(hours=2), 2.0, 4, 0.5


def trades(market):
    bars, found, skipped, days = market.bars, [], Counter(), defaultdict(list)
    for i, day in enumerate(market.days):
        if is_trading_day(day) and bars[i].time >= market.windows[day]["new_york"][0]:
            days[day].append(i)
    for day, index in days.items():
        reason, result = _day(market, day, index)
        if result:
            found.append(result)
        else:
            skipped[reason] += 1
    return found, dict(skipped)


def _day(market, day, index):
    bars, reason, way, broke = market.bars, "no entry", 0, None
    set_at, end = entry_window(market, index[0])
    last = min(market.windows[day]["new_york"][0] + LATEST, end)
    for i in index:
        now = market.close_time(i)
        if now <= set_at:
            continue
        if not market.complete[i]:
            return "price data has a gap", None
        if now > last or i + 1 >= len(bars) or bars[i + 1].time != now:
            break
        levels, b = market.levels(i), bars[i]
        high, low = levels["opening range high"][0], levels["opening range low"][0]
        if way and (b.close - (high if way == 1 else low)) * way <= 0:
            way = 0                                                             # rule 5
        if not way:
            before = bars[i - 1].close
            way = 1 if b.close > high >= before else -1 if b.close < low <= before else 0
            broke = i
        if not way or market.atr[i] is None:
            continue
        line, gap = (high if way == 1 else low), False
        near = (lambda x: x.low) if way == 1 else (lambda x: x.high)            # the side facing the range
        far = (lambda x: x.high) if way == 1 else (lambda x: x.low)
        if i - broke <= 1:
            gap = (near(b) - far(bars[i - 2])) * way > 0
        if gap:
            kind, base = "gap", near(bars[i - 1])
        elif i > broke and (near(b) - line) * way <= 0 and (b.close - b.open) * way > 0:
            kind, base = "retest", (min if way == 1 else max)(near(x) for x in bars[broke + 1:i + 1])
        else:
            continue
        config = market.config
        broker = FuturesBroker(config, market.label.instrument, config["account"]["starting_cash"])
        side, stop = ("long" if way == 1 else "short"), base - way * STOP_TICKS * broker.tick
        entry = broker.entry_price(side, bars[i + 1].open)
        if (entry - stop) * way < NEAREST * market.atr[i]:
            reason = "stop too near"
            continue
        risk = broker.risk_per_contract(entry, stop)
        target = round((entry + way * REWARD * risk / broker.point_value) / broker.tick) * broker.tick
        broker.open(Position("study", side, 1, now, entry, stop, target, risk))
        return None, {**_follow(market, broker, i + 1, day), "day": day, "side": side, "entry": entry, "stop": stop,
                      "target": target, "entry_time": now, "kind": kind, "broke": bars[broke].time}
    return reason, None


def main(argv=None):
    parser = argparse.ArgumentParser(description="Setup E research test")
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
    for label, key in (("year", lambda t: t["day"].year), ("side", lambda t: t["side"]),
                       ("entry", lambda t: t["kind"]), ("exit", lambda t: t["exit_reason"])):
        parts = defaultdict(list)
        for t in found:
            parts[key(t)].append(t["r"])
        print(f"by {label}: " + ", ".join(f"{k}: {len(v)} trades {sum(v):+.1f}R" for k, v in sorted(parts.items())))
    print("days without a trade:", skipped)
    index, bad, total, peak, drop = {b.time: i for i, b in enumerate(bars)}, 0, 0, 0, 0
    for t in found:                              # replay each trade straight from the raw bars
        i, j, up = index[t["entry_time"]], index[t["exit_time"]], t["side"] == "long"
        safe = all((b.low > t["stop"]) if up else (b.high < t["stop"]) for b in bars[i:j])
        end = bars[j]
        hit = {"stop": end.low <= t["stop"] if up else end.high >= t["stop"],
               "target": end.high >= t["target"] if up else end.low <= t["target"]}.get(t["exit_reason"], True)
        bad += not (safe and hit)
        total += t["r"]
        peak = max(peak, total)
        drop = max(drop, peak - total)
    print(f"replayed from raw prices: {bad} mismatches in {len(found)}. Worst drop {drop:.1f}R")


if __name__ == "__main__":
    main()
