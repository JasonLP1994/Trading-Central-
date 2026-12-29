"""Setup detection. These rules are experiments, not proven signals."""
from dataclasses import dataclass, field
from datetime import timedelta

from bot.sessions import is_trading_day


@dataclass(frozen=True)
class Candidate:
    setup: str
    side: str            # "long" or "short"
    index: int           # the bar that just closed
    stop: float
    targets: tuple       # ((name, price), ...) nearest first
    confirmed: bool
    key: tuple           # stops the same opportunity being counted twice
    detail: str
    evidence: dict = field(default_factory=dict)


class _View:
    """Prices as seen by one side, so short rules are exactly mirrored long rules."""
    def __init__(self, market, side):
        self.m, self.side, self.sign = market, side, 1 if side == "long" else -1

    def open(self, i): return self.sign * self.m.bars[i].open
    def close(self, i): return self.sign * self.m.bars[i].close

    def low(self, i):
        b = self.m.bars[i]
        return b.low if self.sign == 1 else -b.high

    def high(self, i):
        b = self.m.bars[i]
        return b.high if self.sign == 1 else -b.low

    def band(self, i):
        value = self.m.lower[i] if self.sign == 1 else self.m.upper[i]
        return None if value is None else self.sign * value

    def swing_lows(self, i, count):
        pivots = self.m.pivot_lows if self.sign == 1 else self.m.pivot_highs
        return [(j, self.sign * p) for j, p in self.m.confirmed(pivots, i, count)]

    def swing_highs(self, i, count):
        pivots = self.m.pivot_highs if self.sign == 1 else self.m.pivot_lows
        return [(j, self.sign * p) for j, p in self.m.confirmed(pivots, i, count)]


def _reversals(market, c, config):
    """Swept levels that price has closed back inside of by bar `c`, with the evidence at that moment."""
    s = config["setups"]["amd_reversal"]
    key = c, s["sweep_window_bars"], s["fvg_search_bars"], s["displacement_atr"]
    if key in market.memo:
        return market.memo[key]
    found = market.memo[key] = []
    start = c - s["sweep_window_bars"]
    if start < 1 or market.atr[c] is None or market.days[start - 1] != market.days[c]:
        return found
    for side, kind in (("long", "low"), ("short", "high")):
        v = _View(market, side)
        for name, (price, known) in market.levels(c).items():
            level = v.sign * price
            if not name.endswith(kind) or v.close(c) <= level:
                continue
            broke = next((j for j in range(start, c + 1) if v.low(j) < level), None)
            if broke is None or v.close(broke - 1) < level or market.bars[broke].time < known:
                continue
            extreme = min(range(broke, c + 1), key=v.low)
            band = v.band(extreme)
            shifts = [p for j, p in v.swing_highs(c, 5) if j < extreme]
            # A fair value gap left by the fall: candle 1's low is above candle 3's high (k).
            # It is inverted once a candle closes beyond its far side after the sweep's extreme.
            zone = None
            for k in range(c - 1, max(2, broke - s["fvg_search_bars"]) - 1, -1):   # ASSUMPTION: newest gap
                bottom, top = v.high(k), v.low(k - 2)
                if bottom < top and v.close(c) > bottom and \
                        all(v.close(j) <= top for j in range(k, extreme + 1)) and \
                        any(v.close(j) > top for j in range(max(k, extreme) + 1, c + 1)):
                    zone = bottom, top
                    break
            found.append((side, name, price, extreme, zone, {
                "overextended": band is not None and v.low(extreme) < band,
                "displacement": any(v.close(j) - v.open(j) >= s["displacement_atr"] * market.atr[j]
                                    for j in range(extreme, c + 1)),
                "ifvg": zone is not None,
                "structure_shift": bool(shifts) and v.close(c) > shifts[-1]}))
    return found


