import tempfile
import unittest
from datetime import timedelta
from pathlib import Path

from bot.config import load_config
from bot.futures_data import FuturesData, load_futures, write_fake_futures
from bot.market import Market
from bot.market_data import Bar
from data_tools import setup_e_test as e


class SetupETests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "fake.csv"
            write_fake_futures(path, load_config(), days=60)
            cls.data = load_futures(path, load_config())
        cls.config = load_config()
        cls.market = Market(cls.data, cls.config)
        cls.found, _ = e.trades(cls.market)

    def test_every_trade_follows_the_rules(self):
        bars, m = self.data.bars, self.market
        index = {b.time: i for i, b in enumerate(bars)}
        self.assertGreater(len(self.found), 10)
        self.assertEqual(len({t["day"] for t in self.found}), len(self.found))
        self.assertEqual({(t["side"], t["kind"]) for t in self.found},
                         {(s, k) for s in ("long", "short") for k in ("gap", "retest")})
        for t in self.found:
            i, k, start = index[t["entry_time"]] - 1, index[t["broke"]], m.windows[t["day"]]["new_york"][0]
            s = 1 if t["side"] == "long" else -1
            # turn shorts upside down, so one set of checks covers both
            up = lambda b: (s * b.open, max(s * b.high, s * b.low), min(s * b.high, s * b.low), s * b.close)
            line = max(up(b)[1] for b in bars if start <= b.time < start + timedelta(minutes=15))
            self.assertGreaterEqual(t["broke"], start + timedelta(minutes=15))
            self.assertTrue(up(bars[k])[3] > line >= up(bars[k - 1])[3])
            self.assertTrue(all(up(b)[3] > line for b in bars[k:i + 1]))
            if t["kind"] == "gap":
                self.assertIn(i - k, (0, 1))
                self.assertGreater(up(bars[i])[2], up(bars[i - 2])[1])
                low = up(bars[i - 1])[2]
            else:
                self.assertGreater(i, k)
                self.assertLessEqual(up(bars[i])[2], line)
                self.assertGreater(up(bars[i])[3], up(bars[i])[0])
                low = min(up(b)[2] for b in bars[k + 1:i + 1])
            self.assertAlmostEqual(s * t["stop"], low - 1)
            self.assertLessEqual(t["entry_time"], start + timedelta(hours=2))
            self.assertAlmostEqual(s * (t["target"] - t["entry"]) / (s * (t["entry"] - t["stop"])), 2, delta=0.6)
            self.assertLess(t["exit_time"], m.windows[t["day"]]["new_york"][1])

    def test_shorts_are_the_mirror_of_longs(self):
        flip = [Bar(b.time, 200000 - b.open, 200000 - b.low, 200000 - b.high, 200000 - b.close, b.volume)
                for b in self.data.bars]
        other, _ = e.trades(Market(FuturesData(self.data.label, flip), self.config))
        self.assertEqual([(t["day"], t["side"], t["kind"], round(t["r"], 6)) for t in other],
                         [(t["day"], "short" if t["side"] == "long" else "long", t["kind"], round(t["r"], 6))
                          for t in self.found])

    def test_later_bars_never_change_the_entry(self):
        for t in self.found[len(self.found) // 2:][:3]:
            cut = [b for b in self.data.bars if b.time <= t["entry_time"]]
            last = e.trades(Market(FuturesData(self.data.label, cut), self.config))[0][-1]
            for k in ("entry_time", "entry", "stop", "target", "kind"):
                self.assertEqual(last[k], t[k])


if __name__ == "__main__":
    unittest.main()
