import http.client
import json
import re
import tempfile
import threading
import unittest
from datetime import date, datetime, timedelta
from pathlib import Path

from backtesting.futures import run
from backtesting.performance import closed, compare, summarise
from bot import checklist, config as cfg, order_flow
from bot.briefing import build
from bot.config import ROOT, SafetyError, load_config, variant
from bot.futures_broker import FuturesBroker, Position
from bot.futures_data import FuturesData, Label, check_label, expiry, load_futures, write_fake_futures, write_label
from bot.market import Market
from bot.market_data import Bar, load_csv
from bot.paper import update
from bot.sessions import UK, UTC, is_trading_day, trade_date, windows
from bot.setups import amd_reversal, detect
from dashboard.server import App, make_server
from database.journal import Journal

CONFIG = load_config()
_folder = tempfile.TemporaryDirectory()
unittest.addModuleCleanup(_folder.cleanup)
FAKE = Path(_folder.name) / "fake.csv"
write_fake_futures(FAKE, CONFIG, days=45)
DATA = load_futures(FAKE, CONFIG)
MARKET = Market(DATA, CONFIG)
# Tests need plenty of trades, so they use a lower ratio than the real 2:1 rule.
EASY = variant(CONFIG, "test", {"risk.min_reward_to_risk": 0.5})
RECORDS = run(Market(DATA, EASY))
T0 = datetime(2026, 6, 2, 14, tzinfo=UTC)


def cut(n):
    return Market(FuturesData(DATA.label, DATA.bars[:n]), EASY)


class SafetyTests(unittest.TestCase):
    def test_only_paper_mode_exists(self):
        self.assertRaises(SafetyError, cfg.check_paper_only, {"mode": "live"})
        self.assertRaises(SafetyError, variant, CONFIG, "x", {"mode": "live"})
        bad = Market(DATA, {**CONFIG, "mode": "live"})
        self.assertRaises(SafetyError, run, bad)

    def test_trading_code_has_no_network_access(self):
        banned = re.compile(r"^\s*(?:import|from)\s+(?:requests|urllib|http|socket|aiohttp|httpx|websocket|ib_insync|ccxt)", re.M)
        for folder in ("bot", "backtesting", "strategies", "database"):
            for path in (ROOT / folder).rglob("*.py"):
                self.assertIsNone(banned.search(path.read_text(encoding="utf-8")), path)

    def test_unapproved_rule_change_stops_the_system(self):
        original = cfg.fingerprint
        self.addCleanup(setattr, cfg, "fingerprint", original)
        cfg.fingerprint = lambda: "changed"
        self.assertRaisesRegex(SafetyError, "approve-rules", load_config)

    def test_checks_cannot_be_disabled_in_paper_trading(self):
        market = Market(DATA, variant(CONFIG, "x", {"disabled_checks": ["REALITY"]}))
        self.assertRaises(ValueError, run, market, checklist.Evidence())


class SessionTests(unittest.TestCase):
    def uk(self, day, name):
        return f"{windows(day)[name][0].astimezone(UK):%H:%M}"

    def test_uk_times_follow_daylight_saving(self):
        winter, gap, summer = date(2026, 1, 6), date(2026, 3, 16), date(2026, 7, 7)
        self.assertEqual([self.uk(winter, n) for n in ("asian", "london", "new_york")], ["00:00", "08:00", "14:30"])
        self.assertEqual(self.uk(gap, "new_york"), "13:30")      # US clocks change before UK clocks
        self.assertEqual([self.uk(summer, n) for n in ("asian", "london", "new_york")], ["01:00", "08:00", "14:30"])

    def test_calendar(self):
        self.assertFalse(is_trading_day(date(2026, 12, 25)))
        self.assertEqual(windows(date(2026, 11, 27))["new_york"][1].astimezone(UK).hour, 18)
        self.assertRaises(SafetyError, is_trading_day, date(2035, 1, 2))
        self.assertEqual(trade_date(datetime(2026, 6, 1, 22, tzinfo=UTC)), date(2026, 6, 2))
        self.assertIn("closed", build(date(2026, 12, 25)))


