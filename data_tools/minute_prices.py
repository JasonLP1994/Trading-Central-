"""1-minute Nasdaq-100 prices from histdata.com (NSXUSD, free, no account). Research only: old prices, never for trading.

Put the yearly or monthly ASCII M1 zips in data/histdata/ (kept off GitHub). They are bid prices of an index CFD with no
volume or spread, about 20 points below OANDA's level. The files say their clock is New York winter time all year. Day by
day against OANDA it is London time minus 5 hours instead: it moves on Europe's clock-change dates.
That was checked for 2019 to 2026. In 2018 the weeks when Europe and New York change clocks apart do not fit it.
The files of 2010 to 2017 use New York time instead: the jump in movement at the open is at 09:30 in every season.
"""
import zipfile
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from bot.config import SafetyError
from bot.market_data import Bar
from bot.sessions import UTC, is_trading_day, trade_date, windows

LONDON, MINUTE, FIVE = ZoneInfo("Europe/London"), timedelta(minutes=1), timedelta(minutes=5)


def read_minutes(folder, zone=LONDON, behind=5, only="*.zip"):
    """zone and behind: the file's clock is that place's time minus so many hours. 2010 to 2017: NEW_YORK and 0."""
    files, shifts, bars = sorted(Path(folder).glob(only)), {}, []
    if not files:
        raise SafetyError(f"no zip files in {folder}")
    for path in files:
        with zipfile.ZipFile(path) as z:
            name, = [n for n in z.namelist() if n.endswith(".csv")]
            for line in z.read(name).decode("ascii").splitlines():
                when, o, h, l, c, _ = line.split(";")
                if when[:11] not in shifts:                                     # one clock lookup for each hour
                    local = datetime(int(when[:4]), int(when[4:6]), int(when[6:8]), int(when[9:11])) + timedelta(hours=behind)
                    shifts[when[:11]] = local.replace(tzinfo=zone).astimezone(UTC)
                bar = Bar(shifts[when[:11]] + timedelta(minutes=int(when[11:13])), float(o), float(h), float(l), float(c), 0)
                if not 0 < bar.low <= min(bar.open, bar.close) <= max(bar.open, bar.close) <= bar.high:
                    raise SafetyError(f"bad price in {path.name}: {line}")
                bars.append(bar)
    bars.sort(key=lambda b: b.time)
    kept = [b for i, b in enumerate(bars) if not i or b.time != bars[i - 1].time]    # the clock change repeats an hour
    return kept


def fives(minutes):
    """The same prices as 5-minute candles."""
    out = []
    for b in minutes:
        start = b.time - timedelta(minutes=b.time.minute % 5)
        if out and out[-1].time == start:
            a = out[-1]
            out[-1] = Bar(start, a.open, max(a.high, b.high), min(a.low, b.low), b.close, 0)
        else:
            out.append(Bar(start, b.open, b.high, b.low, b.close, 0))
    return out


def whole_days(bars):
    """The trading days with every 5-minute candle from New York's open to its close."""
    have = {b.time for b in bars}
    found = set()
    for day in {trade_date(b.time) for b in bars}:
        if is_trading_day(day):
            opens, closes = windows(day)["new_york"]
            if all(opens + i * FIVE in have for i in range((closes - opens) // FIVE)):
                found.add(day)
    return found


def spread_for(bars, spreads):
    """OANDA's spread in the same 5 minutes, or its average where OANDA has none."""
    average = sum(spreads.values()) / len(spreads)
    return {b.time: spreads.get(b.time - timedelta(minutes=b.time.minute % 5), average) for b in bars}
