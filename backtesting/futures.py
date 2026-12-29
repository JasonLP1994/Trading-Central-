"""Replay futures bars through detection, checklist, risk and simulated orders.

Backtests and paper trading share this code. The difference is `evidence`: paper trading needs a
human macro and Bookmap record, and cannot enter before the moment that record was made.
"""
from datetime import timedelta

from bot import checklist
from bot.checklist import FAIL, NOT_TESTED, PASS, WAIT, Account
from bot.config import check_paper_only
from bot.futures_broker import FuturesBroker, Position
from bot.setups import detect


def run(market, evidence=None, cash=None):
    config, bars = market.config, market.bars
    check_paper_only(config)
    broker = FuturesBroker(config, market.label.instrument, cash or config["account"]["starting_cash"])
    minutes = config["session"]["flatten_minutes_before_close"]
    records, seen, pending, current = [], set(), None, None
    day, day_start, trades = None, broker.cash, 0

    def finish(result):
        current.update(result, status="CLOSED")

    for i, bar in enumerate(bars):
        if broker.position:
            limit = market.windows[current["day"]]["new_york"][1] - timedelta(minutes=minutes)
            if bar.time >= limit:
                finish(broker.close(bar.open, bar.time, "end of session"))
        if market.days[i] != day:
            day, day_start, trades = market.days[i], broker.cash, 0

        if pending:
            record, candidate, ready, expires = pending
            if bar.time > expires or bar.time >= checklist.entry_window(market, candidate.index)[1]:
                record.update(status="REJECTED", exit_reason="expired before entry")
                pending = None
            elif bar.time >= ready:
                status, why, plan = checklist.plan_trade(market, broker, candidate, bar.open,
                                                         Account(broker.cash, day_start, trades))
                pending = None
                if status == PASS:
                    broker.open(Position(record["signal_id"], candidate.side, plan["contracts"], bar.time,
                                         plan["entry"], candidate.stop, plan["target"], plan["risk"]))
                    record.update(plan, status="OPEN", entry_time=bar.time)
                    current, trades = record, trades + 1
                else:
                    record.update(status="REJECTED", exit_reason=f"at entry: {why}")

        result = broker.process(bar)
        if result:
            finish(result)
        elif broker.position and config["risk"]["break_even_after_1r"]:
            _break_even(market, i, broker, current)

        for candidate in detect(market, i, config):
            window = market.windows[market.days[i]]["new_york"]
            if candidate.key in seen or not window[0] <= bar.time < window[1]:
                continue
            seen.add(candidate.key)
            overall, checks, plan = checklist.run(market, broker, candidate,
                                                  Account(broker.cash, day_start, trades), evidence)
            now, regime = market.close_time(i), market.regime(i)
            record = {
                "signal_id": checklist.signal_id(market, candidate), "signal_time": now,
                "day": market.days[i], "session": "New York", "contract": market.label.contract,
                "setup": candidate.setup, "side": candidate.side, "regime": regime[0],
                "stop": candidate.stop, "checklist": overall, "checks": checks,
                "evidence": candidate.evidence, "status": {FAIL: "REJECTED", WAIT: "WAIT"}.get(overall, "READY"),
                "exit_reason": None, **(plan or {})}
            records.append(record)
            if overall != PASS:
                continue
            if broker.position or pending:
                record.update(status="REJECTED", exit_reason="another trade was active")
                continue
            if evidence is None:
                pending = record, candidate, now, now           # the very next bar, or not at all
            else:
                valid = timedelta(minutes=config["execution"]["paper_signal_valid_minutes"])
                ready = max(now, evidence.ready_at(record["signal_id"], market.days[i]))
                pending = record, candidate, ready, now + valid

    if broker.position and evidence is None:
        finish(broker.close(bars[-1].close, market.close_time(len(bars) - 1), "end of data"))
    if pending and evidence is None:
        pending[0].update(status="REJECTED", exit_reason="data ended")
    return records


def _break_even(market, i, broker, record):
    """After 1R, and once a new swing confirms the direction, move the stop to the entry price."""
    p = broker.position
    if p.stop != p.first_stop:
        return
    if (market.bars[i].close - p.entry) * p.sign < abs(p.entry - p.first_stop):
        return
    pivots = market.pivot_lows if p.side == "long" else market.pivot_highs
    if any(market.bars[j].time >= p.entry_time and (price - p.first_stop) * p.sign > 0
           for j, price in market.confirmed(pivots, i, 3)):
        broker.move_stop(p.entry)


def mechanical_only(records):
    """True when the human checks were not part of the result."""
    return any(status == NOT_TESTED for r in records for _, status, _ in r["checks"])
