"""Futures price files, with a label file that says exactly what the data is."""
import csv
import json
import math
import random
from dataclasses import asdict, dataclass
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from bot.config import SafetyError
from bot.market_data import COLUMNS, load_csv
from bot.sessions import UTC, is_trading_day, trade_date, windows

MONTHS = {"H": 3, "M": 6, "U": 9, "Z": 12}


@dataclass(frozen=True)
class Label:
    instrument: str          # NQ, MNQ, ES or MES
    exchange: str
    contract: str            # e.g. MNQH2027, or CONTINUOUS (backtests only)
    timeframe_minutes: int
    source: str
    delay_minutes: int       # 0 = real time
    fake: bool = False


@dataclass(frozen=True)
class FuturesData:
    label: Label
    bars: list               # each bar is stamped with its OPENING time, in UTC


def expiry(contract):
    """Third Friday of the contract month. Exchange holidays can move it."""
    first = date(int(contract[-4:]), MONTHS[contract[-5]], 1)
    return first + timedelta(days=(4 - first.weekday()) % 7 + 14)


def check_label(label, config):
    spec = config["instruments"].get(label.instrument)
    if not spec:
        raise SafetyError(f"unknown instrument {label.instrument!r}")
    if label.exchange != spec["exchange"]:
        raise SafetyError(f"{label.instrument} trades on {spec['exchange']}, not {label.exchange}")
    if label.timeframe_minutes != 5:
        raise SafetyError("the setups are defined on 5-minute bars")
    if not label.source.strip() or label.delay_minutes < 0:
        raise SafetyError("the data source and its delay in minutes must be stated")
    if label.contract != "CONTINUOUS":
        root, month, year = label.contract[:-5], label.contract[-5:-4], label.contract[-4:]
        if root != label.instrument or month not in MONTHS or not year.isdigit():
            raise SafetyError(f"contract must look like {label.instrument}H2027, not {label.contract!r}")


def label_path(csv_path):
    return Path(csv_path).with_suffix(".json")


def write_label(csv_path, label, config):
    check_label(label, config)
    label_path(csv_path).write_text(json.dumps(asdict(label), indent=2) + "\n", encoding="utf-8")


def load_futures(csv_path, config, timezone=None):
    path = label_path(csv_path)
    if not path.exists():
        raise SafetyError(f"{path.name} is missing: run 'label-data' first so the data is identified")
    label = Label(**json.loads(path.read_text(encoding="utf-8")))
    check_label(label, config)
    zone = ZoneInfo(timezone) if timezone else None
    bars = load_csv(csv_path, zone)
    if any(b.time.tzinfo is None for b in bars):
        raise SafetyError("timestamps have no time zone: pass --timezone, e.g. America/New_York")
    step, tick = timedelta(minutes=label.timeframe_minutes), config["instruments"][label.instrument]["tick"]
    for b in bars:
        if b.time.timestamp() % step.total_seconds():
            raise SafetyError(f"{b.time} is not the start of a {label.timeframe_minutes}-minute bar")
        if any(abs(p / tick - round(p / tick)) > 1e-6 for p in (b.open, b.high, b.low, b.close)):
            raise SafetyError(f"{b.time}: price is not a multiple of {tick}; is this really {label.instrument}?")
    if any(b.time - a.time < step for a, b in zip(bars, bars[1:])):
        raise SafetyError("bars overlap: the timeframe in the label is wrong")
    if label.contract != "CONTINUOUS" and trade_date(bars[-1].time) > expiry(label.contract):
        raise SafetyError(f"{label.contract} expired on {expiry(label.contract)} but the data goes further")
    return FuturesData(label, bars)


def write_fake_futures(csv_path, config, days=120, seed=11, start=date(2026, 6, 1)):
    """FAKE random bars with realistic hours, to prove the code runs."""
    rng, price, tick = random.Random(seed), 80_000, 0.25   # price counted in ticks
    Path(csv_path).parent.mkdir(parents=True, exist_ok=True)
    with open(csv_path, "w", newline="", encoding="utf-8") as f:
        out = csv.writer(f)
        out.writerow(COLUMNS)
        day, written = start, 0
        while written < days:
            if is_trading_day(day):
                hours = windows(day)
                moment, end = hours["futures_day"]
                if hours["new_york"][1] < end - timedelta(hours=1):
                    end = hours["new_york"][1]             # early close
                while moment < end:
                    active = hours["new_york"][0] <= moment < hours["new_york"][1]
                    size = 70 if active else 25
                    opened = price
                    path = [opened]
                    for _ in range(32):
                        path.append(path[-1] + round(rng.gauss(0, size / math.sqrt(32))))
                    price = path[-1]
                    out.writerow([moment.isoformat(), opened * tick, max(path) * tick, min(path) * tick,
                                  price * tick, rng.randint(2000, 9000) if active else rng.randint(100, 900)])
                    moment += timedelta(minutes=5)
                written += 1
            day += timedelta(days=1)
    write_label(csv_path, Label("MNQ", "CME", "CONTINUOUS", 5, "random numbers", 0, fake=True), config)
