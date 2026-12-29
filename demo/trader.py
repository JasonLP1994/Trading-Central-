"""Find setups on OANDA's Nasdaq and S&P 500 CFDs and trade them on a PRACTICE account.

    python3 -m demo.trader check      connect and look, never trade
    python3 -m demo.trader screen     the same as run, but shown and answered on a private page in the browser
    python3 -m demo.trader run        watch the New York session and trade in the way Jason picks that day
    python3 -m demo.trader score      show what each setup has made so far, without connecting

The fixed rules in demo/setups.py choose the setup, stop and target. The limits in config/system.json choose the size.
OANDA holds every stop, and the target of B. This program closes A by its half-hourly check, B after an hour
and both 5 minutes before New York closes, so it has to stay running while one of them is open. Setup C is different: it
trades the S&P 500 next to A or B, stays open overnight and at weekends with OANDA holding its stop, and is sold at a New
York open, so the bot has to run at the open of every trading day. Each day Jason makes the
MACRO check and types "auto" to let the bot place that day's demo trades, or anything else to approve each one. BOOKMAP is
always NOT TESTED here: Bookmap shows futures orders, not OANDA's CFD. What Jason sees on Bookmap is saved as a note, to
find out later whether it helps. It never passes or blocks a trade.
"""
import argparse
import getpass
import json
import os
import re
import select
import subprocess
import sys
import time
import webbrowser
from datetime import datetime, timedelta, timezone

from bot import order_flow
from bot.checklist import FAIL, NOT_TESTED, PASS, Account, Evidence
from bot.config import ROOT, SafetyError, load_config
from bot.futures_data import expiry
from bot.sessions import UK, is_trading_day, trade_date, windows
from data_tools.oanda_backtest import NAME, add_candles
from demo import screen, setups
from demo.oanda_client import Client, Unreachable

TAG = "trading-lab"
UNITS = 2                   # one "contract" in our limits moves $2 a point, like MNQ. One CFD unit moves $1.
ANSWER_SECONDS = 240        # no answer in this time means no trade
C_NAME = setups.MARKETS["C"]
C_HISTORY = timedelta(days=65)    # long enough for 20 whole days
HISTORY = timedelta(days=30)      # long enough for 14 whole New York sessions
LATE = timedelta(seconds=90)      # a setup seen later than this after its candle closed is skipped
UNCHECKED = timedelta(minutes=5)  # Setup A is closed if its half-hourly check cannot be made for this long
JOURNAL = ROOT / "data" / "demo-journal.jsonl"
MAX_DRIFT = 0.25            # no trade if price moved more than this share of the stop distance while waiting


def moment(text):
    return datetime.fromtimestamp(float(text), timezone.utc)


def money(trade):
    """What a closed trade made, with the overnight charges and dividends OANDA booked on it."""
    return sum(float(trade.get(k) or 0) for k in ("realizedPL", "financing", "dividendAdjustments"))


