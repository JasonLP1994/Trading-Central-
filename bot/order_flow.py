"""Read a manual Bookmap observation. Nothing here invents or estimates order flow."""
from dataclasses import dataclass
from datetime import datetime, timedelta

AGGRESSORS, RESPONSES = ("buyers", "sellers", "none"), ("up", "down", "flat")


@dataclass(frozen=True)
class Observation:
    contract: str
    market_time: datetime    # the time shown on the Bookmap chart
    aggressor: str           # who the large bubbles belong to: buyers = green, sellers = red
    response: str            # what price then did
    recorded_at: datetime    # set by this system, never typed in

    def __post_init__(self):
        if self.aggressor not in AGGRESSORS or self.response not in RESPONSES:
            raise ValueError("unknown Bookmap observation")
        if self.market_time.tzinfo is None or self.recorded_at.tzinfo is None:
            raise ValueError("Bookmap times need a time zone")
        if self.market_time > self.recorded_at:
            raise ValueError("the Bookmap time is in the future")


def interpret(aggressor, response):
    """(direction, meaning): 1 supports longs, -1 supports shorts, 0 neither."""
    if aggressor == "buyers":
        return (1, "potential aggressive buying pressure") if response == "up" else \
               (-1, "potential seller absorption")
    if aggressor == "sellers":
        return (-1, "potential aggressive selling pressure") if response == "down" else \
               (1, "potential buyer absorption")
    return 0, "no significant volume"


def check(observation, contract, side, signal_time, valid_minutes):
    """(PASS/WAIT/FAIL, explanation)"""
    if observation is None:
        return "WAIT", "no Bookmap observation recorded"
    if observation.contract != contract:
        return "FAIL", f"Bookmap shows {observation.contract}, the chart shows {contract}"
    window = timedelta(minutes=valid_minutes)
    if abs(observation.market_time - signal_time) > window:
        return "WAIT", "the Bookmap observation is not from the time of this setup"
    direction, meaning = interpret(observation.aggressor, observation.response)
    wanted = 1 if side == "long" else -1
    return ("PASS" if direction == wanted else "WAIT" if direction == 0 else "FAIL"), meaning
