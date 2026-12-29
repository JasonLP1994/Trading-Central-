"""Load a strategy's rules and ask them for signals."""
import importlib.util
from dataclasses import dataclass
from pathlib import Path

STRATEGIES = Path(__file__).resolve().parent.parent / "strategies"


@dataclass(frozen=True)
class Signal:
    side: str  # "long" or "short"
    stop: float
    target: float
    reason: str

    def __post_init__(self):
        if self.side not in ("long", "short"):
            raise ValueError(f"unknown side: {self.side}")


class SignalEngine:
    def __init__(self, name, params=None):
        coded = sorted(p.parent.name for p in STRATEGIES.glob("*/rules.py"))
        if name not in coded:
            raise ValueError(f"'{name}' has no coded rules yet. Available: {', '.join(coded)}")
        spec = importlib.util.spec_from_file_location(
            f"rules_{name.replace('-', '_')}", STRATEGIES / name / "rules.py")
        self.rules = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.rules)
        self.params = {**self.rules.PARAMS, **(params or {})}

    def check(self, bars, i):
        """Signal at the close of bar i. The rules never receive later bars."""
        start = max(0, i + 1 - self.rules.LOOKBACK)
        return self.rules.generate(bars[start:i + 1], self.params)
