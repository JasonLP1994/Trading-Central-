"""Command line: python -m bot.main --help"""
import argparse
import csv
import json
from datetime import date, datetime
from pathlib import Path

from backtesting.engine import run
from backtesting.metrics import as_table, summarise
from backtesting.performance import compare, report
from bot.briefing import build
from bot.config import SafetyError, approve_rules, load_config
from bot.futures_data import Label, load_futures, write_fake_futures, write_label
from bot.market import Market
from bot.market_data import load_csv, write_sample
from bot.paper import update
from bot.sessions import UK
from bot.signal_engine import SignalEngine
from database.journal import Journal
from database.store import save

ROOT = Path(__file__).resolve().parent.parent


def backtest(args):
    bars, engine = load_csv(args.data), SignalEngine(args.strategy)
    cut = int(len(bars) * 0.7)
    periods = {"First 70% (tuning)": bars[:cut], "Last 30% (unseen)": bars[cut:]}
    run_id = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    results = {}
    for period, part in periods.items():
        trades, curve = run(part, engine, args.cash)
        results[period] = summarise(trades, curve, args.cash)
        if args.save:
            save(run_id, args.strategy, period, trades)
    report = (f"# Backtest: {args.strategy}\n\nData: {Path(args.data).name}, "
              f"{bars[0].time} to {bars[-1].time}\n\n{as_table(results)}\n\n"
              "Simulated, after fees and slippage. Past results do not predict future results.\n")
    out = ROOT / "reports" / f"{run_id}-{args.strategy}.md"
    out.write_text(report)
    print(report + f"\nSaved to {out}")


def fake_futures(args):
    write_fake_futures(ROOT / "data" / "fake-futures.csv", load_config())
    print("Wrote data/fake-futures.csv (FAKE random prices)")


def label_data(args):
    write_label(args.data, Label(args.instrument, "CME", args.contract, 5, args.source, args.delay), load_config())
    print("Labelled. Check that every detail matches the chart you exported.")


def write_trades(path, baseline):
    """Every opportunity, traded or not, for checking by hand."""
    columns = ["signal_id", "signal_time", "contract", "session", "setup", "side", "regime", "checklist", "status",
               "entry_time", "entry", "stop", "target", "target_name", "ratio", "contracts", "exit_time", "exit",
               "exit_reason", "pnl", "r", "checks"]
    with open(path, "w", newline="", encoding="utf-8") as f:
        out = csv.DictWriter(f, columns, extrasaction="ignore")
        out.writeheader()
        for records in baseline.values():
            out.writerows({**r, "checks": "; ".join(f"{n}={s} ({d})" for n, s, d in r["checks"])} for r in records)


def compare_setups(args):
    config = load_config()
    data = load_futures(args.data, config, args.timezone)
    rows, baseline = compare(data, config)
    text = report(data, rows, baseline, config["version"])
    stem = ROOT / "reports" / f"{datetime.now():%Y%m%d-%H%M%S-%f}-comparison"
    stem.with_suffix(".md").write_text(text, encoding="utf-8")
    summary = {"created": stem.name[:15], "fake": data.label.fake, "source": data.label.source,
               "contract": data.label.contract, "rules": config["version"], "rows": rows}
    (ROOT / "reports" / "latest-comparison.json").write_text(json.dumps(summary), encoding="utf-8")
    write_trades(stem.with_suffix(".csv"), baseline)
    print(text + f"\nSaved to {stem}.md, with every opportunity in the .csv next to it")


def paper(args):
    result = update(args.data, load_config(), Journal(), args.timezone)
    waiting = [r for r in result["records"] if r["status"] in ("WAIT", "OPEN", "READY")]
    print(f"{result['contract']}: last finished bar {result['last_bar'].astimezone(UK):%a %d %b %H:%M} UK, "
          f"{result['age_minutes']} minutes old.")
    if result["stale"]:
        print("STALE DATA: no new paper trade can start from this file. Export a newer one.")
    print(f"{len(result['records'])} opportunities in the journal from this file, {len(waiting)} waiting or open.")


def brief(args):
    config, market = load_config(), None
    if args.data:
        market = Market(load_futures(args.data, config, args.timezone), config)
    out = ROOT / "reports" / f"briefing-{args.date}.md"
    if out.exists():
        raise SafetyError(f"{out.name} already exists. Rename it first if you want a new one.")
    out.write_text(build(args.date, market), encoding="utf-8")
    print(f"Wrote {out}")


def dashboard(args):
    from dashboard.server import serve
    load_config()
    serve(args.data, args.timezone, args.port, args.lan)


def approve(args):
    print(f"Rules approved as v{approve_rules(args.note)} and noted in config/CHANGELOG.md")


def main(argv=None):
    parser = argparse.ArgumentParser(description="Trading Lab (paper trading only)")
    commands = parser.add_subparsers(dest="command", required=True)

    def command(name, action, help, data=None):
        c = commands.add_parser(name, help=help)
        c.set_defaults(action=action)
        if data is not None:
            c.add_argument("--data", required=data, help="CSV of 5-minute futures bars")
            c.add_argument("--timezone", help="only if the file's times have no zone, e.g. America/New_York")
        return c

    command("fake-futures", fake_futures, "write FAKE futures data for trying things out")
    c = command("label-data", label_data, "record exactly what a price file contains")
    c.add_argument("--data", required=True)
    c.add_argument("--instrument", required=True, choices=["NQ", "MNQ", "ES", "MES"])
    c.add_argument("--contract", required=True, help="e.g. MNQH2027, or CONTINUOUS for backtests")
    c.add_argument("--source", required=True, help="e.g. TradingView export")
    c.add_argument("--delay", required=True, type=int, help="minutes the data is delayed; 0 = real time")
    command("compare", compare_setups, "backtest each setup alone and test each filter", data=True)
    command("paper", paper, "update the paper-trading journal from a price file", data=True)
    c = command("brief", brief, "write the daily briefing", data=False)
    c.add_argument("--date", type=date.fromisoformat, default=datetime.now(UK).date())
    c = command("dashboard", dashboard, "open the dashboard", data=False)
    c.add_argument("--port", type=int, default=8765)
    c.add_argument("--lan", action="store_true", help="also allow your iPad on the same Wi-Fi")
    c = command("approve-rules", approve, "approve a reviewed change to rules or limits")
    c.add_argument("--note", required=True)

    commands.add_parser("sample-data", help="simple demo: write fake practice data")
    test = commands.add_parser("backtest", help="simple demo: test a textbook strategy")
    test.add_argument("--strategy", required=True)
    test.add_argument("--data", required=True, help="CSV of price bars")
    test.add_argument("--cash", type=float, default=10_000.0)
    test.add_argument("--save", action="store_true", help="record the trades in the database")
    args = parser.parse_args(argv)
    if args.command == "sample-data":
        write_sample(ROOT / "data" / "sample.csv")
        print("Wrote data/sample.csv (fake random prices)")
        return
    if args.command == "backtest" and args.cash <= 0:
        parser.error("--cash must be above 0")
    try:
        (backtest if args.command == "backtest" else args.action)(args)
    except (ValueError, OSError, SafetyError) as e:
        parser.exit(2, f"STOPPED: {e}\n")


if __name__ == "__main__":
    main()
