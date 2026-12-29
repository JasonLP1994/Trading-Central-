"""Command line: python -m bot.main --help"""
import argparse
from datetime import datetime
from pathlib import Path

from backtesting.engine import run
from backtesting.metrics import as_table, summarise
from bot.market_data import load_csv, write_sample
from bot.signal_engine import SignalEngine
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


def main(argv=None):
    parser = argparse.ArgumentParser(description="Trading Lab (paper trading only)")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("sample-data", help="write fake practice data to data/sample.csv")
    test = commands.add_parser("backtest", help="test a strategy on past prices")
    test.add_argument("--strategy", required=True)
    test.add_argument("--data", required=True, help="CSV of price bars")
    test.add_argument("--cash", type=float, default=10_000.0)
    test.add_argument("--save", action="store_true", help="record the trades in the database")
    args = parser.parse_args(argv)
    if args.command == "sample-data":
        write_sample(ROOT / "data" / "sample.csv")
        print("Wrote data/sample.csv (fake random prices)")
        return
    if args.cash <= 0:
        parser.error("--cash must be above 0")
    try:
        backtest(args)
    except (ValueError, OSError) as e:
        parser.error(str(e))


if __name__ == "__main__":
    main()