def amd_reversal(market, i, config):
    """Sweep, close back inside, displacement and IFVG, then a RETEST of the inverted zone.

    The first spike is never the entry. A retest is a later candle that dips into the zone and closes
    back beyond it. Without a zone (only in experiments) the swept level itself is retested.
    """
    s, found = config["setups"]["amd_reversal"], []
    tick = config["instruments"][market.label.instrument]["tick"]
    wait_for_retest = s["entry"] == "retest"

    def add(side, name, price, extreme, evidence, confirmed, detail):
        v, levels = _View(market, side), market.levels(i)
        opposite = "high" if side == "long" else "low"
        targets = [("Bollinger middle", market.middle[i]), ("VWAP", market.vwap[i])]
        targets += [(n, p) for n, (p, _) in levels.items() if n.endswith(opposite)]
        ahead = sorted(((n, p) for n, p in targets if p is not None and v.sign * p > v.close(i)),
                       key=lambda t: v.sign * t[1])
        found.append(Candidate("amd_reversal", side, i, v.sign * (v.low(extreme) - s["stop_buffer_ticks"] * tick),
                               tuple(ahead), confirmed, ("amd", side, name, market.days[i], confirmed),
                               f"swept {name} at {price:.2f}, closed back inside{detail}", evidence))

    for side, name, price, extreme, zone, evidence in _reversals(market, i, config):
        ready = all(evidence[c] for c in s["required_confirmations"])
        add(side, name, price, extreme, evidence, ready and not wait_for_retest,
            "; waiting for a retest" if ready and wait_for_retest else "")
    if not wait_for_retest:
        return found

    done = set()
    for c in range(max(1, i - s["retest_window_bars"]), i):
        if market.days[c] != market.days[i]:
            continue
        for side, name, price, extreme, zone, evidence in _reversals(market, c, config):
            if (side, name) in done or not all(evidence[x] for x in s["required_confirmations"]):
                continue
            v = _View(market, side)
            level = v.sign * price
            bottom, top = zone or (level, level)
            held = all(v.low(j) > v.low(extreme) and v.close(j) >= bottom for j in range(c + 1, i + 1))
            if held and v.low(i) <= top < v.close(i) and v.close(i) > level:
                done.add((side, name))
                add(side, name, price, extreme, evidence, True,
                    ", retested the " + ("IFVG zone" if zone else "level"))
    return found


def trend_pullback_proxy(market, i, config):
    """STAND-IN for Little RZY, whose exact geometry is unverified. Do not call it Little RZY.

    A line through the last two swing lows of an up-trend is touched and rejected. The height from
    that line to the highest high since the first swing is projected beyond that high.
    """
    s, found = config["setups"]["trend_pullback_proxy"], []
    tick = config["instruments"][market.label.instrument]["tick"]
    if market.atr[i] is None:
        return found
    for side in ("long", "short"):
        v = _View(market, side)
        swings = v.swing_lows(i, 2)
        if len(swings) < 2:
            continue
        (a, first), (b, second) = swings
        if second <= first or i - a > s["max_pivot_age_bars"] or market.days[a] != market.days[i]:
            continue

        def line(j):
            return first + (second - first) * (j - a) / (b - a)
        touched = v.low(i) <= line(i) + s["touch_atr"] * market.atr[i]
        rejected = v.close(i) > line(i) and v.close(i) > v.open(i)
        held = all(v.close(j) >= line(j) for j in range(b, i))
        if not (touched and rejected and held):
            continue
        top = max(range(a, i + 1), key=v.high)
        height = v.high(top) - line(top)
        target = round(v.sign * (v.high(top) + height) / tick) * tick
        stop = round(v.sign * (min(v.low(i), line(i)) - s["stop_buffer_ticks"] * tick) / tick) * tick
        found.append(Candidate("trend_pullback_proxy", side, i, stop, (("measured move", target),), True,
                               ("pullback", side, market.bars[a].time, market.bars[b].time),
                               f"trendline touch and rejection, height {height:.2f} points"))
    return found


def opening_breakout(market, i, config):
    """Setup C: a close beyond the first 15 minutes' range, with the 1-hour trend. OANDA demo only.

    The rules are those tested in data_tools/setup_c_test.py. The key is the same all day, so only the
    day's first breakout counts. The target is set in checklist.plan_trade, from the entry price.
    """
    s, session, day = config["setups"]["opening_breakout"], config["session"], market.days[i]
    if not is_trading_day(day) or market.atr[i] is None:
        return []
    start, end = market.windows[day]["new_york"]
    ready = start + timedelta(minutes=session["observe_minutes"])
    latest = min(ready + timedelta(minutes=s["latest_entry_minutes"]),
                 end - timedelta(minutes=session["last_entry_minutes_before_close"]))
    trend, levels = market.trend_1h(i), market.levels(i)
    if not trend or not ready < market.close_time(i) <= latest or "opening range high" not in levels:
        return []
    side, near, far = ("long", "high", "low") if trend == 1 else ("short", "low", "high")
    v, tick = _View(market, side), config["instruments"][market.label.instrument]["tick"]
    edge = levels[f"opening range {near}"][0]
    stop = levels[f"opening range {far}"][0] - trend * s["stop_buffer_ticks"] * tick
    if not v.close(i) > trend * edge >= v.close(i - 1) or \
            v.close(i) - trend * stop < s["min_stop_atr"] * market.atr[i]:
        return []
    return [Candidate("opening_breakout", side, i, stop, (), True, ("breakout", day, "opening range"),
                      f"closed beyond the opening range {near} at {edge:.2f}")]


DETECTORS = {"amd_reversal": amd_reversal, "trend_pullback_proxy": trend_pullback_proxy,
             "opening_breakout": opening_breakout}


def detect(market, i, config):
    return [c for name, find in DETECTORS.items() if config["setups"][name]["enabled"]
            for c in find(market, i, config)]
