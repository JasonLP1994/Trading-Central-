"""Load settings, enforce paper-only mode, and detect unapproved rule changes."""
import copy
import hashlib
import json
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONFIG, LOCK = ROOT / "config" / "system.json", ROOT / "config" / "lock.json"
CHANGELOG = ROOT / "config" / "CHANGELOG.md"
# Everything that can change which trades are taken, how big they are, or how they fill.
RULE_FILES = ("config/system.json", "config/calendar.json", "bot/config.py", "bot/sessions.py",
              "bot/futures_data.py", "bot/market_data.py", "bot/market.py", "bot/setups.py",
              "bot/order_flow.py", "bot/checklist.py", "bot/futures_broker.py",
              "backtesting/futures.py", "data_tools/oanda_backtest.py",
              "demo/oanda_client.py", "demo/screen.html", "demo/screen.py", "demo/setups.py", "demo/trader.py")


class SafetyError(RuntimeError):
    """The system must stop rather than continue."""


def fingerprint():
    digest = hashlib.sha256()
    for name in RULE_FILES:
        digest.update(name.encode() + b"\0" + (ROOT / name).read_text(encoding="utf-8").encode() + b"\0")
    return digest.hexdigest()


def check_paper_only(config):
    if config.get("mode") != "paper":
        raise SafetyError("mode must be 'paper'. This system has no other execution mode.")


def load_config():
    """Settings plus their approved version. Refuses rules changed without approval."""
    config = json.loads(CONFIG.read_text(encoding="utf-8"))
    check_paper_only(config)
    lock = json.loads(LOCK.read_text(encoding="utf-8")) if LOCK.exists() else {}
    if lock.get("fingerprint") != fingerprint():
        raise SafetyError("Strategy, risk or execution rules changed since they were last approved. "
                          "Review the change, then run: python -m bot.main approve-rules --note \"why\"")
    config["version"] = f"v{lock['version']}"
    return config


def approve_rules(note):
    if not note.strip():
        raise ValueError("a note explaining the change is required")
    check_paper_only(json.loads(CONFIG.read_text(encoding="utf-8")))
    lock = json.loads(LOCK.read_text(encoding="utf-8")) if LOCK.exists() else {"version": 0}
    new = fingerprint()
    if lock.get("fingerprint") == new:
        raise ValueError("nothing has changed since the last approval")
    version = lock["version"] + 1
    LOCK.write_text(json.dumps({"version": version, "fingerprint": new}, indent=2) + "\n", encoding="utf-8")
    old = CHANGELOG.read_text(encoding="utf-8") if CHANGELOG.exists() else "# Rule changes\n"
    CHANGELOG.write_text(f"{old}\n- **v{version}** ({date.today()}): {' '.join(note.split())}\n", encoding="utf-8")
    return version


def variant(config, name, changes):
    """Copy of the settings for a labelled experiment. {'risk.min_reward_to_risk': 3}"""
    new = copy.deepcopy(config)
    for path, value in changes.items():
        *parents, key = path.split(".")
        node = new
        for part in parents:
            node = node[part]
        if key not in node:
            raise KeyError(path)
        node[key] = value
    check_paper_only(new)
    new["version"] += f"+{name}"
    return new
