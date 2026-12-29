import contextlib
import functools
import io
import json
import re
import tempfile
import threading
import unittest
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from bot.config import RULE_FILES, ROOT, SafetyError, load_config
from bot.futures_data import load_futures, write_fake_futures
from bot.market_data import Bar
from bot.sessions import trade_date, windows
from data_tools.oanda_backtest import NAME
from demo import oanda_client, setups, trader
from tests.test_oanda import candle

CONFIG = load_config()
candle = functools.lru_cache(200_000)(candle)          # the same candles are sent many times
_folder = tempfile.TemporaryDirectory()
unittest.addModuleCleanup(_folder.cleanup)


@functools.cache
def prices(seed):
    path = Path(_folder.name) / f"{seed}.csv"
    if not path.exists():
        write_fake_futures(path, CONFIG, days=45, seed=seed)
    return load_futures(path, CONFIG).bars


def at(text):
    return datetime.fromisoformat("2026-" + text + "+00:00")


# Made-up moments at which exactly one setup appears: (setup, side, time the candle closed). UTC; New York opens 13:30.
CASES = [("A", "long", at("07-13T14:05")), ("A", "short", at("07-06T14:05")), ("B", "long", at("07-08T13:55")),
         ("B", "short", at("07-02T14:15")), ("C", "long", at("07-08T14:30")), ("C", "short", at("07-15T14:00")),
         ("D", "long", at("07-02T16:00")), ("D", "short", at("07-02T18:00"))]
A, _, B, _, C, C_SHORT, D, _ = CASES
SEED = 0


def ones(b):
    """A 5-minute candle as five 1-minute candles with the same open, high, low and close."""
    out, last = [], b.open
    for i, close in enumerate((b.open, b.high, b.low, (b.low + b.close) / 2, b.close)):
        out.append(Bar(b.time + timedelta(minutes=i), last, max(last, close), min(last, close), close, 1))
        last = close
    return out


class Pretend(BaseHTTPRequestHandler):
    """Enough of OANDA's practice server to trade against."""
    def answer(self, data, code=200):
        body = json.dumps(data).encode()
        self.send_response(code)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass

    def do_GET(self):
        w, url = self.server.world, urlparse(self.path)
        w.keys.add(self.headers["Authorization"])
        query, end = parse_qs(url.query), url.path.rsplit("/", 1)[-1]
        now = w.now.timestamp()
        if w.redirect:
            self.send_response(302)
            self.send_header("Location", w.redirect)
            self.end_headers()
        elif end == "accounts":
            self.answer({"accounts": [{"id": "101-1", "tags": []}, {"id": "101-2", "mt4AccountID": 5, "tags": []}]})
        elif end == "summary":
            self.answer({"account": {"currency": "GBP", "balance": str(w.balance), "NAV": str(w.balance)}})
        elif end == "instruments":
            self.answer({"instruments": [{"name": NAME, "displayPrecision": 1, "minimumTradeSize": "1"}]})
        elif end == "candles":
            start, size = float(query["from"][0]), query["granularity"][0]
            seconds = {"M5": 300, "M1": 60}[size]
            bars = [b for b in w.bars if start - 300 < b.time.timestamp() <= now]
            bars = [b for b in (bars if size == "M5" else [x for b in bars for x in ones(b)])
                    if start <= b.time.timestamp() <= now - (0 if size == "M5" else w.minutes_behind)]
            self.answer({"instrument": NAME, "granularity": size, "candles": [
                candle(b.time.timestamp(), b.open, b.high, b.low, b.close, int(b.volume), 0.5,
                       b.time.timestamp() + seconds <= now) for b in bars][:w.page]})
        elif end == "pricing":
            mid = w.mid()
            self.answer({"time": str(now + w.clock_error), "homeConversions": [{"currency": "USD", "accountLoss": "0.8"}],
                         "prices": [{"time": str(now - w.price_age), "tradeable": True, "bids": [{"price": str(mid - .25)}],
                                     "asks": [{"price": str(mid + .25)}]}]})
        elif end == "trades":
            self.answer({"trades": w.trades})
        else:
            self.answer({"trade": next(t for t in w.trades if t["id"] == end)})

    def do_POST(self):
        w = self.server.world
        order = json.loads(self.rfile.read(int(self.headers["Content-Length"])))["order"]
        w.orders.append(order)
        if w.refuse:
            return self.answer({"orderCancelTransaction": {"reason": "MARKET_HALTED"}}, 201)
        trade = {"id": str(len(w.trades) + 1), "instrument": NAME, "state": "OPEN", "openTime": str(w.now.timestamp()),
                 "price": str(w.mid()), "realizedPL": "0", "financing": "0", "clientExtensions": order["tradeClientExtensions"]}
        if not w.lose_stop:
            trade.update(stopLossOrder=order["stopLossOnFill"])
            if "takeProfitOnFill" in order and not w.lose_target:
                trade.update(takeProfitOrder=order["takeProfitOnFill"])
        w.trades.append(trade)
        if w.lose_reply:
            return self.answer({}, 503)
        self.answer({"orderFillTransaction": {"tradeOpened": {"tradeID": trade["id"]}}}, 201)

    def do_PUT(self):
        w = self.server.world
        self.rfile.read(int(self.headers["Content-Length"]))
        w.finish(self.path.split("/")[-2], 12.5)
        self.answer({})


