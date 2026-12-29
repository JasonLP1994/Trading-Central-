"""Rough backtest on prices saved by get_oanda_prices.sh.

    python3 -m data_tools.oanda_backtest --data data/oanda-nas100.zip

OANDA's Nasdaq CFD is NOT the NQ/MNQ future. Its volume is OANDA's own activity count, so VWAP is only
approximate, and it says nothing about Bookmap. The prices stay in memory with an instrument name that
config/system.json does not know, so they cannot enter the futures paper journal.
"""
import argparse
import copy
import json
import zipfile
from collections import Counter
from datetime import datetime, timedelta, timezone
from statistics import fmean

from backtesting.performance import compare, report
from bot.config import ROOT, SafetyError, load_config
from bot.futures_data import FuturesData, Label
from bot.main import write_trades
from bot.market import Market
from bot.market_data import Bar
from bot.sessions import is_trading_day, trade_date, windows

NAME, STEP = "NAS100_USD", timedelta(minutes=5)
LARGEST = 50_000_000           # bytes in one part; a real one is about 2 MB
WARNING = "> **OANDA CFD, not futures.** A rough check of the price patterns only."


def add_candles(candles, found, spreads, seconds=300):
    """Check OANDA's finished bars of so many seconds and add them at mid price."""
    for c in candles:
        if c["complete"] is not True:
            continue
        time = datetime.fromtimestamp(float(c["time"]), timezone.utc)
        o, h, l, close = (float(c["mid"][k]) for k in "ohlc")
        spread = float(c["ask"]["c"]) - float(c["bid"]["c"])
        # Written so that NaN and infinity fail too.
        if not (0 < l <= min(o, close) <= max(o, close) <= h < 1e7 and 0 <= spread < 1e5
                and 0 <= int(c["volume"]) and time.timestamp() % seconds == 0):
            raise SafetyError(f"{time}: impossible price, spread, volume or time")
        bar = Bar(time, o, h, l, close, int(c["volume"]))
        if found.setdefault(time, bar) != bar:
            raise SafetyError(f"{time}: two different prices for the same bar")
        spreads[time] = spread


def read(path):
    """(bars at mid price, {time: spread at the bar's close}). Refuses bad data; fills nothing in."""
    found, spreads = {}, {}
    with zipfile.ZipFile(path) as z:
        parts = [p for p in z.infolist() if p.filename.endswith(".json")]
        if not parts:
            raise SafetyError("no price files in this zip")
        for part in parts:
            if part.file_size > LARGEST:
                raise SafetyError(f"{part.filename} is too large to be a price file")
            data = json.loads(z.read(part))
            if (data.get("instrument"), data.get("granularity")) != (NAME, "M5"):
                raise SafetyError(f"{part.filename} is not 5-minute {NAME}")
            add_candles(data["candles"], found, spreads)
    if not found:
        raise SafetyError("no finished bars in this zip")
    return [found[t] for t in sorted(found)], spreads


def new_york_spread(bars, spreads):
    hours = {d: windows(d)["new_york"] for d in {trade_date(b.time) for b in bars}}
    inside = [spreads[b.time] for b in bars if hours[trade_date(b.time)][0] <= b.time < hours[trade_date(b.time)][1]]
    if not inside:
        raise SafetyError("no New York session prices")
    return fmean(inside)


def settings(config, spread):
    """A copy of the approved rules with OANDA's costs. The rules and limits are unchanged.

    One 'tick' stays 0.25 points, so the stop buffer equals the futures one. Prices are mid prices, so
    each market fill pays half the spread plus one tick, and a target needs the mid price to pass it by
    half the spread plus one tick.
    """
    new, tick = copy.deepcopy(config), 0.25
    new["instruments"] = {NAME: {"exchange": "OANDA", "tick": tick, "point_value": 2, "commission_per_side": 0}}
    for key in ("slippage_ticks", "target_trade_through_ticks"):
        new["execution"][key] += spread / 2 / tick
    new["version"] += "+oanda-cfd"
    return new


def day_quality(market):
    """Which trading days can be used. The engine will not trade a day after a missing bar."""
    days = {}
    for i, day in enumerate(market.days):
        if is_trading_day(day) and market.bars[i].time < market.windows[day]["new_york"][1]:
            days.setdefault(day, []).append(i)
    result = Counter()
    for day, idx in days.items():
        if market.bars[idx[0]].time != market.windows[day]["futures_day"][0]:
            result["first bar of the day missing"] += 1
        elif not market.complete[idx[-1]]:
            result["a bar missing later"] += 1
        elif market.close_time(idx[-1]) < market.windows[day]["new_york"][1]:
            result["ends early"] += 1
        else:
            result["complete"] += 1
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description="Rough backtest on OANDA practice prices")
    parser.add_argument("--data", required=True, help="the zip made by get_oanda_prices.sh")
    args = parser.parse_args(argv)
    try:
        bars, spreads = read(args.data)
        spread = new_york_spread(bars, spreads)
        config = settings(load_config(), spread)
        data = FuturesData(Label(NAME, "OANDA", "CFD", 5, "OANDA practice, mid prices", 0), bars)
        quality = day_quality(Market(data, config))
        rows, baseline = compare(data, config)
    except (SafetyError, ValueError, KeyError, TypeError, OSError, OverflowError, zipfile.BadZipFile) as e:
        parser.exit(2, f"STOPPED: {e}\n")
    text = report(data, rows, baseline, config["version"]).replace("\n\n", f"\n\n{WARNING}\n\n", 1)
    text += (f"\nCosts: average New York spread {spread:.2f} points, plus 0.25 points of slippage per market fill. "
             "Stops trigger on the mid price, which is slightly kind to the strategy.\n\n"
             f"Days: {', '.join(f'{n} {k}' for k, n in quality.most_common())}. "
             "Trading stops for the day at a missing bar; nothing was filled in.\n")
    stem = ROOT / "reports" / f"{datetime.now():%Y%m%d-%H%M%S-%f}-oanda-cfd"
    stem.with_suffix(".md").write_text(text, encoding="utf-8")
    write_trades(stem.with_suffix(".csv"), baseline)
    print(text + f"\nSaved to {stem}.md")


if __name__ == "__main__":
    main()
