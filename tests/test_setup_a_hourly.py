import random
import unittest
from datetime import datetime, timedelta, timezone

from bot.config import load_config
from bot.futures_broker import FuturesBroker, Position
from bot.market_data import Bar
from data_tools import setup_a_hourly as h
from data_tools import setup_a_test as five
from data_tools.oanda_backtest import NAME, settings


def fake(days=260, seed=5):
    """FAKE random 5-minute bars with a daily hour's break and weekends."""
    rng, price, out = random.Random(seed), 20000.0, []
    t = datetime(2025, 1, 5, 23, tzinfo=timezone.utc)
    drift = 0
    for n in range(days * 288):
        if n % 6000 == 0:
            drift = rng.choice((-1, 1)) * 0.35
        now = t + timedelta(minutes=5 * n)
        end = price + rng.gauss(drift, 9)
        closed = now.weekday() == 5 or (now.weekday() == 4 and now.hour >= 22) or (now.weekday() == 6 and now.hour < 23)
        if not closed and now.hour != 22:
            out.append(Bar(now, price, max(price, end) + 2, min(price, end) - 2, end, 100))
            price = end
    return out


class HourlyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.config, cls.bars = settings(load_config(), 1.0), fake()
        cls.spreads = {b.time: 1.0 for b in cls.bars}
        cls.market = h.hour_market(cls.bars, cls.config)

    def test_hours_are_built_from_their_own_bars(self):
        hours = h.hourly(self.bars[:24])
        self.assertEqual((hours[0].open, hours[0].close, hours[0].high),
                         (self.bars[0].open, self.bars[11].close, max(b.high for b in self.bars[:12])))
        self.assertEqual(hours[1].open, self.bars[12].open)

    def test_later_bars_never_change_earlier_signals(self):
        found = five.signals(self.market)
        self.assertGreater(len(found), 5)
        cut = self.market.close_time(found[len(found) // 2][0].index)
        early = five.signals(h.hour_market([b for b in self.bars if b.time < cut], self.config))
        self.assertEqual(early, [x for x in found if self.market.close_time(x[0].index) <= cut])

    def test_trades_follow_the_rules(self):
        trades, _ = h.trade(self.market, self.bars, self.spreads)
        self.assertGreater(len(trades), 2)
        for t in trades:
            self.assertGreaterEqual(t["ratio"], 2)
            self.assertGreaterEqual(t["holding"], 0)
            self.assertEqual(t["entry_time"].isocalendar()[1] if t["entry_time"].weekday() < 5 else 0,
                             t["exit_time"].isocalendar()[1] if t["entry_time"].weekday() < 5 else 0)
        for x, y in zip(trades, trades[1:]):
            self.assertLess(x["exit_time"], y["entry_time"])

    def test_closes_before_the_weekend_and_after_a_broken_line(self):
        p = five.Pattern("long", 60, 40, 50, 1.0, 1e6, (0, -1e9, 0))
        k = next(i for i, b in enumerate(self.bars) if b.time >= self.market.close_time(60))
        for line, reason in ((-1e9, "before the weekend"), (1e9, "closed beyond the line")):
            broker = FuturesBroker(self.config, NAME, 50000)
            broker.open(Position("t", "long", 1, self.bars[k].time, self.bars[k].open, 1.0, 1e6, 100))
            q = five.Pattern("long", 60, 40, 50, 1.0, 1e6, (0, line, 0))
            result = h._follow(self.market, self.bars, broker, q, k)
            self.assertEqual(result["exit_reason"], reason)
            if line > 0:
                self.assertEqual(result["exit_time"], self.market.close_time(61))
            else:
                self.assertEqual((result["exit_time"].weekday(), result["exit_time"].hour, result["exit_time"].minute), (4, 21, 55))

    def test_mark(self):
        def t(*r): return [{"r": x} for x in r]
        self.assertTrue(h.worth_watching(t(2, 2, 2, -1)))
        self.assertFalse(h.worth_watching(t(9, 9, -1, -1)))
        self.assertFalse(h.worth_watching(t(1, 1, -3, 0.5)))


if __name__ == "__main__":
    unittest.main()
