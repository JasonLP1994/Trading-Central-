import unittest
from datetime import date, datetime, timedelta

from bot.market_data import Bar
from bot.sessions import windows
from data_tools import setup_d_test as d
from tests.test_demo import prices


class SetupDTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.bars = prices(26)
        cls.spreads = {b.time: 1.0 for b in cls.bars}
        cls.found, cls.skipped = d.overnight(cls.bars, cls.spreads)

    def test_times_days_costs_and_result(self):
        self.assertGreater(len(self.found), 5)
        for t in self.found:
            self.assertLessEqual(t["day"].weekday(), 3)
            self.assertEqual(self.bars[t["from"]].time, windows(t["day"])["new_york"][1])
            if t["exit_reason"] != "stop":
                self.assertEqual(self.bars[t["to"]].time, windows(t["day"] + timedelta(days=1))["new_york"][0])
                entry = self.bars[t["from"]].open + 0.75
                gain = self.bars[t["to"]].open - 0.75 - entry - (entry - 0.75) * 0.07 / 365
                self.assertAlmostEqual(t["r"], gain / (entry - t["stop"]))

    def test_no_weekends_or_holidays(self):
        self.assertFalse(d.can_hold(date(2026, 6, 5)))            # a Friday
        self.assertTrue(d.can_hold(date(2026, 6, 8)))
        self.assertFalse(d.can_hold(date(2026, 12, 24)))          # Christmas Day follows

    def test_stop_and_missing_prices(self):
        t = next(t for t in self.found if t["exit_reason"] != "stop")
        i = t["from"] + 50
        b, bars = self.bars[i], list(self.bars)
        bars[i] = Bar(b.time, b.open, b.high, t["stop"] - 5, b.close, 0)
        hit = next(x for x in d.overnight(bars, self.spreads)[0] if x["day"] == t["day"])
        self.assertEqual((hit["exit_reason"], hit["exit"], hit["to"]), ("stop", t["stop"], i))
        self.assertLess(hit["r"], -1)
        bars = self.bars[:t["to"]] + self.bars[t["to"] + 1:]      # the bar at the next open is missing
        self.assertNotIn(t["day"], [x["day"] for x in d.overnight(bars, self.spreads)[0]])

    def test_later_prices_never_change_the_plan(self):
        t = self.found[-2]
        later = [Bar(b.time, b.open + 900, b.high + 900, b.low + 900, b.close + 900, 0) for b in self.bars[t["from"] + 1:]]
        again = next(x for x in d.overnight(self.bars[:t["from"] + 1] + later, self.spreads)[0] if x["day"] == t["day"])
        self.assertEqual((again["entry"], again["stop"]), (t["entry"], t["stop"]))

    def test_daily_prices_and_marks(self):
        start = datetime(2026, 5, 4, 14, 30)                      # a Monday
        bars = [Bar(start + timedelta(days=k), 100, 102, 98, 101, 0) for k in range(25) if (start + timedelta(days=k)).weekday() < 5]
        nights = d.daily_nights(bars)
        self.assertEqual({t["day"].weekday() for t in nights}, {0, 1, 2, 3})
        self.assertTrue(all((t["entry"], t["stop"], t["exit"]) == (101, 97, 100) for t in nights))
        good = [{"r": r, "day": date(y, 1, 1)} for y in (2024, 2025) for r in [0.2, -0.1] * 40]
        self.assertTrue(all(d.marks(good, [{"r": 1}]).values()))
        self.assertFalse(d.marks(good, [{"r": -1}])["profit on QQQ since 1999"])


if __name__ == "__main__":
    unittest.main()
