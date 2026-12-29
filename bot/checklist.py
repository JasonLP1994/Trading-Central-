"""The seven-point pre-trade checklist. It is not an estimate of the chance of success."""
import math
from dataclasses import dataclass
from datetime import timedelta

from bot import order_flow
from bot.sessions import is_trading_day

NAMES = ("MACRO", "SESSION", "DIRECTION", "REALITY", "SETUP", "BOOKMAP", "RISK")
PASS, WAIT, FAIL, NOT_TESTED = "PASS", "WAIT", "FAIL", "NOT TESTED"


@dataclass(frozen=True)
class Account:
    equity: float
    day_start: float
    trades_today: int


def entry_window(market, i):
    s, (start, end) = market.config["session"], market.windows[market.days[i]]["new_york"]
    return (start + timedelta(minutes=s["observe_minutes"]),
            end - timedelta(minutes=s["last_entry_minutes_before_close"]))


def plan_trade(market, broker, candidate, price, account):
    """(status, reason, plan). Used at the signal and again at the real simulated entry price."""
    r = market.config["risk"]
    if account.trades_today >= r["max_trades_per_day"]:
        return FAIL, "daily trade limit reached", None
    if account.equity <= account.day_start * (1 - r["max_daily_loss"]):
        return FAIL, "daily loss limit reached", None
    sign = 1 if candidate.side == "long" else -1
    entry = broker.entry_price(candidate.side, price)
    if (entry - candidate.stop) * sign <= 0:
        return FAIL, "price is already beyond the stop", None
    each = broker.risk_per_contract(entry, candidate.stop)
    # The target is chosen by a fixed rule BEFORE looking at the ratio, so a distant target is never
    # picked just to improve it.
    if candidate.setup == "opening_breakout":       # Setup C has no level ahead: a fixed multiple of the risk
        reward = market.config["setups"]["opening_breakout"]["reward_to_risk"]
        distance = (reward * each + 2 * broker.commission) / broker.point_value
        name, target = f"{reward:g} times the risk", sign * math.ceil(
            (sign * entry + distance) / broker.tick + 1e-6) * broker.tick
    else:
        name, target = choose_target(market.config, candidate, entry, sign)
        if target is None:
            return FAIL, "no realistic target ahead", None
        target = round(target / broker.tick) * broker.tick
    ratio = ((target - entry) * sign * broker.point_value - 2 * broker.commission) / each
    if ratio < r["min_reward_to_risk"]:
        return FAIL, f"{name} offers {ratio:.1f}:1, need {r['min_reward_to_risk']:g}:1", None
    contracts = min(int(account.equity * r["risk_per_trade"] // each), r["max_contracts"])
    if contracts < 1:
        return FAIL, f"one contract risks ${each:.0f}, above the limit", None
    return PASS, f"{ratio:.1f}:1 to {name}, {contracts} contract(s)", {
        "entry": entry, "target": target, "target_name": name, "ratio": ratio,
        "contracts": contracts, "risk": each * contracts}


def choose_target(config, candidate, entry, sign):
    ahead = [(n, p) for n, p in candidate.targets if (p - entry) * sign > 0]
    if candidate.setup == "amd_reversal":
        rule = config["setups"]["amd_reversal"]["target_rule"]
        references = {"Bollinger middle", "VWAP"}
        allowed = {"nearest": lambda n: True, "bollinger": lambda n: n == "Bollinger middle",
                   "vwap": lambda n: n == "VWAP", "liquidity": lambda n: n not in references}[rule]
        ahead = [(n, p) for n, p in ahead if allowed(n)]
    return ahead[0] if ahead else (None, None)


def run(market, broker, candidate, account, evidence=None):
    """(overall, [(name, status, detail)], plan). evidence=None means a backtest, where the two
    human checks cannot be made; they are reported as NOT TESTED, never as passed."""
    i, c, disabled = candidate.index, candidate, set(market.config["disabled_checks"])
    if evidence is not None and disabled:
        raise ValueError("checks can only be disabled in backtests")
    results = {}

    if evidence is None:
        results["MACRO"] = NOT_TESTED, "no historical news record"
    else:
        results["MACRO"] = evidence.macro(market.days[i], market.close_time(i))

    start, end = entry_window(market, i)
    now, levels = market.close_time(i), market.levels(i)
    names = ("opening range",) if c.setup == "opening_breakout" else ("previous day", "asian", "london", "opening range")
    needed = {f"{n} {k}" for n in names for k in ("high", "low")}
    if not is_trading_day(market.days[i]) or now >= end:
        results["SESSION"] = FAIL, "outside the New York entry window"
    elif now < start:
        results["SESSION"] = WAIT, "still observing the New York open"
    elif not market.complete[i]:
        results["SESSION"] = FAIL, "price data has a gap today"
    elif needed - set(levels):
        results["SESSION"] = FAIL, "missing levels: " + ", ".join(sorted(needed - set(levels)))
    else:
        results["SESSION"] = PASS, "New York session, all levels known"

    regime, direction = market.regime(i)
    sign = 1 if c.side == "long" else -1
    if c.setup == "opening_breakout":
        ok = market.trend_1h(i) == sign
        results["DIRECTION"] = (PASS if ok else FAIL), f"1-hour trend {'agrees' if ok else 'does not agree'}"
    elif regime == "UNCLEAR":
        results["DIRECTION"] = FAIL, "regime unclear: no trade"
    elif c.setup == "amd_reversal":
        ok = regime != "IMBALANCE" or direction == sign
        results["DIRECTION"] = (PASS if ok else FAIL), f"{regime} and a {c.side} reversal"
    else:
        ok = regime == "IMBALANCE" and direction == sign
        results["DIRECTION"] = (PASS if ok else FAIL), f"{regime} and a {c.side} continuation"

    middle, vwap, close = market.middle[i], market.vwap[i], market.bars[i].close
    if c.setup == "opening_breakout":
        results["REALITY"] = NOT_TESTED, "not part of Setup C's tested rules"
    elif middle is None or vwap is None:
        results["REALITY"] = FAIL, "Bollinger Bands or VWAP unavailable"
    elif c.setup == "amd_reversal":
        ok = c.evidence["overextended"] and max((middle - close) * sign, (vwap - close) * sign) > 0
        results["REALITY"] = (PASS if ok else FAIL), "sweep beyond the band with value still ahead" if ok \
            else "no overextension, or value already reached"
    else:
        ok = (close - vwap) * sign > 0
        results["REALITY"] = (PASS if ok else FAIL), f"price is {'' if ok else 'not '}on the trend side of VWAP"

    if c.setup == "trend_pullback_proxy" and evidence is not None and \
            not market.config["setups"][c.setup]["verified_little_rzy_geometry"]:
        results["SETUP"] = WAIT, "Little RZY geometry is not verified yet: backtests only"
    else:
        results["SETUP"] = (PASS if c.confirmed else WAIT), c.detail + (
            "" if c.confirmed else "; reversal not confirmed")

    if evidence is None:
        results["BOOKMAP"] = NOT_TESTED, "no historical Bookmap record"
    else:
        results["BOOKMAP"] = evidence.bookmap(signal_id(market, c), market.label.contract, c.side, now,
                                              market.config["execution"]["paper_signal_valid_minutes"])
    status, detail, plan = plan_trade(market, broker, c, close, account)
    results["RISK"] = status, detail

    for name in disabled & {"DIRECTION", "REALITY"}:
        results[name] = NOT_TESTED, "switched off for this experiment"
    rows = [(n, *results[n]) for n in NAMES]
    statuses = {s for _, s, _ in rows}
    return (FAIL if FAIL in statuses else WAIT if WAIT in statuses else PASS), rows, plan


def signal_id(market, c):
    level = "-".join(str(k) for k in c.key[2:3]).replace(" ", "_")
    return f"{market.label.contract}|{c.setup}|{c.side}|{market.close_time(c.index).isoformat()}|{level}"


class Evidence:
    """Human observations for paper trading, plus when each was recorded."""
    def __init__(self, macro=None, bookmap=None):
        self._macro, self._bookmap = macro or {}, bookmap or {}

    def macro(self, day, now):
        m = self._macro.get(day)
        if not m:
            return WAIT, "no macro briefing recorded for this day"
        if not m["understood"]:
            return FAIL, "you marked the market story as not understood"
        for event in m["events"]:
            if abs(event - now) <= timedelta(minutes=m["blackout_minutes"]):
                return WAIT, "too close to a major scheduled event"
        return PASS, m["note"]

    def bookmap(self, sid, contract, side, now, valid):
        return order_flow.check(self._bookmap.get(sid), contract, side, now, valid)

    def ready_at(self, sid, day):
        """A trade cannot start before the evidence for it existed."""
        return max(self._macro[day]["recorded_at"], self._bookmap[sid].recorded_at)
