"""Setups A, B, C and D on other markets and at other times of day: research only. Nothing in the bot uses this file.

Jason asked for this on 29 December 2026: which markets suit our strategies, and what time is best for each?
Written BEFORE any result was seen. The setups are not changed at all; only the market and the starting time change.

Markets: Nasdaq-100, S&P 500, DAX, FTSE 100, Nikkei 225, gold, silver, oil (WTI), EUR/USD, GBP/USD and Bitcoin.
Times: the setups treat 09:30 New York as "the open". Here that is moved to three opens, each in its own local time:
  Tokyo 09:00, London 08:00 (also the main German open) and New York 09:30. A session stays 6.5 hours long.
Prices: histdata.com 1-minute, and Binance BTCUSDT for Bitcoin. CFD, spot or exchange prices, not futures.
  - Weeks when Europe and New York change clocks apart are left out, because histdata.com's clock is not certain there.
  - New York's holidays are left out everywhere, and so are days with a missing 5-minute candle.
  - Each year is multiplied to start at 15,000, so the Nasdaq setups' tick sizes keep their meaning.
Costs per market fill, as a share of the price: half a typical spread plus slippage. ASSUMED, except the Nasdaq (OANDA's
  average). They must be checked against OANDA's real spreads before any market is used. Bitcoin's is a kind guess.

The choice. For each setup and market, among the times that pass all four marks on 2018 to 2023, take the one with the
largest total without its best 5. That one must then pass all four marks on 2024 to 2026, which it was not chosen on.
There are 132 mixes, so some would pass by luck. For comparison, the share of the mixes that did NOT qualify on 2018 to
2023 but pass 2024 to 2026 is printed: if it is as high as for the chosen ones, the choice means nothing.
The Nasdaq at New York time is where the setups were built, so it is shown but is not new evidence.
"""
import argparse
import json
import zipfile
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from bot.config import SafetyError
from bot.market_data import Bar
from bot.sessions import NEW_YORK, UTC
from data_tools.crt_improve import LEVEL, clocks_apart
from data_tools.doji_test import split
from data_tools.minute_prices import MINUTE, read_minutes
from data_tools.older_test import marks, use_older_calendar
from data_tools.together_test import pick, signals_from

DATA = Path("data")
COSTS = {"nasdaq": 0.000048, "sp500": 0.00006, "dax": 0.00006, "ftse": 0.00009, "nikkei": 0.00014, "gold": 0.0001,
         "silver": 0.0006, "oil": 0.0003, "eurusd": 0.00005, "gbpusd": 0.00007, "bitcoin": 0.0005}
FOLDERS = {"nasdaq": ("histdata-older", "histdata")}
TIMES = {"Tokyo": (ZoneInfo("Asia/Tokyo"), 9 * 60), "London": (ZoneInfo("Europe/London"), 8 * 60), "New York": (NEW_YORK, 570)}
YEARS = range(2018, 2027)


def binance(path):
    out = []
    with zipfile.ZipFile(path) as z:
        for line in z.read(z.namelist()[0]).decode("ascii").splitlines():
            when, o, h, l, c = line.split(",")[:5]
            if when.isdigit():
                seconds = int(when) // (1_000_000 if len(when) > 13 else 1000)              # microseconds since 2025
                out.append(Bar(datetime.fromtimestamp(seconds, timezone.utc), float(o), float(h), float(l), float(c), 0))
    return out


def files(market, year):
    """The files with a year and the December before it."""
    found = [p for f in FOLDERS.get(market, (market,)) for p in sorted((DATA / f).glob("*.zip"))]
    out = []
    for p in found:
        digits = "".join(ch for ch in p.stem.replace("M1", "") if ch.isdigit())
        y, month = int(digits[:4]), int(digits[4:6] or 0)
        if y == year or y == year - 1 and month in (0, 12):
            out.append(p)
    return out


def load(market, year):
    bars = []
    for p in files(market, year):
        bars += binance(p) if market == "bitcoin" else read_minutes(p.parent, only=p.name)
    first = datetime(year - 1, 12, 1, tzinfo=UTC)
    bars = sorted((b for b in bars if first <= b.time and b.time.year <= year), key=lambda b: b.time)
    return [b for i, b in enumerate(bars) if not i or b.time != bars[i - 1].time]


