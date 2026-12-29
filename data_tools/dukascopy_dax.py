"""Download free 1-minute DAX prices from Dukascopy, politely, for old research only. Never for trading.

They fill the years in which histdata.com has no early-morning DAX prices. The files stay in data/, which is off GitHub.
One file at a time, at most 60 a minute, and slower when the server asks for it. Run it again to fetch what is missing.
"""
import argparse
import lzma
import struct
import subprocess
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from bot.market_data import Bar

FOLDER = Path("data/dax-dukascopy")
SITE = "https://datafeed.dukascopy.com/datafeed/DEUIDXEUR/{:%Y}/{:02d}/{:%d}/BID_candles_min_1.bi5"        # January is 00


def weekdays(first, last):
    return [first + timedelta(days=n) for n in range((last - first).days + 1) if (first + timedelta(days=n)).weekday() < 5]


def config(days):
    """What curl should fetch: only files that are not there yet."""
    lines = []
    for d in days:
        path = FOLDER / f"{d}.bi5"
        if not path.exists():
            lines += [f'url = "{SITE.format(d, d.month - 1, d)}"', f'output = "{path}"']
    return "\n".join(lines)


def read_day(path, day):
    """Bid candles. A minute without any trade repeats the last price with volume 0, and is left out."""
    raw = path.read_bytes()
    data = lzma.decompress(raw) if raw else b""
    start, out = datetime(day.year, day.month, day.day, tzinfo=timezone.utc), []
    for at in range(0, len(data), 24):
        seconds, o, c, low, high, volume = struct.unpack(">5if", data[at:at + 24])
        if volume > 0:
            out.append(Bar(start + timedelta(seconds=seconds), o / 1000, high / 1000, low / 1000, c / 1000, 0))
    return out


def load(first, last):
    out = []
    for d in weekdays(first, last):
        path = FOLDER / f"{d}.bi5"
        if path.exists():
            out += read_day(path, d)
    return out


def main(argv=None):
    parser = argparse.ArgumentParser(description="Free DAX prices from Dukascopy")
    parser.add_argument("first", type=date.fromisoformat)
    parser.add_argument("last", type=date.fromisoformat)
    args = parser.parse_args(argv)
    FOLDER.mkdir(parents=True, exist_ok=True)
    wanted = config(weekdays(args.first, args.last))
    if wanted:
        subprocess.run(["curl", "-sS", "--http1.1", "--fail", "--rate", "60/m", "--retry", "8", "--retry-all-errors", "--retry-max-time", "600",
                        "--connect-timeout", "30", "--max-time", "60", "-K", "-"], input=wanted, text=True)
    days = weekdays(args.first, args.last)
    print(f"{sum((FOLDER / f'{d}.bi5').exists() for d in days)} of {len(days)} weekdays from {args.first} to {args.last}", flush=True)


if __name__ == "__main__":
    main()
