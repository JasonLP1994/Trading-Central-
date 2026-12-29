import unittest
from datetime import date, datetime, timedelta, timezone

from bot.market_data import Bar
from data_tools import london_test as l

DAY = date(2026, 6, 9)                                               # UK summer time: 08:00 UK is 07:00 UTC


def night(moves, day=DAY, minutes=5):
    """A quiet range from 95 to 105, then `moves` maps 5-minute steps after 08:00 to (open, high, low, close)."""
    start = l.uk(day, 0)
    out = [Bar(start + k * l.FIVE, 100, 105, 95, 100, 0) for k in range(200)]
    for k, p in moves.items():
        out[96 + k] = Bar(out[96 + k].time, *p, 0)
    return out


def run(bars):
    return l.trades(bars, {b.time: 1.0 for b in bars})


UP = {3: (100, 107, 100, 106)}


class LondonTests(unittest.TestCase):
    def test_target_stop_and_time_exits(self):
        t, = run(night(UP | {k: (106, 108, 104, 106) for k in range(4, 104)}))[0]
        self.assertEqual((t["side"], t["entry_time"], t["entry"], t["stop"]),
                         ("long", datetime(2026, 6, 9, 7, 20, tzinfo=timezone.utc), 106.75, 94))
        self.assertAlmostEqual(t["target"], 106.75 + 2 * 13.5)
        self.assertEqual((t["exit_reason"], t["exit_time"]),
                         ("New York next", datetime(2026, 6, 9, 13, 25, tzinfo=timezone.utc)))
        self.assertAlmostEqual(t["r"], -1.5 / 13.5)
        hold = UP | {4: (106, 108, 104, 106)}
        t, = run(night(hold | {5: (106, 140, 105, 139)}))[0]
        self.assertEqual((t["exit_reason"], round(t["r"], 6)), ("target", 2))
        t, = run(night(hold | {5: (106, 140, 90, 139)}))[0]             # both in one candle: the stop counts
        self.assertEqual((t["exit_reason"], round(t["r"], 6)), ("stop", -1))
        t, = run(night(hold | {5: (90, 92, 89, 91)}))[0]                # opened beyond the stop: worse than -1R
        self.assertLess(t["r"], -1.2)

    def test_shorts_are_the_mirror(self):
        bars = night(UP | {4: (106, 108, 104, 106), 5: (106, 140, 105, 139)})
        a, = run(bars)[0]
        b, = run([Bar(x.time, 500 - x.open, 500 - x.low, 500 - x.high, 500 - x.close, 0) for x in bars])[0]
        self.assertEqual((b["side"], b["stop"], round(b["r"], 6)), ("short", 500 - a["stop"], round(a["r"], 6)))

    def test_no_trade(self):
        self.assertEqual(run(night({})), ([], {"no breakout by 10:00": 1}))
        self.assertEqual(len(run(night({23: (100, 107, 100, 106)}))[0]), 1)     # closes at 10:00: last chance
        self.assertEqual(run(night({24: (100, 107, 100, 106)}))[0], [])
        bars = night(UP)
        self.assertEqual(run(bars[:50] + bars[51:])[1], {"candles missing from the range": 1})
        self.assertEqual(run(bars[:97] + bars[98:])[1], {"candles missing before an entry": 1})
        self.assertEqual(run(night(UP, date(2026, 6, 13)))[0], [])              # a Saturday

    def test_later_prices_never_change_the_entry(self):
        bars = night(UP)
        a, = run(bars)[0]
        b, = run(bars[:a["from"] + 1])[0]
        self.assertEqual([a[k] for k in ("entry", "stop", "target")], [b[k] for k in ("entry", "stop", "target")])

    def test_clock_changes(self):
        self.assertEqual(l.uk(date(2026, 1, 9), 8).hour, 8)
        self.assertEqual(l.uk(DAY, 8).hour, 7)
        self.assertEqual((l.windows(date(2026, 3, 16))["new_york"][0] - l.FIVE).astimezone(l.UK).hour, 13)


if __name__ == "__main__":
    unittest.main()
