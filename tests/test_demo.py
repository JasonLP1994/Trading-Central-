import functools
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
from bot.market import Market
from bot.sessions import trade_date, windows
from bot.setups import detect
from data_tools.oanda_backtest import NAME
from demo import oanda_client, trader
from tests.test_oanda import candle

CONFIG = load_config()
_folder = tempfile.TemporaryDirectory()
unittest.addModuleCleanup(_folder.cleanup)


@functools.cache
def MARKET(seed):
    prices(seed)
    return Market(load_futures(Path(_folder.name) / f"{seed}.csv", CONFIG), CONFIG)


def prices(seed):
    path = Path(_folder.name) / f"{seed}.csv"
    if not path.exists():
        write_fake_futures(path, CONFIG, days=30, seed=seed)
    return load_futures(path, CONFIG).bars


# Made-up days on which the fixed rules find a complete setup: (seed, side, time the signal bar closed)
LONG = 26, "long", datetime(2026, 6, 8, 15, 0, tzinfo=timezone.utc)
SHORT = 3, "short", datetime(2026, 6, 26, 16, 35, tzinfo=timezone.utc)

# Setup C: the first breakout of a day, one each way, and a second breakout on the first of those days
BREAK_LONG = 26, "long", datetime(2026, 6, 16, 14, 0, tzinfo=timezone.utc)
BREAK_SHORT = 3, "short", datetime(2026, 6, 15, 14, 0, tzinfo=timezone.utc)
BREAK_AGAIN = 26, "long", datetime(2026, 6, 16, 14, 15, tzinfo=timezone.utc)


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
            start = float(query["from"][0])
            bars = [b for b in w.bars if start <= b.time.timestamp() <= now]
            self.answer({"instrument": NAME, "granularity": "M5", "candles": [
                candle(b.time.timestamp(), b.open, b.high, b.low, b.close, int(b.volume), 0.5,
                       b.time.timestamp() + 300 <= now) for b in bars][:5000]})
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
            trade.update(stopLossOrder=order["stopLossOnFill"], takeProfitOrder=order["takeProfitOnFill"])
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
        self.refuse = self.lose_reply = self.lose_stop = False
        self.redirect, self.clock_error, self.price_age = None, 0, 1
        self.answers = {"yes": "yes"}

    def mid(self):
        return next(b.open if self.now < b.time + timedelta(minutes=4) else b.close
                    for b in reversed(self.bars) if b.time <= self.now)

    def finish(self, trade_id, result):
        trade = next(t for t in self.trades if t["id"] == trade_id)
        trade.update(state="CLOSED", closeTime=str(self.now.timestamp()), realizedPL=str(result), averageClosePrice="1")


