import unittest

from data_tools import noise_area_test as noise
from data_tools import together_test as g
from data_tools.minute_prices import whole_days
from tests.test_demo import prices


class TogetherTests(unittest.TestCase):
    def test_one_at_a_time_three_a_day_and_the_order(self):
        day = [("D", 30, 60, 1), ("A", 30, 50, 2), ("B", 30, 45, 3), ("C", 40, 90, 4), ("C", 45, 70, 5), ("D", 70, 80, 6), ("C", 90, 95, 7)]
        self.assertEqual([s[3] for s in g.pick(day)], [3, 5, 6])
        self.assertEqual([s[3] for s in g.pick(day, "D")], [1])
        self.assertEqual([s[3] for s in g.pick(day, "AC")], [2, 7])

    def test_c_alone_is_exactly_setup_c(self):
        checked = 0
        for seed in (3, 26, 45):
            bars, history = prices(seed), []
            sessions, kept = noise.sessions_of(bars, whole_days(bars)), []
            noise.run(sessions, noise.MAIN, 0.7, kept)
            for n, (day, candles) in enumerate(sessions):
                mine = [t for t in kept if t["day"] == day]
                if mine:
                    got = g.pick(g.c_signals(candles, mine[0]["moves"], sessions[n - 1][1][-1].close, 0.7), "C")
                    self.assertEqual([(5 * t["entry"], round(t["r"], 9)) for t in mine], [(s[1], round(s[3], 9)) for s in got])
                    checked += 1
        self.assertGreater(checked, 5)


if __name__ == "__main__":
    unittest.main()
