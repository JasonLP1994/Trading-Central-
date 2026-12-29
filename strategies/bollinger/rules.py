from statistics import fmean, pstdev

from bot.signal_engine import Signal

PARAMS = {"length": 20, "width": 2.0, "stop": 1.0}
LOOKBACK = 200


def bands(closes, p):
    window = closes[-p["length"]:]
    mid, dev = fmean(window), pstdev(window)
    return mid, dev, mid - p["width"] * dev, mid + p["width"] * dev


def generate(bars, p):
    if len(bars) < p["length"] + 1:
        return None
    closes = [b.close for b in bars[-p["length"] - 1:]]
    _, _, old_low, old_high = bands(closes[:-1], p)
    mid, dev, low, high = bands(closes, p)
    before, now = closes[-2:]
    if before < old_low and low < now < mid:
        return Signal("long", now - p["stop"] * dev, mid, "closed back above lower band")
    if before > old_high and mid < now < high:
        return Signal("short", now + p["stop"] * dev, mid, "closed back below upper band")
    return None
