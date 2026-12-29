import random
import unittest
from datetime import date, timedelta

from bot.market_data import Bar
from data_tools import rsi_two as g


def candles(rows, start=date(2010, 1, 1)):
    return [Bar(start + timedelta(days=i), *row, 0) for i, row in enumerate(rows)]


def walk(seed, n=900):
    random.seed(seed)
    out, last = [], 100.0
    for _ in range(n):
        o = last * (1 + random.gauss(0, .003))
        c = o * (1 + random.gauss(0, .01))
        out.append((o, max(o, c) * 1.004, min(o, c) * .996, c))
        last = c
    return out


class RsiTests(unittest.TestCase):
    def test_rsi_by_hand(self):
        got = g.rsi([10, 11, 10, 9, 12])
        # averages: up .5, down .5; then .25, .75; then 1.625, .375
        self.assertEqual([None if x is None else round(x, 4) for x in got], [None, None, 50, 25, 81.25])

    def test_a_trade_by_hand(self):
        rows = [(100, 101, 99, 100)] * 220 + [(100, 100, 97, 98), (97, 98, 96, 97), (96, 99, 95, 98.5), (99, 103, 99, 103), (104, 105, 103, 104)]
        t, = g.run(candles(rows), {}, {}, g.AS_TOLD, False)
        # RSI(2) is 0 after the first two falls and first above 70 after the 103 close, so out at the 104 open
        self.assertEqual((t["in"], t["out"], t["held"]), (candles(rows)[221].time, candles(rows)[224].time, 3))
        day = {b.time: b for b in candles(rows)}
        self.assertAlmostEqual(t["pct"], (day[t["out"]].open * .9999 / (97 * 1.0001) - 1) * 100, 3)

    def test_signal_the_day_before_and_one_at_a_time(self):
        for seed in range(4):
            bars = candles(walk(seed))
            strength, index = g.rsi([b.close for b in bars]), {b.time: i for i, b in enumerate(bars)}
            found = g.run(bars, {}, {}, g.AS_TOLD, False)
            self.assertGreater(len(found), 40)
            last = -1
            for t in found:
                i, j = index[t["in"]], index[t["out"]]
                self.assertGreaterEqual(i, last)
                self.assertLess(strength[i - 1], 30)
                self.assertGreater(strength[j - 1], 70)
                self.assertTrue(all(strength[k] <= 70 for k in range(i, j - 1)))
                self.assertEqual(t["held"], j - i)
                last = j

    def test_the_future_does_not_matter(self):
        rows = walk(5)
        for v in g.VERSIONS:
            whole, part = g.run(candles(rows), {}, {}, v), g.run(candles(rows[:600]), {}, {}, v)
            self.assertEqual(whole[:len(part)], part)

    def test_stop_gap_nightly_charge_and_dividend(self):
        rows = [(100, 101, 99, 100)] * 220 + [(100, 100, 97, 98), (97, 98, 96, 97), (80, 81, 79, 80), (80, 81, 79, 80)]
        bars = candles(rows)
        first = g.run(bars, {}, {}, g.MAIN, False)[0]
        self.assertEqual(first["reason"], "stop")
        self.assertAlmostEqual(first["r"], (80 * .9999 - 97 * 1.0001) / first["size"])          # filled at the gap, worse than the stop
        dear = g.run(bars, {}, {date(2009, 1, 1): .05}, g.MAIN)[0]
        self.assertAlmostEqual((first["r"] - dear["r"]) * first["size"], 97 * .075 / 365)
        paid = g.run(bars, {bars[222].time: 1.5}, {}, g.MAIN, False)[0]
        self.assertAlmostEqual((paid["r"] - first["r"]) * first["size"], 1.5)


if __name__ == "__main__":
    unittest.main()
