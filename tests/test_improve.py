import unittest
from datetime import date, datetime, timedelta, timezone

from bot.market_data import Bar
from data_tools import improve as m

DAY, START = date(2026, 6, 9), datetime(2026, 6, 9, 14, 0, tzinfo=timezone.utc)


def bars(*moves):
    """Candles as (open, high, low, close) from 14:00 UTC, then quiet ones at the last close to the session end."""
    moves = list(moves) + [(moves[-1][3],) * 4] * (80 - len(moves))
    return [Bar(START + k * m.FIVE, *p, 0) for k, p in enumerate(moves)]


def go(b, target="2R", to_entry=False, sign=1, stop=90, own=None, cost=0):
    return m.follow(b, {"i": 0, "sign": sign, "stop": stop, "own": own, "day": DAY}, target, to_entry, cost)


class ImproveTests(unittest.TestCase):
    def test_targets_and_stop(self):
        b = bars((100, 104, 99, 103), (103, 125, 102, 124), (124, 135, 120, 130))
        self.assertEqual(go(b), (2, 1))
        self.assertEqual(go(b, "3R"), (3, 2))
        self.assertEqual(go(b, "none")[0], 3)
        self.assertEqual(go(b, "own", own=112), (1.2, 1))
        self.assertIsNone(go(b, "own", own=105))                                # nearer than the stop
        self.assertEqual(go(bars((100, 130, 89, 120))), (-1, 0))                # both in one candle: the stop counts
        self.assertAlmostEqual(go(bars((100, 101, 99, 100)), cost=1)[0], -2 / 12)

    def test_stop_moves_only_after_a_finished_candle(self):
        fell = bars((100, 111, 99, 105), (105, 106, 95, 96), (96, 97, 85, 86))
        self.assertEqual(go(fell, "3R"), (-1, 2))
        self.assertEqual(go(fell, "3R", True), (0, 1))
        same = bars((100, 109, 99, 105), (105, 106, 95, 96), (96, 97, 85, 86))   # never reached 1 times the risk
        self.assertEqual(go(same, "3R", True), (-1, 2))

    def test_shorts_are_the_mirror(self):
        b = bars((100, 111, 99, 105), (105, 125, 101, 124))
        flip = [Bar(x.time, 200 - x.open, 200 - x.low, 200 - x.high, 200 - x.close, 0) for x in b]
        for target in m.TARGETS:
            for move in (False, True):
                self.assertEqual(go(b, target, move, cost=1), go(flip, target, move, sign=-1, stop=110, cost=1))

    def test_one_trade_at_a_time_and_the_choice(self):
        b = bars((100, 104, 99, 103), (103, 125, 102, 124))
        e = {"i": 0, "sign": 1, "stop": 90, "own": None, "day": DAY}
        self.assertEqual(len(m.run(b, [e, {**e, "i": 1}, {**e, "i": 2}], "2R", False, 0)), 2)
        good = m.score([(date(y, 1, 1), r) for y in (2024, 2025) for r in [2, -1] * 40])
        bad = m.score([(date(y, 1, 1), r) for y, r in ((2024, 9), (2025, -1)) for _ in range(80)])
        self.assertEqual(m.best({"good": good, "bad year": bad}), "good")
        self.assertIsNone(m.best({"bad year": bad}))
        self.assertEqual([len(m.versions(n)) for n in ("A", "B", "Zone sweep")], [12, 18, 16])


if __name__ == "__main__":
    unittest.main()
