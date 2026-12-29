import unittest
from datetime import date

from bot.sessions import windows
from data_tools import fake_move_improve as g
from tests.test_demo import prices


class FakeMoveImproveTests(unittest.TestCase):
    def test_filters_on_made_up_prices(self):
        bars = prices(26)
        spreads = {b.time: 1.0 for b in bars}
        groups = g.candidates(bars, spreads)
        every = [e for group in groups for e in group]
        self.assertGreater(len(every), 20)
        for name in ("New York", "with trend", "more room", "real move"):
            self.assertEqual({e[name] for e in every}, {True, False}, name)
        for e in every:
            self.assertEqual(e["New York"], bars[e["i"]].time >= windows(e["day"])["new_york"][0])
            self.assertEqual(e["more room"], abs(bars[e["i"]].open - e["stop"]) >= 15)
        self.assertEqual((len(g.VERSIONS), len(set(g.VERSIONS))), (96, 96))
        count = {v: len(g.run(bars, groups, v)) for v in g.VERSIONS}
        self.assertLess(count["New York", "any trend", "any room", "any move", "2R", False],
                        count["any hour", "any trend", "any room", "any move", "2R", False])
        e = every[len(every) // 2]                                     # later prices never change the plan
        cut = [x for group in g.candidates(bars[:e["i"] + 1], spreads) for x in group]
        self.assertIn(e, cut)

    def test_the_choice_never_uses_2026(self):
        def t(*years):
            return [(date(y, 1, 1), r) for y, rs in years for r in rs]
        good, bad = [2, -1] * 40, [-1] * 80
        results = {"early": t((2024, good), (2025, good), (2026, bad)), "late": t((2024, bad), (2025, good), (2026, good * 9))}
        self.assertEqual(g.choose(results), ("early", 1))
        self.assertEqual(g.choose({"late": results["late"]}), (None, 0))


if __name__ == "__main__":
    unittest.main()
