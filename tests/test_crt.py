import unittest
from datetime import date

from bot.market_data import Bar
from bot.sessions import windows
from data_tools import crt_test as c
from data_tools.minute_prices import MINUTE

DAY = date(2026, 6, 9)
OPEN = windows(DAY)["new_york"][0]
C = 0.5


def chart(points, flip=False):
    """1-minute candles along straight lines between (minute after the open, price) points, flat at both ends."""
    out, prev = {}, points[0][1]
    for k in range(-180, 390):
        price = points[-1][1] if k >= points[-1][0] else points[0][1]
        for (a, p), (b, q) in zip(points, points[1:]):
            if a <= k < b:
                price = p + (q - p) * (k + 1 - a) / (b - a)
        row = (prev, max(prev, price), min(prev, price), price)
        prev = price
        if flip:
            row = (2000 - row[0], 2000 - row[2], 2000 - row[1], 2000 - row[3])
        out[k] = Bar(OPEN + k * MINUTE, *row, 0)
    return out


# 9:00 to 9:30 between 1000 and 1060; 9:30 to 10:00 up to 1070, down to 1040, closing at 1045; then the fall to 990
VIDEO = [(-30, 1030), (-20, 1000), (-10, 1060), (0, 1050), (10, 1070), (25, 1040), (30, 1045), (50, 990), (60, 1030)]


def go(points, version=c.MAIN, flip=False):
    return c.day_trades(chart(points, flip), 390, version, C)


class CrtTests(unittest.TestCase):
    def test_the_picture_in_the_video(self):
        t, = go(VIDEO)
        self.assertEqual((t["sign"], t["level"], t["target"]), (-1, 1040, 1000))
        self.assertAlmostEqual(t["stop"], 1040 + 40 / 1.5)
        self.assertTrue(30 <= t["in"] < 40 < t["out"] < 50)
        self.assertAlmostEqual(t["r"], (1039.5 - 1000) / (40 / 1.5 + 2 * C))
        self.assertEqual(go(VIDEO, (30, 1, "swing", False))[0]["stop"], 1071)

    def test_a_loss_and_the_end_of_the_day(self):
        t, = go(VIDEO[:7] + [(35, 1035), (55, 1100)])
        self.assertAlmostEqual(t["r"], -1)
        t, = go(VIDEO[:7] + [(35, 1035)])
        self.assertEqual((t["out"], round(t["r"], 6)), (385, round((1039.5 - 1035 - C) / (40 / 1.5 + 2 * C), 6)))

    def test_what_is_not_a_setup(self):
        self.assertEqual(c.setup((10, 5, 7), (11, 6, 8)), -1)
        self.assertEqual(c.setup((10, 5, 7), (9, 4, 8)), 1)
        for second in ((11, 6, 10.5), (11, 4, 7), (9, 6, 7), None):           # closes outside, both sides, inside bar, missing
            self.assertEqual(c.setup((10, 5, 7), second), 0)
        self.assertEqual(go(VIDEO[:7] + [(60, 1050), (90, 1050), (120, 990)]), [])    # candle 3 never breaks candle 2

    def test_buys_are_the_mirror(self):
        for v in c.VERSIONS:
            one, two = go(VIDEO, v), go(VIDEO, v, True)
            self.assertEqual([(t["in"], t["out"], round(t["stop"], 6), round(t["r"], 6)) for t in one],
                             [(t["in"], t["out"], round(2000 - t["stop"], 6), round(t["r"], 6)) for t in two])
        self.assertEqual(len(set(c.VERSIONS)), 24)

    def test_times_and_no_look_ahead(self):
        path = [(-180 + 9 * i, 1000 + (37 * i * i) % 61) for i in range(63)]
        for v in c.VERSIONS:
            full, found = chart(path), go(path, v)
            self.assertLessEqual(len(found), v[1])
            for a, b in zip(found, found[1:]):
                self.assertGreater(b["in"], a["out"])
            for t in found:
                self.assertTrue(15 <= t["in"] < 360 and t["out"] <= 385)
                self.assertEqual((t["start"] + 30) % v[0], 0)
                cut = {k: b for k, b in full.items() if k <= t["out"]}
                again = c.day_trades(cut, 390, v, C)
                self.assertIn((t["in"], t["stop"], t["r"]), [(x["in"], x["stop"], x["r"]) for x in again])
        self.assertTrue(any(go(path, v) for v in c.VERSIONS))

    def test_by_day(self):
        bars = sorted(chart(VIDEO).values(), key=lambda b: b.time)
        (day, length, minutes), = c.by_day(bars, {DAY})
        self.assertEqual((day, length, min(minutes), max(minutes)), (DAY, 390, -180, 389))
        self.assertEqual(minutes[0].time, OPEN)


if __name__ == "__main__":
    unittest.main()
