import copy
import tempfile
import unittest
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from pathlib import Path

from bot.config import load_config
from bot.market_data import Bar
from bot.futures_data import FuturesData, Label, load_futures, write_fake_futures
from bot.market import Market
from data_tools import setup_a_test as a
from data_tools.oanda_backtest import NAME, settings

START = datetime(2026, 6, 9, 22, tzinfo=timezone.utc)


def market(path, config, mirror=False):
    """Bars that open at the last close; each step is (close, extra wick low)."""
    bars, last = [], path[0][0]
    for n, (close, wick) in enumerate(path):
        o, c, low, high = last, close, min(last, close) - wick, max(last, close) + 1
        last = close
        if mirror:
            o, c, low, high = 40000 - o, 40000 - c, 40000 - high, 40000 - low
        bars.append(Bar(START + timedelta(minutes=5 * n), o, high, low, c, 100))
    return Market(FuturesData(Label(NAME, "OANDA", "CFD", 5, "made up", 0), bars), config)


# Flat, a low, a rise, a higher low, a strong rise, then a pullback to the middle band and a turn up.
PATH = ([(20000, 1)] * 30 + [(19994, 1), (19990, 1), (19986, 3), (19994, 1), (20010, 1), (20022, 1), (20030, 1)]
        + [(20014, 1), (19995, 3), (20008, 1), (20020, 1), (20026, 1)] + [(20030 + 8 * n, 1) for n in range(8)]
        + [(20076, 1), (20066, 1), (20056, 1), (20048, 1), (20042, 1), (20037, 2), (20058, 1), (20066, 1)])


class SetupATests(unittest.TestCase):
    def setUp(self):
        self.config = settings(load_config(), 1.0)

    def find(self, m, side):
        return [p for i in range(len(m.bars)) if (p := a.pattern(m, i, side))]

    def test_long_pattern_and_exact_mirror(self):
        m = market(PATH, self.config)
        found = self.find(m, "long")
        self.assertTrue(found)
        p = found[0]
        bars = m.bars
        self.assertEqual((bars[p.first].low, bars[p.second].low), (19983, 19992))
        top = max(range(p.first, p.index + 1), key=lambda j: bars[j].high)
        line = 19983 + (19992 - 19983) / (p.second - p.first) * (top - p.first)
        self.assertAlmostEqual(p.target, 2 * bars[top].high - line, delta=0.25)
        self.assertEqual(p.stop, min(b.low for b in bars[top + 1:p.index + 1]) - 1)
        mirror = self.find(market(PATH, self.config, mirror=True), "short")
        self.assertEqual([(q.index, 40000 - q.stop, 40000 - q.target) for q in mirror],
                         [(q.index, q.stop, q.target) for q in found])

    def test_weak_move_or_broken_line_is_ignored(self):
        strong = a.STRONG_ATR
        self.addCleanup(setattr, a, "STRONG_ATR", strong)
        a.STRONG_ATR = 100
        self.assertEqual(self.find(market(PATH, self.config), "long"), [])
        a.STRONG_ATR = strong
        broken = PATH[:-3] + [(19990, 1), (20058, 1), (20066, 1)]
        self.assertEqual(self.find(market(broken, self.config), "long"), [])

    def test_close_beyond_the_line_exits_at_the_next_open(self):
        m = market(PATH + [(20060, 1), (20050, 1), (20047, 1), (20046, 1)], self.config)
        p = replace(self.find(m, "long")[0], stop=19000, target=30000)
        p = replace(p, line=(p.index, 20055, 0))
        broker = a.FuturesBroker(self.config, NAME, 50000)
        broker.open(a.Position("t", "long", 1, m.bars[p.index + 1].time, 20058, p.stop, p.target, 100))
        j, result = a._follow(m, broker, p)
        self.assertEqual(result["exit_reason"], "closed beyond the line")
        self.assertLess(m.bars[j - 1].close, 20055)
        self.assertEqual(result["exit"], m.bars[j].open - broker.slippage)

    def test_later_bars_never_change_earlier_signals_and_limits_hold(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "fake.csv"
            write_fake_futures(path, load_config(), days=60)
            data = load_futures(path, load_config())
        config = copy.deepcopy(load_config())
        whole = Market(data, config)
        found = a.signals(whole)
        self.assertGreater(len(found), 5)
        cut = found[len(found) // 2][0].index + 1
        self.assertEqual(a.signals(Market(FuturesData(data.label, data.bars[:cut]), config)),
                         [x for x in found if x[0].index < cut])
        trades, _ = a.trade(whole, found, 1.0)
        for x, y in zip(trades, trades[1:]):
            self.assertLessEqual(x["exit_time"], y["entry_time"])
        for t in trades:
            self.assertGreaterEqual(t["ratio"], 1)
            self.assertLessEqual(t["number"], 2)

    def test_pass_mark(self):
        def s(r): return a.summary([{"r": x, "day": n} for n, x in enumerate(r)])
        self.assertTrue(a.passed(s([2, -1] * 60)))
        self.assertFalse(a.passed(s([2, -1] * 40)))               # too few
        self.assertFalse(a.passed(s([-0.1] * 115 + [10] * 5)))    # a few lucky trades


if __name__ == "__main__":
    unittest.main()
