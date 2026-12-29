"""Private dashboard, using only Python's standard library. Every request needs the start-up key."""
import json
import secrets
import socket
import threading
from datetime import date, datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from backtesting.performance import breakdown, summarise
from bot.config import ROOT, SafetyError, load_config
from bot.paper import update
from bot.sessions import EARLY_CLOSES, UK, UTC, is_trading_day, windows
from database.journal import Journal

PAGE = Path(__file__).with_name("index.html")


class App:
    def __init__(self, data=None, timezone=None, journal=None):
        self.data, self.timezone, self.journal = data, timezone, journal or Journal()
        self.feed = None
        self.lock = threading.Lock()

    def state(self):
        config, now = load_config(), self.journal.clock()
        today = now.astimezone(UK).date()
        sessions = []
        if is_trading_day(today):
            sessions = [{"name": n, "start": f"{windows(today)[k][0].astimezone(UK):%H:%M}",
                         "end": f"{windows(today)[k][1].astimezone(UK):%H:%M}",
                         "active": windows(today)[k][0] <= now < windows(today)[k][1]}
                        for n, k in (("Asian", "asian"), ("London", "london"), ("New York", "new_york"))]
        rows = self.journal.all()
        trades = sorted((r for r in rows if r["status"] == "CLOSED"), key=lambda r: r["exit_time"])
        latest = ROOT / "reports" / "latest-comparison.json"
        return {"rules": config["version"], "now": f"{now.astimezone(UK):%a %d %b %H:%M}", "today": str(today),
                "sessions": sessions, "early_close": today in EARLY_CLOSES,
                "valid_minutes": config["execution"]["paper_signal_valid_minutes"],
                "macro_done": today in self.journal.evidence()._macro,
                "feed": self.feed, "has_file": bool(self.data), "opportunities": rows[:200],
                "trades": [{"time": t["exit_time"], "r": t["r"], "setup": t["setup"]} for t in trades],
                "summary": summarise(trades), "by_setup": breakdown(trades, "setup"),
                "by_regime": breakdown(trades, "regime"),
                "comparison": json.loads(latest.read_text(encoding="utf-8")) if latest.exists() else None}

    def act(self, path, body):
        if path == "/api/update":
            if not self.data:
                raise ValueError("start the dashboard with --data to use a price file")
            result = update(self.data, load_config(), self.journal, self.timezone)
            self.feed = {"contract": result["contract"], "stale": result["stale"],
                         "last_bar": f"{result['last_bar'].astimezone(UK):%a %d %b %H:%M}",
                         "age": result["age_minutes"], "delay": result["delay_minutes"]}
        elif path == "/api/macro":
            self.journal.add_macro(date.fromisoformat(body["day"]), body["note"], body["understood"] is True,
                                   body.get("events", "").split(","))
        elif path == "/api/bookmap":
            when = datetime.fromisoformat(body["market_time"])
            when = (when if when.tzinfo else when.replace(tzinfo=UK)).astimezone(UTC)
            self.journal.add_bookmap(body["signal_id"], body["contract"].strip().upper(), when, body["aggressor"],
                                     body["response"], body.get("note", ""),
                                     load_config()["execution"]["paper_signal_valid_minutes"])
        elif path == "/api/note":
            self.journal.annotate(body["signal_id"], body.get("lesson", ""), body.get("rules_followed", ""),
                                  body.get("screenshot", ""))
        else:
            raise KeyError(path)


def make_server(app, key, host="127.0.0.1", port=8765):
    class Handler(BaseHTTPRequestHandler):
        def allowed(self):
            given = parse_qs(urlsplit(self.path).query).get("key", [""])[0] or self.headers.get("X-Key", "")
            if secrets.compare_digest(given.encode(), key.encode()):
                return True
            self.reply(403, {"error": "open the full link printed when the dashboard started"})
            return False

        def reply(self, status, body, kind="application/json"):
            data = body if isinstance(body, bytes) else json.dumps(body, default=str).encode()
            self.send_response(status)
            self.send_header("Content-Type", f"{kind}; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Content-Security-Policy", "default-src 'none'; style-src 'unsafe-inline'; "
                             "script-src 'unsafe-inline'; connect-src 'self'; frame-ancestors 'none'")
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            if not self.allowed():
                return
            path = urlsplit(self.path).path
            if path == "/":
                self.reply(200, PAGE.read_bytes(), "text/html")
            elif path == "/api/state":
                self.guard(app.state)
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
            except ValueError as e:
                self.close_connection = True
                return self.reply(400, {"error": str(e)})

            def act():
                app.act(urlsplit(self.path).path, body)
                return app.state()
            self.guard(act)

        def guard(self, work):
            try:
                with app.lock:
                    result = work()
            except KeyError as e:
                return self.reply(400, {"error": f"missing or unknown: {e}"})
            except (ValueError, TypeError, AttributeError, OSError, SafetyError) as e:
                return self.reply(400, {"error": str(e)})
            self.reply(200, result)

        def log_message(self, *args):   # the default log would print the key
            pass

    return ThreadingHTTPServer((host, port), Handler)


def serve(data, timezone, port, lan):
    key = secrets.token_urlsafe(16)
    server = make_server(App(data, timezone), key, "0.0.0.0" if lan else "127.0.0.1", port)
    print(f"On this computer: http://127.0.0.1:{port}/?key={key}")
    if lan:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:   # finds our address; sends nothing
            s.connect(("192.0.2.1", 9))
            address = s.getsockname()[0]
        print(f"On your iPad:     http://{address}:{port}/?key={key}\nUse --lan only on Wi-Fi you trust.")
    print("Press Control-C to stop.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
