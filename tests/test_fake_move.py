import unittest
from datetime import datetime, timedelta

from bot.market_data import Bar
from bot.sessions import NEW_YORK, UTC, windows
from data_tools import fake_move_test as f
from tests.test_demo import prices

OPEN = datetime(2026, 6, 9, 10, 0, tzinfo=NEW_YORK).astimezone(UTC)
# after a quiet first hour between 95 and 110: a fall that leaves a gap (88 to 93), then a close back above it
FALL = [(97, 98, 93, 94), (94, 94, 84, 85), (85, 88, 82, 86), (86, 90, 85, 89), (89, 96, 88, 95)]


def chart(moves, back=20):
    rows = [(100, 110, 95, 100)] * (back + 12) + list(moves)
    rows += [(rows[-1][3],) * 4] * (back + 90 - len(rows))
    return [Bar(OPEN + (k - back) * f.FIVE, *p, 0) for k, p in enumerate(rows)]


def run(bars, version=f.MAIN):
    return f.trades(bars, {b.time: 1.0 for b in bars}, version)


class FakeMoveTests(unittest.TestCase):
    def test_the_picture_in_the_video(self):
        t, = run(chart(FALL))
        self.assertEqual((t["side"], t["gap"][:2], t["floor"], t["bottom"]), ("long", (88, 93), 95, 82))
        self.assertEqual((t["entry"], t["stop"], t["target"], t["from"]), (95.75, 87, 110, 37))
        t, = run(chart(FALL + [(95, 96, 94, 95), (95, 111, 94, 110)]))
        self.assertEqual(t["exit_reason"], "target")
        self.assertAlmostEqual(t["r"], (110 - 95.75) / (95.75 - 87 + .75))
        t = run(chart(FALL), (4, "whole move", "all hours", "2R"))[0]
        self.assertEqual((t["stop"], t["target"]), (81, 95.75 + 2 * 15.5))

    def test_shorts_are_the_mirror(self):
        bars = chart(FALL + [(95, 96, 94, 95), (95, 111, 94, 110)])
        flip = [Bar(b.time, 200 - b.open, 200 - b.low, 200 - b.high, 200 - b.close, 0) for b in bars]
        for v in f.VERSIONS:
            self.assertEqual([(round(t["r"], 9), 200 - t["stop"]) for t in run(bars, v)],
                             [(round(t["r"], 9), t["stop"]) for t in run(flip, v)])

    def test_no_trade_without_every_step(self):
        no_gap = [(97, 98, 93, 94), (94, 94, 84, 85), (85, 94, 82, 86)] + FALL[3:]
        self.assertEqual(run(chart(no_gap)), [])
        self.assertEqual(run(chart(FALL[:4])), [])                                       # never closes back above the gap
        above = [tuple(x + 9 for x in p) for p in [(97, 98, 96, 97), (97, 97, 90, 91), (91, 91, 87, 90)]]
        self.assertEqual([s for s in f.signals(chart(above), 20, 60, 4) if s["sign"] == 1], [])   # stayed inside the range

    def test_all_versions_on_made_up_prices(self):
        bars = prices(26)
        self.assertEqual((len(f.VERSIONS), len(set(f.VERSIONS))), (16, 16))
        total = 0
        for v in f.VERSIONS:
            found = run(bars, v)
            total += len(found)
            for a, b in zip(found, found[1:]):
                self.assertGreater(b["from"], a["to"])
            for t in found:
                opens, close = windows(t["day"])["new_york"]
                self.assertLess(bars[t["from"]].time, close - timedelta(hours=1))
                self.assertLess((bars[t["from"]].time - bars[t["start"]].time), timedelta(hours=v[0]))
                self.assertTrue(v[2] == "all hours" or bars[t["from"]].time >= opens)
            for t in found[len(found) // 2:][:1]:                                       # later prices never change the plan
                last = run(bars[:t["from"] + 1], v)
                self.assertEqual([last[-1][k] for k in ("from", "stop", "target")] if last else None,
                                 [t[k] for k in ("from", "stop", "target")])
        self.assertGreater(total, 50)


if __name__ == "__main__":
    unittest.main()
