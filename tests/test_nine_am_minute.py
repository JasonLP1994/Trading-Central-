import tempfile
import unittest
import zipfile
from datetime import datetime, timedelta
from pathlib import Path

from bot.config import SafetyError
from bot.market_data import Bar
from bot.sessions import UTC
from data_tools import minute_prices as m
from data_tools import nine_am_minute as nm
from data_tools import nine_am_test as n
from tests.test_nine_am import DAY, RISE


def chart(moves):
    rows = [(100, 110, 90, 100)] * 80 + list(moves)
    rows[70] = (100, 110, 70, 100)
    rows += [(rows[-1][3],) * 4] * (520 - len(rows))
    return [Bar(n.at(DAY, 8) + (k - 20) * m.MINUTE, *p, 0) for k, p in enumerate(rows)]


class MinuteTests(unittest.TestCase):
    def folder(self, lines):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        with zipfile.ZipFile(Path(folder.name) / "a.zip", "w") as z:
            z.writestr("a.csv", "\n".join(lines))
        return folder.name

    def test_clock_moves_with_europe(self):
        rows = [f"{d} 083000;10;12;9;11;0" for d in ("20260302", "20260316", "20260330", "20261026", "20261102")]
        times = [b.time for b in m.read_minutes(self.folder(rows))]
        self.assertEqual([t.hour for t in times], [13, 13, 12, 13, 13])
        self.assertEqual(times[0], datetime(2026, 3, 2, 13, 30, tzinfo=UTC))

    def test_bad_or_missing_files_stop(self):
        self.assertRaises(SafetyError, m.read_minutes, self.folder(["20260302 083000;10;9;9;11;0"]))
        with tempfile.TemporaryDirectory() as empty:
            self.assertRaises(SafetyError, m.read_minutes, empty)

    def test_five_minute_candles(self):
        bars = [Bar(n.at(DAY, 9) + i * m.MINUTE, 10 + i, 11 + i, 9 + i, 10.5 + i, 0) for i in range(7)]
        a, b = m.fives(bars)
        self.assertEqual((a.open, a.high, a.low, a.close, b.open), (10, 15, 9, 14.5, 15))
        self.assertEqual(m.spread_for(bars, {a.time: 1.0, a.time - m.FIVE: 3.0})[bars[6].time], 2.0)

    def test_the_exact_entry(self):
        bars = chart(RISE + [(99, 99, 99, 99)] * 3)
        days, _ = n.signals(bars, {b.time: 1.0 for b in bars}, m.MINUTE)
        keep = []
        nm.run(bars, days, nm.MAIN, keep)
        t, = keep
        self.assertEqual((t["i"], t["sign"], t["stop"], t["own"], t["both signs"]), (85, -1, 114, 70, True))
        self.assertEqual(bars[t["i"]].time, n.at(DAY, 9) + 5 * m.MINUTE)
        self.assertEqual(len(nm.run(bars, days, nm.MAIN[:4] + (True,))), 1)         # 15 points is 20 times 0.75
        wide = {d: [{**e, "cost": 1.0} for e in g] for d, g in days.items()}
        self.assertEqual(nm.run(bars, wide, nm.MAIN[:4] + (True,)), [])
        self.assertEqual(len(set(nm.VERSIONS)), 32)


if __name__ == "__main__":
    unittest.main()
