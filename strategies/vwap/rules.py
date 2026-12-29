from bot.signal_engine import Signal

PARAMS = {"warmup": 12, "swing": 6, "reward": 2.0}
LOOKBACK = 1440  # one full day of 1-minute bars


def vwap(bars):
    volume = sum(b.volume for b in bars)
    if not volume:
        return None
    return sum((b.high + b.low + b.close) / 3 * b.volume for b in bars) / volume


def generate(bars, p):
    today = bars[-1].time.date()
    day = [b for b in bars if b.time.date() == today]
    if len(day) < p["warmup"]:
        return None
    old, new = vwap(day[:-1]), vwap(day)
    if old is None or new is None:
        return None
    before, now = day[-2].close, day[-1].close
    swing = day[-p["swing"]:]
    if before < old and now > new:
        stop = min(b.low for b in swing)
        if stop < now:
            return Signal("long", stop, now + p["reward"] * (now - stop), "closed back above VWAP")
    if before > old and now < new:
        stop = max(b.high for b in swing)
        if stop > now:
            return Signal("short", stop, now - p["reward"] * (stop - now), "closed back below VWAP")
    return None
