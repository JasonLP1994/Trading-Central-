import unittest
from datetime import datetime, timedelta, timezone

from bot.market_data import Bar
from data_tools import improve_four as g
from data_tools import together_test as old
from tests.test_demo import ones, prices


def minutes(seed, factor=1):
    return [Bar(m.time, m.open * factor, m.high * factor, m.low * factor, m.close * factor, 0) for b in prices(seed) for m in ones(b)]


def day(*closes):
    """5-minute candles that open where the last one closed."""
    out, last, start = [], 100, datetime(2026, 6, 8, 13, 30, tzinfo=timezone.utc)
    for i, c in enumerate(closes):
        out.append(Bar(start + timedelta(minutes=5 * i), last, max(last, c), min(last, c), c, 0))
        last = c
    return out


class ImproveFourTests(unittest.TestCase):
    def test_the_originals_are_the_tested_setups(self):
        seen = {}
        for seed in (0, 3):
            now, before = g.signals(minutes(seed), lambda d: True), old.signals_from(minutes(seed), g.COST, lambda d: True)
            for names in ("A", "B", "C", "D", "BACD"):
                mine = [(d, round(r, 6)) for d, r in g.bot(now, {n: g.ORIGINAL[n] for n in names})]
                self.assertEqual(mine, [(d, round(t[3], 6)) for d, s in before.items() for t in old.pick(s, names)])
                seen[names] = seen.get(names, 0) + len(mine)
        self.assertGreater(min(seen.values()), 8, seen)

    def test_scaled_prices_give_the_same_results(self):
        a, b = (g.signals(minutes(0, f), lambda d: True, True) for f in (1, 0.2))
        for name in "ABCD":
            for v in g.VERSIONS[name]:
                one, two = g.bot(a, {name: v}), g.bot(b, {name: v})
                self.assertEqual([d for d, _ in one], [d for d, _ in two])
                for (_, x), (_, y) in zip(one, two):
                    self.assertAlmostEqual(x, y, 6)

    def test_filters_only_remove_and_the_past_is_all_they_use(self):
        whole = minutes(0)
        cut = whole[:len(whole) * 3 // 4]
        full, part = g.signals(whole, lambda d: True), g.signals(cut, lambda d: True)
        for d in part:
            self.assertEqual(full[d], part[d])
            for name in "AB":
                for out in ("2R", "average", "both"):
                    for days in ("trend", "narrow"):
                        self.assertLessEqual(set(full[d][name, (days, out)]), set(full[d][name, ("all", out)]))
            for v in g.VERSIONS["C"]:
                self.assertLessEqual({s[1] for s in full[d]["C", v]}, {s[1] for s in full[d]["C", ("all", 360, v[2])]})

    def test_the_mixes(self):
        self.assertEqual(g.with_trend(""), g.ORIGINAL)
        self.assertEqual([n for n in "ABCD" if g.with_trend("AC")[n] != g.ORIGINAL[n]], ["A", "C"])
        self.assertTrue(all(g.TREND[n] in g.VERSIONS[n] for n in "ABC"))
        a, b = ({"total": x, "without best 5": x - 5, "drop": y} for x, y in ((9, 3), (8, 3)))
        self.assertEqual((g.mix_is_better(a, b), g.mix_is_better(b, a), g.mix_is_better({**a, "drop": 4}, b)), (True, False, False))

    def test_ways_out_by_hand(self):
        c = day(101, 102, 103, 104, 110, 112, 111, 109, 108, 107, 106, 100, 99, 98)
        # in at 104 (candle 4), stop 90: 14 at risk, 2R is 132. The look after candle 12 is below the day's average
        r, free = g.follow(c, 4, 1, 90, "average", 0)
        self.assertEqual((round(r, 6), free), (round((100 - 104) / 14, 6), 60))
        self.assertEqual(g.follow(c, 4, 1, 90, "both", 0), (r, free))
        r, free = g.follow(c, 4, 1, 90, "2R", 0)
        self.assertEqual((round(r, 6), free), (round((99 - 104) / 14, 6), 70))
        self.assertEqual(g.follow(c, 4, 1, 101, "both", 0), (2, 30))                 # 3 at risk; 110 must be passed, not touched
        self.assertEqual(g.follow(c, 4, 1, 101, "average", 0)[0], -1)                # opens at 106 after 107, then trades to 100
        self.assertEqual(g.follow_c(c, {5: .5, 11: .5}, 4, 1, 90, "area", 0)[1], 30)
        self.assertEqual(g.follow_c(c, {5: .5, 11: .5}, 4, 1, 90, "average", 0)[1], 60)


if __name__ == "__main__":
    unittest.main()