def moved(bars, zone, opens):
    """The same candles, with the local opening time (in minutes) put at 09:30 New York."""
    out, hours, delta = [], {}, timedelta(minutes=570 - opens)
    for b in bars:
        hour = b.time.replace(minute=b.time.minute // 30 * 30)
        if hour not in hours:
            hours[hour] = ((hour.astimezone(zone).replace(tzinfo=None) + delta).replace(tzinfo=NEW_YORK)).astimezone(UTC)
        out.append(Bar(hours[hour] + (b.time - hour), b.open, b.high, b.low, b.close, 0))
    out.sort(key=lambda b: b.time)
    return [b for i, b in enumerate(out) if not i or b.time != out[i - 1].time]


def multiplied(bars, year):
    f = LEVEL / next(b.open for b in bars if b.time.year == year)
    return [Bar(b.time, b.open * f, b.high * f, b.low * f, b.close * f, 0) for b in bars]


def work(job):
    """[(time, day, [signal])] for one market and year."""
    market, year = job
    use_older_calendar()
    bars, out = load(market, year), []
    if not any(b.time.year == year for b in bars):
        return market, []
    bars = multiplied(bars, year)
    for name, (zone, opens) in TIMES.items():
        found = signals_from(moved(bars, zone, opens), COSTS[market] * LEVEL, lambda d: not clocks_apart(d))
        out += [(name, str(d), s) for d, s in found.items() if d.year == year]
    return market, out


def results(days):
    """{setup: [(day, r)]} from {day: [signal]}, each setup alone."""
    return {s: [(d, t[3]) for d, x in sorted(days.items()) for t in pick(x, s, 99 if s in "AB" else 3)] for s in "ABCD"}


def main(argv=None):
    parser = argparse.ArgumentParser(description="Other markets and times")
    parser.add_argument("markets", nargs="*", default=list(COSTS), help="only these")
    parser.add_argument("--save", required=True, help="a folder for the signals, kept off GitHub")
    parser.add_argument("--read", action="store_true", help="read saved signals and print the tables")
    args = parser.parse_args(argv)
    folder = Path(args.save)
    folder.mkdir(parents=True, exist_ok=True)
    if not args.read:
        try:
            with ProcessPoolExecutor(3) as pool:
                for market in args.markets:
                    rows = [r for _, part in pool.map(work, [(market, y) for y in YEARS]) for r in part]
                    (folder / f"{market}.json").write_text(json.dumps(rows))
                    print(market, {t: sum(r[0] == t for r in rows) for t in TIMES}, "whole days", flush=True)
        except (SafetyError, ValueError, OSError, zipfile.BadZipFile) as e:
            parser.exit(2, f"STOPPED: {e}\n")
        return
    from datetime import date
    table = {}
    for market in args.markets:
        rows = json.loads((folder / f"{market}.json").read_text())
        for t in TIMES:
            days = {date.fromisoformat(d): [tuple(x) for x in s] for name, d, s in rows if name == t}
            for setup, found in results(days).items():
                table[setup, market, t] = split(found)
    good = {k: [all(marks(s).values()) for s in v] for k, v in table.items()}
    chosen = []
    for setup in "ABCD":
        print(f"\nSetup {setup}: 2018 to 2023 | 2024 to 2026 (trades, total R, without best 5, worst drop)")
        for market in args.markets:
            ready = [t for t in TIMES if good[setup, market, t][0]]
            best = max(ready, key=lambda t: table[setup, market, t][0]["without best 5"]) if ready else None
            for t in TIMES:
                k = setup, market, t
                note = ""
                if t == best:
                    known = market == "nasdaq" and t == "New York"
                    note = " <- known" if known else " <- PASS" if good[k][1] else " <- chosen, FAIL"
                    chosen += [] if known else [k]
                print(f"  {market:8}{t:9}" + " | ".join(f"{s['trades']:5} {s['total']:+7.1f} {s['without best 5']:+7.1f} {s['drop']:6.1f}" for s in table[k]) + note)
    rest = [k for k in table if not good[k][0] and k[1:] != ("nasdaq", "New York")]
    print(f"\nChosen on 2018 to 2023: {len(chosen)}. Of these, {sum(good[k][1] for k in chosen)} passed 2024 to 2026: {[k for k in chosen if good[k][1]]}")
    print(f"Not qualified on 2018 to 2023: {len(rest)}. Of these, {sum(good[k][1] for k in rest)} pass 2024 to 2026 anyway (luck or change).")


if __name__ == "__main__":
    main()
