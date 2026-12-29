import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path

from backtesting.engine import run
from backtesting.metrics import summarise
from bot.execution import Costs, PaperBroker
from bot.market_data import Bar, load_csv, write_sample
from bot.risk_manager import RiskManager
from bot.signal_engine import Signal, SignalEngine
from database.store import save

START = datetime(2026, 1, 5)
FREE = Costs(0, 0)


def bar(i, o, h, l, c):
    return Bar(START + timedelta(minutes=5 * i), o, h, l, c, 100)


class Once:
    """Gives one signal, at bar 0."""
    def __init__(self, signal):
        self.signal = signal

    def check(self, bars, i):
        return self.signal if i == 0 else None


class EngineTests(unittest.TestCase):
    def test_fills_next_open_and_hits_target(self):
        bars = [bar(0, 100, 100, 100, 100), bar(1, 101, 102, 100, 101), bar(2, 101, 112, 101, 110)]
        trades, curve = run(bars, Once(Signal("long", 91, 111, "t")), costs=FREE)
        self.assertEqual((trades[0].entry, trades[0].exit), (101, 111))
        self.assertAlmostEqual(trades[0].r, 1)
        self.assertAlmostEqual(curve[-1], 10_050)

    def test_stop_wins_when_bar_hits_both(self):
        bars = [bar(0, 100, 100, 100, 100), bar(1, 100, 120, 80, 100)]
        trades, _ = run(bars, Once(Signal("long", 90, 110, "t")), costs=FREE)
        self.assertEqual(trades[0].exit_reason, "stop")
        self.assertAlmostEqual(trades[0].pnl, -50)

    def test_gap_through_stop_fills_at_open(self):
        bars = [bar(0, 100, 100, 100, 100), bar(1, 100, 101, 99, 100), bar(2, 120, 121, 119, 120)]
        trades, _ = run(bars, Once(Signal("short", 110, 90, "t")), costs=FREE)
        self.assertEqual(trades[0].exit, 120)
        self.assertAlmostEqual(trades[0].r, -2)

    def test_gap_past_stop_before_entry_is_skipped(self):
        bars = [bar(0, 100, 100, 100, 100), bar(1, 80, 81, 79, 80)]
        self.assertEqual(run(bars, Once(Signal("long", 90, 110, "t")))[0], [])

    def test_cash_matches_trades_with_costs(self):
        broker = PaperBroker(1000)
        broker.open(Signal("short", 110, 90, "t"), 2, 100, START)
        broker.close(90, START, "target")
        self.assertAlmostEqual(broker.cash, 1000 + broker.trades[0].pnl)
        self.assertLess(broker.trades[0].pnl, 20)


class RiskTests(unittest.TestCase):
    signal = Signal("long", 90, 120, "t")

    def test_limits(self):
        risk = RiskManager()
        risk.new_bar(START, 10_000)
        self.assertAlmostEqual(risk.size(self.signal, 100, 10_000), 5)
        self.assertEqual(risk.size(self.signal, 100, 9_800), 0)
        tight = Signal("long", 99.99, 120, "t")
        self.assertAlmostEqual(risk.size(tight, 100, 10_000), 100)
        for _ in range(5):
            risk.opened()
        self.assertEqual(risk.size(self.signal, 100, 10_000), 0)
        risk.new_bar(START + timedelta(days=1), 9_800)
        self.assertGreater(risk.size(self.signal, 100, 9_800), 0)


class DataAndRulesTests(unittest.TestCase):
    def test_strategies_run_and_never_see_the_future(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "s.csv"
            write_sample(path, 1500)
            bars = load_csv(path)
            for name in ("bollinger", "vwap"):
                with self.subTest(name):
                    engine = SignalEngine(name)
                    trades, curve = run(bars, engine)
                    self.assertTrue(trades)
                    result = summarise(trades, curve, 10_000)
                    self.assertAlmostEqual(curve[-1], 10_000 * (1 + result["net_return"]))
                    for i in range(0, 1000, 50):
                        self.assertEqual(engine.check(bars, i), engine.check(bars[:i + 1], i))
            save("run", "vwap", "all", trades, Path(folder) / "t.db")

    def test_bad_data_is_rejected(self):
        head = "timestamp,open,high,low,close,volume\n"
        bad = ["2026-01-05,10,9,8,9,1\n", "2026-01-05,10,11,9,nan,1\n",
               "2026-01-05,1,1,1,1,1\n2026-01-05,1,1,1,1,1\n", ""]
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "b.csv"
            for rows in bad:
                with self.subTest(rows):
                    path.write_text(head + rows)
                    self.assertRaises(ValueError, load_csv, path)

    def test_uncoded_strategy_is_refused(self):
        self.assertRaisesRegex(ValueError, "no coded rules", SignalEngine, "fabio")


if __name__ == "__main__":
    unittest.main()
