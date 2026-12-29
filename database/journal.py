"""Paper-trading journal and human evidence, in a local SQLite file that is never committed."""
import json
import sqlite3
from contextlib import closing
from datetime import date, datetime, time, timedelta
from pathlib import Path

from bot.checklist import Evidence
from bot.order_flow import Observation
from bot.sessions import UK, UTC, is_trading_day

DEFAULT = Path(__file__).resolve().parent / "journal.db"
SCHEMA = """
CREATE TABLE IF NOT EXISTS opportunities (
    signal_id TEXT PRIMARY KEY, signal_time TEXT NOT NULL, status TEXT NOT NULL, rules TEXT NOT NULL,
    source TEXT NOT NULL, data TEXT NOT NULL,
    lesson TEXT NOT NULL DEFAULT '', rules_followed TEXT NOT NULL DEFAULT '', screenshot TEXT NOT NULL DEFAULT '');
CREATE TABLE IF NOT EXISTS macro (
    day TEXT PRIMARY KEY, note TEXT NOT NULL, understood INTEGER NOT NULL, events TEXT NOT NULL,
    blackout_minutes INTEGER NOT NULL, recorded_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS bookmap (
    signal_id TEXT PRIMARY KEY, contract TEXT NOT NULL, market_time TEXT NOT NULL, aggressor TEXT NOT NULL,
    response TEXT NOT NULL, note TEXT NOT NULL, recorded_at TEXT NOT NULL);
"""


def now_utc():
    return datetime.now(UTC)


class Journal:
    def __init__(self, path=DEFAULT, clock=now_utc):
        self.path, self.clock = path, clock
        with self._db() as db:
            db.executescript(SCHEMA)

    def _db(self):
        db = sqlite3.connect(self.path)
        db.row_factory = sqlite3.Row
        return closing(db)

    # Evidence is written once, so results cannot be improved with hindsight.
    def add_macro(self, day, note, understood, event_times=(), blackout_minutes=15):
        """event_times are UK clock times such as '13:30' for major scheduled events."""
        if not note.strip():
            raise ValueError("write what the market story is")
        if not is_trading_day(day):
            raise ValueError(f"{day} is not a trading day")
        if not 0 <= blackout_minutes <= 240:
            raise ValueError("blackout must be 0 to 240 minutes")
        events = [datetime.combine(day, time.fromisoformat(t.strip()), UK).astimezone(UTC).isoformat()
                  for t in event_times if t.strip()]
        self._insert("macro", (day.isoformat(), note.strip(), int(understood), json.dumps(events),
                               blackout_minutes, self.clock().isoformat()))

    def add_bookmap(self, signal_id, contract, market_time, aggressor, response, note="", valid_minutes=30):
        row = self.get(signal_id)
        if not row:
            raise ValueError("unknown setup")
        now = self.clock()
        if now > datetime.fromisoformat(row["signal_time"]) + timedelta(minutes=valid_minutes):
            raise ValueError("this setup has expired; it can no longer be entered")
        Observation(contract, market_time, aggressor, response, now)      # validates
        self._insert("bookmap", (signal_id, contract, market_time.isoformat(), aggressor, response,
                                 note.strip(), now.isoformat()))

    def _insert(self, table, values):
        try:
            with self._db() as db, db:
                db.execute(f"INSERT INTO {table} VALUES ({','.join('?' * len(values))})", values)
        except sqlite3.IntegrityError as e:
            raise ValueError("already recorded; evidence cannot be rewritten") from e

    def evidence(self):
        with self._db() as db:
            macro = {date.fromisoformat(r["day"]): {
                "note": r["note"], "understood": bool(r["understood"]), "blackout_minutes": r["blackout_minutes"],
                "events": [datetime.fromisoformat(e) for e in json.loads(r["events"])],
                "recorded_at": datetime.fromisoformat(r["recorded_at"])} for r in db.execute("SELECT * FROM macro")}
            bookmap = {r["signal_id"]: Observation(
                r["contract"], datetime.fromisoformat(r["market_time"]), r["aggressor"], r["response"],
                datetime.fromisoformat(r["recorded_at"])) for r in db.execute("SELECT * FROM bookmap")}
        return Evidence(macro, bookmap)

    def save(self, records, rules, source):
        """Add or update opportunities. Finished trades are never rewritten."""
        with self._db() as db, db:
            db.executemany(
                """INSERT INTO opportunities (signal_id, signal_time, status, rules, source, data)
                   VALUES (?,?,?,?,?,?) ON CONFLICT(signal_id) DO UPDATE SET
                   status=excluded.status, rules=excluded.rules, source=excluded.source, data=excluded.data
                   WHERE opportunities.status != 'CLOSED'""",
                [(r["signal_id"], r["signal_time"].isoformat(), r["status"], rules, source,
                  json.dumps(r, default=str)) for r in records])

    def annotate(self, signal_id, lesson="", rules_followed="", screenshot=""):
        with self._db() as db, db:
            done = db.execute("UPDATE opportunities SET lesson=?, rules_followed=?, screenshot=? WHERE signal_id=?",
                              (lesson.strip(), rules_followed.strip(), screenshot.strip(), signal_id))
            if not done.rowcount:
                raise ValueError("unknown setup")

    def get(self, signal_id):
        return next((r for r in self.all() if r["signal_id"] == signal_id), None)

    def all(self):
        with self._db() as db:
            rows = db.execute("SELECT * FROM opportunities ORDER BY signal_time DESC").fetchall()
        return [{**json.loads(r["data"]), **{k: r[k] for k in r.keys() if k != "data"}} for r in rows]
