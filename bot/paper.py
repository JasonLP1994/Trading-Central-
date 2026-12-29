"""Forward paper trading from an exported price file. Safe to run again as the file grows."""
from datetime import timedelta

from backtesting.futures import run
from bot.config import SafetyError
from bot.futures_data import load_futures
from bot.market import Market


def update(csv_path, config, journal, timezone=None):
    data = load_futures(csv_path, config, timezone)
    if data.label.fake:
        raise SafetyError("fake data cannot be used for paper trading")
    if data.label.contract == "CONTINUOUS":
        raise SafetyError("paper trading needs a named contract, e.g. MNQH2027, to match Bookmap")
    now, step = journal.clock(), timedelta(minutes=data.label.timeframe_minutes)
    if data.bars[-1].time > now:
        raise SafetyError("the file has bars from the future: check the time zone")
    bars = [b for b in data.bars if b.time + step <= now]      # drop a bar that is still forming
    if not bars:
        raise SafetyError("no finished bars in the file")
    market = Market(type(data)(data.label, bars), config)
    earlier = [r for r in journal.all() if r["status"] in ("OPEN", "CLOSED")]
    cash = config["account"]["starting_cash"] + sum(
        r["pnl"] for r in earlier if r["status"] == "CLOSED" and r["entry_time"] < str(bars[0].time))
    records = run(market, journal.evidence(), cash)
    found = {r["signal_id"] for r in records}
    lost = [r["signal_id"] for r in earlier if r["status"] == "OPEN" and r["signal_id"] not in found]
    if lost:
        raise SafetyError("a paper trade is open but this file or the current rules no longer show it: "
                          "use the same contract's file, going back at least five trading days")
    journal.save(records, config["version"], data.label.source)
    age = now - (bars[-1].time + step)
    return {"records": records, "last_bar": bars[-1].time, "age_minutes": int(age.total_seconds() // 60),
            "stale": age > timedelta(minutes=config["execution"]["paper_signal_valid_minutes"]),
            "delay_minutes": data.label.delay_minutes, "contract": data.label.contract}
