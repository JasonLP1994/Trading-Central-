import unittest
from datetime import date, timedelta

from bot.market_data import Bar
from bot.sessions import windows
from data_tools import setup_b_minute as b
from data_tools.minute_prices import FIVE, MINUTE, fives
from tests.test_demo import prices

DAY = date(2026, 6, 9)
OPEN = windows(DAY)["new_york"][0]
# 9:30 to 9:45 between 90 and 110, then a 5-minute candle that closes at 113 and leaves no gap in its last minute
BREAK = [(100, 104, 99, 103), (103, 107, 102, 106), (106, 110, 105, 109), (109, 112, 108, 111), (111, 114, 109, 113)]


def chart(moves, flip=False):
    rows = [(100, 101, 99, 100)] * 20 + [(100, 110, 90, 100)] * 15 + BREAK + list(moves)
    rows += [(rows[-1][3],) * 4] * (420 - len(rows))
    if flip:
        rows = [(200 - o, 200 - l, 200 - h, 200 - c) for o, h, l, c in rows]
    return [Bar(OPEN + (k - 20) * MINUTE, *p, 0) for k, p in enumerate(rows)]


def go(bars, version=b.MAIN):
    keep, (days, missing) = [], b.entries(bars, 0.75, MINUTE)
    b.run(bars, days, version, keep)
    return keep, missing


class SetupBMinuteTests(unittest.TestCase):
    def test_gap_entry(self):
        bars = chart([(113, 118, 112, 117), (117, 122, 115, 121), (121, 122, 120, 121)])
        t, = go(bars)[0]
        # 9:51's low of 115 is above 9:49's high of 114, so the entry is the open of 9:52
        self.assertEqual((t["i"], t["sign"], t["kind"], t["stop"]), (42, 1, "gap", 111))
        self.assertEqual(bars[t["i"]].time, OPEN + 22 * MINUTE)

    def test_retest_entry(self):
        quiet = [(113, 114, 111, 112), (112, 113, 108, 109), (109, 113, 108.5, 112), (112, 113, 111, 112)]
        t, = go(chart(quiet))[0]
        self.assertEqual((t["i"], t["kind"], t["stop"]), (43, "retest", 107))    # not the falling candle before it
        self.assertEqual(go(chart(quiet), ("gap only",) + b.MAIN[1:])[0], [])

    def test_a_five_minute_close_back_inside_cancels(self):
        back = [(113, 113, 111, 112), (112, 112, 111, 111), (111, 111, 108, 109), (109, 109, 107, 108), (108, 108, 106, 107)]
        self.assertEqual(go(chart(back + [(107, 112, 107, 111)]))[0], [])

    def test_late_gap_needs_its_version(self):
        flat = [(113, 114, 112, 113)] * 6
        jump = [(113, 118, 112, 117), (117, 122, 115, 121), (121, 122, 120, 121)]
        self.assertEqual(go(chart(flat + jump))[0], [])
        self.assertEqual(len(go(chart(flat + jump), ("gap or retest", "any time") + b.MAIN[2:])[0]), 1)

    def test_shorts_mirror_and_missing_candles(self):
        moves = [(113, 118, 112, 117), (117, 122, 115, 121), (121, 122, 120, 121)]
        for v in b.VERSIONS:
            one, two = go(chart(moves), v)[0], go(chart(moves, True), v)[0]
            self.assertEqual([(t["i"], t["stop"], round(t["r"], 9)) for t in one],
                             [(t["i"], 200 - t["stop"], round(t["r"], 9)) for t in two])
        bars = chart(moves)
        self.assertEqual(go(bars[:38] + bars[39:]), ([], 1))
        self.assertEqual(len(set(b.VERSIONS)), 32)

    def test_no_look_ahead(self):
        bars = prices(26)
        days, _ = b.entries(bars, 0.75, FIVE)
        self.assertGreater(len(days), 3)
        day, group = list(days.items())[-1]
        cut = b.entries(bars[:group[0]["i"] + 1], 0.75, FIVE)[0]
        self.assertEqual(cut[day][0], group[0])
        self.assertTrue(all(e["i"] and bars[e["i"]].time <= windows(d)["new_york"][0] + timedelta(hours=2)
                            for d, g in days.items() for e in g))
        self.assertTrue(all((x.time, x.open, x.high, x.low, x.close) == (y.time, y.open, y.high, y.low, y.close)
                            for x, y in zip(fives(bars), bars, strict=True)))


if __name__ == "__main__":
    unittest.main()