class World:
    def __init__(self, bars, now):
        self.bars, self.now, self.balance = bars, now, 50_000
        self.trades, self.orders, self.keys, self.said = [], [], set(), []
        self.refuse = self.lose_reply = self.lose_stop = self.lose_target = False
        self.page, self.minutes_behind = 5000, 0
        self.redirect, self.clock_error, self.price_age = None, 0, 1
        self.answers = {"yes": "yes"}

    def mid(self):
        return next(b.open if self.now < b.time + timedelta(minutes=4) else b.close
                    for b in reversed(self.bars) if b.time <= self.now)

    def finish(self, trade_id, result):
        trade = next(t for t in self.trades if t["id"] == trade_id)
        trade.update(state="CLOSED", closeTime=str(self.now.timestamp()), realizedPL=str(result), averageClosePrice="1")


class DemoTests(unittest.TestCase):
    def start(self, case=B, approve="yes", order="BACD", news="none", story="Calm day", bookmap=("none",), mode="ask"):
        self.setup, self.side, signal = case
        if order:                                       # A is switched off in the bot, but stays tested
            self.addCleanup(setattr, setups, "ORDER", setups.ORDER)
            setups.ORDER = order
        w = self.w = World(list(prices(SEED)), signal + timedelta(seconds=5))
        server = HTTPServer(("127.0.0.1", 0), Pretend)
        server.world = w
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        old = oanda_client.PRACTICE
        oanda_client.PRACTICE = f"http://127.0.0.1:{server.server_port}"
        self.addCleanup(setattr, oanda_client, "PRACTICE", old)
        client = oanda_client.Client("pretend-key")
        client.account, = client.accounts()          # the MetaTrader account is left out

        replies = iter(bookmap)

        def ask(question, seconds):
            if "Type auto" in question:
                return mode
            if "Bookmap" in question:
                return next(replies)
            return story if "story" in question else news if "news" in question else approve() if callable(approve) else approve
        self.journal = Path(tempfile.mkdtemp(dir=_folder.name)) / "j.jsonl"
        bot = trader.Trader(client, CONFIG, ask, w.said.append, lambda: w.now,
                            lambda s: setattr(w, "now", w.now + timedelta(seconds=s)), self.journal)
        bot.connect()
        return bot

    def go(self, bot):
        bot.step()       # macro
        bot.step()       # look at the bar that just closed

    def events(self):
        return [json.loads(x)["event"] for x in self.journal.read_text().splitlines()]

    def test_only_the_practice_address_exists(self):
        self.assertEqual(oanda_client.PRACTICE, "https://api-fxpractice.oanda.com")
        code = "".join(p.read_text() for p in (ROOT / "demo").glob("*.py"))
        self.assertEqual(set(re.findall(r"https?://[\w.-]+", code)), {"https://api-fxpractice.oanda.com"})
        self.assertNotIn("fxtrade", code)
        self.assertNotIn("environ", code)
        self.assertLessEqual({"demo/oanda_client.py", "demo/trader.py"}, set(RULE_FILES))

    def test_each_setup_both_ways(self):
        for case in CASES:
            bot = self.start(case)
            self.go(bot)
            order, = self.w.orders
            sign, day = (1 if self.side == "long" else -1), windows(trade_date(case[2]))["new_york"][0]
            entry, stop, units = float(order["priceBound"]), float(order["stopLossOnFill"]["price"]), int(order["units"])
            self.assertGreater(units * sign, 0)
            self.assertGreater((entry - stop) * sign, 0)
            self.assertLessEqual(abs(units) * abs(entry - stop) * 0.8, 50_000 * CONFIG["risk"]["risk_per_trade"])
            self.assertEqual((order["type"], order["timeInForce"], order["positionFill"]), ("MARKET", "FOK", "OPEN_ONLY"))
            self.assertEqual(setups.read_id(order["tradeClientExtensions"]["comment"]), (self.setup, sign, case[2]))
            if self.setup == "C":
                self.assertNotIn("takeProfitOnFill", order)
            else:
                target = float(order["takeProfitOnFill"]["price"])
                self.assertGreater((target - entry) * sign, 0)
                if self.setup in "AB":
                    self.assertAlmostEqual((target - entry) * sign / ((entry - stop) * sign + 0.5), 2, delta=0.05)
            if self.setup == "A":
                opening = [b for b in self.w.bars if day <= b.time < day + timedelta(minutes=15)]
                self.assertAlmostEqual(stop, min(b.low for b in opening) - 1 if sign == 1
                                       else max(b.high for b in opening) + 1, delta=0.06)
            self.assertIn(setups.NAMES[self.setup], " ".join(self.w.said))
            self.assertIn("not proof", " ".join(self.w.said))
            self.assertEqual(self.events(), ["macro", "mode", "bookmap contract", "setup", "bookmap",
                                             "approved by Jason", "order", "opened"])
            self.w.now += timedelta(minutes=10)
            bot.step()
            self.assertEqual(len(self.w.orders), 1)           # watching, not looking for another
            self.w.finish("1", 100)
            bot.step()
            closed = self.journal_events()[-1]
            self.assertEqual((closed["event"], closed["setup"]), ("closed", self.setup))
            self.assertGreater(closed["r"], 0)
            self.assertEqual(self.w.keys, {"Bearer pretend-key"})
            self.assertNotIn("pretend-key", self.journal.read_text() + "".join(self.w.said))

    def journal_events(self):
        return [json.loads(x) for x in self.journal.read_text().splitlines()]

    def test_nothing_but_yes_places_a_trade(self):
        for case in (A, B, C, D):
            for answer in (None, "", "no", "y", "ok go", "yes please"):
                self.go(self.start(case, approve=answer))
                self.assertEqual((self.w.orders, self.events()[-1]), ([], "not approved"))

    def test_order_when_two_show_up_together(self):
        for when, first in (("07-07T14:00", "B"), ("07-21T13:50", "B"), ("07-14T14:00", "B"), ("07-15T14:30", "B")):
            self.go(self.start(("B", "", at(when)), mode="auto"))
            self.assertEqual([o["tradeClientExtensions"]["comment"][0] for o in self.w.orders], [first])

    def test_a_is_switched_off(self):
        self.assertEqual(setups.ORDER, "BCD")
        for case in CASES:
            self.go(self.start(case, mode="auto", order=None))
            self.assertEqual(len(self.w.orders), case[0] != "A")
        self.go(self.start(("B", "", at("07-21T13:50")), mode="auto", order=None))          # A and B together
        self.assertEqual([o["tradeClientExtensions"]["comment"][0] for o in self.w.orders], ["B"])

    def test_a_and_b_only_the_first_of_the_day(self):
        for case in (A, B):
            bot = self.start(case, mode="auto")
            self.w.now = windows(trade_date(case[2]))["new_york"][0] + timedelta(minutes=20, seconds=5)
            bot.step()
            found = []
            bot.look = lambda bars, day, account, used: found.extend(
                s.setup for s in bot.signals(bars, day, bot.quote(), used))
            while self.w.now < windows(trade_date(case[2]))["new_york"][0] + timedelta(minutes=140):
                bot.done = None
                bot.step()
                self.w.now += timedelta(minutes=5)
            self.assertEqual(found.count(case[0]), 1)

    def test_setup_d_once_a_day(self):
        bot = self.start(D, mode="auto")
        self.go(bot)
        self.w.finish("1", 5)
        self.w.now = CASES[7][2] + timedelta(seconds=5)         # the same day has another one two hours later
        bot.active, bot.done = None, None
        bot.step()
        self.assertEqual(len(self.w.orders), 1)

    def test_setup_d_needs_fresh_one_minute_prices(self):
        bot = self.start(D, mode="auto")
        self.w.minutes_behind = 120
        self.go(bot)
        self.assertEqual(self.w.orders, [])
        self.assertIn("1-minute prices are late", " ".join(self.w.said))

    def test_setup_d_closes_when_candle_3_ends_also_after_a_restart(self):
        for restart in (False, True):
            bot = self.start(D, mode="auto")
            self.go(bot)
            if restart:
                bot = self.restarted()
                bot.ask = lambda *a: ""                                      # no story: only the open trade matters
            self.w.now = D[2] + timedelta(minutes=59, seconds=50)
            self.assertLessEqual(bot.step(), 10)
            self.assertEqual(self.w.trades[0]["state"], "OPEN")
            self.w.now = D[2] + timedelta(minutes=60)
            bot.step()
            self.assertEqual(self.w.trades[0]["state"], "CLOSED")
            self.assertIn("Candle 3 has ended", " ".join(self.w.said))
            bot.step()
            closed = next(e for e in self.journal_events() if e["event"] == "closed")
            self.assertEqual(closed["setup"], "D")
            self.assertIsNotNone(closed["r"])                          # the risk is still known after a restart

    def restarted(self):
        w = self.w
        bot = trader.Trader(oanda_client.Client("pretend-key"), CONFIG, lambda *a: self.fail("asked"), w.said.append,
                            lambda: w.now, lambda s: None, self.journal)
        bot.client.account = "101-1"
        return bot

    def test_setup_c_is_checked_every_half_hour(self):
        for restart in (False, True):
            for case in (C, C_SHORT):
                bot = self.start(case, mode="auto")
                self.go(bot)
                if restart:
                    bot = self.restarted()
                day, sign = trade_date(case[2]), 1 if case[1] == "long" else -1
                opens = windows(day)["new_york"][0]
                history = setups.usual_moves(self.w.bars, day)
                look = case[2]
                end = windows(day)["new_york"][1] - timedelta(minutes=5)
                while look + timedelta(minutes=30) < end and self.w.trades[0]["state"] == "OPEN":
                    self.w.now = look + timedelta(minutes=29)
                    bot.step()
                    self.assertEqual(self.w.trades[0]["state"], "OPEN")       # never between two looks
                    look += timedelta(minutes=30)
                    self.w.now = look + timedelta(seconds=3)
                    bot.step()
                    today = [b for b in self.w.bars if opens <= b.time < look]
                    leave = setups.leave_c(today, history, sign)
                    self.assertEqual(self.w.trades[0]["state"], "CLOSED" if leave else "OPEN")
                self.w.now = end
                bot.step()
                self.assertEqual(self.w.trades[0]["state"], "CLOSED")

    def test_setup_c_closes_when_it_cannot_be_checked(self):
        bot = self.start(C, mode="auto")
        self.go(bot)
        self.w.bars = [b for b in self.w.bars if b.time < C[2]]                # prices stop arriving
        self.w.mid = lambda: 100
        self.w.now = C[2] + timedelta(minutes=30, seconds=3)
        self.assertEqual(bot.step(), 3)
        self.assertEqual(self.w.trades[0]["state"], "OPEN")
        self.w.now = C[2] + timedelta(minutes=35)
        bot.step()
        self.assertEqual(self.w.trades[0]["state"], "CLOSED")
        self.assertIn("to be safe", " ".join(self.w.said))

    def test_missing_prices_give_no_setup(self):
        for case in (A, B, C, D):
            bot = self.start(case, mode="auto")
            gone = windows(trade_date(case[2]))["new_york"][0] + timedelta(minutes=10)
            self.w.bars = [b for b in self.w.bars if b.time != gone]
            self.go(bot)
            self.assertEqual(self.w.orders, [])
            self.assertIn("missing", " ".join(self.w.said))
        bot = self.start(C, mode="auto")
        self.w.bars = [b for b in self.w.bars if b.time > C[2] - timedelta(days=9)]      # too few past days
        self.go(bot)
        self.assertEqual(self.w.orders, [])
        self.assertIn("C and D are off", " ".join(self.w.said))

    def test_a_setup_seen_late_is_skipped(self):
        bot = self.start(B, mode="auto")
        bot.step()
        self.w.now += timedelta(seconds=100)
        bot.step()
        self.assertEqual(self.w.orders, [])

    def test_after_a_trade_the_next_chance_is_the_next_candle(self):
        bot = self.start(("C", "", at("07-08T14:25")), mode="auto")
        bot.step()
        bot.active = {"id": "9", "signal": None, "setup": "B", "risk": 100}
        self.w.trades = [{"id": "9", "instrument": NAME, "state": "CLOSED", "openTime": str(self.w.now.timestamp()),
                          "closeTime": str(self.w.now.timestamp()), "realizedPL": "1", "financing": "0"}]
        self.w.now = C[2] + timedelta(seconds=5)
        self.w.trades[0]["closeTime"] = str(self.w.now.timestamp() - 2)         # closed just after the candle did
        bot.step()
        self.assertEqual(self.w.orders, [])
        bot.active, bot.done = {"id": "9", "signal": None, "setup": "B", "risk": 100}, None
        self.w.trades[0]["closeTime"] = str(self.w.now.timestamp() - 9)         # closed just before the candle did
        bot.step()
        bot.step()
        self.assertEqual(len(self.w.orders), 1)

    def test_past_prices_arrive_in_pages(self):
        bot = self.start(B, mode="auto")
        whole = bot.prices(B[2])
        self.w.page, bot.past = 5000, (None, [])
        self.assertGreater(len(whole), 5000)
        self.assertEqual([b.time for b in whole], [b.time for b in self.w.bars if whole[0].time <= b.time < B[2]])

    def test_the_score_of_each_setup(self):
        bot = self.start(B, mode="auto")
        self.go(bot)
        self.w.finish("1", 100)                                  # closed by OANDA while the bot is off
        bot = self.restarted()
        bot.catch_up()
        bot.catch_up()
        self.assertEqual(self.events().count("closed"), 1)
        with open(self.journal, "a") as f:
            f.write(json.dumps({"event": "closed", "signal": "old amd_reversal", "result": 5, "r": 1}) + '\n{"cut short')
        old, trader.JOURNAL = trader.JOURNAL, self.journal
        self.addCleanup(setattr, trader, "JOURNAL", old)
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            trader.main(["score"])
        line = next(x for x in out.getvalue().splitlines() if x.startswith("SETUP B")).split()
        self.assertEqual((line[-4], line[-3], line[-1]), ("1", "1", "+100.00"))
        self.assertRegex(out.getvalue(), r"All +1 +1 ")

    def test_a_price_that_ran_away(self):
        def ran():
            i = next(i for i, b in enumerate(self.w.bars) if b.time + timedelta(minutes=5) > self.w.now)
            b, move = self.w.bars[i], 0.4 * abs(self.w.bars[i].open - self.planned_stop())
            self.w.bars[i] = type(b)(b.time, b.open + move, b.high + move, b.low, b.close + move, b.volume)
            return "yes"
        self.go(self.start(A, approve=ran))
        self.assertEqual(self.w.orders, [])
        self.assertIn("moved too far", " ".join(self.w.said))

    def planned_stop(self):
        text = next(x for x in self.w.said if "stop " in x and "units near" in x)
        return float(re.search(r"stop ([\d,.]+\d)", text)[1].replace(",", ""))

    def test_the_futures_paper_system_does_not_use_these_setups(self):
        self.assertEqual(set(CONFIG["setups"]), {"amd_reversal", "trend_pullback_proxy"})
        code = (ROOT / "demo" / "setups.py").read_text()
        self.assertNotIn("oanda_client", code)
        self.assertIn("demo/setups.py", RULE_FILES)

    def test_bookmap_is_a_note_and_never_a_check(self):
        def note(): return next(e for e in map(json.loads, self.journal.read_text().splitlines()) if e["event"] == "bookmap")
        for case, bookmap, reading in (
                (B, ("mnqu2026", "sellers", "flat"), "supports"), (B, ("NQU2026", "buyers", "flat"), "against"),
                (CASES[3], ("MNQU2026", " Buyers ", "down"), "supports"), (B, ("MNQU2026", "none", "flat"), "neutral"),
                (B, ("ESU2026", "MNQH2026", "MNQU2026", "what", "sellers", "sideways", "up"), "supports"),
                (B, ("MNQU2026", "skip"), "skipped"), (B, ("none",), "not available")):
            self.go(self.start(case, bookmap=bookmap))
            self.assertEqual(note()["reading"], reading)
            self.assertEqual(len(self.w.orders), 1)                # his yes decides, whatever the note says
            checks = next(json.loads(x) for x in self.journal.read_text().splitlines() if '"setup"' in x)["checks"]
            self.assertEqual(next(s for n, s, _ in checks if n == "BOOKMAP"), "NOT TESTED")
        self.go(self.start(approve="no", bookmap=("MNQU2026", "sellers", "flat")))
        self.assertEqual(self.w.orders, [])                        # a good reading places nothing by itself

    def test_time_limit_covers_all_questions(self):
        bot = self.start(bookmap=("MNQU2026",))
        bot.step()
        asked = []

        def slow(question, seconds):
            asked.append(seconds)
            self.w.now += timedelta(seconds=150)
            return "sellers" if "bubbles" in question else "flat"
        bot.ask = slow
        bot.step()
        self.assertEqual((len(asked), self.w.orders, self.events()[-1]), (2, [], "not approved"))
        self.assertLess(asked[1], 100)

    def test_automatic_places_the_same_order_without_asking(self):
        for case in CASES:
            self.go(self.start(case))
            asked, = self.w.orders
            bot = self.start(case, mode=" Auto ", approve=lambda: self.fail("asked"), bookmap=())
            self.go(bot)
            self.assertEqual(self.w.orders, [asked])
            self.assertEqual(self.events(), ["macro", "mode", "setup", "automatic", "order", "opened"])
            self.w.now += timedelta(minutes=10)
            bot.step()
            self.assertEqual(len(self.w.orders), 1)

    def test_only_the_exact_word_turns_automatic_on_and_only_for_that_day(self):
        for mode in (None, "", "yes", "ask", "automatic", "autopilot", "cd ~ && auto"):
            self.go(self.start(mode=mode, approve="no"))
            self.assertEqual((self.w.orders, self.events()[-1]), ([], "not approved"))
        bot = self.start(mode="auto", approve="no")
        bot.step()
        bot.auto_day -= timedelta(days=1)                  # yesterday's choice does not count today
        bot.step()
        self.assertEqual((self.w.orders, self.events()[-1]), ([], "not approved"))

    def test_automatic_keeps_every_safety_check(self):
        self.go(self.start(mode="auto", story=""))
        self.assertEqual(self.w.orders, [])
        self.go(self.start(mode="auto", news="15:00"))
        self.assertEqual(self.w.orders, [])
        bot = self.start(mode="auto")
        self.lost_today()
        self.go(bot)
        self.assertEqual(self.w.orders, [])
        bot = self.start(mode="auto")
        self.w.trades.append({"id": "9", "instrument": NAME, "state": "OPEN", "openTime": "0"})
        self.go(bot)
        self.assertEqual(self.w.orders, [])
        bot = self.start(mode="auto")
        self.w.lose_stop = True
        self.assertRaisesRegex(SafetyError, "without its stop", self.go, bot)
        self.assertEqual(self.w.trades[0]["state"], "CLOSED")

    def test_macro_check_blocks(self):
        self.go(self.start(story=""))
        self.assertEqual(self.w.orders, [])
        self.go(self.start(news="15:00"))          # UK summer time: five minutes after this signal
        self.assertEqual(self.w.orders, [])
        self.go(self.start(news="13:30, 19:00"))
        self.assertEqual(len(self.w.orders), 1)

    def test_everything_is_checked_again_after_yes(self):
        def later(change):
            def approve():
                change()
                return "yes"
            return approve
        cases = {"too old": lambda: setattr(self.w, "now", self.w.now + timedelta(minutes=31)),
                 "tradeable": lambda: setattr(self.w, "price_age", 60),
                 "stop or target": lambda: self.crash(),
                 "daily loss": lambda: self.lost_today(),
                 "another Nasdaq": lambda: self.w.trades.append(
                     {"id": "9", "instrument": NAME, "state": "OPEN", "openTime": "0"})}
        for reason, change in cases.items():
            self.go(self.start(approve=later(change)))
            self.assertEqual(self.w.orders, [], reason)
            self.assertIn(reason, " ".join(self.w.said))

    def crash(self):
        i = next(i for i, b in enumerate(self.w.bars) if b.time + timedelta(minutes=5) > self.w.now)
        b = self.w.bars[i]
        self.w.bars[i] = type(b)(b.time, b.open, b.high, b.low - 5000, b.close, b.volume)

    def lost_today(self):
        at = str(self.w.now.timestamp())
        self.w.balance = 48_900
        self.w.trades.append({"id": "8", "instrument": "EUR_USD", "state": "CLOSED", "openTime": at, "closeTime": at,
                              "realizedPL": "-1100", "financing": "0"})

    def test_lost_reply_never_sends_twice(self):
        bot = self.start()
        self.w.lose_reply = True
        self.go(bot)
        self.assertEqual((len(self.w.orders), self.events()[-1]), (1, "opened"))

    def test_refused_order(self):
        bot = self.start()
        self.w.refuse = True
        self.go(bot)
        self.assertEqual(self.events()[-1], "not placed")
        bot.step()
        self.assertEqual(len(self.w.orders), 1)

    def test_trade_without_stop_is_closed_and_bot_stops(self):
        bot = self.start()
        self.w.lose_stop = True
        self.assertRaisesRegex(SafetyError, "without its stop", self.go, bot)
        self.assertEqual(self.w.trades[0]["state"], "CLOSED")

    def test_restart_finds_the_trade_and_closes_it_at_the_end_of_the_session(self):
        for case in (A, B):
            self.go(self.start(case))
            w, bot = self.w, self.restarted()
            self.assertLessEqual(bot.step(), 15)
            self.assertEqual(w.trades[0]["state"], "OPEN")
            w.now = windows(trade_date(w.now))["new_york"][1] - timedelta(minutes=5)
            bot.step()
            self.assertEqual(w.trades[0]["state"], "CLOSED")

    def test_missing_target_is_closed_too(self):
        bot = self.start(D, mode="auto")
        self.w.lose_target = True
        self.assertRaisesRegex(SafetyError, "without its stop or target", self.go, bot)
        self.assertEqual(self.w.trades[0]["state"], "CLOSED")

    def test_late_prices_wrong_clock_and_redirects(self):
        bot = self.start()
        self.w.bars = [b for b in self.w.bars if b.time < B[2] - timedelta(minutes=5)]
        self.go(bot)
        self.assertEqual(bot.step(), 3)
        self.w.now += timedelta(minutes=1)
        bot.step()
        self.assertIn("late or missing", self.w.said[-1])
        self.w.clock_error = 90
        self.assertRaisesRegex(SafetyError, "clock", bot.quote)
        self.w.redirect = "http://127.0.0.1:9/elsewhere"
        self.assertRaises(SafetyError, bot.client.summary)
        self.assertEqual(self.w.orders, [])

    def test_daily_limits_count_todays_trades(self):
        bot = self.start()
        at = str(self.w.now.timestamp())
        self.w.trades = [{"id": str(n), "instrument": NAME, "state": "CLOSED", "openTime": at, "closeTime": at,
                          "realizedPL": "-10", "financing": "0"} for n in range(3)]
        self.go(bot)
        self.assertEqual(self.w.orders, [])
        self.assertIn("daily trade limit", " ".join(self.w.said))


if __name__ == "__main__":
    unittest.main()
