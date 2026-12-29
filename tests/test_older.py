import json
import re
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

from bot.config import ROOT
from data_tools import older_test as o
from tests.test_demo import prices

SCRIPT = (ROOT / "data_tools" / "get_oanda_prices.sh").read_text(encoding="utf-8")


def save(path, bars, shift):
    """Fake bars saved the way OANDA sends them, moved by whole days."""
    rows = [{"complete": True, "time": str(b.time.timestamp() - shift * 86400), "volume": 1,
             "mid": dict(zip("ohlc", map(str, (b.open, b.high, b.low, b.close)))),
             "ask": {"c": str(b.close + .5)}, "bid": {"c": str(b.close - .5)}} for b in bars]
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("part-001.json", json.dumps({"instrument": "NAS100_USD", "granularity": "M5", "candles": rows}))


class OlderTests(unittest.TestCase):
    def test_marks(self):
        good = {"trades": 100, "total": 5, "without best 5": 1, "years": {2018: 1, 2019: 1, 2020: -1}}
        self.assertTrue(all(o.marks(good).values()))
        self.assertFalse(all(o.marks({**good, "years": {2018: 1, 2019: -1}}).values()))         # half is not enough
        self.assertFalse(all(o.marks({**good, "trades": 99}).values()))

    def test_the_script_asks_only_for_the_older_years(self):
        self.assertIsNotNone(re.search(r"older\) START=1514851200; END=1704067200;", SCRIPT))    # 2 Jan 2018, 1 Jan 2024
        r = subprocess.run(["bash", str(ROOT / "data_tools" / "get_oanda_prices.sh"), "oldest"], input="", text=True,
                           capture_output=True)
        self.assertEqual((r.returncode, "STOPPED" in r.stdout, "key" in r.stdout), (1, True, False))

    def test_a_full_run_and_newer_prices_refused(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "older.zip"
            for shift, code, words in ((364 * 4, 0, "B original"), (0, 2, "not new")):
                save(path, prices(30), shift)
                # a separate program, so the older calendar never leaks into the other tests
                r = subprocess.run([sys.executable, "-m", "data_tools.older_test", "--data", str(path)], cwd=ROOT,
                                   text=True, capture_output=True)
                self.assertEqual(r.returncode, code, r.stderr[-500:])
                self.assertIn(words, r.stdout + r.stderr)


if __name__ == "__main__":
    unittest.main()
