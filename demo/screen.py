"""The demo bot's screen: a private web page on this computer that shows the bot and takes Jason's answers.

It only listens on 127.0.0.1, so no other device can open it, and every request needs the key in the link. The page can
answer the question the bot is asking right now, switch between automatic and asking first, pause new trades for today, or
stop the bot. It cannot place, change or size a trade by itself, and
the OANDA key never reaches it. If the page fails or is closed, the bot keeps working.
"""
import json
import secrets
import subprocess
import sys
import threading
import time
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from bot.config import SafetyError
from bot.sessions import UK, is_trading_day, trade_date, windows
from demo import setups
from demo.oanda_client import Unreachable

PAGE = Path(__file__).with_name("screen.html")
QUOTES, CANDLES = 15, 60             # seconds between looks at prices, and at the chart
KINDS = (("Type yes to place", "trade"), ("still open", "close"))
CHOICES = ("auto", "ask", "pause", "resume")
MARKET_NAMES = {"NAS100_USD": "Nasdaq 100", "SPX500_USD": "S&P 500"}


def next_look(setup, now):
    """When the bot looks for this setup next, as words for the screen."""
    day = trade_date(now)
    if not is_trading_day(day):
        return "The US market is closed"
    opens, closes = windows(day)["new_york"]
    last = closes - setups.LATEST
    times = {"A": [opens + timedelta(minutes=30 * k) for k in range(1, 14)],
             "B": [opens + timedelta(minutes=30 + 60 * k) for k in range(7)], "C": [opens]}[setup]
    due = [t for t in times if t > now and (t <= last if setup == "A" else t < last)]
    return f"Next look at {due[0].astimezone(UK):%H:%M}" if due else "Finished looking for today"


