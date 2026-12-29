"""Simulated orders. There is deliberately no live broker here."""
from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True)
class Costs:
    fee: float = 0.0005       # 0.05% of position value, on entry and on exit
    slippage: float = 0.0002  # 0.02% worse price on entry and on stops


@dataclass(frozen=True)
class Trade:
    side: str
    units: float
    entry_time: datetime
    entry: float
    exit_time: datetime
    exit: float
    pnl: float  # after fees
    r: float    # pnl divided by the amount risked at the stop
    reason: str
    exit_reason: str


class PaperBroker:
    def __init__(self, cash=10_000.0, costs=None):
        self.cash = cash
        self.costs = costs or Costs()
        self.position = None
        self.trades = []

    def entry_price(self, side, price):
        slip = self.costs.slippage
        return price * (1 + slip if side == "long" else 1 - slip)

    def open(self, signal, units, entry, time):
        if self.position:
            raise RuntimeError("a position is already open")
        fee = units * entry * self.costs.fee
        self.cash -= fee
        self.position = (signal, units, entry, time, fee)

    def process(self, bar):
        """Close the position if this bar reached its stop or target."""
        if not self.position:
            return
        signal = self.position[0]
        is_long = signal.side == "long"
        hit_stop = bar.low <= signal.stop if is_long else bar.high >= signal.stop
        hit_target = bar.high >= signal.target if is_long else bar.low <= signal.target
        # If one bar reaches both, we cannot know which came first: assume the loss.
        if hit_stop:
            gap = min(signal.stop, bar.open) if is_long else max(signal.stop, bar.open)
            self.close(gap, bar.time, "stop", slip=True)
        elif hit_target:
            self.close(signal.target, bar.time, "target")

    def close(self, price, time, why, slip=False):
        signal, units, entry, entry_time, entry_fee = self.position
        direction = 1 if signal.side == "long" else -1
        if slip:
            price *= 1 - direction * self.costs.slippage
        exit_fee = units * price * self.costs.fee
        gross = direction * (price - entry) * units
        self.cash += gross - exit_fee
        pnl = gross - entry_fee - exit_fee
        self.trades.append(Trade(signal.side, units, entry_time, entry, time, price, pnl,
                                 pnl / (abs(entry - signal.stop) * units), signal.reason, why))
        self.position = None

    def equity(self, price):
        if not self.position:
            return self.cash
        signal, units, entry, *_ = self.position
        return self.cash + (1 if signal.side == "long" else -1) * (price - entry) * units