class DemoTests(unittest.TestCase):
    def start(self, case=LONG, approve="yes", news="none", story="Calm day", bookmap=("none",), mode="ask"):
        seed, self.side, signal = case
        w = self.w = World(prices(seed), signal + timedelta(seconds=5))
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

    def test_approved_trade_long_and_short(self):
        for case in (LONG, SHORT):
            bot = self.start(case)
            self.go(bot)
            order, = self.w.orders
            sign = 1 if self.side == "long" else -1
            entry, stop, target = (float(x) for x in (order["priceBound"], order["stopLossOnFill"]["price"],
                                                      order["takeProfitOnFill"]["price"]))
            units = int(order["units"])
            self.assertGreater(units * sign, 0)
            self.assertGreaterEqual((target - entry) * sign, 2 * (entry - stop) * sign)
            self.assertLessEqual(abs(units) * abs(entry - stop) * 0.8, 50_000 * CONFIG["risk"]["risk_per_trade"])
            self.assertEqual((order["type"], order["timeInForce"], order["positionFill"]), ("MARKET", "FOK", "OPEN_ONLY"))
            self.assertEqual(self.events(), ["macro", "mode", "bookmap contract", "setup", "bookmap",
                                             "approved by Jason", "order", "opened"])
            self.w.now += timedelta(minutes=10)
            bot.step()
            self.assertEqual(len(self.w.orders), 1)           # watching, not looking for another
            self.w.finish("1", 100)
            bot.step()
            self.assertEqual(self.events()[-1], "closed")
            self.assertEqual(self.w.keys, {"Bearer pretend-key"})
            self.assertNotIn("pretend-key", self.journal.read_text() + "".join(self.w.said))

    def test_nothing_but_yes_places_a_trade(self):
        for case in (LONG, BREAK_LONG):
            for answer in (None, "", "no", "y", "ok go", "yes please"):
                self.go(self.start(case, approve=answer))
                self.assertEqual((self.w.orders, self.events()[-1]), ([], "not approved"))

    def test_setup_c_order_stop_target_and_records(self):
        for case in (BREAK_LONG, BREAK_SHORT):
            bot = self.start(case)
            self.go(bot)
            order, = self.w.orders
            day = windows(trade_date(case[2]))["new_york"][0]
            opening = [b for b in self.w.bars if day <= b.time < day + timedelta(minutes=15)]
            sign = 1 if self.side == "long" else -1
            stop = min(b.low for b in opening) - 1 if sign == 1 else max(b.high for b in opening) + 1
            entry, target = float(order["priceBound"]), float(order["takeProfitOnFill"]["price"])
            self.assertAlmostEqual(float(order["stopLossOnFill"]["price"]), stop, delta=0.06)
            self.assertAlmostEqual((target - entry) / (entry - stop), 2, delta=0.1)
            self.assertGreater(int(order["units"]) * sign, 0)
            self.assertLessEqual(abs(int(order["units"]) * (entry - stop)) * 0.8, 250)
            self.assertIn("opening_breakout", order["tradeClientExtensions"]["comment"])
            self.assertIn("SETUP C", " ".join(self.w.said))
            self.assertIn("UNPROVEN", " ".join(self.w.said))
            again = trader.Trader(bot.client, CONFIG, lambda *a: "", self.w.said.append,
                                  lambda: self.w.now, lambda x: None, self.journal)
            again.step()                                  # after a restart the result still names its setup
            self.w.finish("1", 50)
            again.step()
            closed, = [e for e in map(json.loads, self.journal.read_text().splitlines()) if e["event"] == "closed"]
            self.assertIn("opening_breakout", closed["signal"])

    def test_setup_c_only_the_first_breakout_of_the_day(self):
        self.go(self.start(BREAK_AGAIN))
        self.assertEqual(self.w.orders, [])
        self.assertNotIn("SETUP C", " ".join(self.w.said))

    def test_setup_c_is_blocked_by_news_and_by_a_price_that_ran_away(self):
        self.go(self.start(BREAK_LONG, news="15:05"))      # UK summer time: five minutes after the signal
        self.assertEqual(self.w.orders, [])

        def ran():
            i = next(i for i, b in enumerate(self.w.bars) if b.time + timedelta(minutes=5) > self.w.now)
            b = self.w.bars[i]
            self.w.bars[i] = type(b)(b.time, b.open + 30, b.high + 30, b.low, b.close + 30, b.volume)
            return "yes"
        self.go(self.start(BREAK_LONG, approve=ran))
        self.assertEqual(self.w.orders, [])
        self.assertIn("moved too far", " ".join(self.w.said))

    def test_setup_c_is_for_the_demo_only(self):
        self.assertFalse(CONFIG["setups"]["opening_breakout"]["enabled"])
        found = {c.setup for i in range(200, 1500) for c in detect(MARKET(26), i, CONFIG)}
        self.assertNotIn("opening_breakout", found)

    def test_bookmap_is_a_note_and_never_a_check(self):
        def note(): return next(e for e in map(json.loads, self.journal.read_text().splitlines()) if e["event"] == "bookmap")
        for case, bookmap, reading in (
                (LONG, ("mnqu2026", "sellers", "flat"), "supports"), (LONG, ("NQU2026", "buyers", "flat"), "against"),
                (SHORT, ("MNQU2026", " Buyers ", "down"), "supports"), (LONG, ("MNQU2026", "none", "flat"), "neutral"),
                (LONG, ("ESU2026", "MNQH2026", "MNQU2026", "what", "sellers", "sideways", "up"), "supports"),
                (LONG, ("MNQU2026", "skip"), "skipped"), (LONG, ("none",), "not available")):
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
        for case in (LONG, SHORT, BREAK_LONG, BREAK_SHORT):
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
        self.go(self.start(mode="auto", news="16:05"))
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
        self.go(self.start(news="16:05"))          # UK summer time: five minutes after this signal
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
        self.go(self.start())
        w = self.w
        bot = trader.Trader(oanda_client.Client("pretend-key"), CONFIG, lambda *a: self.fail("asked"), w.said.append,
                            lambda: w.now, lambda s: None, self.journal)
        bot.client.account = "101-1"
        self.assertLessEqual(bot.step(), 15)
        self.assertEqual(w.trades[0]["state"], "OPEN")
        w.now = windows(trade_date(w.now))["new_york"][1] - timedelta(minutes=5)
        bot.step()
        self.assertEqual(w.trades[0]["state"], "CLOSED")

    def test_late_prices_wrong_clock_and_redirects(self):
        bot = self.start()
        self.w.bars = [b for b in self.w.bars if b.time < LONG[2] - timedelta(minutes=5)]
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
