"""Local SQLite record of simulated trades. The .db file is never committed."""
import sqlite3
from contextlib import closing
from pathlib import Path

DEFAULT = Path(__file__).resolve().parent / "trades.db"
SCHEMA = """CREATE TABLE IF NOT EXISTS trades (
    id INTEGER PRIMARY KEY, run TEXT NOT NULL, strategy TEXT NOT NULL, period TEXT NOT NULL,
    side TEXT NOT NULL, units REAL NOT NULL,
    entry_time TEXT NOT NULL, entry REAL NOT NULL, exit_time TEXT NOT NULL, exit REAL NOT NULL,
    pnl REAL NOT NULL, r REAL NOT NULL, reason TEXT NOT NULL, exit_reason TEXT NOT NULL)"""


def save(run, strategy, period, trades, path=DEFAULT):
    with closing(sqlite3.connect(path)) as db, db:
        db.execute(SCHEMA)
        db.executemany(
            "INSERT INTO trades VALUES (NULL,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            [(run, strategy, period, t.side, t.units, t.entry_time.isoformat(), t.entry,
              t.exit_time.isoformat(), t.exit, t.pnl, t.r, t.reason, t.exit_reason) for t in trades])
