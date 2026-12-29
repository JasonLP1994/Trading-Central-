"""Decide whether a trade is allowed, and how big it can be."""
from dataclasses import dataclass


@dataclass(frozen=True)
class RiskLimits:
    risk_per_trade: float = 0.005   # lose at most about 0.5% of the account at the stop
    max_daily_loss: float = 0.02    # no new trades after losing 2% in a day
    max_trades_per_day: int = 5
    max_leverage: float = 1.0       # position value never above the account value


class RiskManager:
    def __init__(self, limits=None):
        self.limits = limits or RiskLimits()
        self.day = None
        self.day_start_equity = 0.0
        self.trades_today = 0

    def new_bar(self, time, equity):
        if time.date() != self.day:
            self.day, self.day_start_equity, self.trades_today = time.date(), equity, 0

    def size(self, signal, entry, equity):
        """Units to trade, or 0 if the trade is not allowed."""
        if equity <= 0 or self.trades_today >= self.limits.max_trades_per_day:
            return 0.0
        if equity <= self.day_start_equity * (1 - self.limits.max_daily_loss):
            return 0.0
        # A gap can leave the entry beyond the stop or target: skip those trades.
        if signal.side == "long":
            valid = signal.stop < entry < signal.target
        else:
            valid = signal.target < entry < signal.stop
        if not valid:
            return 0.0
        by_risk = equity * self.limits.risk_per_trade / abs(entry - signal.stop)
        by_value = equity * self.limits.max_leverage / entry
        return min(by_risk, by_value)

    def opened(self):
        self.trades_today += 1
