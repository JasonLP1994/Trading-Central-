"""Setup detection. These rules are experiments, not proven signals."""
from dataclasses import dataclass, field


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


def amd_reversal(market, i, config):
    """Sweep of a known level, close back inside, then displacement and an inverse FVG."""
    s, found = config["setups"]["amd_reversal"], []
    tick = config["instruments"][market.label.instrument]["tick"]
    start = i - s["sweep_window_bars"]
    if start < 1 or market.atr[i] is None or market.days[start - 1] != market.days[i]:
        return found
    levels = market.levels(i)
    for side, kind in (("long", "low"), ("short", "high")):
        v = _View(market, side)
        for name, (price, known) in levels.items():
            level = v.sign * price
            if not name.endswith(kind) or v.close(i) <= level:
                continue
            broke = next((j for j in range(start, i + 1) if v.low(j) < level), None)
            if broke is None or v.close(broke - 1) < level or market.bars[broke].time < known:
                continue
            extreme = min(range(broke, i + 1), key=v.low)
            band = v.band(extreme)
            shifts = [p for j, p in v.swing_highs(i, 5) if j < extreme]
            evidence = {
                "overextended": band is not None and v.low(extreme) < band,
                "displacement": any(v.close(j) - v.open(j) >= s["displacement_atr"] * market.atr[j]
                                    for j in range(extreme, i + 1)),
                # A gap left by the fall (high below the low two bars earlier) that price closes back through.
                "ifvg": any(v.high(k) < v.low(k - 2) < v.close(i)
                            for k in range(max(2, broke - s["fvg_search_bars"]), i)),
                "structure_shift": bool(shifts) and v.close(i) > shifts[-1],
            }
            confirmed = all(evidence[c] for c in s["required_confirmations"])
            targets = [("Bollinger middle", market.middle[i]), ("VWAP", market.vwap[i])]
            targets += [(n, p) for n, (p, _) in levels.items() if not n.endswith(kind)]
            ahead = sorted(((n, p) for n, p in targets if p is not None and v.sign * p > v.close(i)),
                           key=lambda t: v.sign * t[1])
            stop = v.sign * (v.low(extreme) - s["stop_buffer_ticks"] * tick)
            found.append(Candidate("amd_reversal", side, i, stop, tuple(ahead), confirmed,
                                   ("amd", side, name, market.days[i], confirmed),
                                   f"swept {name} at {price:.2f}, closed back inside", evidence))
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


DETECTORS = {"amd_reversal": amd_reversal, "trend_pullback_proxy": trend_pullback_proxy}


def detect(market, i, config):
    return [c for name, find in DETECTORS.items() if config["setups"][name]["enabled"]
            for c in find(market, i, config)]