class Screen:
    def __init__(self, echo=print, clock=lambda: datetime.now(timezone.utc)):
        self.echo, self.clock = echo, clock
        self.lock, self.wake = threading.Condition(threading.RLock()), threading.Event()
        self.log, self.view, self.question, self.answer = [], {}, None, None
        self.stopping, self.finished, self.checked = False, None, None
        self.choose, self.wishes = None, []             # the bot's own `choose`, and switches it has not handled yet
        self.trouble, self.looked, self.charted, self.count, self.trades = False, 0, 0, 0, None

    # --- what the bot calls, always from its own thread ------------------------------------------

    def say(self, text):
        self.echo(text)
        with self.lock:
            self.log = (self.log + [{"at": f"{self.clock().astimezone(UK):%H:%M}", "text": text.strip("\n")}])[-200:]

    def ask(self, question, seconds=None):
        """Show a question on the page and wait. Silence returns None after so many seconds."""
        kind = next((k for words, k in KINDS if words in question), "text")
        self.echo("Waiting for your answer on the screen in your browser.")
        if seconds is not None and sys.platform == "darwin":
            subprocess.Popen(["osascript", "-e", 'display notification "Answer in your browser" with title '
                              '"Trading Lab: demo setup found" sound name "Glass"'], stderr=subprocess.DEVNULL)
        end = None if seconds is None else time.monotonic() + seconds
        with self.lock:
            self.count += 1
            self.question, self.answer = {"id": self.count, "kind": kind, "text": question.strip().rstrip(":"), "end": end}, None
            try:
                while self.answer is None and not self.stopping:
                    self.switch()
                    left = None if end is None else end - time.monotonic()
                    if left is not None and left <= 0:
                        return None
                    self.lock.wait(1 if left is None else min(1, left))
                self.interrupt()
                return self.answer
            finally:
                self.question = None

    def sleep(self, seconds):
        self.wake.wait(max(0, seconds))
        self.wake.clear()
        self.switch()
        self.interrupt()

    def switch(self):
        """Hand Jason's switches to the bot, in the bot's own thread."""
        while self.wishes and self.choose:
            choice = self.wishes.pop(0)
            self.choose(choice)
            self.view = {**self.view, **({"mode": choice} if choice in ("auto", "ask") else {"paused": choice == "pause"})}

    def interrupt(self):
        if self.stopping:
            self.stopping = False
            raise KeyboardInterrupt

    def refresh(self, trader, trouble):
        """After each step of the bot. A problem here is never allowed to stop the bot."""
        self.trouble = trouble
        if not trouble:
            self.checked = time.monotonic()
        try:
            view = dict(self.view, **self.plain(trader))
            trades = trader.active and trader.active["id"], trader.held and trader.held["id"]
            if not trouble and (trades != self.trades or time.monotonic() - self.looked >= QUOTES):
                self.looked, self.trades = time.monotonic(), trades           # a new or finished trade shows at once
                view.update(self.money(trader))
                if time.monotonic() - self.charted >= CANDLES:
                    self.charted = time.monotonic()
                    view["charts"] = self.charts(trader)
            with self.lock:
                self.view = view
        except (Unreachable, SafetyError, ValueError, KeyError, TypeError, StopIteration, OSError) as e:
            self.echo(f"(The screen could not be updated: {type(e).__name__}. The bot itself carries on.)")

    def finish(self, why):
        with self.lock:
            self.finished = why

    # --- what is shown ---------------------------------------------------------------------------

    def plain(self, trader):
        """Everything known without asking OANDA."""
        now, events = trader.clock(), trader.history()
        here = [e for e in events if e["event"] == "closed" and e.get("setup") in setups.NAMES]
        live = {"C": trader.held, **({trader.active["setup"]: trader.active} if trader.active else {})}
        names = [n for n in setups.NAMES if setups.MARKETS[n] in trader.shape]
        return {"rules": trader.config["version"], "account": trader.client.account[-3:],
                "mode": trader.mode, "paused": trader.paused == trade_date(now),
                "setups": [{"letter": n, "name": setups.NAMES[n].split(": ")[1], "market": MARKET_NAMES[setups.MARKETS[n]],
                            "open": bool(live.get(n)), "next": next_look(n, now), "trades": len(mine),
                            "winners": sum(e["result"] > 0 for e in mine), "r": sum(e["r"] or 0 for e in mine),
                            "money": sum(e["result"] for e in mine)}
                           for n in names for mine in [[e for e in here if e["setup"] == n]]],
                "closed": [{"at": f"{datetime.fromisoformat(e['at']).astimezone(UK):%d %b %H:%M}", "setup": e["setup"],
                            "result": e["result"], "r": e["r"]} for e in here[::-1][:30]]}

    def money(self, trader):
        summary, trades, now = trader.client.summary(), trader.client.trades(), trader.clock()
        out, prices = [], {}
        for name in trader.shape:
            quote = trader.quote(need_open=False, name=name)
            prices[name] = {"name": MARKET_NAMES[name], "price": quote["mid"], "open": quote["open"]}
        for t in trades:
            tag = t.get("clientExtensions", {})
            known = setups.read_id(tag.get("comment"))
            if t["state"] == "CLOSED" or tag.get("tag") != "trading-lab" or not known:
                continue
            mine = next((x for x in (trader.active, trader.held) if x and x["id"] == t["id"]), {})
            gain, level = float(t.get("unrealizedPL") or 0), lambda k: float(t[k]["price"]) if t.get(k) else None
            out.append({"setup": known[0], "market": t["instrument"], "name": MARKET_NAMES.get(t["instrument"], t["instrument"]),
                        "side": "Buy" if known[1] == 1 else "Sell", "units": abs(float(t.get("currentUnits") or 0)),
                        "entry": float(t["price"]), "stop": level("stopLossOrder"), "target": level("takeProfitOrder"),
                        "since": f"{datetime.fromtimestamp(float(t['openTime']), UK):%a %d %b %H:%M}",
                        "gain": gain, "r": gain / mine["risk"] if mine.get("risk") else None})
        today = trade_date(now)
        closed = [t for t in trades if t["state"] == "CLOSED"
                  and trade_date(datetime.fromtimestamp(float(t["closeTime"]), timezone.utc)) == today]
        return {"balance": float(summary["balance"]), "currency": summary["currency"], "markets": prices, "open": out,
                "today": sum(float(t.get(k) or 0) for t in closed for k in ("realizedPL", "financing", "dividendAdjustments"))}

    def charts(self, trader):
        """{market: [[UK time, price]]} for the last hours, from finished 5-minute candles."""
        now = trader.clock()
        end = datetime.fromtimestamp(now.timestamp() // 300 * 300, timezone.utc)
        opens = windows(trade_date(now))["new_york"][0]
        start = opens - timedelta(hours=2) if now > opens else end - timedelta(hours=6)
        return {name: [[f"{(b.time + setups.FIVE).astimezone(UK):%H:%M}", b.close] for b in trader.fetch(start, end, "M5", name)]
                for name in trader.shape}

    def state(self):
        with self.lock:
            q = self.question
            age = None if self.checked is None else time.monotonic() - self.checked
            status = ("stopped" if self.finished is not None else "question" if q else "trouble" if self.trouble
                      else "starting" if age is None else "late" if age > 120 else "working")
            return {**self.view, "status": status, "why": self.finished, "age": age and round(age),
                    "now": f"{self.clock().astimezone(UK):%H:%M}", "log": self.log[::-1][:60],
                    "question": q and {"id": q["id"], "kind": q["kind"], "text": q["text"], "offer": self.offer(),
                                       "left": None if q["end"] is None else max(0, round(q["end"] - time.monotonic()))}}

    def offer(self):
        """The plan the bot printed last, line by line."""
        for i in range(len(self.log) - 1, -1, -1):
            if self.log[i]["text"].startswith("==="):
                return [x["text"].strip() for x in self.log[i:]]
        return []

    # --- what the page may do ----------------------------------------------------------------------

    def act(self, path, body):
        with self.lock:
            if path == "/api/answer":
                if not self.question or body.get("id") != self.question["id"] or self.answer is not None:
                    raise ValueError("that question is no longer open")
                if not isinstance(body.get("answer"), str) or len(body["answer"]) > 2000:
                    raise ValueError("that answer cannot be used")
                self.answer = body["answer"]
            elif path == "/api/choose":
                if body.get("choice") not in CHOICES or not self.choose:
                    raise ValueError("that choice cannot be used now")
                self.wishes.append(body["choice"])
                self.wake.set()
            elif path == "/api/stop":
                self.stopping = True
                self.wake.set()
            else:
                raise KeyError(path)
            self.lock.notify_all()


def make_server(screen, key, port=8770):
    class Handler(BaseHTTPRequestHandler):
        def allowed(self):
            given = parse_qs(urlsplit(self.path).query).get("key", [""])[0] or self.headers.get("X-Key", "")
            if secrets.compare_digest(given.encode(), key.encode()):
                return True
            self.reply(403, {"error": "open the full link printed in Terminal"})
            return False

        def reply(self, status, body, kind="application/json"):
            data = body if isinstance(body, bytes) else json.dumps(body, default=str).encode()
            self.send_response(status)
            for name, value in (("Content-Type", f"{kind}; charset=utf-8"), ("Content-Length", str(len(data))),
                                ("Cache-Control", "no-store"), ("Referrer-Policy", "no-referrer"),
                                ("X-Content-Type-Options", "nosniff"),
                                ("Content-Security-Policy", "default-src 'none'; style-src 'unsafe-inline'; script-src "
                                 "'unsafe-inline'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'")):
                self.send_header(name, value)
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            path = urlsplit(self.path).path
            if self.allowed():
                if path == "/":
                    self.reply(200, PAGE.read_bytes(), "text/html")
                elif path == "/api/state":
                    self.reply(200, screen.state())
                else:
                    self.reply(404, {"error": "not found"})

        def do_POST(self):
            if not self.allowed():
                return
            try:
                size = int(self.headers.get("Content-Length", 0))
                if not 0 < size <= 20_000:
                    raise ValueError("request too large or empty")
                body = json.loads(self.rfile.read(size))
                if not isinstance(body, dict):
                    raise ValueError("expected an object")
                screen.act(urlsplit(self.path).path, body)
                self.reply(200, {"ok": True})
            except KeyError:
                self.reply(404, {"error": "not found"})
            except ValueError as e:
                self.close_connection = True
                self.reply(409, {"error": str(e)})

        def log_message(self, *args):
            pass

    class Server(ThreadingHTTPServer):
        daemon_threads = True

    try:
        return Server(("127.0.0.1", port), Handler)
    except OSError:
        return Server(("127.0.0.1", 0), Handler)          # that port is taken: use any free one


def show(screen):
    """Start the page and return its private link."""
    key = secrets.token_urlsafe(24)
    server = make_server(screen, key)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return f"http://127.0.0.1:{server.server_port}/?key={key}"
