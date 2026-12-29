import unittest
from datetime import date

from bot.market_data import Bar
from data_tools import nine_am_test as n
from tests.test_demo import prices

DAY = date(2026, 6, 9)
# the video's picture from 9:00: a rise that leaves a gap (103 to 106), above the 8:00 high of 110, then a fall
RISE = [(100, 103, 99, 102), (102, 108, 102, 107), (107, 113, 106, 112), (112, 113, 104, 105), (105, 106, 98, 99)]


def chart(moves):
    rows = [(100, 110, 90, 100)] * 32 + list(moves)
    rows[22] = (100, 110, 70, 100)                                           # the 8:00 low
    rows += [(rows[-1][3],) * 4] * (130 - len(rows))
    return [Bar(n.at(DAY, 8) + (k - 20) * n.FIVE, *p, 0) for k, p in enumerate(rows)]


def go(bars, version=n.MAIN):
    keep = []
    days, skipped = n.signals(bars, {b.time: 1.0 for b in bars})
    n.run(bars, days, version, keep)
    return keep, skipped


class NineAmTests(unittest.TestCase):
    def test_the_picture_in_the_video(self):
        flat = [(99, 99, 99, 99)] * 3
        (t,), _ = go(chart(RISE[:3] + [(112, 113, 105, 106.5)] + flat))
        self.assertEqual((t["sign"], t["stop"], t["own"], t["8am"]), (-1, 114, 70, (70, 110)))
        self.assertEqual((t["i"], t["block"], t["both signs"]), (36, 34, False))
        (t,), _ = go(chart(RISE + flat), ("both signs", 11, "own", False))
        self.assertEqual((t["i"], t["both signs"]), (37, True))                  # waits for the close below the gap
        drop = [(99, 99, 65, 66)]
        (t,), _ = go(chart(RISE[:3] + [(112, 113, 105, 106.5)] + flat + drop))
        entry, risk = 99 - .75, 114 - (99 - .75) + .75
        self.assertEqual(t["to"], 39)
        self.assertAlmostEqual(t["r"], (entry - 70) / risk)

    def test_longs_are_the_mirror(self):
        bars = chart(RISE)
        flip = [Bar(b.time, 200 - b.open, 200 - b.low, 200 - b.high, 200 - b.close, 0) for b in bars]
        for v in n.VERSIONS:
            a, b = go(bars, v)[0], go(flip, v)[0]
            self.assertEqual([(t["i"], t["stop"], round(t["r"], 9)) for t in a],
                             [(t["i"], 200 - t["stop"], round(t["r"], 9)) for t in b])

    def test_no_trade(self):
        self.assertEqual(go(chart([])), ([], {"neither side hit": 1}))
        self.assertEqual(go(chart([(100, 111, 69, 100)])), ([], {"both sides in one candle": 1}))
        self.assertEqual(go(chart(RISE[:3] + [(112, 113, 69, 100)]))[0], [])     # the target was hit first
        self.assertEqual(go(chart([(100, 101, 99, 100)] * 12 + RISE))[0], [])    # not hit until after 10:00
        bars = chart(RISE)
        self.assertEqual(go(bars[:25] + bars[26:]), ([], {"candles missing": 1}))

    def test_made_up_prices(self):
        bars = prices(26)
        spreads = {b.time: 1.0 for b in bars}
        days, _ = n.signals(bars, spreads)
        self.assertGreater(len(days), 3)
        for day, group in days.items():
            for e in group:
                self.assertTrue(n.at(day, 9) < bars[e["i"]].time <= n.at(day, 11))
                self.assertTrue(n.at(day, 9) <= bars[e["hit"]].time < n.at(day, 10))
        day, group = list(days.items())[len(days) // 2]                          # later prices never change the plan
        self.assertEqual(n.signals(bars[:group[0]["i"] + 1], spreads)[0][day][0], group[0])
        self.assertEqual(len(set(n.VERSIONS)), 16)


if __name__ == "__main__":
    unittest.main()
