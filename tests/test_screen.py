import contextlib
import io
import json
import re
import threading
import time
import unittest
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from unittest import mock

from bot.config import ROOT, RULE_FILES
from demo import oanda_client, screen, setups, trader
from tests import test_demo as td


def call(link, path="/api/state", body=None, key=None):
    base, good = link.split("/?key=")
    request = urllib.request.Request(base + path, None if body is None else json.dumps(body).encode(),
                                     {"X-Key": good if key is None else key})
    with urllib.request.urlopen(request, timeout=5) as r:
        data = r.read()
        return json.loads(data) if "json" in r.headers["Content-Type"] else data.decode()


def until(check):
    end = time.monotonic() + 5
    while time.monotonic() < end:
        if (found := check()):
            return found
        time.sleep(0.01)
    raise AssertionError("it did not happen")


class ScreenTests(unittest.TestCase):
    def setUp(self):
        self.said = []
        self.page = screen.Screen(self.said.append)
        self.link = screen.show(self.page)

    def background(self, work):
        out = []

        def run():
            try:
                out.append(work())
            except KeyboardInterrupt:
                out.append("interrupted")
        thread = threading.Thread(target=run, daemon=True)
        thread.start()
        return thread, out

    def question(self):
        return until(lambda: call(self.link)["question"])

    def test_only_this_computer_and_only_with_the_key(self):
        self.assertRegex(self.link, r"^http://127\.0\.0\.1:\d+/\?key=.{30,}$")
        for path, body in (("/", None), ("/api/state", None), ("/api/answer", {"id": 1, "answer": "yes"}), ("/api/stop", {})):
            with self.assertRaises(urllib.error.HTTPError) as e:
                call(self.link, path, body, "wrong")
            self.assertEqual(e.exception.code, 403)
        self.assertFalse(self.page.stopping)
        self.assertIn("Trading Lab", call(self.link, "/"))
        self.assertLessEqual({"demo/screen.py", "demo/screen.html"}, set(RULE_FILES))

    def test_the_page_loads_nothing_from_outside_and_never_builds_html_from_text(self):
        page = (ROOT / "demo" / "screen.html").read_text(encoding="utf-8")
        self.assertEqual(set(re.findall(r"https?://[\w.-]+", page)), {"http://www.w3.org"})       # the name of SVG
        self.assertNotRegex(page, r"innerHTML|insertAdjacentHTML|document\.write|eval\(")

    def test_every_question_of_the_bot_has_its_own_form(self):
        code = (ROOT / "demo" / "trader.py").read_text(encoding="utf-8")
        page = (ROOT / "demo" / "screen.html").read_text(encoding="utf-8")
        for words, kind in screen.KINDS:
            self.assertIn(words, code)
            self.assertRegex(page, rf"\b{kind}: \{{title")

    def test_one_answer_for_the_question_that_is_open(self):
        thread, out = self.background(lambda: self.page.ask("Type yes to place this demo trade: ", 60))
        q = self.question()
        self.assertEqual((q["kind"], call(self.link)["status"]), ("trade", "question"))
        self.assertGreater(q["left"], 50)
        for body in ({"id": q["id"] + 1, "answer": "yes"}, {"id": q["id"], "answer": 1}, {"answer": "yes"}):
            with self.assertRaises(urllib.error.HTTPError):
                call(self.link, "/api/answer", body)
        self.assertTrue(thread.is_alive())
        call(self.link, "/api/answer", {"id": q["id"], "answer": "yes"})
        thread.join(5)
        self.assertEqual(out, ["yes"])
        with self.assertRaises(urllib.error.HTTPError):
            call(self.link, "/api/answer", {"id": q["id"], "answer": "yes"})
        self.assertIsNone(self.page.ask("Type yes to place this demo trade: ", 0.05))              # silence is no answer

    def test_stop_button_works_while_waiting_and_while_asking(self):
        for work in (lambda: self.page.sleep(60), lambda: self.page.ask("Type yes to close it now: ", None)):
            thread, out = self.background(work)
            time.sleep(0.05)
            call(self.link, "/api/stop", {})
            thread.join(5)
            self.assertEqual(out, ["interrupted"])
        self.page.sleep(0)                                                                        # it works again afterwards

    def test_switches_reach_the_bot_while_it_waits_and_while_it_asks(self):
        with self.assertRaises(urllib.error.HTTPError):
            call(self.link, "/api/choose", {"choice": "auto"})                                    # no bot yet
        got = []
        self.page.choose = got.append
        for wrong in ("yes", None, ["auto"]):
            with self.assertRaises(urllib.error.HTTPError):
                call(self.link, "/api/choose", {"choice": wrong})
        thread, _ = self.background(lambda: self.page.sleep(60))
        call(self.link, "/api/choose", {"choice": "auto"})
        thread.join(5)
        self.assertEqual((thread.is_alive(), got, call(self.link)["mode"]), (False, ["auto"], "auto"))
        thread, out = self.background(lambda: self.page.ask("Type yes to place this demo trade: ", 60))
        q = self.question()
        call(self.link, "/api/choose", {"choice": "pause"})
        until(lambda: call(self.link).get("paused"))
        self.assertEqual((got, call(self.link)["question"]["id"], out), (["auto", "pause"], q["id"], []))   # still asking
        call(self.link, "/api/answer", {"id": q["id"], "answer": "no"})
        thread.join(5)

    def test_status_words(self):
        self.assertEqual(call(self.link)["status"], "starting")
        self.page.checked = time.monotonic()
        self.assertEqual(call(self.link)["status"], "working")
        self.page.checked -= 200
        self.assertEqual(call(self.link)["status"], "late")
        self.page.trouble = True
        self.assertEqual(call(self.link)["status"], "trouble")
        self.page.finish("the reason")
        self.assertEqual((call(self.link)["status"], call(self.link)["why"]), ("stopped", "the reason"))

    def test_next_look_matches_the_times_the_setups_are_tried(self):
        at = lambda h, m: datetime(2026, 7, 8, h, m, tzinfo=timezone.utc)                          # New York opens 13:30
        self.assertEqual([screen.next_look(s, at(13, 0))[-5:] for s in "ABC"], ["15:00", "15:00", "14:30"])
        self.assertEqual([screen.next_look(s, at(18, 45))[-5:] for s in "ABC"], ["20:00", "20:00", "today"])
        self.assertEqual([screen.next_look(s, at(19, 5))[-5:] for s in "ABC"], ["20:30", "today", "today"])
        self.assertIn("closed", screen.next_look("A", at(13, 0) + timedelta(days=3)))

    def test_it_shows_a_real_trade_and_hides_the_oanda_key(self):
        case = td.DemoTests()
        self.addCleanup(case.doCleanups)
        bot = case.start(td.B, mode="auto")
        bot.say = self.page.say
        case.go(bot)
        case.w.trades[0].update(unrealizedPL="25", currentUnits="-3")
        self.page.refresh(bot, False)
        s = call(self.link)
        self.assertEqual((s["status"], s["mode"], s["balance"], s["currency"]), ("working", "auto", 50_000, "GBP"))
        trade, = s["open"]
        self.assertEqual((trade["setup"], trade["gain"], trade["units"], trade["name"]), ("B", 25, 3, "Nasdaq 100"))
        self.assertTrue(trade["stop"] and trade["target"])
        self.assertGreater(len(s["charts"]["NAS100_USD"]), 20)
        self.assertEqual([x["letter"] for x in s["setups"] if x["open"]], ["B"])
        self.assertNotIn("pretend-key", json.dumps(s) + "".join(self.said))
        orders = len(case.w.orders)
        case.w.finish("1", 100)
        bot.step()
        self.page.looked = 0
        self.page.refresh(bot, False)
        s = call(self.link)
        self.assertEqual((s["open"], s["today"], s["closed"][0]["setup"], len(case.w.orders)), ([], 100, "B", orders))

    def test_a_problem_with_the_screen_never_stops_the_bot(self):
        case = td.DemoTests()
        self.addCleanup(case.doCleanups)
        bot = case.start(td.B)
        with mock.patch.object(self.page, "money", side_effect=oanda_client.Unreachable("no")):
            self.page.refresh(bot, False)
        self.assertIn("carries on", self.said[-1])

    def test_the_whole_program_with_answers_from_the_page(self):
        case = td.DemoTests()
        self.addCleanup(case.doCleanups)
        case.start(td.B)
        now, links, printed = case.w.now, [], io.StringIO()
        real = trader.Trader

        def pretend_time(*args, **options):
            return real(*args, clock=lambda: now, journal=case.journal, **options)
        done = []

        def work():
            with mock.patch.object(trader.sys, "stdin", mock.Mock(isatty=lambda: True)), \
                    mock.patch.object(trader.sys, "platform", "linux"), \
                    mock.patch.object(trader.getpass, "getpass", return_value="pretend-key"), \
                    mock.patch.object(trader.webbrowser, "open", links.append), \
                    mock.patch.object(trader, "Trader", pretend_time), mock.patch.object(trader.time, "sleep"), \
                    contextlib.redirect_stdout(printed):
                trader.main(["screen"])
            done.append(True)
        threading.Thread(target=work, daemon=True).start()
        self.link = until(lambda: links and links[0])
        seen = []
        for kind, answer in (("trade", "yes"),):                          # nothing is asked before the trade
            q = until(lambda: (x := call(self.link)["question"]) and x["id"] not in seen and x)
            seen.append(q["id"])
            self.assertEqual(q["kind"], kind)
            if kind == "trade":
                self.assertIn(setups.NAMES["B"], q["offer"][0])
                self.assertEqual(case.w.orders, [])
            call(self.link, "/api/answer", {"id": q["id"], "answer": answer})
        until(lambda: case.w.orders)
        until(lambda: call(self.link).get("open"))
        call(self.link, "/api/stop", {})
        q = self.question()
        self.assertEqual(q["kind"], "close")
        call(self.link, "/api/answer", {"id": q["id"], "answer": "yes"})
        until(lambda: done)
        self.assertEqual((case.w.trades[0]["state"], len(case.w.orders)), ("CLOSED", 1))
        self.assertEqual(call(self.link)["status"], "stopped")
        self.assertNotIn("pretend-key", printed.getvalue())


if __name__ == "__main__":
    unittest.main()
