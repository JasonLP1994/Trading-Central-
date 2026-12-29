import unittest
from datetime import datetime, timedelta

from bot.market_data import Bar
from data_tools import setup_a_again as a
from tests.test_demo import prices


def chart(closes):
    bars, before = [], closes[0]
    for i, c in enumerate(closes):
        bars.append(Bar(datetime(2000, 1, 1) + timedelta(days=i), before, max(before, c) + 1, min(before, c) - 1, c, 0))
        before = c
    return bars


# A fall to 1000, a strong rise from 1000 to 1100, a pullback to 1060, then a turn up
FALL = [1180 - 2 * i for i in range(91)]
SHAPE = FALL + [1000 + 5 * k for k in range(1, 21)] + [1092, 1084, 1076, 1068, 1060, 1064, 1072]



class SetupAAgainTests(unittest.TestCase):
    cost = staticmethod(lambda price: 0.0)

    def run_it(self, after):
        return a.trades(chart(SHAPE + after), self.cost)

    def test_shape_line_stop_and_measured_target(self):
        found = a.signals(a.Side(chart(SHAPE), 1))
        self.assertEqual(len(found), 1)
        p = found[0]
        self.assertTrue(p["a"] < p["top"] < p["b"] < p["i"])                    # the high sits between the line's ends
        self.assertEqual((SHAPE[p["top"]], SHAPE[p["b"]]), (1100, 1060))
        line_at_top = 999 + (1059 - 999) * (p["top"] - p["a"]) / (p["b"] - p["a"])
        self.assertAlmostEqual(p["target"], 1101 + (1101 - line_at_top))
        self.assertAlmostEqual(p["stop"], 1059 - 0.1 * p["atr"])

    def test_target_stop_and_line_exits(self):
        up = [1072 + 6 * k for k in range(1, 30)]
        t, = self.run_it(up)
        self.assertEqual((t["exit_reason"], t["side"]), ("target", "long"))
        self.assertAlmostEqual(t["r"], (t["target"] - t["entry"]) / (t["entry"] - t["stop"]))
        t, = self.run_it([1040, 1030])
        self.assertEqual(t["exit_reason"], "stop")
        self.assertAlmostEqual(t["r"], -1)
        t, = self.run_it([1073, 1072, 1071, 1070, 1069, 1068, 1068])
        self.assertEqual(t["exit_reason"], "closed beyond the line")

    def test_shorts_are_the_mirror_and_nothing_uses_later_bars(self):
        bars = a.hourly(prices(26))
        flip = [Bar(b.time, 200000 - b.open, 200000 - b.low, 200000 - b.high, 200000 - b.close, 0) for b in bars]
        five = prices(26)[:4000]
        key = lambda f, swap=False: [(t["n"], (t["side"] == "long") != swap, round(t["r"], 6)) for t in f]
        self.assertEqual(key(a.trades(bars, self.cost)), key(a.trades(flip, self.cost), True))
        whole = a.signals(a.Side(five, 1))
        self.assertGreater(len(whole), 5)
        i = whole[len(whole) // 2]["i"]
        cut = a.signals(a.Side(five[:i + 1], 1))
        self.assertEqual([(p["i"], p["stop"], p["target"], p["number"]) for p in cut],
                         [(p["i"], p["stop"], p["target"], p["number"]) for p in whole if p["i"] <= i])
        self.assertEqual(a.replay(five, a.trades(five, self.cost)), 0)

    def test_a_broken_pattern_ends_the_trend(self):
        v = a.Side(a.hourly(prices(26)) + [], 1)
        found, both = a.signals(v), a.signals(a.Side(prices(26), 1))
        self.assertGreater(len(found), 1)
        for v, found in ((v, found), (a.Side(prices(26), 1), both)):
            for old, new in zip(found, found[1:]):
                broke = any(v.close[j] < v.low[old["b"]] for j in range(old["i"] + 1, new["i"] + 1))
                self.assertEqual(new["number"], 1 if broke else old["number"] + 1)
        self.assertGreater(sum(p["number"] <= 2 for p in both), len(both) / 2)   # rising markets are not locked out

    def test_marks(self):
        t = lambda *r: [{"r": x} for x in r]
        good = t(*[2, -1] * 30)
        self.assertTrue(all(a.marks({"x": good, "y": good}).values()))
        self.assertFalse(a.marks({"x": good * 2, "y": t(-1)})["profit in both markets"])
        self.assertFalse(a.marks({"x": t(*[-0.1] * 60, 40), "y": t(*[-0.1] * 60, 9)})["profit without best 5"])


if __name__ == "__main__":
    unittest.main()
