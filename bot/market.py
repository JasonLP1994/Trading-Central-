"""Everything known at the close of each bar: indicators, levels and market regime.

Every method takes a bar index `i` and uses only bars up to and including `i`.
"""
from bisect import bisect_right
from datetime import timedelta
from statistics import fmean, pstdev

from bot.sessions import is_trading_day, trade_date, windows


class Market:
    def __init__(self, data, config):
        self.label, self.bars, self.config = data.label, data.bars, config
        self.memo = {}           # repeated setup calculations; holds only facts known at each bar
        self.step = timedelta(minutes=data.label.timeframe_minutes)
        self.days = [trade_date(b.time) for b in self.bars]
        self._indicators()
        self._sessions()
        self._pivots()
        self.m15, self.count15 = self._higher(15)
        self.h1, self.count1h = self._higher(60)

    def close_time(self, i):
        return self.bars[i].time + self.step

    def _indicators(self):
        s, bars = self.config["indicators"], self.bars
        n, k, a = s["bollinger_length"], s["bollinger_deviations"], s["atr_length"]
        self.middle, self.upper, self.lower, self.vwap, self.atr = [], [], [], [], []
        ranges, value, volume = [], 0.0, 0.0
        for i, b in enumerate(bars):
            closes = [x.close for x in bars[max(0, i + 1 - n):i + 1]]
            mid, dev = (fmean(closes), pstdev(closes)) if len(closes) == n else (None, 0)
            self.middle.append(mid)
            self.upper.append(None if mid is None else mid + k * dev)
            self.lower.append(None if mid is None else mid - k * dev)
            if i == 0 or self.days[i] != self.days[i - 1]:   # session anchor
                value = volume = 0.0
            value += (b.high + b.low + b.close) / 3 * b.volume
            volume += b.volume
            self.vwap.append(value / volume if volume else None)
            last = bars[i - 1].close if i else b.open
            ranges.append(max(b.high, last) - min(b.low, last))
            self.atr.append(fmean(ranges[-a:]) if len(ranges) >= a else None)

    def _sessions(self):
        """Highs and lows of finished windows, and whether each day has gaps so far."""
        self.windows = {d: windows(d) for d in set(self.days)}
        self.complete, ranges, order = [], {}, []
        observe = timedelta(minutes=self.config["session"]["observe_minutes"])
        for i, b in enumerate(self.bars):
            day, w = self.days[i], self.windows[self.days[i]]
            if not order or order[-1] != day:
                order.append(day)
                good = b.time == w["futures_day"][0]
            else:
                good = self.complete[-1] and b.time - self.bars[i - 1].time == self.step
            self.complete.append(good)
            opening = (w["new_york"][0], w["new_york"][0] + observe)
            for name, (start, end) in {"day": w["futures_day"], "asian": w["asian"],
                                       "london": w["london"], "opening": opening}.items():
                if start <= b.time < end:
                    high, low = ranges.get((day, name), (b.high, b.low))
                    ranges[day, name] = max(high, b.high), min(low, b.low)
        self._ranges, self._observe = ranges, observe
        last = {day: i for i, day in enumerate(self.days)}
        whole = {d for d in order if self.complete[last[d]]
                 and self.close_time(last[d]) >= self.windows[d]["new_york"][1]}
        self._previous = {d: p for p, d in zip(order, order[1:])
                          if p in whole and not any(is_trading_day(p + timedelta(days=n)) for n in range(1, (d - p).days))}

    def levels(self, i):
        """{name: (price, time it became known)} for the day of bar i."""
        day, now = self.days[i], self.close_time(i)
        w, found = self.windows[day], {}
        sources = {"asian": (day, "asian", w["asian"][1]), "london": (day, "london", w["london"][1]),
                   "opening range": (day, "opening", w["new_york"][0] + self._observe)}
        if day in self._previous:
            sources["previous day"] = (self._previous[day], "day", w["futures_day"][0])
        for name, (source, window, known) in sources.items():
            if known <= now and (source, window) in self._ranges:
                high, low = self._ranges[source, window]
                found[f"{name} high"], found[f"{name} low"] = (high, known), (low, known)
        return found

    def _pivots(self):
        """Swing highs/lows as (index, price), known only `pivot_bars` bars later."""
        k = self.config["indicators"]["pivot_bars"]
        self.pivot_highs, self.pivot_lows = [], []
        for i in range(k, len(self.bars) - k):
            around = self.bars[i - k:i] + self.bars[i + 1:i + k + 1]
            if self.bars[i].high > max(b.high for b in around):
                self.pivot_highs.append((i, self.bars[i].high))
            if self.bars[i].low < min(b.low for b in around):
                self.pivot_lows.append((i, self.bars[i].low))
        self._pivot_bars = k

    def confirmed(self, pivots, i, count):
        end = bisect_right(pivots, (i - self._pivot_bars, float("inf")))
        return pivots[max(0, end - count):end]

    def _higher(self, minutes):
        """Closes of larger bars, and how many had finished at the close of each bar."""
        seconds, closes, counts, current = minutes * 60, [], [], None
        for i, b in enumerate(self.bars):
            bucket = b.time.timestamp() // seconds
            if bucket != current:
                closes.append(b.close)
                current = bucket
            closes[-1] = b.close
            finished = self.close_time(i).timestamp() >= (bucket + 1) * seconds
            counts.append(len(closes) if finished else len(closes) - 1)
        return closes, counts

    def trend_1h(self, i):
        """1 up, -1 down, 0 no clear direction, None too little data."""
        n = self.config["regime"]["trend_length_1h"]
        c = self.h1[:self.count1h[i]][-n - 3:]
        if len(c) < n + 3:
            return None
        now, before = fmean(c[-n:]), fmean(c[:n])
        return 1 if c[-1] > now > before else -1 if c[-1] < now < before else 0

    def regime(self, i):
        """(name, direction). Thresholds are our ASSUMPTIONS, set in config."""
        r = self.config["regime"]
        closes = self.m15[max(0, self.count15[i] - r["lookback_15m"] - 1):self.count15[i]]
        trend = self.trend_1h(i)
        if len(closes) <= r["lookback_15m"] or trend is None:
            return "UNCLEAR", 0
        travelled = sum(abs(b - a) for a, b in zip(closes, closes[1:]))
        net = closes[-1] - closes[0]
        efficiency = abs(net) / travelled if travelled else 0
        direction = 1 if net > 0 else -1
        if efficiency >= r["imbalance_efficiency"]:
            return ("TRANSITION", 0) if trend == -direction else ("IMBALANCE", direction)
        if efficiency <= r["balance_efficiency"]:
            return "BALANCE", 0
        recent = closes[-1] - closes[-1 - r["momentum_bars_15m"]]
        return ("TRANSITION", 0) if trend and recent * trend < 0 else ("UNCLEAR", 0)
