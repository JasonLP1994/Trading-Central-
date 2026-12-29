import json
import tempfile
import threading
import unittest
from datetime import date
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

from bot.config import SafetyError, load_config
from bot.futures_data import load_futures
from data_tools import databento_history as history

START, END = date(2026, 6, 2), date(2026, 6, 3)
HEAD = "ts_event,rtype,publisher_id,instrument_id,open,high,low,close,volume\n"


def row(minute, prices, contract=1, volume=10):
    return f"2026-06-02T14:{minute:02d}:00.000000000Z,33,1,{contract},{','.join(map(str, prices))},{volume}\n"


class PretendDatabento(BaseHTTPRequestHandler):
    def do_POST(self):
        body = self.rfile.read(int(self.headers["Content-Length"])).decode()
        self.server.calls.append((self.path, body))
        data = json.dumps(self.server.price).encode() if "get_cost" in self.path else (HEAD + row(0, (100, 101, 99, 100))).encode()
        self.send_response(200)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *args):
        pass


class DatabentoTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.server = HTTPServer(("127.0.0.1", 0), PretendDatabento)
        self.server.calls, self.server.price = [], 3.5
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.base = f"http://127.0.0.1:{self.server.server_port}"

    def buy(self, approved):
        return history.download("MNQ", START, END, approved, self.folder, self.base)

    def bought(self):
        return any("get_range" in path for path, _ in self.server.calls)

    def test_nothing_is_bought_above_the_approved_amount(self):
        self.assertRaisesRegex(SafetyError, "Nothing was bought", self.buy, 3)
        self.server.price = history.MOST + 1
        self.assertRaisesRegex(SafetyError, "Nothing was bought", self.buy, 10_000)
        for unclear in (None, "free", -1, True):
            self.server.price = unclear
            self.assertRaisesRegex(SafetyError, "nothing was bought", self.buy, 10)
        self.assertFalse(self.bought())
        self.assertEqual(list(self.folder.iterdir()), [])

    def test_buys_once(self):
        raw, price = self.buy(5)
        self.assertEqual((raw.exists(), price), (True, 3.5))
        self.server.calls.clear()
        self.assertRaisesRegex(SafetyError, "already here", self.buy, 5)
        self.assertEqual(self.server.calls, [])

    def test_joins_minutes_and_removes_contract_changes(self):
        raw = self.folder / "x-1m.csv"
        raw.write_text(HEAD + row(0, (100, 101, 99, 100.5)) + row(4, (100.5, 105, 100, 104)) + row(5, (104, 104, 103, 103))
                       + row(10, (203, 204, 202, 203), 2) + row(15, (203, 206, 203, 205), 2))
        out, count, rolls = history.convert(raw, "MNQ", load_config())
        bars = load_futures(out, load_config()).bars
        self.assertEqual((count, rolls), (3, ["2026-06-02"]))
        self.assertEqual([b.time.minute for b in bars], [0, 5, 15])
        self.assertEqual((bars[0].open, bars[0].high, bars[0].low, bars[0].close, bars[0].volume), (100, 105, 99, 104, 20))
        self.assertRaisesRegex(SafetyError, "not overwritten", history.convert, raw, "MNQ", load_config())


if __name__ == "__main__":
    unittest.main()
