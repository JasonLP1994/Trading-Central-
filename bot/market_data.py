"""Load and check price bars."""
import csv
import math
import random
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path

COLUMNS = ("timestamp", "open", "high", "low", "close", "volume")


@dataclass(frozen=True)
class Bar:
    time: datetime
    open: float
    high: float
    low: float
    close: float
    volume: float


def parse_time(text, zone=None):
    """ISO text or Unix seconds. With `zone`, plain times are read in it; aware times become UTC."""
    if text.strip().isdigit():
        return datetime.fromtimestamp(int(text), timezone.utc)
    time = datetime.fromisoformat(text)
    if time.tzinfo is None and zone:
        time = time.replace(tzinfo=zone)
    return time.astimezone(timezone.utc) if time.tzinfo else time


def load_csv(path, zone=None):
    """Read bars from a CSV and reject bad data instead of guessing."""
    bars = []
    with open(path, newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        names = [n.strip().lower() for n in reader.fieldnames or ()]
        reader.fieldnames = ["timestamp" if n in ("time", "ts_event") else n for n in names]
        missing = set(COLUMNS) - set(reader.fieldnames or ())
        if missing:
            raise ValueError(f"{path} is missing columns: {', '.join(sorted(missing))}")
        for row in reader:
            line = reader.line_num
            try:
                bar = Bar(parse_time(row["timestamp"], zone),
                          *(float(row[c]) for c in COLUMNS[1:]))
            except (AttributeError, TypeError, ValueError) as e:
                raise ValueError(f"{path} line {line}: {e}") from e
            prices = (bar.open, bar.high, bar.low, bar.close)
            if not all(math.isfinite(v) for v in (*prices, bar.volume)):
                raise ValueError(f"{path} line {line}: values must be real numbers")
            if min(prices) <= 0 or bar.volume < 0:
                raise ValueError(f"{path} line {line}: prices must be above 0 and volume not negative")
            if bar.high != max(prices) or bar.low != min(prices):
                raise ValueError(f"{path} line {line}: high/low do not contain open/close")
            if bars and bar.time <= bars[-1].time:
                raise ValueError(f"{path} line {line}: timestamps must go up with no repeats")
            bars.append(bar)
    if not bars:
        raise ValueError(f"{path} has no price rows")
    return bars


def write_sample(path, count=5000, seed=7):
    """Write FAKE random 5-minute bars, for checking that the code runs."""
    rng = random.Random(seed)
    time, price = datetime(2026, 1, 5), 100.0
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="") as f:
        out = csv.writer(f)
        out.writerow(COLUMNS)
        for _ in range(count):
            close = price * (1 + rng.gauss(0, 0.001))
            high = max(price, close) * (1 + abs(rng.gauss(0, 0.0004)))
            low = min(price, close) * (1 - abs(rng.gauss(0, 0.0004)))
            out.writerow([time.isoformat(), price, high, low, close, rng.randint(100, 1000)])
            time, price = time + timedelta(minutes=5), close
