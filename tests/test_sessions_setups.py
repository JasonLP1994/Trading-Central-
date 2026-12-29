import unittest
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from bot.market_data import Bar
from bot.sessions import UTC
from data_tools import sessions_test as s

START, SHARE = datetime(2026, 6, 9, tzinfo=UTC), 0.0001


def day(points, flip=False):
    """5-minute candles on straight lines between (candle, price) points. The range before the open is 990 to 1010."""
    points = [(-72, 1000), (-60, 990), (-40, 1010), (-10, 1000)] + points
    out, prev = {}, 1000
    for k in range(-72, 73):
        price = points[-1][1]
        for (a, p), (b, q) in zip(points, points[1:]):
            if a <= k < b:
                price = p + (q - p) * (k + 1 - a) / (b - a)
        row = prev, max(prev, price), min(prev, price), price
        prev = price
        out[k] = Bar(START + k * timedelta(minutes=5), *((2000 - row[0], 2000 - row[2], 2000 - row[1], 2000 - row[3]) if flip else row), 0)
    return out


BREAK = [(0, 1000), (10, 1020), (40, 1060)]
FAKE = [(0, 1000), (5, 1015), (9, 1005), (30, 985)]


class SessionTests(unittest.TestCase):
    def test_break(self):
        c = day(BREAK)
        t = s.day_trade(c, ("Break", "2R", "all"), None, SHARE)
        self.assertEqual((t["sign"], t["stop"]), (1, 1000))
        self.assertGreater(c[t["in"] - 1].close, 1010)
        self.assertLessEqual(c[t["in"] - 2].close, 1010)
        self.assertAlmostEqual(t["r"], 2)
        self.assertEqual(s.day_trade(c, ("Break", "end", "all"), None, SHARE)["out"], 72)
        t = s.day_trade(day([(0, 1000), (10, 1020), (20, 990)]), ("Break", "2R", "all"), None, SHARE)
        self.assertAlmostEqual(t["r"], -1)

    def test_fake(self):
        c = day(FAKE)
        t = s.day_trade(c, ("Fake", "far side", "all"), None, SHARE)
        self.assertEqual(t["sign"], -1)
        self.assertAlmostEqual(t["stop"], 1015 + SHARE * 1000)
        price = c[t["in"]].open - SHARE * 1000
        self.assertAlmostEqual(t["r"], (price - 990) / t["risk"])
        self.assertIsNone(s.day_trade(day(BREAK), ("Fake", "middle", "all"), None, SHARE))
        self.assertIsNone(s.day_trade(day([(0, 1000), (3, 1000)]), ("Break", "2R", "all"), None, SHARE))

    def test_trend_mirror_and_no_later_prices(self):
        for points in (BREAK, FAKE):
            for v in s.VERSIONS:
                one = s.day_trade(day(points), v, 1 if points is BREAK else -1, SHARE)
                two = s.day_trade(day(points, True), v, -1 if points is BREAK else 1, SHARE)
                self.assertEqual(one is None, two is None)
                if one:
                    self.assertAlmostEqual(one["r"], two["r"], 6)
                    cut = {k: b for k, b in day(points).items() if k <= one["out"]}
                    self.assertAlmostEqual(s.day_trade(cut, v, 1 if points is BREAK else -1, SHARE)["r"], one["r"])
                    if v[2] == "trend":
                        self.assertIsNone(s.day_trade(day(points), v, -one["sign"], SHARE))

    def test_local_days(self):
        for zone, h, m, name in (("Asia/Tokyo", 9, 0, "Tokyo"), ("Europe/London", 8, 0, "London"), ("America/New_York", 9, 30, "New York")):
            for month in (1, 7):
                opens = datetime(2025, month, 15, h, m, tzinfo=ZoneInfo(zone)).astimezone(UTC)
                bars = [Bar(opens + k * timedelta(minutes=5), 1, 1, 1, 1, 0) for k in range(-80, 80)]
                got = s.local_days(bars, *s.TIMES[name])[date(2025, month, 15)]
                self.assertEqual((min(got), max(got), got[0].time), (-72, 72, opens), (name, month))
                self.assertTrue(s.whole(got))
        self.assertEqual(len(set(s.VERSIONS)), 8)


if __name__ == "__main__":
    unittest.main()
