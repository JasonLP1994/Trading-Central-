"""Session times. Time zones handle daylight saving; config/calendar.json handles holidays."""
import json
from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

from bot.config import ROOT, SafetyError

UTC, UK = timezone.utc, ZoneInfo("Europe/London")
NEW_YORK, TOKYO = ZoneInfo("America/New_York"), ZoneInfo("Asia/Tokyo")
_calendar = json.loads((ROOT / "config" / "calendar.json").read_text(encoding="utf-8"))
HOLIDAYS = {date.fromisoformat(d) for d in _calendar["holidays"]}
EARLY_CLOSES = {date.fromisoformat(d) for d in _calendar["early_closes"]}
YEARS = set(_calendar["years"])


def trade_date(moment):
    """CME equity-index day: it starts at 18:00 New York on the evening before."""
    return (moment.astimezone(NEW_YORK).replace(tzinfo=None) + timedelta(hours=6)).date()


def is_trading_day(day):
    if day.year not in YEARS:
        raise SafetyError(f"no holiday calendar for {day.year}: add it to config/calendar.json")
    return day.weekday() < 5 and day not in HOLIDAYS


def _at(day, hour, minute, zone):
    return datetime.combine(day, time(hour, minute), zone).astimezone(UTC)


def windows(day):
    """Start and end in UTC of each window for one trade date."""
    london, new_york = _at(day, 8, 0, UK), _at(day, 9, 30, NEW_YORK)
    close = _at(day, 13 if day in EARLY_CLOSES else 16, 0, NEW_YORK)
    return {"futures_day": (_at(day - timedelta(days=1), 18, 0, NEW_YORK), _at(day, 17, 0, NEW_YORK)),
            "asian": (_at(day, 9, 0, TOKYO), london),
            "london": (london, new_york),
            "new_york": (new_york, close)}
