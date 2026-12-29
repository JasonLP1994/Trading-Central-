"""Buy and prepare past futures prices from Databento, with a hard spending limit.

    python3 -m data_tools.databento_history cost     --instrument MNQ --start 2025-01-01 --end 2026-12-01
    python3 -m data_tools.databento_history download --instrument MNQ --start ... --end ... --approve-cost 5

`cost` is free and downloads nothing. `download` refuses if the price is above the amount approved,
and never downloads the same request twice. The key is read from DATABENTO_API_KEY, never typed here.
"""
import argparse
import base64
import csv
import json
import os
import urllib.error
import urllib.parse
import urllib.request
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from bot.config import ROOT, SafetyError, load_config
from bot.futures_data import Label, write_label
from bot.market_data import COLUMNS
from bot.sessions import trade_date

BASE = "https://hist.databento.com/v0"
MOST = 25.0      # dollars per download, whatever is approved on the command line


def _request(path, fields, base=BASE):
    # In the cloud workspace the saved key is added outside this program, so a placeholder is sent.
    key = os.environ.get("DATABENTO_API_KEY", "db-placeholder")
    request = urllib.request.Request(f"{base}/{path}", urllib.parse.urlencode(fields).encode())
    request.add_header("Authorization", "Basic " + base64.b64encode(f"{key}:".encode()).decode())
    try:
        return urllib.request.urlopen(request, timeout=300)
    except urllib.error.HTTPError as e:
        if e.code == 401:
            raise SafetyError("Databento did not accept the key. Check that it is saved.") from e
        raise SafetyError(f"Databento refused the request ({e.code}): {e.read(300).decode(errors='replace')}") from e
    except urllib.error.URLError as e:
        raise SafetyError(f"Databento could not be reached: {e.reason}") from e


def query(instrument, start, end):
    """One-minute bars of whichever contract trades most (rolls by volume, prices not adjusted)."""
    return {"dataset": "GLBX.MDP3", "symbols": f"{instrument}.v.0", "stype_in": "continuous",
            "schema": "ohlcv-1m", "start": start.isoformat(), "end": end.isoformat()}


def cost(instrument, start, end, base=BASE):
    with _request("metadata.get_cost", query(instrument, start, end), base) as reply:
        value = json.loads(reply.read())
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not 0 <= value < float("inf"):
        raise SafetyError("Databento did not return a clear price, so nothing was bought")
    return float(value)


def download(instrument, start, end, approved, folder=ROOT / "data", base=BASE):
    raw = Path(folder) / f"databento-{instrument}-{start}-{end}-1m.csv"
    if raw.exists():
        raise SafetyError(f"{raw.name} is already here; use 'convert' instead of paying again")
    price = cost(instrument, start, end, base)
    if price > min(approved, MOST):
        raise SafetyError(f"this costs ${price:.2f}, above the ${min(approved, MOST):.2f} limit. Nothing was bought.")
    fields = {**query(instrument, start, end), "stype_out": "instrument_id", "encoding": "csv",
              "pretty_px": "true", "pretty_ts": "true"}
    partial = raw.with_suffix(".partial")
    with _request("timeseries.get_range", fields, base) as reply, open(partial, "wb") as out:
        while block := reply.read(1 << 20):
            out.write(block)
    partial.rename(raw)
    return raw, price


def convert(raw, instrument, config, out=None):
    """Join 1-minute bars into 5-minute bars and label the file. Returns (path, bars, roll dates)."""
    five, seconds = [], 300
    rolls, contract = [], None
    with open(raw, newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            time = datetime.fromisoformat(row["ts_event"]).astimezone(timezone.utc)
            opened, high, low, close = (float(row[k]) for k in ("open", "high", "low", "close"))
            volume = int(row["volume"])
            stamp = time.timestamp()
            bucket = datetime.fromtimestamp(stamp - stamp % seconds, timezone.utc)
            rolled = contract is not None and row["instrument_id"] != contract
            contract = row["instrument_id"]
            if five and bucket < five[-1][0]:
                raise SafetyError("the download is not in time order")
            if rolled:
                rolls.append(bucket)
            if five and bucket == five[-1][0]:
                bar = five[-1]
                bar[2], bar[3], bar[4], bar[5] = max(bar[2], high), min(bar[3], low), close, bar[5] + volume
            else:
                five.append([bucket, opened, high, low, close, volume])
    if not five:
        raise SafetyError("the download has no bars")
    # Two contracts have different prices, so levels cannot be carried across a change. Leaving out the
    # bar where it happens makes the engine refuse that day, and refuse it as the next day's reference.
    skip = set(rolls)
    out = Path(out or Path(raw).with_name(Path(raw).name.replace("-1m.csv", "-5m.csv")))
    if out == Path(raw) or out.exists():
        raise SafetyError(f"{out.name} already exists; it was not overwritten")
    with open(out, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(COLUMNS)
        writer.writerows([b[0].isoformat(), *b[1:]] for b in five if b[0] not in skip)
    write_label(out, Label(instrument, "CME", "CONTINUOUS", 5, "Databento GLBX.MDP3, 1-minute bars joined", 0), config)
    return out, len(five) - len(skip), [str(trade_date(r)) for r in rolls]


def main(argv=None):
    parser = argparse.ArgumentParser(description="Past futures prices from Databento")
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("cost", "download", "convert"):
        c = commands.add_parser(name)
        c.add_argument("--instrument", required=True, choices=["NQ", "MNQ", "ES", "MES"])
        if name == "convert":
            c.add_argument("--raw", required=True)
            continue
        c.add_argument("--start", required=True, type=date.fromisoformat)
        c.add_argument("--end", required=True, type=date.fromisoformat, help="the first day NOT included")
        if name == "download":
            c.add_argument("--approve-cost", required=True, type=float, help="the most you agree to spend, in dollars")
    args = parser.parse_args(argv)
    try:
        config = load_config()
        if args.command != "convert" and args.end - args.start < timedelta(days=1):
            raise SafetyError("the end must be after the start")
        if args.command == "cost":
            print(f"${cost(args.instrument, args.start, args.end):.2f} for {args.instrument}, {args.start} to {args.end}. "
                  "Nothing was bought.")
            return
        raw = args.raw if args.command == "convert" else None
        if raw is None:
            raw, price = download(args.instrument, args.start, args.end, args.approve_cost)
            print(f"Downloaded {raw.name}. Quoted price: ${price:.2f}")
        out, count, rolls = convert(raw, args.instrument, config)
        print(f"Wrote {out} with {count} five-minute bars. Contract changes on: {', '.join(rolls) or 'none'}")
    except (SafetyError, ValueError, KeyError, OSError) as e:
        parser.exit(2, f"STOPPED: {e}\n")


if __name__ == "__main__":
    main()
