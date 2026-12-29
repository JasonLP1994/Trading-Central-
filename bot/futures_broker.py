"""Simulated futures orders. There is deliberately no live broker here."""
from dataclasses import dataclass, field


@dataclass
class Position:
    signal_id: str
    side: str
    contracts: int
    entry_time: object
    entry: float
    stop: float
    target: float
    risk: float              # dollars at risk at the first stop, including costs
    first_stop: float = field(init=False)

    def __post_init__(self):
        self.first_stop = self.stop

    @property
    def sign(self):
        return 1 if self.side == "long" else -1


class FuturesBroker:
    def __init__(self, config, instrument, cash):
        spec, e = config["instruments"][instrument], config["execution"]
        self.tick, self.point_value = spec["tick"], spec["point_value"]
        self.commission = spec["commission_per_side"]
        self.slippage = e["slippage_ticks"] * self.tick
        self.trade_through = e["target_trade_through_ticks"] * self.tick
        self.cash, self.position = cash, None

    def entry_price(self, side, price):
        return price + self.slippage * (1 if side == "long" else -1)

    def risk_per_contract(self, entry, stop):
        return (abs(entry - stop) + self.slippage) * self.point_value + 2 * self.commission

    def open(self, position):
        if self.position:
            raise RuntimeError("a position is already open")
        self.position = position

    def move_stop(self, price):
        """Only ever towards safety: a stop can never be widened."""
        if (price - self.position.stop) * self.position.sign <= 0:
            raise ValueError("a stop may not be widened")
        self.position.stop = price

    def process(self, bar):
        """Closed-trade result if this bar reached the stop or target, else None."""
        p = self.position
        if not p:
            return None
        is_long = p.side == "long"
        if (bar.low <= p.stop) if is_long else (bar.high >= p.stop):
            worst = min(p.stop, bar.open) if is_long else max(p.stop, bar.open)
            return self.close(worst, bar.time, "stop" if p.stop == p.first_stop else "break-even stop")
        # A limit order may not fill on a touch, so price must trade past the target. If one bar
        # reaches both levels we cannot know the order, so the stop above wins.
        if (bar.high >= p.target + self.trade_through) if is_long else (bar.low <= p.target - self.trade_through):
            return self.close(p.target, bar.time, "target", slip=False)
        return None

    def close(self, price, time, reason, slip=True):
        p = self.position
        if slip:
            price -= p.sign * self.slippage
        pnl = (p.sign * (price - p.entry) * self.point_value - 2 * self.commission) * p.contracts
        self.cash += pnl
        self.position = None
        return {"exit_time": time, "exit": price, "exit_reason": reason, "pnl": pnl, "r": pnl / p.risk}
