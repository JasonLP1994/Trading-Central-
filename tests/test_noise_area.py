import unittest
from datetime import date

from bot.market_data import Bar
from bot.sessions import windows
from data_tools import noise_area_test as n
from data_tools.minute_prices import FIVE, whole_days
from tests.test_demo import prices

OPEN = windows(date(2026, 6, 9))["new_york"][0]
MOVES = {i: 0.01 for i in range(5, 78, 6)}


def day(closes):
    """78 candles, each from the last close to the next; the last price holds to the end."""
    closes = list(closes) + [closes[-1]] * (78 - len(closes))
    return [Bar(OPEN + i * FIVE, a, max(a, b), min(a, b), b, 0) for i, (a, b) in enumerate(zip([1000] + closes, closes))]


def flip(candles):
    return [Bar(b.time, 2000 - b.open, 2000 - b.low, 2000 - b.high, 2000 - b.close, 0) for b in candles]


class NoiseAreaTests(unittest.TestCase):
    def test_buy_and_hold_to_the_end(self):
        t, = n.day_trades(day([1000] * 5 + [1012] + [1030] * 10), MOVES, 1000, n.MAIN, 0.5)
        self.assertEqual((t["sign"], t["entry"], t["exit"], t["stop"]), (1, 6, 77, 990))
        self.assertAlmostEqual(t["risk"], 1012.5 - 990 + 0.5)
        self.assertAlmostEqual(t["r"], (1030 - 1012.5 - 0.5) / 23)

    def test_only_looks_on_the_half_hour(self):
        self.assertEqual(n.day_trades(day([1000] * 3 + [1012, 1012, 1005]), MOVES, 1000, n.MAIN, 0.5), [])

    def test_exit_at_a_look_and_hold(self):
        path = [1000] * 5 + [1012] * 5 + [1008]                                 # back inside the area at 10:25
        t, = n.day_trades(day(path + [1008]), MOVES, 1000, n.MAIN, 0.5)
        self.assertEqual((t["exit"], round(t["r"], 6)), (12, round((1008 - 1012.5 - 0.5) / 23, 6)))
        t, = n.day_trades(day(path + [1008]), MOVES, 1000, ("open", "hold", "far side", 3), 0.5)
        self.assertEqual(t["exit"], 77)

    def test_stop_and_gap_through_it(self):
        candles = day([1000] * 5 + [1012, 1012, 980])
        t, = n.day_trades(candles, MOVES, 1000, ("open", "trail", "far side", 1), 0.5)
        self.assertAlmostEqual(t["r"], (990 - 1012.5 - 0.5) / 23)
        candles[7] = Bar(candles[7].time, 985, 985, 980, 980, 0)
        self.assertLess(n.day_trades(candles, MOVES, 1000, n.MAIN, 0.5)[0]["r"], -1)

    def test_versions(self):
        path = day([1000] * 5 + [1012] + [1030] * 10)
        self.assertEqual(n.day_trades(path, MOVES, 1010, n.MAIN, 0.5)[0]["entry"], 6)
        self.assertEqual(n.day_trades(path, MOVES, 1010, ("open or close",) + n.MAIN[1:], 0.5)[0]["entry"], 12)
        self.assertEqual(n.day_trades(path, MOVES, 1000, ("open", "trail", "middle", 3), 0.5)[0]["stop"], 1000)
        self.assertEqual(len(set(n.VERSIONS)), 16)

    def test_sells_are_the_mirror(self):
        for v in n.VERSIONS:
            path = day([1000] * 5 + [1012] * 6 + [1005] * 6 + [985] * 12 + [992] * 9 + [1020])
            one, two = n.day_trades(path, MOVES, 1000, v, 0.5), n.day_trades(flip(path), MOVES, 1000, v, 0.5)
            self.assertEqual([(t["sign"], t["entry"], t["exit"], round(t["r"], 9)) for t in one],
                             [(-t["sign"], t["entry"], t["exit"], round(t["r"], 9)) for t in two])
            self.assertTrue(1 <= len(one) <= v[3])

    def test_usual_move_uses_only_earlier_days(self):
        bars = prices(45)
        sessions = n.sessions_of(bars, whole_days(bars))
        self.assertGreater(len(sessions), n.LOOKBACK + 2)
        a, b = [], []
        n.run(sessions, n.MAIN, 0.7, a)
        n.run(sessions[:-1], n.MAIN, 0.7, b)
        self.assertGreater(len(b), 0)
        self.assertEqual([t for t in a if t["day"] != sessions[-1][0]], b)
        self.assertTrue(all(t["day"] > sessions[n.LOOKBACK - 1][0] for t in a))


if __name__ == "__main__":
    unittest.main()
