import tempfile
import unittest
import zipfile
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from bot.market_data import Bar
from bot.sessions import UTC, windows
from data_tools import markets_test as m
from tests.test_crt import C, chart
from tests.test_crt_improve import PATH
from data_tools import together_test


def at(zone, *when):
    return datetime(*when, tzinfo=ZoneInfo(zone)).astimezone(UTC)


class MarketTests(unittest.TestCase):
    def test_every_open_lands_on_new_york_s_open(self):
        for month in (1, 7):
            day = date(2025, month, 15)
            for zone, hour, minute, name in (("Asia/Tokyo", 9, 0, "Tokyo"), ("Europe/London", 8, 0, "London"),
                                             ("America/New_York", 9, 30, "New York")):
                start = at(zone, 2025, month, 15, hour, minute)
                bars = [Bar(start + timedelta(minutes=k), 1, 1, 1, 1 + k, 0) for k in (-75, 0, 1, 389)]
                got = m.moved([Bar(b.time, 1, b.close, 1, b.close, 0) for b in bars], *m.TIMES[name])
                opens = windows(day)["new_york"][0]
                self.assertEqual([(b.time - opens) // timedelta(minutes=1) for b in got], [-75, 0, 1, 389], (name, month))

    def test_new_york_time_changes_nothing(self):
        bars = sorted(chart(PATH).values(), key=lambda b: b.time)
        self.assertEqual(m.moved(bars, *m.TIMES["New York"]), bars)
        up = m.multiplied(bars, 2026)
        self.assertAlmostEqual(up[0].open, m.LEVEL)
        self.assertAlmostEqual(up[50].low / up[0].open, bars[50].low / bars[0].open)
        self.assertEqual(together_test.signals_from(bars, C, lambda d: False), {})

    def test_binance_milliseconds_and_microseconds(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "a.zip"
            with zipfile.ZipFile(path, "w") as z:
                z.writestr("a.csv", "open_time,open,high,low,close\n1514764800000,1,3,1,2,9\n1748736000000000,1,3,1,2,9\n")
            self.assertEqual([b.time for b in m.binance(path)], [datetime(2018, 1, 1, tzinfo=UTC), datetime(2025, 6, 1, tzinfo=UTC)])

    def test_files_of_a_year(self):
        with tempfile.TemporaryDirectory() as folder:
            old, m.DATA = m.DATA, Path(folder)
            try:
                (m.DATA / "gold").mkdir()
                for name in ("2024", "2025", "202601", "202602"):
                    (m.DATA / "gold" / f"{name}.zip").touch()
                (m.DATA / "histdata-older").mkdir()
                (m.DATA / "histdata-older" / "DAT_ASCII_NSXUSD_M1_2023.zip").touch()
                self.assertEqual([p.stem for p in m.files("gold", 2026)], ["2025", "202601", "202602"])
                self.assertEqual([p.stem for p in m.files("gold", 2024)], ["2024"])
                self.assertEqual(len(m.files("nasdaq", 2023)), 1)
            finally:
                m.DATA = old


if __name__ == "__main__":
    unittest.main()
