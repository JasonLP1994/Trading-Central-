"""Replay past bars through the bot's own signal, risk and paper-order code."""
from bot.execution import PaperBroker
from bot.risk_manager import RiskManager


def run(bars, engine, cash=10_000.0, costs=None, limits=None):
    """Return (trades, equity at each bar's close)."""
    broker, risk = PaperBroker(cash, costs), RiskManager(limits)
    pending, curve = None, []
    for i, bar in enumerate(bars):
        risk.new_bar(bar.time, broker.equity(bar.open))
        if pending:
            entry = broker.entry_price(pending.side, bar.open)
            units = risk.size(pending, entry, broker.cash)
            if units:
                broker.open(pending, units, entry, bar.time)
                risk.opened()
            pending = None
        broker.process(bar)
        if not broker.position:
            pending = engine.check(bars, i)
        if broker.position and i == len(bars) - 1:
            broker.close(bar.close, bar.time, "end of data", slip=True)
        curve.append(broker.equity(bar.close))
    return broker.trades, curve
