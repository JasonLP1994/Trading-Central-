import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path

from bot.config import load_config
from bot.futures_data import FuturesData, load_futures, write_fake_futures
from bot.market import Market
from bot.market_data import Bar
from data_tools import setup_c_test as c


class SetupCTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "fake.csv"
            write_fake_futures(path, load_config(), days=60)
            cls.data = load_futures(path, load_config())
        cls.config = load_config()
        cls.market = Market(cls.data, cls.config)
        cls.found, _ = c.trades(cls.market)

    def test_every_trade_follows_the_rules(self):
        m, index = self.market, {b.time: i for i, b in enumerate(self.data.bars)}
        self.assertGreater(len(self.found), 10)
        self.assertEqual(len({t["day"] for t in self.found}), len(self.found))
        self.assertEqual({t["side"] for t in self.found}, {"long", "short"})
        for t in self.found:
            i, start = index[t["entry_time"]] - 1, m.windows[t["day"]]["new_york"][0]
            opening = [b for b in self.data.bars if start <= b.time < start + timedelta(minutes=15)]
            high, low = max(b.high for b in opening), min(b.low for b in opening)
            up = t["side"] == "long"
            self.assertEqual(m.trend_1h(i), 1 if up else -1)
            self.assertTrue(m.bars[i].close > high if up else m.bars[i].close < low)
            self.assertEqual(t["stop"], low - 1 if up else high + 1)
            self.assertGreater(t["entry_time"], start + timedelta(minutes=15))
            self.assertLessEqual(t["entry_time"], start + timedelta(minutes=135))
            self.assertAlmostEqual(abs(t["target"] - t["entry"]) / abs(t["entry"] - t["stop"]), 2, delta=0.3)
            self.assertLess(t["exit_time"], m.windows[t["day"]]["new_york"][1])

    def test_shorts_are_the_mirror_of_longs(self):
        flip = [Bar(b.time, 200000 - b.open, 200000 - b.low, 200000 - b.high, 200000 - b.close, b.volume)
                for b in self.data.bars]
        other, _ = c.trades(Market(FuturesData(self.data.label, flip), self.config))
        self.assertEqual([(t["day"], t["side"], round(t["r"], 6)) for t in other],
                         [(t["day"], "short" if t["side"] == "long" else "long", round(t["r"], 6)) for t in self.found])

    def test_later_bars_never_change_the_entry(self):
        t = self.found[len(self.found) // 2]
        cut = [b for b in self.data.bars if b.time <= t["entry_time"]]
        last = c.trades(Market(FuturesData(self.data.label, cut), self.config))[0][-1]
        self.assertEqual([last[k] for k in ("entry_time", "entry", "stop", "target")],
                         [t[k] for k in ("entry_time", "entry", "stop", "target")])

    def test_marks(self):
        def t(*groups):
            return [{"r": r, "day": date(y, 1, 1)} for y, rs in groups for r in rs]
        good = [2, -1] * 20
        self.assertTrue(all(c.marks(t((2024, good), (2025, good), (2026, good))).values()))
        self.assertFalse(c.marks(t((2024, good), (2025, [-1] * 5), (2026, [-1])))["profit in 2 of 3 years"])
        self.assertFalse(c.marks(t((2024, [-0.1] * 99), (2025, [9] * 5)))["profit without best 5"])
        self.assertFalse(c.marks(t((2024, good)))["100 trades"])


if __name__ == "__main__":
    unittest.main()