class Trader:
    def __init__(self, client, config, ask, say=print, clock=lambda: datetime.now(timezone.utc),
                 sleep=time.sleep, journal=JOURNAL):
        self.client, self.config = client, config
        self.ask, self.say, self.clock, self.sleep, self.journal = ask, say, clock, sleep, journal
        self.macro, self.done, self.active = {}, None, None
        self.auto_day = None              # the one day on which Jason typed "auto"
        self.bookmap_contract = None      # the live NQ or MNQ contract on Jason's Bookmap today, if any
        self.shape = {}                   # {market: (digits of a price, digits of a size)}
        self.held = None                  # Setup C's open trade, which lives next to self.active
        self.days = None, None            # (day, the S&P 500's daily candles before it)
        self.done_c = None                # the day on which Setup C's chance to buy has been used
        self.told_c = None                # the last thing said about an open Setup C trade
        self.past = None, []              # (day, the 5-minute candles before it)
        self.looked = None                # the last half-hourly check of an open Setup A trade
        self.again = False                # Setup A was just closed by its check, so this candle may still be used

    def note(self, event, **details):
        self.journal.parent.mkdir(parents=True, exist_ok=True)
        with open(self.journal, "a", encoding="utf-8") as f:
            f.write(json.dumps({"at": self.clock().isoformat(), "event": event, "rules": self.config["version"],
                                "market": "OANDA CFD, not futures", **details}, default=str) + "\n")

    # --- what OANDA says ------------------------------------------------------------------------

    def connect(self):
        spec = self.client.instrument(NAME)
        self.shape[NAME] = int(spec["displayPrecision"]), 0
        if float(spec["minimumTradeSize"]) > 1 or not 1 <= self.shape[NAME][0] <= 5:
            raise SafetyError("OANDA's trade size or price format is not what this bot was built for")
        try:
            spec = self.client.instrument(C_NAME)
            digits, small = int(spec["displayPrecision"]), min(2, int(spec.get("tradeUnitsPrecision", 0)))
            if float(spec["minimumTradeSize"]) > 10 ** -small:
                small = 0
            if float(spec["minimumTradeSize"]) > 1 or not 0 <= digits <= 5 or small < 0:
                raise SafetyError("its trade size or price format is not what this bot was built for")
            self.shape[C_NAME] = digits, small
        except SafetyError as e:
            self.say(f"Setup C is OFF, because OANDA's S&P 500 ({C_NAME}) cannot be used: {e}")
        summary, quote = self.client.summary(), self.quote(need_open=False)
        self.say(f"Connected to OANDA PRACTICE account ending {self.client.account[-3:]}: "
                 f"{float(summary['balance']):,.2f} {summary['currency']} of pretend money.")
        self.say(f"{NAME} is {quote['mid']:,.1f}, gap between buy and sell {quote['spread']:.1f} points, "
                 f"market {'open' if quote['open'] else 'closed'}.")

    def quote(self, need_open=True, name=NAME):
        data = self.client.price(name)
        price, = data["prices"]
        now = self.clock()
        if abs(now - moment(data["time"])) > timedelta(seconds=30):
            raise SafetyError("this computer's clock and OANDA's do not agree")
        is_open = price["tradeable"] is True and bool(price["bids"]) and bool(price["asks"])
        if need_open and (not is_open or now - moment(price["time"]) > timedelta(seconds=30)):
            return None
        bid = float(price["bids"][0]["price"] if price["bids"] else price["closeoutBid"])
        ask = float(price["asks"][0]["price"] if price["asks"] else price["closeoutAsk"])
        rate = next(float(c["accountLoss"]) for c in data["homeConversions"] if c["currency"] == "USD")
        if not (0 < bid <= ask < 1e7 and 0 < rate < 1e6):
            raise SafetyError("OANDA sent an impossible price")
        return {"mid": (bid + ask) / 2, "spread": ask - bid, "rate": rate, "open": is_open, "name": name}

    def positions(self, name=NAME):
        """(our open trade or None, any other open trade in this market, today's Account, setups traded today)"""
        trades, today = self.client.trades(), trade_date(self.clock())
        summary = self.client.summary()
        here = [t for t in trades if t["instrument"] == name and t["state"] != "CLOSED"]
        ours = [t for t in here if t.get("clientExtensions", {}).get("tag") == TAG]
        if len(ours) > 1:
            raise SafetyError("more than one bot trade is open. Close them in OANDA, then start again.")
        balance = float(summary["balance"])
        won = sum(money(t) for t in trades
                  if t["state"] == "CLOSED" and trade_date(moment(t["closeTime"])) == today)
        opened = [t for t in trades if trade_date(moment(t["openTime"])) == today]
        used = {(setups.read_id(t.get("clientExtensions", {}).get("comment")) or "?")[0] for t in opened}
        account = Account(min(balance, float(summary["NAV"])), balance - won, len(opened))
        return (ours[0] if ours else None), len(here) > len(ours), account, used

    # --- prices ---------------------------------------------------------------------------------

    def fetch(self, start, end, size="M5", name=NAME):
        """OANDA's finished candles from start up to end."""
        found, seconds = {}, {"M1": 60, "M5": 300, "M30": 1800}[size]
        at = start
        while at < end:
            batch = self.client.candles(name, at, size)
            add_candles(batch, found, {}, seconds)
            if len(batch) < 5000 or not found or max(found) < at:
                break
            at = max(found) + timedelta(seconds=seconds)
        return [found[t] for t in sorted(found) if start <= t < end]

    def prices(self, end):
        """All 5-minute candles up to end, or None if the newest one is not there yet."""
        day = trade_date(self.clock())
        begins = windows(day)["futures_day"][0]
        if self.past[0] != day:
            self.past = day, self.fetch(begins - HISTORY, begins)
        today = self.fetch(begins, end)
        return self.past[1] + today if today and today[-1].time + setups.FIVE == end else None

    def cost(self, quote):
        """Points paid at one market fill, as in the tests."""
        return quote["spread"] / 2 + 0.25 if quote["name"] == NAME else max(quote["spread"] / 2, setups.C_FILL * quote["mid"])

    def signals(self, bars, day, quote, used):
        """Today's setups on the newest candle, in the fixed order."""
        opens, closes = windows(day)["new_york"]
        price, cost, found = quote["mid"], self.cost(quote), {}
        today, history = setups.new_york(bars, day), setups.usual_moves(bars, day)
        if not today:
            self.say("One of today's New York candles is missing, so this one is skipped.")
            return []
        if not history:
            self.idle("OANDA's past prices do not have 14 whole New York days, so no setup can be judged.")
        else:
            found["A"] = setups.setup_a(today, history, closes, price, cost)
            if "B" not in used and setups.b_is_due(today, closes):
                end = bars[-1].time + setups.FIVE
                minutes = self.fetch(opens - timedelta(hours=3), end, "M1")
                if minutes and minutes[-1].time + setups.MINUTE == end:
                    found["B"] = setups.setup_b(today, history, {(b.time - opens) // setups.MINUTE: b for b in minutes},
                                                price, cost)
                else:
                    self.say("OANDA's 1-minute prices are late, so Setup B is skipped this time.")
        return [found[name] for name in setups.ORDER if found.get(name)]

    # --- one step -------------------------------------------------------------------------------

    def step(self):
        """Do whatever is due now. Returns the seconds to wait."""
        soon = self.watch_c()
        ours, other, account, used = self.positions()
        if ours:
            return min(soon, self.watch(ours))
        if soon <= 1:
            return soon                                  # Setup C was just sold, or is about to be
        now, today = self.clock(), trade_date(self.clock())
        bar_end = datetime.fromtimestamp(now.timestamp() // 300 * 300, timezone.utc)
        if self.active:
            closed_at = self.report_closed(self.active)
            self.active = None
            if closed_at >= bar_end and not self.again:
                self.done = bar_end                      # as in the tests, the next chance is the next candle
        self.again = False
        if not is_trading_day(today):
            return self.idle("The US market is closed today.")
        session = windows(today)["new_york"]
        first = session[0] + timedelta(minutes=self.config["session"]["observe_minutes"])
        if now >= session[1] - setups.LATEST + LATE:
            return self.idle("No new trades today: the entry window has finished.")
        if today not in self.macro:
            self.ask_macro(today)
            return 0
        if C_NAME in self.shape and self.done_c != today and session[0] <= now and self.look_c(today, session[0]):
            return 1
        if now < first:
            return min(soon, max(1, (session[0] - now).total_seconds()) if now < session[0] else 30, self.idle(f"Waiting. New trades are possible from {first.astimezone(UK):%H:%M} UK time"
                             + (f", for Setup C at {session[0].astimezone(UK):%H:%M}." if C_NAME in self.shape else ".")))
        if now - bar_end > LATE:
            self.done = bar_end
        if bar_end == self.done:
            return max(1, (bar_end + timedelta(minutes=5, seconds=3) - now).total_seconds())
        if other:
            self.done = bar_end
            self.say("You have your own Nasdaq trade open in this account, so the bot is not looking for one.")
            return 1
        bars = self.prices(bar_end)
        if bars is None:
            if now - bar_end < timedelta(seconds=45):
                return 3
            self.done = bar_end
            self.say("OANDA's latest prices are late or missing, so this candle is skipped.")
            return 1
        self.done = bar_end
        self.look(bars, today, account, used)
        return 0

    def idle(self, message):
        if message != getattr(self, "_idle", None):
            self._idle = message
            self.say(message)
        return 30

    def look(self, bars, day, account, used):
        quote = self.quote()
        if quote is None:
            self.say("The market is not tradeable right now.")
            return
        for signal in self.signals(bars, day, quote, used):
            if self.consider(signal, day, quote, account):
                return

    def consider(self, signal, day, quote, account):
        """Check a setup and offer it. False if a check stopped it."""
        checks, plan = self.check(signal, day, quote, account)
        self.note("setup", signal=signal.id, setup=signal.setup, checks=checks, plan=plan)
        why = "; ".join(f"{n}: {d}" for n, s, d in checks if s not in (PASS, NOT_TESTED))
        if why:
            self.say(f"{self.clock().astimezone(UK):%H:%M} {setups.NAMES[signal.setup]}, "
                     f"{'buy' if signal.sign == 1 else 'sell'}, not traded. {why}")
            return False
        self.offer(signal, day, checks, plan)
        return True

    def check(self, signal, day, quote, account):
        """([(name, status, detail)], plan)"""
        plan, why = self.plan(signal, quote, account)
        return [("MACRO", *Evidence(self.macro).macro(day, self.clock())),
                ("SETUP", PASS, signal.detail),
                ("BOOKMAP", NOT_TESTED, "Bookmap shows futures orders, not OANDA's CFD"),
                ("RISK", PASS if plan else FAIL, why)], plan

    def plan(self, signal, quote, account):
        """(plan or None, why). The stop, the target and the way out come from the setup. Only the size is worked out here."""
        r, sign, cost = self.config["risk"], signal.sign, self.cost(quote)
        if account.trades_today >= r["max_trades_per_day"]:
            return None, "daily trade limit reached"
        if account.equity <= account.day_start * (1 - r["max_daily_loss"]):
            return None, "daily loss limit reached"
        entry = quote["mid"] + sign * cost
        points = (entry - signal.stop) * sign + cost               # lost at the stop, costs included
        if points <= 2 * cost:
            return None, "price is already beyond the stop"
        target = signal.target
        if target is not None and (target - entry) * sign <= 0:
            return None, "price is already at the target"
        each = points * quote["rate"]                              # for one CFD unit, in the account's own currency
        parts = 10 ** self.shape[quote["name"]][1]                 # OANDA may allow parts of a unit
        units = min(int(account.equity * r["risk_per_trade"] / each * parts) / parts, r["max_contracts"] * UNITS)
        units = int(units) if parts == 1 else units
        if units <= 0:
            return None, f"the smallest size risks {each / parts:,.0f}, above the limit"
        return {"entry": entry, "target": target, "ratio": (target - entry) * sign / points if target is not None else None,
                "units": units, "risk": each * units}, f"{units} units, {each * units:,.0f} at risk"

    def way_out(self, signal, day):
        if signal.setup == "C":
            return ("no target: sold at the New York open after RSI(2) closes above 70, usually within a week. "
                    "It stays open overnight and at weekends")
        if signal.setup == "A":
            return "no target: checked every half hour until New York closes"
        end = setups.deadline(signal.setup, signal.at, day)
        return f"closed at {end.astimezone(UK):%H:%M} UK time if neither is reached"

    def offer(self, signal, day, checks, plan):
        currency, sid = self.client.summary()["currency"], signal.id
        self.say(f"\n=== {setups.NAMES[signal.setup]} (OANDA CFD, pretend money) ===")
        self.say("  Good past tests are not proof that it will make money from here.")
        for name, status, detail in checks:
            self.say(f"  {name:<10}{status:<11}{detail}")
        target = f", target {plan['target']:,.1f}" if plan["target"] is not None else ""
        self.say(f"  {'BUY' if signal.sign == 1 else 'SELL'} {plan['units']} units near {plan['entry']:,.1f}, "
                 f"stop {signal.stop:,.1f}{target}")
        self.say(f"  Way out: {self.way_out(signal, day)}.")
        self.say(f"  Planned risk {plan['risk']:,.2f} {currency}" + (
            f", reward about {plan['ratio']:.1f} times that." if plan["ratio"] is not None else "."))
        if self.auto_day == day:
            self.say("  Automatic today: checking the price again and placing it.")
            self.note("automatic", signal=sid)
            return self.send(signal, day, plan)
        self.say(f"  You have {ANSWER_SECONDS // 60} minutes in total to answer.")
        end = self.clock() + timedelta(seconds=ANSWER_SECONDS)
        if signal.setup != "C":                                    # the Bookmap questions are about the Nasdaq
            self.ask_bookmap("long" if signal.sign == 1 else "short", sid, end)
        answer = self.ask_before("Type yes to place this demo trade: ", end)
        if (answer or "").strip().lower() != "yes":
            self.note("not approved", signal=sid, answer=answer)
            self.say("No trade.")
            return
        self.note("approved by Jason", signal=sid)
        self.send(signal, day, plan)

    def send(self, signal, day, plan):
        refused = self.place(signal, day, plan)
        if refused:
            self.note("not placed", signal=signal.id, reason=refused)
            self.say(f"Not placed: {refused}.")

    def place(self, signal, day, seen):
        """Check everything again at the current price, then send one order. Returns why not, or None."""
        now, sign, stop, name = self.clock(), signal.sign, signal.stop, setups.MARKETS[signal.setup]
        if now - signal.at > timedelta(seconds=ANSWER_SECONDS) + (setups.C_WINDOW if signal.setup == "C" else LATE):
            return "the setup is too old"
        status, why = Evidence(self.macro).macro(day, now)
        if status != PASS:
            return why
        for c in self.client.candles(name, signal.at):
            worst, best = float(c["mid"]["l" if sign == 1 else "h"]), float(c["mid"]["h" if sign == 1 else "l"])
            if (worst - stop) * sign <= 0 or seen["target"] is not None and (best - seen["target"]) * sign >= 0:
                return "price reached the stop or target while waiting"
        ours, other, account, _ = self.positions(name)
        if ours or other:
            return f"another {'S&P 500' if name == C_NAME else 'Nasdaq'} trade is open"
        quote = self.quote(name=name)
        if quote is None:
            return "the market is not tradeable right now"
        plan, why = self.plan(signal, quote, account)
        if not plan:
            return why
        if abs(plan["entry"] - seen["entry"]) > MAX_DRIFT * abs(seen["entry"] - stop):
            return "the price moved too far while waiting"
        size, price = min(plan["units"], seen["units"]), lambda p: f"{p:.{self.shape[name][0]}f}"
        client_id = f"{TAG}-{signal.setup}-{int(signal.at.timestamp())}"
        order = {"type": "MARKET", "instrument": name, "units": str(sign * size), "timeInForce": "FOK",
                 "positionFill": "OPEN_ONLY", "priceBound": price(plan["entry"]),
                 "stopLossOnFill": {"price": price(stop), "timeInForce": "GTC"},
                 "tradeClientExtensions": {"id": client_id, "tag": TAG, "comment": signal.id}}
        if plan["target"] is not None:
            order["takeProfitOnFill"] = {"price": price(plan["target"]), "timeInForce": "GTC"}
        self.note("order", signal=signal.id, order=order, plan=plan)
        try:
            reply = self.client.order(order)
            opened = reply.get("orderFillTransaction", {}).get("tradeOpened")
            if not opened:
                return f"OANDA did not fill it ({reply.get('orderCancelTransaction', {}).get('reason', 'no reason given')})"
            trade_id = opened["tradeID"]
        except Unreachable:
            trade_id = self.find(client_id)        # never send it twice
        trade = {"id": trade_id, "signal": signal.id, "setup": signal.setup, "risk": plan["risk"] * size / plan["units"]}
        if signal.setup == "C":
            self.held = trade
        else:
            self.active = trade
        self.note("opened", trade=trade_id, account=self.client.account[-3:], units=sign * size, signal=signal.id,
                  setup=signal.setup, risk=trade["risk"])
        self.protect(trade_id, plan["target"] is not None)
        trade = self.client.trade(trade_id)
        self.say(f"OPENED on the demo account: {sign * size} units at {float(trade['price']):,.1f}. OANDA holds the stop"
                 + (" and target." if plan["target"] is not None else ", also while this computer is off. Run the bot at every "
                    "New York open, so it can sell." if signal.setup == "C" else ". Keep this window open: the bot makes the exit."))

    def find(self, client_id):
        for _ in range(10):
            try:
                for t in self.client.trades():
                    if t.get("clientExtensions", {}).get("id") == client_id:
                        return t["id"]
            except Unreachable:
                pass
            self.sleep(3)
        raise SafetyError("OANDA did not confirm the order. Open OANDA and check for a trade before starting again.")

    def protect(self, trade_id, needs_target):
        """A trade without its stop, or without the target it should have, is closed at once."""
        for _ in range(5):
            try:
                trade = self.client.trade(trade_id)
                if trade["state"] == "CLOSED" or (trade.get("stopLossOrder")
                                                  and (trade.get("takeProfitOrder") or not needs_target)):
                    return
                self.client.close(trade_id)
                self.note("closed: no stop or target", trade=trade_id)
                raise SafetyError("the trade opened without its stop or target, so it was closed")
            except Unreachable:
                self.sleep(2)
        raise SafetyError("could not confirm the stop and target. Check the trade in OANDA now.")

    # --- an open trade --------------------------------------------------------------------------

    def watch(self, trade):
        comment = trade["clientExtensions"].get("comment")
        setup, sign, at = setups.read_id(comment) or (None, 0, moment(trade["openTime"]))
        if not self.active or self.active["id"] != trade["id"]:
            opened = next((e for e in self.history() if e["event"] == "opened" and e["trade"] == trade["id"]
                           and e.get("account") == self.client.account[-3:]), {})
            self.active = {"id": trade["id"], "signal": comment, "setup": setup, "risk": opened.get("risk")}
            self.say("Found the bot's open demo trade and watching it.")
            self.protect(trade["id"], setup != "A")
        now, day = self.clock(), trade_date(moment(trade["openTime"]))
        end = setups.deadline(setup, at, day)
        if now >= end:
            early = end < windows(day)["new_york"][1] - setups.FLATTEN
            return self.leave(trade, "Candle 3 has ended" if early else "End of the New York session")
        if setup == "A":
            opens = windows(day)["new_york"][0]
            look = opens + (now - opens) // timedelta(minutes=30) * timedelta(minutes=30)
            if look > at and look != self.looked:
                try:
                    bars = self.prices(look)
                    today = bars and setups.new_york(bars, day)
                    history = today and setups.usual_moves(bars, day)
                    out = setups.leave_a(today, history, sign) if history else None
                except (Unreachable, SafetyError):
                    out = None
                if out is None and now - look < UNCHECKED:
                    return 3
                if out is None:
                    return self.leave(trade, "The half-hourly check could not be made, so to be safe")
                if out:
                    self.again = now - look <= LATE
                    return self.leave(trade, "Price is no longer moving more than usual")
                self.looked = look
                self.note("checked", trade=trade["id"], setup="A", decision="stay")
        return min(15, max(1, (end - now).total_seconds()))

    # --- Setup C, on the S&P 500 ----------------------------------------------------------------

    def daily(self, day):
        """The S&P 500's daily candles before `day`, or None if they cannot be judged. Asked once a day."""
        if self.days[0] != day:
            days = None
            try:
                begins = windows(day)["futures_day"][0]
                days = setups.whole_days(self.fetch(begins - C_HISTORY, begins, "M30", C_NAME), day)
            except SafetyError as e:
                self.say(f"OANDA's S&P 500 prices look wrong: {e}")
            self.days = day, days
            if days:
                self.say(f"Setup C: the S&P 500's daily RSI(2) closed at {setups.rsi_two(days)[-1]:.0f}. "
                         f"It buys after a close below {setups.C_BUY} and sells after one above {setups.C_SELL}.")
            else:
                self.say("Setup C cannot be judged today: some of OANDA's daily S&P 500 prices are missing or wrong.")
        return self.days[1]

    def watch_c(self):
        """Look after Setup C's open trade. Returns the longest time to wait."""
        if C_NAME not in self.shape:
            return 30
        ours, *_ = self.positions(C_NAME)
        if self.held and (not ours or ours["id"] != self.held["id"]):
            self.report_closed(self.held)
            self.held = None
        if not ours:
            return 30
        if not self.held:
            opened = next((e for e in self.history() if e["event"] == "opened" and e["trade"] == ours["id"]
                           and e.get("account") == self.client.account[-3:]), {})
            self.held = {"id": ours["id"], "signal": ours["clientExtensions"].get("comment"), "setup": "C",
                         "risk": opened.get("risk")}
            self.say("Found Setup C's open demo trade.")
            self.protect(ours["id"], False)
        now, today = self.clock(), trade_date(self.clock())
        if not is_trading_day(today):
            return 30
        days, (opens, closes) = self.daily(today), windows(today)["new_york"]
        sell = bool(days) and setups.leave_c(days, trade_date(moment(ours["openTime"])))
        if sell and opens <= now < closes:
            self.leave(ours, "RSI(2) closed above 70, so Setup C is finished")
            return 1
        words = (f"it will be sold at {opens.astimezone(UK):%H:%M} UK time" if sell and now < opens else
                 "it will be sold at the next New York open" if sell else
                 "it stays open, with OANDA holding the stop" + ("" if days else ". Nothing can be decided today"))
        if (today, words) != self.told_c:
            self.told_c = today, words
            self.say(f"Setup C's trade: {words}.")
        return min(30, max(1, (opens - now).total_seconds())) if sell and now < opens else 30

    def look_c(self, today, opens):
        """Setup C's one chance a day to buy: just after New York opens. True if time has passed, so everything else must be
        looked at again."""
        self.done_c = today
        ours, other, account, used = self.positions(C_NAME)
        days = self.daily(today)
        if ours or "C" in used or not days or setups.rsi_two(days)[-1] >= setups.C_BUY:
            return False
        if self.clock() > opens + setups.C_WINDOW:
            self.say("Too late for Setup C today: it only buys in the first 30 minutes after New York opens.")
            return False
        if other:
            self.say("You have your own S&P 500 trade open in this account, so Setup C is not looking for one.")
            return False
        quote = self.quote(name=C_NAME)
        if quote is None:
            self.done_c = None                                      # not open yet: look again
            return True
        return self.consider(setups.setup_c(days, opens, quote["mid"]), today, quote, account)

    def leave(self, trade, why):
        self.say(f"{why}: closing the demo trade.")
        self.note("closing", trade=trade["id"], reason=why)
        self.client.close(trade["id"])
        return 1

    def report_closed(self, mine):
        """Record a finished trade of the bot. Returns when it closed."""
        trade = self.client.trade(mine["id"])
        result, risk, setup = money(trade), mine.get("risk"), mine.get("setup")
        self.note("closed", trade=trade["id"], account=self.client.account[-3:], result=result, setup=setup,
                  price=trade.get("averageClosePrice"), r=result / risk if risk else None, signal=mine.get("signal"))
        self.say((f"{setups.NAMES[setup]} " if setup else "") + f"CLOSED: {result:+,.2f}"
                 + (f" ({result / risk:+.2f}R)" if risk else "") + " of pretend money.")
        return moment(trade["closeTime"])

    # --- the score ------------------------------------------------------------------------------

    def history(self):
        return read_journal(self.journal)

    def catch_up(self):
        """Record trades that OANDA closed while the bot was not running."""
        events, here = self.history(), self.client.account[-3:]
        closed = {e["trade"] for e in events if e["event"] == "closed" and e.get("account") == here}
        for e in events:
            if e["event"] == "opened" and e.get("account") == here and e["trade"] not in closed:
                if self.client.trade(e["trade"])["state"] == "CLOSED":
                    self.report_closed({"id": e["trade"], "signal": e["signal"], "setup": e["setup"], "risk": e["risk"]})

    # --- Jason's part ---------------------------------------------------------------------------

    def ask_before(self, question, end):
        """One answer, or None once the time is up."""
        left = (end - self.clock()).total_seconds()
        return self.ask(question, left) if left > 0 else None

    def ask_bookmap(self, side, sid, end):
        """Save what Jason sees on Bookmap. It is a note: it cannot pass, block or place anything."""
        if not self.bookmap_contract:
            self.note("bookmap", signal=sid, side=side, reading="not available")
            return
        seen = []
        for question, words in ((f"Bookmap {self.bookmap_contract}: who made the big bubbles? buyers, sellers, none or skip: ",
                                 order_flow.AGGRESSORS),
                                ("Bookmap: what did price do next? up, down, flat or skip: ", order_flow.RESPONSES)):
            word = None
            while word not in words:
                answer = self.ask_before(question, end)
                word = (answer or "").strip().lower()
                if answer is None or word == "skip":
                    self.note("bookmap", signal=sid, side=side, reading="no answer" if answer is None else "skipped")
                    return
            seen.append(word)
        direction, meaning = order_flow.interpret(*seen)
        wanted = 1 if side == "long" else -1
        reading = "neutral" if not direction else "supports" if direction == wanted else "against"
        self.note("bookmap", signal=sid, side=side, contract=self.bookmap_contract, aggressor=seen[0],
                  response=seen[1], meaning=meaning, reading=reading)
        self.say({"supports": f"  Bookmap note: {meaning}. This supports the trade.",
                  "against": f"  Bookmap note: {meaning}. This is AGAINST the trade. Your playbook would not take it.",
                  "neutral": f"  Bookmap note: {meaning}. This does not confirm the trade."}[reading])

    def ask_contract(self, day):
        while True:
            text = (self.ask("Live Bookmap contract you are watching, e.g. MNQH2027 (or none; delayed data counts as none): ",
                             None) or "none").strip().upper()
            if text == "NONE":
                self.bookmap_contract = None
                break
            if re.fullmatch(r"M?NQ[HMUZ]20\d\d", text) and expiry(text) >= day:
                self.bookmap_contract = text
                break
            self.say("Please type a current NQ or MNQ contract like MNQH2027, or the word none.")
        self.note("bookmap contract", day=day, contract=self.bookmap_contract)

    def ask_mode(self, day):
        """Only the exact word turns automatic trading on, and only for this day."""
        answer = self.ask("Type auto to let the bot place today's demo trades by itself, or ask to approve each one: ", None)
        self.auto_day = day if (answer or "").strip().lower() == "auto" else None
        self.note("mode", day=day, mode="automatic" if self.auto_day else "approve each")
        self.say("AUTOMATIC today, pretend money only. Press Control and C together to stop." if self.auto_day
                 else "You will approve each trade today.")

    def ask_macro(self, day):
        self.say(f"\nMACRO check for {day:%A %d %B}. Only you can make this one.")
        story = (self.ask("Today's market story in your own words (leave empty if you don't understand it): ", None) or "").strip()
        events = []
        while story:
            text = self.ask("Major US news times today, UK time, e.g. 13:30, 19:00 (or none): ", None) or ""
            try:
                events = [] if text.strip().lower() == "none" else [
                    datetime.combine(windows(day)["new_york"][0].astimezone(UK).date(),
                                     datetime.strptime(x.strip(), "%H:%M").time(), UK).astimezone(timezone.utc)
                    for x in text.split(",")]
                break
            except ValueError:
                self.say("Please type times like 13:30, separated by commas, or the word none.")
        self.macro[day] = {"understood": bool(story), "note": story, "events": events, "blackout_minutes": 15,
                           "recorded_at": self.clock()}
        self.note("macro", day=day, **self.macro[day])
        if story:
            self.ask_mode(day)
            if self.auto_day != day:
                self.ask_contract(day)
        self.say("Recorded." if story else "No story, so no trades today. That is a good reason not to trade.")

    def run(self, after=None):
        """after(trader, trouble) is called after every step, for the screen."""
        trouble = 0
        while True:
            try:
                wait, trouble = self.step(), 0
            except Unreachable as e:
                trouble += 1
                if trouble in (1, 10):
                    self.say(f"{e}. Trying again; no trade can start until it answers.")
                wait = 10
            began = time.monotonic()
            if after:
                after(self, trouble > 0)
            self.sleep(max(0, wait - (time.monotonic() - began)))


def read_journal(path):
    """The saved events. A last line cut short by a crash is left out."""
    out = []
    for line in path.read_text(encoding="utf-8").splitlines() if path.exists() else []:
        try:
            out.append(json.loads(line))
        except ValueError:
            pass
    return out


def score(events):
    """Lines that show what each setup made, from the bot's own journal."""
    lines = ["Demo account, pretend money. R is the amount risked on a trade.",
             f"{'Setup':34}{'Trades':>7}{'Winners':>9}{'Result':>10}{'Money':>12}"]
    closed = [e for e in events if e["event"] == "closed" and e.get("setup") in setups.NAMES]
    for name, title in setups.NAMES.items():
        mine = [e for e in closed if e["setup"] == name]
        known = [e["r"] for e in mine if e["r"] is not None]
        lines.append(f"{title:34}{len(mine):7}{sum(e['result'] > 0 for e in mine):9}{sum(known):+9.1f}R"
                     f"{sum(e['result'] for e in mine):+12,.2f}" + (" (some without R)" if len(known) < len(mine) else ""))
    return lines + [f"{'All':34}{len(closed):7}{sum(e['result'] > 0 for e in closed):9}"
                    f"{sum(e['r'] or 0 for e in closed):+9.1f}R{sum(e['result'] for e in closed):+12,.2f}",
                    "Fewer than 100 trades of a setup says very little about it."]


def ask_person(question, seconds):
    """Read one line. With a time limit, silence returns None. Anything typed earlier is thrown away."""
    if seconds is None:
        return input(question)
    if sys.platform == "darwin":
        subprocess.Popen(["osascript", "-e", 'display notification "Answer in Terminal" with title '
                          '"Trading Lab: demo setup found" sound name "Glass"'], stderr=subprocess.DEVNULL)
    if sys.stdin.isatty():
        import termios
        termios.tcflush(sys.stdin, termios.TCIFLUSH)
    print("\a" + question, end="", flush=True)
    ready, _, _ = select.select([sys.stdin], [], [], seconds)
    if not ready:
        print()
        return None
    return sys.stdin.readline()


def main(argv=None):
    parser = argparse.ArgumentParser(description="OANDA PRACTICE account only")
    parser.add_argument("command", choices=["check", "run", "screen", "score"])
    args = parser.parse_args(argv)
    if args.command == "score":
        print("\n".join(score(read_journal(JOURNAL))))
        return
    if not sys.stdin.isatty():
        parser.exit(2, "STOPPED: run this yourself in Terminal. A person has to answer its questions each day.\n")
    trader = page = None
    try:
        config = load_config()
        print("OANDA PRACTICE account only. The key is hidden as you paste it, and never saved.")
        client = Client(getpass.getpass("Practice key: ").strip())
        accounts = client.accounts()
        if not accounts:
            raise SafetyError("no usable demo account. The bot needs an OANDA (v20) one, not MetaTrader.")
        choice = 1
        if len(accounts) > 1:
            for n, a in enumerate(accounts, 1):
                print(f"  {n}. account ending {a[-3:]}")
            choice = int(input("Which account number? "))
        if not 1 <= choice <= len(accounts):
            raise SafetyError("no such account")
        client.account = accounts[choice - 1]
        if args.command == "screen":
            page = screen.Screen()
            link = screen.show(page)
            print(f"The bot's screen opens in your browser. If it does not, open this private link:\n{link}\n"
                  "Leave this Terminal window open: the bot runs in it.")
            webbrowser.open(link)
        trader = Trader(client, config, page.ask if page else ask_person, page.say if page else print,
                        sleep=page.sleep if page else time.sleep)
        trader.connect()
        if args.command == "check":
            print("Everything needed is available. No trade was placed.")
            return
        if sys.platform == "darwin":        # keep the Mac awake while this runs
            subprocess.Popen(["caffeinate", "-i", "-w", str(os.getpid())])
        trader.catch_up()
        trader.say(f"Watching for Setups {', '.join(setups.ORDER + ('C' if C_NAME in trader.shape else ''))}. Press Control and C together to stop.")
        trader.run(page.refresh if page else None)
    except KeyboardInterrupt:
        print("\nStopping.")
        if trader and args.command != "check":
            stop(trader)
        goodbye(page, "You stopped the bot.")
    except (SafetyError, Unreachable, ValueError, KeyError, TypeError, StopIteration, OSError) as e:
        print(f"\nSTOPPED: {e or type(e).__name__}")
        if page:
            page.say(f"STOPPED: {e or type(e).__name__}")
        if trader and args.command != "check":
            stop(trader)
        goodbye(page, str(e) or type(e).__name__)
        sys.exit(2)


def goodbye(page, why):
    """Let the page show that the bot has ended before this program closes."""
    if page:
        page.finish(why)
        time.sleep(5)


def stop(trader):
    """Never leave an open trade without saying so."""
    try:
        ours, *_ = trader.positions()
        long = trader.positions(C_NAME)[0] if C_NAME in trader.shape else None
        if long:
            trader.say("Setup C's S&P 500 trade stays open, as planned. OANDA holds its stop. Start the bot at the next New York "
                  "open, or close the trade yourself in OANDA.")
        if not ours:
            trader.say("The bot has no open Nasdaq trade.")
        elif (trader.ask("A Nasdaq demo trade is still open. Type yes to close it now: ", None) or "").strip().lower() == "yes":
            trader.client.close(ours["id"])
            trader.say("Closed.")
        else:
            trader.say("Left open. OANDA holds its stop, but nothing else will close it on time. Start the bot again to manage it.")
    except (Exception, KeyboardInterrupt):
        trader.say("Could not check for an open trade. Please look in OANDA.")


if __name__ == "__main__":
    main()
