"""The setups of the demo bot, exactly as they were tested. This file only reads prices: it cannot place orders.

    A  momentum out of the noise area                   data_tools/noise_area_test.py, MAIN      (called C until 29 Dec 2026)
    B  candle range theory on quiet days                data_tools/crt_improve.py, CHOSEN        (called D until 29 Dec 2026)

The opening range breakout and the gap or retest (then called A and B) were taken out by Jason on 29 December 2026, after
they lost on 2010 to 2017 prices. Their code is in data_tools/improve_four.py.
All prices are finished candles, plus `price`, the price now, where the tests used the next candle's opening price.
`cost` is what one market fill costs in points: half the spread plus 0.25.
"""
from dataclasses import dataclass
from datetime import datetime, timedelta
from statistics import fmean

from bot.sessions import is_trading_day, trade_date, windows

ORDER = "AB"                      # first in line first. They cannot both show up on the same candle
NAMES = {"A": "SETUP A: momentum", "B": "SETUP B: candle range theory"}
MINUTE, FIVE, HOUR = timedelta(minutes=1), timedelta(minutes=5), timedelta(hours=1)
FLATTEN = FIVE                    # everything is closed this long before New York closes
TICKS = 1.0                       # stops sit 4 ticks of 0.25 beyond the candle
LOOKBACK = 14                     # days that make the usual move
LATEST = timedelta(minutes=30)    # no new trade later than this before the close


@dataclass(frozen=True)
class Signal:
    setup: str
    sign: int                     # 1 buys, -1 sells
    at: datetime                  # the close of the candle that made it
    stop: float
    target: float | None          # a fixed price (B), or None (A)
    detail: str

    @property
    def id(self):
        return f"{self.setup}|{'long' if self.sign == 1 else 'short'}|{self.at.isoformat()}"


def read_id(text):
    """(setup, sign, time) from Signal.id, or None for anything else."""
    parts = (text or "").split("|")
    if len(parts) != 3 or parts[0] not in NAMES or parts[1] not in ("long", "short"):
        return None
    return parts[0], 1 if parts[1] == "long" else -1, datetime.fromisoformat(parts[2])


def deadline(setup, at, day):
    """When the bot closes the trade itself, if nothing else has."""
    end = windows(day)["new_york"][1] - FLATTEN
    return min(end, at + HOUR) if setup == "B" else end


def new_york(bars, day):
    """The day's New York 5-minute candles so far. None if one is missing."""
    opens, closes = windows(day)["new_york"]
    found = [b for b in bars if opens <= b.time < closes]
    return found if all(b.time == opens + i * FIVE for i, b in enumerate(found)) else None


def usual_moves(bars, day):
    """[{candle number: move from the open}] for the last 14 whole New York sessions before `day`, or None."""
    out = []
    for past in sorted({trade_date(b.time) for b in bars if trade_date(b.time) < day}, reverse=True):
        if is_trading_day(past):
            opens, closes = windows(past)["new_york"]
            candles = new_york(bars, past)
            if candles and len(candles) == (closes - opens) // FIVE:
                out.append({i: abs(b.close / candles[0].open - 1) for i, b in enumerate(candles)})
        if len(out) == LOOKBACK:
            return out
    return None


def usual_move(history, i):
    known = [h[i] for h in history if i in h]
    return fmean(known) if len(known) > LOOKBACK / 2 else None


# --- Setup A -------------------------------------------------------------------------------------------------------

def noise_area(today, history):
    """(bottom, top, the day's average price) at the newest candle, or None."""
    move = usual_move(history, len(today) - 1)
    if move is None:
        return None
    opened = today[0].open
    return opened * (1 - move), opened * (1 + move), fmean((b.high + b.low + b.close) / 3 for b in today)


def setup_a(today, history, closes, price, cost):
    now = today[-1].time + FIVE
    area = None if len(today) % 6 or now > closes - LATEST else noise_area(today, history)
    if not area:
        return None
    (bottom, top, mean), close = area, today[-1].close
    way = 1 if close > top else -1 if close < bottom else 0
    stop = bottom if way == 1 else top
    if not way or (close - mean) * way < 0 or (price - stop) * way <= 0:
        return None
    return Signal("A", way, now, stop, None, "moved further from the open than usual for this time of day")


def leave_a(today, history, sign):
    """At a look on the hour or half-hour: True to close, False to stay, None if it cannot be judged."""
    area = noise_area(today, history)
    if not area:
        return None
    (bottom, top, mean), close = area, today[-1].close
    return close < max(top, mean) if sign == 1 else close > min(bottom, mean)


# --- Setup B -------------------------------------------------------------------------------------------------------

def b_is_due(today, closes):
    now = today[-1].time + FIVE
    begin = 5 * len(today)
    return begin >= 30 and (begin - 30) % 60 == 0 and now < closes - LATEST


def _candle(minutes, start):
    """(high, low, close) of the hour from minute `start`, or None when more than a tenth is missing."""
    part = [minutes[k] for k in range(start, start + 60) if k in minutes]
    return (max(b.high for b in part), min(b.low for b in part), part[-1].close) if len(part) >= 54 else None


def setup_b(today, history, minutes, price, cost):
    """minutes: {minutes after New York's open: 1-minute candle}, from 3 hours before the open."""
    begin, move = 5 * len(today), usual_move(history, len(today) - 1)
    if not move or abs(today[-1].close / today[0].open - 1) > move:                   # only inside the noise area
        return None
    first, second = _candle(minutes, begin - 120), _candle(minutes, begin - 60)
    if not first or not second:
        return None
    up, down = second[0] > first[0], second[1] < first[1]
    if up == down or not first[1] < second[2] < first[0]:                             # one side only, closed back inside
        return None
    way = -1 if up else 1
    before = [b for k, b in minutes.items() if k < begin - 60]
    if not (second[0] > max(b.high for b in before) if way == -1 else second[1] < min(b.low for b in before)):
        return None
    target = first[1] if way == -1 else first[0]
    stop = second[0] + TICKS if way == -1 else second[1] - TICKS
    recent = [minutes[k] for k in range(begin - 14, begin) if k in minutes]
    if (target - second[2]) * way <= 0 or not recent or \
            (second[2] - stop) * way < max(fmean(b.high - b.low for b in recent) / 2, 20 * cost):
        return None
    if (price - stop) * way <= 0 or (target - price) * way <= 0:
        return None
    return Signal("B", way, today[-1].time + FIVE, stop, target,
                  f"the last hour swept the {'high' if way == -1 else 'low'} of the hour before and closed back inside")
