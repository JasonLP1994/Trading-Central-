import lzma
import struct
import tempfile
import unittest
from datetime import date, datetime, timezone
from pathlib import Path

from data_tools import dukascopy_dax as d


class DukascopyTests(unittest.TestCase):
    def test_a_file(self):
        with tempfile.TemporaryDirectory() as folder:
            old, d.FOLDER = d.FOLDER, Path(folder)
            try:
                raw = struct.pack(">5if", 60, 14000000, 14002000, 13999000, 14003000, 1.5) + struct.pack(">5if", 120, 1, 1, 1, 1, 0.0)
                (d.FOLDER / "2021-06-15.bi5").write_bytes(lzma.compress(raw, format=lzma.FORMAT_ALONE))
                bar, = d.load(date(2021, 6, 14), date(2021, 6, 16))
                self.assertEqual((bar.time, bar.open, bar.high, bar.low, bar.close),
                                 (datetime(2021, 6, 15, 0, 1, tzinfo=timezone.utc), 14000, 14003, 13999, 14002))
                text = d.config(d.weekdays(date(2021, 6, 11), date(2021, 6, 15)))
                self.assertIn("/2021/05/11/", text)                             # their months start at 0
                self.assertEqual(text.count("url"), 2)                          # no weekend, and nothing twice
            finally:
                d.FOLDER = old


if __name__ == "__main__":
    unittest.main()
