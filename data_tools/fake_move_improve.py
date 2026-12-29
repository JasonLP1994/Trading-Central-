"""Try to make the fake move and gap reversal work: research only. Nothing in the bot or the demo uses this file.

Jason asked for this on 29 December 2026. The first version (data_tools/fake_move_test.py) lost mostly to costs, because
its stops were small and it traded often. Every version here uses 5-minute candles inside each 4-hour candle and a stop
beyond the whole fake move. The 96 versions combine these changes, all written BEFORE any of their results were seen:
- Hours: any, or New York entries only.
- Trend: any, or only with the 1-hour trend.
- Room: any, or only when the stop is at least 20 times the cost of one fill away.
- Fake move: any size, or at least half the height of the quiet range.
- Target: the other side of the big candle, 2 times the risk, or 3 times the risk.
- Stop: stays, or moves to the entry price once a finished candle has gone 1 times the risk in favour.

The choice uses 2024 and 2025 only: at least 100 trades, a profit in both years, then the largest total without its best
5 trades. That one version is then checked on 2026. To pass: a profit in 2026 after costs, and the usual four marks over
all three years. 2026 is not fully new, because the first 16 versions were already seen on it. A pass is a lead, not proof.
Costs: as before, but the exit pays the same as the entry.
"""
import argparse
import zipfile
from datetime import timedelta
from itertools import product
from statistics import fmean

from bot.config import SafetyError, load_config
from bot.futures_data import FuturesData, Label
from bot.market import Market
from bot.sessions import windows
from data_tools.fake_move_test import ATR, TICKS, big_candles, signals
from data_tools.improve import follow, score
from data_tools.oanda_backtest import NAME, new_york_spread, read, settings
from data_tools.setup_a_test import summary

VERSIONS = list(product(("any hour", "New York"), ("any trend", "with trend"), ("any room", "more room"),
                        ("any move", "real move"), ("own", "2R", "3R"), (False, True)))


def candidates(bars, spreads):
    """[[signal]] for each big candle, with what the versions need. Only facts known at the entry are used."""
    market = Market(FuturesData(Label(NAME, "OANDA", "CFD", 5, "OANDA practice, mid prices", 0), bars),
                    settings(load_config(), new_york_spread(bars, spreads)))
    average, out = fmean(spreads.values()), []
    for day, start, end in big_candles(bars, 4):
        opens, close = windows(day)["new_york"]
        group = []
        for s in signals(bars, start, end, 4):
            i, sign = s["i"] + 1, s["sign"]
            if i < ATR or bars[i].time >= close - timedelta(hours=1):
                continue
            stop, cost = sign * (s["bottom"] - TICKS), max(average, spreads[bars[i - 1].time]) / 2 + 0.25
            away = (bars[i].open - stop) * sign
            if away < fmean(b.high - b.low for b in bars[i - ATR:i]) / 2:
                continue
            quiet = bars[start:start + 12]
            height = max(b.high for b in quiet) - min(b.low for b in quiet)
            group.append({"i": i, "sign": sign, "stop": stop, "own": sign * s["top"], "day": day, "cost": cost,
                          "New York": bars[i].time >= opens, "with trend": market.trend_1h(i - 1) == sign,
                          "more room": away >= 20 * cost, "real move": s["floor"] - s["bottom"] >= height / 2})
        if group:
            out.append(group)
    return out


def run(bars, groups, version):
    """The first allowed signal in each big candle, and one trade at a time."""
    *filters, target, to_entry = version
    filters, found, free = [f for f in filters if not f.startswith("any")], [], -1
    for group in groups:
        for e in group:
            if e["i"] <= free or not all(e[f] for f in filters):
                continue
            result = follow(bars, e if target == "own" else {**e, "own": None}, target, to_entry, e["cost"])
            if result:
                found.append((e["day"], result[0]))
                free = result[1]
                break
    return found


def choose(results):
    """The best version on 2024 and 2025 alone."""
    early = {v: score([t for t in found if t[0].year < 2026]) for v, found in results.items()}
    ready = {v: s for v, s in early.items() if s["qualifies"] and len(s["years"]) == 2}
    return max(ready, key=lambda v: ready[v]["without best 5"]) if ready else None, len(ready)


def main(argv=None):
    parser = argparse.ArgumentParser(description="Fake move improvement study")
    parser.add_argument("--data", required=True, help="the zip made by get_oanda_prices.sh")
    args = parser.parse_args(argv)
    try:
        bars, spreads = read(args.data)
        groups = candidates(bars, spreads)
    except (SafetyError, ValueError, KeyError, TypeError, OSError, zipfile.BadZipFile) as e:
        parser.exit(2, f"STOPPED: {e}\n")
    results = {v: run(bars, groups, v) for v in VERSIONS}
    pick, ready = choose(results)
    last = {v: sum(r for d, r in found if d.year == 2026) for v, found in results.items()}
    print(f"{len(VERSIONS)} versions. {ready} qualified on 2024 and 2025. {sum(x > 0 for x in last.values())} made a profit in 2026.")
    if pick:
        s = score(results[pick])
        ok = {"profit in 2026": last[pick] > 0, "100 trades": s["trades"] >= 100, "profit after costs": s["total"] > 0,
              "profit without best 5": s["without best 5"] > 0, "profit in 2 of 3 years": sum(v > 0 for v in s["years"].values()) >= 2}
        print("CHOSEN", pick, "PASS" if all(ok.values()) else "FAIL", ok)
        print(summary([{"r": r, "day": d} for d, r in results[pick]]))
    else:
        print("No version qualified, so there is nothing to check on 2026.")
    order = sorted(VERSIONS, key=lambda v: -score([t for t in results[v] if t[0].year < 2026])["without best 5"])
    for v in order:
        s = score(results[v])
        print(f"{' / '.join(v[:4]):48} {v[4]:3} {'to entry' if v[5] else 'stays':8} {s['trades']:5} trades {s['winners']:4} winners "
              f"{s['total']:+7.1f}R no best 5 {s['without best 5']:+7.1f}R drop {s['drop']:5.1f}R "
              + " ".join(f"{y}:{x:+.1f}" for y, x in s["years"].items()) + (" <- CHOSEN" if v == pick else ""))


if __name__ == "__main__":
    main()