class DataTests(unittest.TestCase):
    def test_expiry_and_label_checks(self):
        self.assertEqual(expiry("MNQH2027"), date(2027, 3, 19))
        good = dict(instrument="MNQ", exchange="CME", contract="MNQH2027", timeframe_minutes=5, source="x", delay_minutes=0)
        check_label(Label(**good), CONFIG)
        for change in ({"contract": "NQH2027"}, {"contract": "MNQH7"}, {"exchange": "NYSE"},
                       {"instrument": "GC"}, {"timeframe_minutes": 1}, {"source": ""}):
            with self.subTest(change):
                self.assertRaises(SafetyError, check_label, Label(**{**good, **change}), CONFIG)

    def test_bad_files_are_refused(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "x.csv"
            path.write_text("time,open,high,low,close,Volume\n1780408800,100,101,99,100,5\n")
            self.assertEqual(load_csv(path)[0].time, T0)
            self.assertRaisesRegex(SafetyError, "label-data", load_futures, path, CONFIG)
            write_label(path, Label("MNQ", "CME", "MNQH2026", 5, "test", 0), CONFIG)
            self.assertRaisesRegex(SafetyError, "expired", load_futures, path, CONFIG)
            write_label(path, Label("MNQ", "CME", "MNQM2026", 5, "test", 0), CONFIG)
            self.assertEqual(len(load_futures(path, CONFIG).bars), 1)
            path.write_text("time,open,high,low,close,volume\n2026-06-02T10:00:00,100,101,99,100,5\n")
            self.assertRaisesRegex(SafetyError, "time zone", load_futures, path, CONFIG)
            self.assertEqual(load_futures(path, CONFIG, "America/New_York").bars[0].time, T0)
            path.write_text("time,open,high,low,close,volume\n1780408800,100.1,101,99,100,5\n")
            self.assertRaisesRegex(SafetyError, "multiple", load_futures, path, CONFIG)

    def test_gap_blocks_the_rest_of_the_day(self):
        i = next(i for i, d in enumerate(MARKET.days) if d == MARKET.days[2000]) + 50
        m = Market(FuturesData(DATA.label, DATA.bars[:i] + DATA.bars[i + 1:]), CONFIG)
        day = m.days[i]
        after = [m.complete[j] for j in range(i, len(m.bars)) if m.days[j] == day]
        self.assertTrue(m.complete[i - 1])
        self.assertFalse(any(after))
        self.assertTrue(all(m.complete[j] for j in range(len(m.bars)) if m.days[j] > day))


class NoLookAheadTests(unittest.TestCase):
    def test_decisions_do_not_change_when_later_bars_arrive(self):
        for n in range(3000, len(DATA.bars), 1237):
            m, i = cut(n), n - 1
            self.assertEqual(m.regime(i), MARKET.regime(i))
            self.assertEqual(m.levels(i), MARKET.levels(i))
            self.assertEqual(m.trend_1h(i), MARKET.trend_1h(i))
            self.assertEqual(detect(m, i, CONFIG), detect(MARKET, i, CONFIG))
            end = m.close_time(i)
            early = [r for r in run(m) if r["status"] == "CLOSED" and r["exit_reason"] != "end of data"]
            later = [r for r in RECORDS if r["status"] == "CLOSED" and r["exit_time"] < end]
            self.assertEqual(early, later)

    def test_entries_come_after_signals_and_inside_the_window(self):
        trades = closed(RECORDS)
        self.assertGreater(len(trades), 5)
        for t in trades:
            w = MARKET.windows[t["day"]]["new_york"]
            self.assertGreaterEqual(t["entry_time"], t["signal_time"])
            self.assertGreaterEqual(t["entry_time"], w[0] + timedelta(minutes=15))
            self.assertLess(t["exit_time"], w[1])
            self.assertGreaterEqual(t["ratio"], 0.5)
            self.assertLessEqual(t["risk"], 60_000 * 0.005)


class PlaybookDrawing:
    """Page 8 of Jason's playbook as candles: bearish gap, sweep, close through, retest."""
    CANDLES = [(120, 121, 112, 114), (114, 115, 102, 104), (104, 105, 96, 98), (98, 104, 92, 103),   # sweep of 95
               (103, 119, 102, 117)]                                                                 # close through
    RETEST = (117, 118, 108, 114)                    # dips into the 105-112 zone, closes back above it

    def __init__(self, *after):
        flat = [(120, 121, 119, 120)] * 10
        self.bars = [Bar(T0 + timedelta(minutes=5 * i), *c, 100) for i, c in enumerate(flat + self.CANDLES + list(after))]
        n = len(self.bars)
        self.label, self.days, self.memo = DATA.label, [T0.date()] * n, {}
        self.atr, self.lower, self.upper = [5] * n, [97] * n, [140] * n
        self.middle, self.vwap = [125] * n, [130] * n
        self.pivot_highs = self.pivot_lows = []

    def levels(self, i):
        return {"asian low": (95, T0), "asian high": (150, T0)}

    def confirmed(self, pivots, i, count):
        return []

    def last(self, config=CONFIG):
        return amd_reversal(self, len(self.bars) - 1, config)


class SetupTests(unittest.TestCase):
    def test_page_8_waits_for_the_retest(self):
        first, = PlaybookDrawing().last()
        self.assertFalse(first.confirmed)
        self.assertIn("waiting for a retest", first.detail)
        self.assertTrue(first.evidence["ifvg"] and first.evidence["displacement"] and first.evidence["overextended"])
        entry, = [c for c in PlaybookDrawing(PlaybookDrawing.RETEST).last() if c.confirmed]
        self.assertEqual((entry.side, entry.stop), ("long", 91))       # 4 ticks below the sweep at 92

    def test_page_8_failed_retests(self):
        for name, candles in {"no touch": [(117, 120, 114, 119)], "closes in the zone": [(117, 118, 108, 110)],
                              "closes through the zone first": [(117, 118, 100, 101), (101, 116, 101, 115)],
                              "new low first": [(117, 118, 91, 113), (113, 115, 110, 114)]}.items():
            with self.subTest(name):
                self.assertFalse(any(c.confirmed for c in PlaybookDrawing(*candles).last()))

    def test_target_rule_is_fixed_and_never_stretches_for_the_ratio(self):
        broker = FuturesBroker(CONFIG, "MNQ", 50_000)
        drawing = PlaybookDrawing(PlaybookDrawing.RETEST)
        entry = next(c for c in drawing.last() if c.confirmed)
        for rule, name in (("nearest", "Bollinger middle"), ("vwap", "VWAP"), ("liquidity", "asian high")):
            config = variant(CONFIG, "t", {"setups.amd_reversal.target_rule": rule})
            self.assertEqual(checklist.choose_target(config, entry, 114.25, 1)[0], name)
        drawing.config = variant(CONFIG, "t", {"setups.amd_reversal.target_rule": "nearest"})
        status, why, _ = checklist.plan_trade(drawing, broker, entry, 114, checklist.Account(50_000, 50_000, 0))
        self.assertEqual(status, "FAIL")                               # 2:1 exists further away, but is not used
        self.assertIn("Bollinger middle", why)

    def test_sweep_must_close_back_inside(self):
        found = [(i, c) for i in range(len(DATA.bars)) for c in amd_reversal(MARKET, i, CONFIG)]
        self.assertTrue(found)
        for i, c in found:
            sign, level = (1 if c.side == "long" else -1), MARKET.levels(i)[c.key[2]][0]
            self.assertGreater((DATA.bars[i].close - level) * sign, 0)
            self.assertLess((c.stop - level) * sign, 0)
            if c.confirmed:
                self.assertTrue(c.evidence["ifvg"] and c.evidence["displacement"])

    def test_long_and_short_rules_are_mirror_images(self):
        def flip(b):
            return Bar(b.time, 60_000 - b.open, 60_000 - b.low, 60_000 - b.high, 60_000 - b.close, b.volume)
        n = 4000
        mirror = Market(FuturesData(DATA.label, [flip(b) for b in DATA.bars[:n]]), CONFIG)
        normal = cut(n)

        def tally(m, side):
            return sorted((c.setup, i, c.confirmed) for i in range(n) for c in detect(m, i, CONFIG) if c.side == side)
        self.assertTrue(tally(normal, "long"))
        self.assertEqual(tally(normal, "long"), tally(mirror, "short"))
        self.assertEqual(tally(normal, "short"), tally(mirror, "long"))


class BrokerTests(unittest.TestCase):
    def broker(self, side="long", entry=100, stop=90, target=120):
        b = FuturesBroker(CONFIG, "MNQ", 50_000)
        b.open(Position("x", side, 2, T0, entry, stop, target, b.risk_per_contract(entry, stop) * 2))
        return b

    def test_stop_costs_exactly_one_r(self):
        b = self.broker()
        result = b.process(Bar(T0, 100, 125, 85, 100, 1))       # both levels touched: assume the loss
        self.assertEqual((result["exit_reason"], result["exit"]), ("stop", 89.75))
        self.assertAlmostEqual(result["r"], -1)
        self.assertAlmostEqual(b.cash, 50_000 + result["pnl"])

    def test_gap_target_touch_and_micro_value(self):
        self.assertEqual(self.broker().process(Bar(T0, 80, 81, 79, 80, 1))["exit"], 79.75)
        b = self.broker()
        self.assertIsNone(b.process(Bar(T0, 110, 120, 110, 119, 1)))
        self.assertAlmostEqual(b.process(Bar(T0, 119, 120.25, 118, 120, 1))["pnl"], (20 * 2 - 1.5) * 2)

    def test_stop_never_widens(self):
        for side, stop, target, worse, better in (("long", 90, 120, 89, 100), ("short", 110, 80, 111, 100)):
            b = self.broker(side, stop=stop, target=target)
            self.assertRaises(ValueError, b.move_stop, worse)
            b.move_stop(better)
            self.assertEqual(b.position.stop, better)


class ChecklistTests(unittest.TestCase):
    def test_backtests_never_claim_the_human_checks_passed(self):
        for r in RECORDS:
            checks = {n: s for n, s, _ in r["checks"]}
            self.assertEqual(tuple(checks), checklist.NAMES)
            self.assertEqual((checks["MACRO"], checks["BOOKMAP"]), ("NOT TESTED", "NOT TESTED"))
            if r["status"] == "CLOSED":
                self.assertTrue({"FAIL", "WAIT"}.isdisjoint(checks.values()))

    def test_unclear_regime_is_no_trade(self):
        unclear = [r for r in RECORDS if r["regime"] == "UNCLEAR"]
        self.assertTrue(unclear)
        self.assertEqual({r["status"] for r in unclear}, {"REJECTED"})

    def test_bookmap_reading(self):
        read = {(a, r): order_flow.interpret(a, r)[0] for a in order_flow.AGGRESSORS for r in order_flow.RESPONSES}
        self.assertEqual((read["buyers", "up"], read["buyers", "flat"], read["sellers", "down"],
                          read["sellers", "flat"], read["none", "up"]), (1, -1, -1, 1, 0))
        seen = order_flow.Observation("NQM2026", T0, "buyers", "up", T0)
        self.assertEqual(order_flow.check(seen, "MNQM2026", "long", T0, 30)[0], "FAIL")
        self.assertEqual(order_flow.check(seen, "NQM2026", "long", T0 + timedelta(hours=1), 30)[0], "WAIT")
        self.assertEqual(order_flow.check(seen, "NQM2026", "long", T0, 30)[0], "PASS")
        self.assertEqual(order_flow.check(seen, "NQM2026", "short", T0, 30)[0], "FAIL")

    def test_risk_limits(self):
        c = next(c for i in range(len(DATA.bars)) for c in amd_reversal(MARKET, i, CONFIG) if c.targets)
        broker, price = FuturesBroker(CONFIG, "MNQ", 50_000), DATA.bars[c.index].close
        for account in (checklist.Account(50_000, 50_000, 3), checklist.Account(49_000, 50_000, 0)):
            self.assertEqual(checklist.plan_trade(MARKET, broker, c, price, account)[0], "FAIL")


class PerformanceTests(unittest.TestCase):
    def test_summary(self):
        s = summarise([{"r": r} for r in (2, -1, -1, 3)])
        self.assertEqual((s["win_rate"], s["expectancy_r"], s["profit_factor"], s["max_drawdown_r"],
                          s["consecutive_losses"]), (0.5, 0.75, 2.5, 2, 2))
        self.assertIsNone(summarise([])["win_rate"])

    def test_setups_are_tested_separately(self):
        rows, baseline = compare(DATA, CONFIG, experiments={"baseline": {}, "3:1 minimum": {"risk.min_reward_to_risk": 3.0}})
        self.assertEqual(len(rows), 4)
        for name, records in baseline.items():
            self.assertEqual({r["setup"] for r in records}, {name})


class PaperTests(unittest.TestCase):
    """One trade from signal to journal, with a pretend clock."""
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.csv = Path(folder.name) / "p.csv"
        self.now = T0
        self.journal = Journal(Path(folder.name) / "j.db", lambda: self.now)
        self.trade = next(r for r in closed(RECORDS) if r["setup"] == "amd_reversal")
        self.sid = self.trade["signal_id"].replace("CONTINUOUS", "MNQZ2026")
        self.lines = FAKE.read_text().splitlines()

    def feed(self, now):
        """The file as it would be exported at `now`, including the bar still forming."""
        self.now = now
        n = sum(b.time <= now for b in DATA.bars)
        self.csv.write_text("\n".join(self.lines[:n + 1]) + "\n")
        write_label(self.csv, Label("MNQ", "CME", "MNQZ2026", 5, "test", 0), CONFIG)
        return update(self.csv, EASY, self.journal)

    def record_evidence(self, response="up"):
        long = self.trade["side"] == "long"
        self.journal.add_macro(self.trade["day"], "quiet day", True)
        self.journal.add_bookmap(self.sid, "MNQZ2026", self.trade["signal_time"], "buyers" if long else "sellers",
                                 "up" if long else "down")

    def test_waits_for_evidence_then_enters_only_afterwards(self):
        signal = self.trade["signal_time"]
        self.feed(signal + timedelta(minutes=1))
        self.assertEqual(self.journal.get(self.sid)["status"], "WAIT")
        self.now = signal + timedelta(minutes=7)
        self.record_evidence()
        self.assertRaisesRegex(ValueError, "rewritten", self.record_evidence)
        self.feed(signal + timedelta(hours=8))
        row = self.journal.get(self.sid)
        if row["status"] == "CLOSED":
            self.assertGreaterEqual(row["entry_time"], str(signal + timedelta(minutes=7)))
        else:
            self.assertRegex(row["exit_reason"], "^at entry")
        self.assertTrue(all(c[1] == "PASS" for c in row["checks"]))
        self.journal.annotate(self.sid, "waited", "all followed", "a.png")
        self.feed(signal + timedelta(hours=9))
        self.assertEqual(self.journal.get(self.sid)["lesson"], "waited")

    def test_no_evidence_means_no_trade(self):
        self.feed(self.trade["signal_time"] + timedelta(hours=8))
        self.assertTrue({"CLOSED", "OPEN"}.isdisjoint(r["status"] for r in self.journal.all()))
        self.assertRaisesRegex(ValueError, "expired", self.record_evidence)

    def test_stale_fake_and_unnamed_data(self):
        result = self.feed(self.trade["signal_time"])
        self.assertFalse(result["stale"])
        self.now += timedelta(hours=2)
        self.assertTrue(update(self.csv, CONFIG, self.journal)["stale"])
        self.assertRaisesRegex(SafetyError, "fake", update, FAKE, CONFIG, self.journal)
        self.now = DATA.bars[0].time
        self.assertRaisesRegex(SafetyError, "future", update, self.csv, CONFIG, self.journal)

    def test_dashboard_needs_key_and_saves(self):
        self.feed(self.trade["signal_time"] + timedelta(minutes=1))
        server = make_server(App(self.csv, None, self.journal), "secret", port=0)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)

        def ask(method, path, body=None, key="secret"):
            c = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=20)
            c.request(method, path, json.dumps(body) if body is not None else None, {"X-Key": key})
            r = c.getresponse()
            data = r.read()
            c.close()
            return r.status, data
        self.assertEqual(ask("GET", "/api/state", key="wrong")[0], 403)
        self.assertEqual(ask("POST", "/api/macro", {}, "wrong")[0], 403)
        self.assertIn(b"Paper trading only", ask("GET", "/")[1])
        story = {"day": str(self.trade["day"]), "note": "calm", "understood": True, "events": "13:30"}
        self.assertEqual(ask("POST", "/api/macro", story)[0], 200)
        self.assertEqual(ask("POST", "/api/macro", story)[0], 400)
        self.assertEqual(ask("POST", "/api/macro", [])[0], 400)
        self.assertEqual(ask("POST", "/api/nothing", {"x": 1})[0], 400)
        self.assertEqual(ask("POST", "/api/update", {"x": 1})[0], 200)
        state = json.loads(ask("GET", "/api/state")[1])
        self.assertTrue(state["macro_done"])
        self.assertTrue(state["opportunities"])


if __name__ == "__main__":
    unittest.main()
