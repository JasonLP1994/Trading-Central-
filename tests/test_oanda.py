import contextlib
import io
import json
import os
import re
import shutil
import subprocess
import tempfile
import threading
import time
import unittest
import zipfile
from datetime import timedelta
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from bot.config import ROOT, SafetyError, load_config
from bot.futures_data import FuturesData, Label, load_futures, write_fake_futures
from bot.market import Market
from data_tools import oanda_backtest as oanda

SCRIPT = ROOT / "data_tools" / "get_oanda_prices.sh"
KEY = "pretend-0123-key"


def candle(when, o, h, l, c, volume=10, spread=2.0, complete=True):
    def side(shift): return {k: str(v + shift) for k, v in zip("ohlc", (o, h, l, c))}
    return {"complete": complete, "volume": volume, "time": f"{when:.9f}",
            "mid": side(0), "bid": side(-spread / 2), "ask": side(spread / 2)}


class PretendOanda(BaseHTTPRequestHandler):
    def do_GET(self):
        self.server.calls.append((self.path, dict(self.headers)))
        start = int(parse_qs(urlparse(self.path).query)["from"][0])
        body = json.dumps({"instrument": oanda.NAME, "granularity": parse_qs(urlparse(self.path).query)["granularity"][0],
                           "candles": [candle(start, 100, 101, 99, 100)]}).encode()
        self.send_response(self.server.code)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


class OandaTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)

    def zip(self, candles, name=oanda.NAME):
        path = self.folder / "prices.zip"
        with zipfile.ZipFile(path, "w") as z:
            z.writestr("part-001.json", json.dumps({"instrument": name, "granularity": "M5", "candles": candles}))
        return path

    def test_script_reads_prices_only_from_the_practice_server(self):
        code = "\n".join(x for x in SCRIPT.read_text().splitlines() if not x.lstrip().startswith("#"))
        self.assertEqual(re.findall(r"https?://[^\s\"?]+", code),
                         ["https://api-fxpractice.oanda.com/v3/instruments/NAS100_USD/candles"])
        self.assertNotRegex(code, r"orders|accounts|POST|PUT|--data|fxtrade|\s-L\b|--location")

    @unittest.skipUnless(all(map(shutil.which, ("bash", "curl", "zip"))), "needs bash, curl and zip")
    def test_script_downloads_everything_and_keeps_the_key_private(self):
        server = HTTPServer(("127.0.0.1", 0), PretendOanda)
        server.calls, server.code = [], 200
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        copy = self.folder / "script.sh"
        copy.write_text(SCRIPT.read_text().replace("https://api-fxpractice.oanda.com", f"http://127.0.0.1:{server.server_port}")
                        .replace("=https", "=http"))
        home = self.folder / "home"
        home.mkdir()
        env = {"PATH": os.environ["PATH"], "HOME": str(home), "TMPDIR": str(self.folder), "NO_PROXY": "127.0.0.1"}

        def go(key): return subprocess.run(["bash", str(copy)], input=key + "\n", env=env, text=True, capture_output=True)
        self.assertEqual((go('bad"key').returncode, server.calls), (1, []))
        done = go(KEY)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertNotIn(KEY, done.stdout + done.stderr)
        ranges = [parse_qs(urlparse(p).query) for p, _ in server.calls]
        edges = [(int(q["from"][0]), int(q["to"][0])) for q in ranges]
        self.assertTrue(all(a[1] == b[0] for a, b in zip(edges, edges[1:])))
        self.assertTrue(all((b - a) / 300 <= 5000 for a, b in edges))
        self.assertLessEqual(edges[-1][1], time.time())
        self.assertEqual({h["Authorization"] for _, h in server.calls}, {f"Bearer {KEY}"})
        result, = home.glob("*.zip")
        with zipfile.ZipFile(result) as z:
            self.assertEqual(len(z.namelist()), len(edges))
            self.assertFalse(any(KEY.encode() in z.read(n) for n in z.namelist()))
        self.assertEqual(len(oanda.read(result)[0]), len(edges))
        server.code = 401
        refused = go(KEY)
        self.assertEqual(refused.returncode, 1)
        self.assertIn("did not accept", refused.stdout)
        self.assertEqual([p.name for p in self.folder.glob("oanda.*")], [])

    @unittest.skipUnless(all(map(shutil.which, ("bash", "curl", "zip"))), "needs bash, curl and zip")
    def test_script_downloads_one_minute_prices(self):
        server = HTTPServer(("127.0.0.1", 0), PretendOanda)
        server.calls, server.code = [], 200
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        copy, first = self.folder / "script.sh", int(time.time()) // 86400 * 86400 - 10 * 86400
        text = SCRIPT.read_text().replace("https://api-fxpractice.oanda.com", f"http://127.0.0.1:{server.server_port}")
        self.assertIn("START=1704153600 ", text)
        copy.write_text(text.replace("=https", "=http").replace("START=1704153600 ", f"START={first} "))
        env = {"PATH": os.environ["PATH"], "HOME": str(self.folder), "TMPDIR": str(self.folder), "NO_PROXY": "127.0.0.1"}
        done = subprocess.run(["bash", str(copy), "minute"], input=KEY + "\n", env=env, text=True, capture_output=True)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        asked = [parse_qs(urlparse(p).query) for p, _ in server.calls]
        self.assertEqual({q["granularity"][0] for q in asked}, {"M1"})
        edges = [(int(q["from"][0]), int(q["to"][0])) for q in asked]
        self.assertEqual((edges[0][0], edges[-1][1], len(edges)), (first, first + 10 * 86400, 4))
        self.assertTrue(all((b - a) / 60 <= 5000 for a, b in edges))
        self.assertTrue(all(a[1] == b[0] for a, b in zip(edges, edges[1:])))
        result, = self.folder.glob("oanda-nas100-1min-*.zip")
        self.assertRaisesRegex(SafetyError, "not 5-minute", oanda.read, result)     # never mixed up with 5-minute prices

    def test_bad_prices_are_refused(self):
        t = 1767623400
        good = candle(t, 100, 101, 99, 100)
        self.assertEqual(len(oanda.read(self.zip([good, good, candle(t + 300, 1, 1, 1, 1, complete=False)]))[0]), 1)
        for bad in ([candle(t, 100, 99, 98, 100)], [candle(t, 100, float("inf"), 99, 100)], [candle(t + 60, 100, 101, 99, 100)],
                    [candle(t, 100, 101, 99, 100, spread=-1)], [good, candle(t, 100, 102, 99, 100)], []):
            self.assertRaises(SafetyError, oanda.read, self.zip(bad))
        self.assertRaisesRegex(SafetyError, "not 5-minute", oanda.read, self.zip([good], "EUR_USD"))

    def test_rules_stay_the_same_and_costs_include_the_spread(self):
        config = load_config()
        new = oanda.settings(config, 2.0)
        self.assertEqual(new["execution"]["slippage_ticks"] * 0.25, 1.25)
        for part in ("risk", "setups", "session", "regime", "indicators"):
            self.assertEqual(new[part], config[part])
        self.assertNotIn(oanda.NAME, load_config()["instruments"])

    def test_full_run_and_never_paper(self):
        config = load_config()
        fake = self.folder / "fake.csv"
        write_fake_futures(fake, config, days=30)
        bars = load_futures(fake, config).bars
        gone = bars[-1000].time
        path = self.zip([candle(b.time.timestamp(), b.open, b.high, b.low, b.close, int(b.volume))
                         for b in bars if b.time != gone])
        read, spreads = oanda.read(path)
        self.assertAlmostEqual(oanda.new_york_spread(read, spreads), 2.0)
        data = FuturesData(Label(oanda.NAME, "OANDA", "CFD", 5, "x", 0), read)
        quality = oanda.day_quality(Market(data, oanda.settings(config, 2.0)))
        self.assertEqual((quality["complete"], quality["a bar missing later"]), (29, 1))
        (self.folder / "reports").mkdir()
        root, oanda.ROOT = oanda.ROOT, self.folder
        self.addCleanup(setattr, oanda, "ROOT", root)
        with contextlib.redirect_stdout(io.StringIO()) as out:
            oanda.main(["--data", str(path)])
        self.assertIn("OANDA CFD, not futures", out.getvalue())
        self.assertEqual(len(list((self.folder / "reports").iterdir())), 2)
        fake.with_suffix(".json").write_text(json.dumps(data.label.__dict__))
        self.assertRaisesRegex(SafetyError, "unknown instrument", load_futures, fake, config)


if __name__ == "__main__":
    unittest.main()
