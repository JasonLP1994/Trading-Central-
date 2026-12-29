"""Find setups on OANDA's Nasdaq CFD and trade them on a PRACTICE account.

    python3 -m demo.trader check      connect and look, never trade
    python3 -m demo.trader run        watch the New York session and trade in the way Jason picks that day

The fixed rules in bot/ choose the setup, stop, target and size. Each day Jason makes the MACRO check and
types "auto" to let the bot place that day's demo trades, or anything else to approve each one. BOOKMAP is always NOT TESTED here: Bookmap shows futures orders, not OANDA's CFD. What Jason
sees on Bookmap is saved as a note, to find out later whether it helps. It never passes or blocks a trade.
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
from datetime import datetime, timedelta, timezone

from bot import checklist, order_flow
from bot.checklist import NOT_TESTED, PASS, Account, Evidence
from bot.config import ROOT, SafetyError, load_config
from bot.futures_broker import FuturesBroker
from bot.futures_data import FuturesData, Label, expiry
from bot.market import Market
from bot.sessions import UK, is_trading_day, trade_date, windows
from bot.setups import detect
from data_tools.oanda_backtest import NAME, add_candles, settings
from demo.oanda_client import Client, Unreachable

TAG = "trading-lab"
UNITS = 2                   # one "contract" in our rules moves $2 a point, like MNQ. One CFD unit moves $1.
ANSWER_SECONDS = 240        # no answer in this time means no trade
HISTORY = timedelta(days=14)
JOURNAL = ROOT / "data" / "demo-journal.jsonl"
NAMES = {"amd_reversal": "SETUP B: sweep and reversal", "opening_breakout": "SETUP C: opening range breakout",
         "trend_pullback_proxy": "Trend pullback (backtests only)"}
MAX_DRIFT = 0.25            # Setup C: no trade if price moved more than this share of the stop distance


class DemoEvidence(Evidence):
    def bookmap(self, sid, contract, side, now, valid):
        return NOT_TESTED, "Bookmap cannot match OANDA's CFD; Jason's approval is asked instead"


def moment(text):
    return datetime.fromtimestamp(float(text), timezone.utc)


class Trader:
    def __init__(self, client, config, ask, say=print, clock=lambda: datetime.now(timezone.utc),
                 sleep=time.sleep, journal=JOURNAL):
        self.client, self.config = client, config
        self.ask, self.say, self.clock, self.sleep, self.journal = ask, say, clock, sleep, journal
        self.macro, self.done, self.active = {}, None, None
        self.auto_day = None              # the one day on which Jason typed "auto"
        self.bookmap_contract = None      # the live NQ or MNQ contract on Jason's Bookmap today, if any
        self.digits = None

    def note(self, event, **details):
        self.journal.parent.mkdir(parents=True, exist_ok=True)
        with open(self.journal, "a", encoding="utf-8") as f:
            f.write(json.dumps({"at": self.clock().isoformat(), "event": event, "rules": self.config["version"],
                                "market": "OANDA CFD, not futures", **details}, default=str) + "\n")

    # --- what OANDA says ------------------------------------------------------------------------

    def connect(self):
        spec = self.client.instrument(NAME)
        self.digits = int(spec["displayPrecision"])
        if float(spec["minimumTradeSize"]) > UNITS or not 1 <= self.digits <= 5:
            raise SafetyError("OANDA's trade size or price format is not what this bot was built for")
        summary, quote = self.client.summary(), self.quote(need_open=False)
        self.say(f"Connected to OANDA PRACTICE account ending {self.client.account[-3:]}: "
                 f"{float(summary['balance']):,.2f} {summary['currency']} of pretend money.")
        self.say(f"{NAME} is {quote['mid']:,.1f}, gap between buy and sell {quote['spread']:.1f} points, "
                 f"market {'open' if quote['open'] else 'closed'}.")

    def quote(self, need_open=True):
        data = self.client.price(NAME)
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
        return {"mid": (bid + ask) / 2, "spread": ask - bid, "rate": rate, "open": is_open}

    def positions(self):
        """(our open trade or None, any other open trade in this market, today's Account)"""
        trades, today = self.client.trades(), trade_date(self.clock())
        summary = self.client.summary()
        here = [t for t in trades if t["instrument"] == NAME and t["state"] != "CLOSED"]
        ours = [t for t in here if t.get("clientExtensions", {}).get("tag") == TAG]
        if len(ours) > 1:
            raise SafetyError("more than one bot trade is open. Close them in OANDA, then start again.")
        balance = float(summary["balance"])
        won = sum(float(t["realizedPL"]) + float(t["financing"]) for t in trades
                  if t["state"] == "CLOSED" and trade_date(moment(t["closeTime"])) == today)
        count = sum(trade_date(moment(t["openTime"])) == today for t in trades)
        account = Account(min(balance, float(summary["NAV"])), balance - won, count)
        return (ours[0] if ours else None), len(here) > len(ours), account

    def broker(self, quote, account):
        config = settings(self.config, quote["spread"])
        config["instruments"][NAME]["point_value"] = UNITS * quote["rate"]     # in the account's own currency
        for setup in config["setups"].values():
            setup["enabled"] = setup["enabled"] or setup.get("demo", False)
        return config, FuturesBroker(config, NAME, account.equity)

    # --- one step -------------------------------------------------------------------------------

    def step(self):
        """Do whatever is due now. Returns the seconds to wait."""
        ours, other, account = self.positions()
        if ours:
            return self.watch(ours)
        if self.active:
            self.report_closed()
        now, today = self.clock(), trade_date(self.clock())
        if not is_trading_day(today):
            return self.idle("The US market is closed today.")
        session = windows(today)["new_york"]
        s = self.config["session"]
        first = session[0] + timedelta(minutes=s["observe_minutes"])
        last = session[1] - timedelta(minutes=s["last_entry_minutes_before_close"])
        if now >= last:
            return self.idle("No new trades today: the entry window has finished.")
        if today not in self.macro:
            self.ask_macro(today)
            return 0
        if now < first:
            return self.idle(f"Waiting. New trades are possible from {first.astimezone(UK):%H:%M} UK time.")
        bar_end = datetime.fromtimestamp(now.timestamp() // 300 * 300, timezone.utc)
        if bar_end == self.done:
            return max(1, (bar_end + timedelta(minutes=5, seconds=3) - now).total_seconds())
        if other:
            self.done = bar_end
            self.say("You have your own Nasdaq trade open in this account, so the bot is not looking for one.")
            return 1
        found, spreads = {}, {}
        add_candles(self.client.candles(NAME, now - HISTORY), found, spreads)
        bars = [found[t] for t in sorted(found) if t < bar_end]
        if not bars or bars[-1].time + timedelta(minutes=5) != bar_end:
            if now - bar_end < timedelta(seconds=45):
                return 3
            self.done = bar_end
            self.say("OANDA's latest prices are late or missing, so this bar is skipped.")
            return 1
        self.done = bar_end
        self.look(bars, account)
        return 0

    def idle(self, message):
        if message != getattr(self, "_idle", None):
            self._idle = message
            self.say(message)
        return 30

    def look(self, bars, account):
        quote = self.quote()
        if quote is None:
            self.say("The market is not tradeable right now.")
            return
        config, broker = self.broker(quote, account)
        market = Market(FuturesData(Label(NAME, "OANDA", "CFD", 5, "OANDA practice, mid prices", 0), bars), config)
        last = len(bars) - 1
        start = market.windows[market.days[last]]["new_york"][0]
        today = [i for i in range(last) if market.days[i] == market.days[last] and bars[i].time >= start]
        seen = {c.key for i in today for c in detect(market, i, config)}     # each opportunity counts once
        for candidate in detect(market, last, config):
            if candidate.key in seen:
                continue
            overall, checks, plan = checklist.run(market, broker, candidate, account, DemoEvidence(self.macro))
            sid = checklist.signal_id(market, candidate)
            self.note("setup", signal=sid, result=overall, checks=checks, plan=plan)
            if overall != PASS:
                why = "; ".join(f"{n}: {d}" for n, s, d in checks if s not in (PASS, NOT_TESTED))
                self.say(f"{self.clock().astimezone(UK):%H:%M} {NAMES[candidate.setup]}, {candidate.side}, "
                         f"not traded. {why}")
                continue
            self.offer(market, candidate, checks, plan, sid)
            return

    def offer(self, market, candidate, checks, plan, sid):
        currency = self.client.summary()["currency"]
        self.say(f"\n=== {NAMES[candidate.setup]} (OANDA CFD, pretend money) ===")
        self.say("  UNPROVEN: past tests have not shown that this setup makes money.")
        for name, status, detail in checks:
            self.say(f"  {name:<10}{status:<11}{detail}")
        self.say(f"  {'BUY' if candidate.side == 'long' else 'SELL'} {plan['contracts'] * UNITS} units near "
                 f"{plan['entry']:,.1f}, stop {candidate.stop:,.1f}, target {plan['target']:,.1f} ({plan['target_name']})")
        self.say(f"  Planned risk {plan['risk']:,.2f} {currency}, reward about {plan['ratio']:.1f} times that.")
        if candidate.setup == "opening_breakout":
            self.say("  The target is set again from the real entry price. The stop does not move.")
        if self.auto_day == market.days[candidate.index]:
            self.say("  Automatic today: checking the price again and placing it.")
            self.note("automatic", signal=sid)
            return self.send(market, candidate, plan, sid)
        self.say(f"  You have {ANSWER_SECONDS // 60} minutes in total to answer.")
        end = self.clock() + timedelta(seconds=ANSWER_SECONDS)
        self.ask_bookmap(candidate.side, sid, end)
        answer = self.ask_before("Type yes to place this demo trade: ", end)
        if (answer or "").strip().lower() != "yes":
            self.note("not approved", signal=sid, answer=answer)
            self.say("No trade.")
            return
        self.note("approved by Jason", signal=sid)
        self.send(market, candidate, plan, sid)

    def send(self, market, candidate, plan, sid):
        refused = self.place(market, candidate, plan, sid)
        if refused:
            self.note("not placed", signal=sid, reason=refused)
            self.say(f"Not placed: {refused}.")

    def place(self, market, candidate, seen_plan, sid):
        """Check everything again at the current price, then send one order. Returns why not, or None."""
        now, day, sign = self.clock(), market.days[candidate.index], 1 if candidate.side == "long" else -1
        signal_time = market.close_time(candidate.index)
        if now >= checklist.entry_window(market, candidate.index)[1] or \
                now - signal_time > timedelta(minutes=self.config["execution"]["paper_signal_valid_minutes"]):
            return "the setup is too old"
        status, why = DemoEvidence(self.macro).macro(day, now)
        if status != PASS:
            return why
        for c in self.client.candles(NAME, signal_time):
            high, low = float(c["mid"]["h"]), float(c["mid"]["l"])
            if (low <= candidate.stop or high >= seen_plan["target"]) if sign == 1 else \
                    (high >= candidate.stop or low <= seen_plan["target"]):
                return "price reached the stop or target while waiting"
        ours, other, account = self.positions()
        if ours or other:
            return "another Nasdaq trade is open"
        quote = self.quote()
        if quote is None:
            return "the market is not tradeable right now"
        market.config, broker = self.broker(quote, account)
        status, why, plan = checklist.plan_trade(market, broker, candidate, quote["mid"], account)
        if status != PASS:
            return why
        if candidate.setup == "opening_breakout":
            if abs(plan["entry"] - seen_plan["entry"]) > MAX_DRIFT * abs(seen_plan["entry"] - candidate.stop):
                return "the price moved too far while waiting"
        elif plan["target"] != seen_plan["target"]:
            return "the target changed while waiting"
        units, price = sign * min(plan["contracts"], seen_plan["contracts"]) * UNITS, lambda p: f"{p:.{self.digits}f}"
        client_id = f"{TAG}-{int(signal_time.timestamp())}"
        order = {"type": "MARKET", "instrument": NAME, "units": str(units), "timeInForce": "FOK",
                 "positionFill": "OPEN_ONLY", "priceBound": price(plan["entry"]),
                 "stopLossOnFill": {"price": price(candidate.stop), "timeInForce": "GTC"},
                 "takeProfitOnFill": {"price": price(plan["target"]), "timeInForce": "GTC"},
                 "tradeClientExtensions": {"id": client_id, "tag": TAG, "comment": sid}}
        self.note("order", signal=sid, order=order, plan=plan)
        try:
            reply = self.client.order(order)
            opened = reply.get("orderFillTransaction", {}).get("tradeOpened")
            if not opened:
                return f"OANDA did not fill it ({reply.get('orderCancelTransaction', {}).get('reason', 'no reason given')})"
            trade_id = opened["tradeID"]
        except Unreachable:
            trade_id = self.find(client_id)        # never send it twice
        self.protect(trade_id)
        trade = self.client.trade(trade_id)
        self.active = {"id": trade_id, "signal": sid, "risk": plan["risk"] * abs(units) / (plan["contracts"] * UNITS)}
        self.note("opened", trade=trade_id, price=trade["price"], units=units, signal=sid)
        self.say(f"OPENED on the demo account: {units} units at {float(trade['price']):,.1f}. "
                 "The stop and target are held by OANDA.")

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

    def protect(self, trade_id):
        """A trade without both its stop and its target is closed at once."""
        for _ in range(5):
            try:
                trade = self.client.trade(trade_id)
                if trade["state"] == "CLOSED" or (trade.get("stopLossOrder") and trade.get("takeProfitOrder")):
                    return
                self.client.close(trade_id)
                self.note("closed: no stop or target", trade=trade_id)
                raise SafetyError("the trade opened without its stop or target, so it was closed")
            except Unreachable:
                self.sleep(2)
        raise SafetyError("could not confirm the stop and target. Check the trade in OANDA now.")

    # --- an open trade --------------------------------------------------------------------------

    def watch(self, trade):
        if not self.active or self.active["id"] != trade["id"]:
            self.active = {"id": trade["id"], "signal": trade["clientExtensions"].get("comment")}
            self.say("Found the bot's open demo trade and watching it.")
            self.protect(trade["id"])
        day = trade_date(moment(trade["openTime"]))
        limit = windows(day)["new_york"][1] - timedelta(minutes=self.config["session"]["flatten_minutes_before_close"])
        if self.clock() >= limit:
            self.say("End of the New York session: closing the demo trade.")
            self.client.close(trade["id"])
            return 1
        return min(15, max(1, (limit - self.clock()).total_seconds()))

    def report_closed(self):
        trade = self.client.trade(self.active["id"])
        result = float(trade["realizedPL"]) + float(trade["financing"])
        risk = self.active.get("risk")
        self.note("closed", trade=trade["id"], result=result, price=trade.get("averageClosePrice"),
                  r=result / risk if risk else None, signal=self.active.get("signal"))
        self.say(f"CLOSED: {result:+,.2f}" + (f" ({result / risk:+.2f}R)" if risk else "") + " of pretend money.")
        self.active = None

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

    def run(self):
        trouble = 0
        while True:
            try:
                wait, trouble = self.step(), 0
            except Unreachable as e:
                trouble += 1
                if trouble in (1, 10):
                    self.say(f"{e}. Trying again; no trade can start until it answers.")
                wait = 10
            self.sleep(wait)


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
    parser.add_argument("command", choices=["check", "run"])
    args = parser.parse_args(argv)
    if not sys.stdin.isatty():
        parser.exit(2, "STOPPED: run this yourself in Terminal. A person has to answer its questions each day.\n")
    trader = None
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
        trader = Trader(client, config, ask_person)
        trader.connect()
        if args.command == "check":
            print("Everything needed is available. No trade was placed.")
            return
        if sys.platform == "darwin":        # keep the Mac awake while this runs
            subprocess.Popen(["caffeinate", "-i", "-w", str(os.getpid())])
        print("Watching. Press Control and C together to stop.")
        trader.run()
    except KeyboardInterrupt:
        print("\nStopping.")
        if trader and args.command == "run":
            stop(trader)
    except (SafetyError, Unreachable, ValueError, KeyError, TypeError, StopIteration, OSError) as e:
        print(f"\nSTOPPED: {e or type(e).__name__}")
        if trader and args.command == "run":
            stop(trader)
        sys.exit(2)


def stop(trader):
    """Never leave an open trade without saying so."""
    try:
        ours, _, _ = trader.positions()
        if not ours:
            print("The bot has no open trade.")
        elif input("A demo trade is still open. Type yes to close it now: ").strip().lower() == "yes":
            trader.client.close(ours["id"])
            print("Closed.")
        else:
            print("Left open. OANDA holds its stop and target, but it will NOT close at the end of the session by itself.")
    except (Exception, KeyboardInterrupt):
        print("Could not check for an open trade. Please look in OANDA.")


if __name__ == "__main__":
    main()
