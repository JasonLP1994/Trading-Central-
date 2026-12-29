import re
import unittest

from bot.config import RULE_FILES, load_config
from bot.market_data import Bar
from data_tools import practice
from tests.test_demo import prices


class PracticeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.bars = prices(26)
        cls.data = practice.build(cls.bars, {b.time: 1.0 for b in cls.bars}, load_config())
        cls.charts = practice.Charts(cls.bars)

    def test_setup_rounds_stop_at_the_signal_and_match_the_prices(self):
        rounds = self.data["setups"]
        self.assertGreater(len(rounds), 8)
        self.assertEqual(len({r["id"] for r in rounds}), len(rounds))
        index = {f"{b.time:%Y%m%d%H%M}": i for i, b in enumerate(self.bars)}
        for r in rounds:
            entry = index[r["id"][1:]]
            base = self.bars[entry - 1].close
            self.assertEqual(r["main"][r["seen"] * 4 - 1], 0)                 # the last candle seen ends at zero
            self.assertEqual(r["main"][r["seen"] * 4], round((self.bars[entry].open - base) * 10))
            self.assertEqual((r["hour"][-1], r["day"][-1]), (0, 0))           # the background ends there too
            up = r["side"] == "long"
            self.assertTrue(r["stop"] < r["entry"] < r["target"] if up else r["stop"] > r["entry"] > r["target"])
            if r["setup"] == "C":
                self.assertGreater(0 if up else r["range"][1], r["range"][0] if up else 0)

    def test_background_never_uses_later_prices(self):
        for last in (3000, 4321):
            cut = self.bars[:last + 1]
            self.assertEqual(self.charts.hourly(last), practice.by_hour(cut)[-practice.HOURS:])
            self.assertEqual(self.charts.daily(last), practice.by_day(cut)[-practice.DAYS:])

    def test_drawing_moments_never_use_later_prices(self):
        hours = self.charts.hours
        found = practice.moments(hours)
        self.assertTrue(found)
        i = found[len(found) // 2]
        later = [Bar(b.time, 1, 1, 1, 1, 0) for b in hours[i + 1:]]
        self.assertEqual([x for x in practice.moments(hours[:i + 1] + later) if x <= i], [x for x in found if x <= i])
        for r in self.data["drawings"]:
            self.assertEqual((r["main"][r["seen"] * 4 - 1], r["day"][-1]), (0, 0))
            self.assertEqual(len(r["main"]) // 4, practice.HOURS + practice.FUTURE_HOURS)

    def test_page_is_private_and_cannot_trade(self):
        text = practice.page(self.data)
        self.assertNotIn("/*DATA*/null", text)
        self.assertIsNone(re.search(r"https?://|fetch\(|XMLHttp|WebSocket|<script src", text))
        self.assertIn("No broker, no orders", text)
        self.assertEqual(practice.OUTPUT.parent.name, "data")                 # kept off GitHub
        self.assertFalse([f for f in RULE_FILES if "practice" in f])


if __name__ == "__main__":
    unittest.main()
