"""The four setups of the demo bot, exactly as they were tested. This file only reads prices: it cannot place orders.

    A  opening range breakout with the 1-hour trend     data_tools/setup_c_test.py (old letter C)
    B  opening range gap or retest                      data_tools/setup_e_test.py (old letter E)
    C  momentum out of the noise area                   data_tools/noise_area_test.py, MAIN
    D  candle range theory on quiet days                data_tools/crt_improve.py, CHOSEN

All prices are finished candles, plus `price`, the price now, where the tests used the next candle's opening price.
`cost` is what one market fill costs in points: half the spread plus 0.25.
"""
from dataclasses import dataclass
from datetime import datetime, timedelta
from statistics import fmean

from bot.sessions import is_trading_day, trade_date, windows

ORDER = "BCD"                     # the setups that are switched on, first in line first. A is off: on 29 December 2026
                                  # Jason kept only the better one of A and B (RESEARCH_LOG.md)
NAMES = {"A": "SETUP A: opening range breakout", "B": "SETUP B: gap or retest",
         "C": "SETUP C: momentum", "D": "SETUP D: candle range theory"}
MINUTE, FIVE, HOUR = timedelta(minutes=1), timedelta(minutes=5), timedelta(hours=1)
FLATTEN = FIVE                    # everything is closed this long before New York closes
TICKS = 1.0                       # stops sit 4 ticks of 0.25 beyond the candle
LOOKBACK = 14                     # days that make the usual move, for C and D
A_B_LATEST = {"A": timedelta(minutes=135), "B": timedelta(minutes=120)}      # after the open
C_D_LATEST = timedelta(minutes=30)                                           # before the close


@dataclass(frozen=True)
class Signal:
    setup: str
    sign: int                     # 1 buys, -1 sells
    at: datetime                  # the close of the candle that made it
    stop: float
    target: float | None          # a fixed price (D), or None
    reward: float | None          # a multiple of the risk (A and B), or None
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
    return min(end, at + HOUR) if setup == "D" else end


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


# --- Setup A and Setup B: `market` knows the opening range, the 1-hour trend and the average candle ----------------

def _opening(market, first, latest, price):
    """Each finished candle after the first 15 minutes: (number, candle, range high, range low, price of an entry)."""
    bars, (opens, closes) = market.bars, market.windows[market.days[first]]["new_york"]
    last = min(opens + latest, closes - HOUR)
    for i in range(first + 3, len(bars)):
        if market.close_time(i) > last:
            return
        levels = market.levels(i)
        yield (i, bars[i], levels["opening range high"][0], levels["opening range low"][0],
               bars[i + 1].open if i + 1 < len(bars) else price)


def setup_a(market, first, price, cost):
    """The day's first valid breakout, if it is the newest candle."""
    bars = market.bars
    for i, b, high, low, entry in _opening(market, first, A_B_LATEST["A"], price):
        way, atr = market.trend_1h(i), market.atr[i]
        if not way or atr is None or not ((b.close > high >= bars[i - 1].close) if way == 1
                                          else (b.close < low <= bars[i - 1].close)):
            continue
        stop = (low if way == 1 else high) - way * TICKS
        if (entry + way * cost - stop) * way < atr:
            continue
        return Signal("A", way, market.close_time(i), stop, None, 2.0,
                      "closed outside the first 15 minutes, with the 1-hour trend") if i == len(bars) - 1 else None
    return None


def setup_b(market, first, price, cost):
    """The day's first valid gap or retest, if it is the newest candle."""
    bars, way, broke = market.bars, 0, None
    for i, b, high, low, entry in _opening(market, first, A_B_LATEST["B"], price):
        if way and (b.close - (high if way == 1 else low)) * way <= 0:
            way = 0
        if not way:
            before = bars[i - 1].close
            way = 1 if b.close > high >= before else -1 if b.close < low <= before else 0
            broke = i
        if not way or market.atr[i] is None:
            continue
        line = high if way == 1 else low
        near = (lambda x: x.low) if way == 1 else (lambda x: x.high)
        far = (lambda x: x.high) if way == 1 else (lambda x: x.low)
        if i - broke <= 1 and (near(b) - far(bars[i - 2])) * way > 0:
            kind, base = "gap", near(bars[i - 1])
        elif i > broke and (near(b) - line) * way <= 0 and (b.close - b.open) * way > 0:
            kind, base = "retest", (min if way == 1 else max)(near(x) for x in bars[broke + 1:i + 1])
        else:
            continue
        stop = base - way * TICKS
        if (entry + way * cost - stop) * way < market.atr[i] / 2:
            continue
        return Signal("B", way, market.close_time(i), stop, None, 2.0,
                      f"broke the first 15 minutes, then a {kind}") if i == len(bars) - 1 else None
    return None


# --- Setup C -------------------------------------------------------------------------------------------------------

def noise_area(today, history):
    """(bottom, top, the day's average price) at the newest candle, or None."""
    move = usual_move(history, len(today) - 1)
    if move is None:
        return None
    opened = today[0].open
    return opened * (1 - move), opened * (1 + move), fmean((b.high + b.low + b.close) / 3 for b in today)


def setup_c(today, history, closes, price, cost):
    now = today[-1].time + FIVE
    area = None if len(today) % 6 or now > closes - C_D_LATEST else noise_area(today, history)
    if not area:
        return None
    (bottom, top, mean), close = area, today[-1].close
    way = 1 if close > top else -1 if close < bottom else 0
    stop = bottom if way == 1 else top
    if not way or (close - mean) * way < 0 or (price - stop) * way <= 0:
        return None
    return Signal("C", way, now, stop, None, None, "moved further from the open than usual for this time of day")


def leave_c(today, history, sign):
    """At a look on the hour or half-hour: True to close, False to stay, None if it cannot be judged."""
    area = noise_area(today, history)
    if not area:
        return None
    (bottom, top, mean), close = area, today[-1].close
    return close < max(top, mean) if sign == 1 else close > min(bottom, mean)


# --- Setup D -------------------------------------------------------------------------------------------------------

def d_is_due(today, closes):
    now = today[-1].time + FIVE
    begin = 5 * len(today)
    return begin >= 30 and (begin - 30) % 60 == 0 and now < closes - C_D_LATEST


def _candle(minutes, start):
    """(high, low, close) of the hour from minute `start`, or None when more than a tenth is missing."""
    part = [minutes[k] for k in range(start, start + 60) if k in minutes]
    return (max(b.high for b in part), min(b.low for b in part), part[-1].close) if len(part) >= 54 else None


def setup_d(today, history, minutes, price, cost):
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
    return Signal("D", way, today[-1].time + FIVE, stop, target, None,
                  f"the last hour swept the {'high' if way == -1 else 'low'} of the hour before and closed back inside")
