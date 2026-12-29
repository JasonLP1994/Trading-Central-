import unittest
from datetime import date, timedelta

from bot.market_data import Bar
from bot.sessions import windows
from data_tools import doji_test as d
from data_tools.minute_prices import MINUTE

DAY = date(2026, 6, 9)
OPEN = windows(DAY)["new_york"][0]


def chart(moves, flip=False, after=()):
    """A long fall, then the given candles from 9:40, then flat."""
    rows, price = [], 1000.0
    while len(rows) < 410:
        rows.append((price, price + 0.5, price - 1.5, price - 1))
        price -= 1
    for body, up, down in moves:
        rows.append((price, max(price, price + body) + up, min(price, price + body) - down, price + body))
        price += body
    for move in after:
        rows.append((price, max(price, price + move), min(price, price + move), price + move))
        price += move
    rows += [(price,) * 4] * (900 - len(rows))
    if flip:
        rows = [(2000 - o, 2000 - l, 2000 - h, 2000 - c) for o, h, l, c in rows]
    return [Bar(OPEN + (k - 400) * MINUTE, *r, 0) for k, r in enumerate(rows)]


PULLBACK = [(5, 1, 0), (5, 1, 0), (5, 1, 0), (5, 1, 0), (-3, 12, 12)]        # four rises, then a large doji


def go(bars, version=d.MAIN):
    keep = []
    d.run(bars, d.entries(bars, {DAY}, 0.72), version, keep)
    return keep


class DojiTests(unittest.TestCase):
    def test_heikin_ashi(self):
        a, b = d.heikin_ashi([Bar(OPEN, 10, 14, 8, 12, 0), Bar(OPEN + MINUTE, 12, 13, 11, 12, 0)])
        self.assertEqual(a[:4], (11, 14, 8, 11))
        self.assertEqual(b[:4], (11, 13, 11, 12))
        self.assertAlmostEqual(b[4], 11 + 2 / 101)

    def test_the_picture_in_the_video(self):
        bars = chart(PULLBACK, after=(-10, -10, -10, -10, -10))
        t, = go(bars)
        self.assertEqual((t["i"], t["sign"], t["back"]), (415, -1, 1))
        self.assertEqual(t["stop"], bars[414].high + 1)                       # 4 ticks above the doji
        self.assertAlmostEqual(t["r"], 1)                                         # the limit order at the target has no cost
        self.assertAlmostEqual(go(bars, (1, "2R", "all day", False))[0]["r"], 2)

    def test_what_is_not_a_signal(self):
        self.assertEqual(go(chart([(5, 1, 0)] + PULLBACK[-1:])), [])          # only one rising candle
        self.assertEqual(go(chart(PULLBACK[:4] + [(-3, 12, 0)])), [])         # no long lower wick
        self.assertEqual(go(chart(PULLBACK[:4] + [(0, 1, 1)])), [])           # smaller than the candle before it
        self.assertEqual(go(chart([(30, 1, 0)] * 4 + [(0, 60, 60)])), [])     # not wholly below the average
        bars = chart(PULLBACK)
        self.assertEqual(go(bars[:411] + bars[412:]), [])                     # a missing candle

    def test_buys_are_the_mirror(self):
        for v in d.VERSIONS:
            one, two = go(chart(PULLBACK, after=(-10,) * 5), v), go(chart(PULLBACK, True, (-10,) * 5), v)
            self.assertEqual([(t["i"], round(t["stop"], 6), round(t["r"], 6)) for t in one],
                             [(t["i"], round(2000 - t["stop"], 6), round(t["r"], 6)) for t in two])
            self.assertTrue(all(t["sign"] == 1 for t in two))
        self.assertEqual(len(set(d.VERSIONS)), 16)

    def test_no_look_ahead_and_one_trade_at_a_time(self):
        bars = chart((PULLBACK + [(-6, 1, 1)] * 6) * 5)
        found = go(bars, (5, "1R", "all day", False))
        self.assertGreater(len(found), 1)
        self.assertLessEqual(len(found), 3)
        self.assertTrue(all(b["i"] > a["to"] for a, b in zip(found, found[1:])))
        for t in found:
            cut = d.entries(bars[:t["i"] + 1], {DAY}, 0.72)[DAY][-1]
            self.assertEqual((cut["i"], cut["stop"], cut["sign"]), (t["i"], t["stop"], t["sign"]))
            self.assertLess(bars[t["i"]].time, windows(DAY)["new_york"][1] - timedelta(minutes=29))


if __name__ == "__main__":
    unittest.main()
