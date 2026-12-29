"""Try to improve the setups: research only. Nothing in the bot or the demo uses this file.

Jason asked for this on 29 December 2026. Stage 1 (this file) uses 2024 to 2026 as PRACTICE prices, which every setup
has already seen, so a better number here proves nothing. Stage 2 runs the chosen version and the original once on
prices from before 2024, which nobody has looked at. That result decides.

The whole list of changes, written BEFORE any result was seen. Entries and stops stay as they were.
- Target: as it is, 2 times the risk, 3 times the risk, or none (hold until 5 minutes before New York closes).
- Stop: as it is, or moved to the entry price once a finished candle has gone 1 times the risk in favour.
- One filter for each setup, from an idea already in our notes:
    A (opening range breakout, old letter C): enter only in the first hour after the range is set.
    B (opening range gap or retest, old letter E): only with the 1-hour trend, or only the gap entries.
    Zone sweep (tried as C): only entries during New York.
The London breakout, overnight hold and Little RZY are left out: they had little or no profit even before costs.

The choice, also fixed now: among versions with at least 100 trades and a profit in every year, take the largest
total without its best 5 trades. If none qualifies, or the original is best, there is no improvement.
Costs: half the average New York spread plus 0.25 points for each market fill. The stop counts first in any candle.
"""
import argparse
import zipfile
from collections import defaultdict
from datetime import timedelta

from bot.config import SafetyError, load_config
from bot.futures_data import FuturesData, Label
from bot.market import Market
from bot.sessions import is_trading_day, trade_date, windows
from data_tools import setup_c_test, setup_e_test, zone_sweep_test
from data_tools.oanda_backtest import NAME, new_york_spread, read, settings

FIVE, TARGETS = timedelta(minutes=5), ("2R", "3R", "none")


def entries(bars, spreads, days=None, sweep=True):
    """{setup: [entry]}, each with its stop, own target (if any) and what the filters need.

    days: for prices with gaps at night. Setups A and B then use exactly these days, whose New York candles are all there.
    """
    market = Market(FuturesData(Label(NAME, "OANDA", "CFD", 5, "OANDA practice, mid prices", 0), bars),
                    settings(load_config(), new_york_spread(bars, spreads)))
    if days is not None:
        market.complete = [d in days for d in market.days]
    index, out = {b.time: i for i, b in enumerate(bars)}, {"A": [], "B": [], "Zone sweep": []}
    for name, module in (("A", setup_c_test), ("B", setup_e_test)):
        for t in module.trades(market)[0]:
            i, sign = index[t["entry_time"]], 1 if t["side"] == "long" else -1
            first = t["entry_time"] <= windows(t["day"])["new_york"][0] + timedelta(minutes=75)
            out[name].append({"i": i, "sign": sign, "stop": t["stop"], "own": None, "day": t["day"], "first hour": first,
                              "with trend": market.trend_1h(i - 1) == sign, "gap only": t.get("kind") == "gap"})
    if not sweep:
        return out
    found = zone_sweep_test.signals(zone_sweep_test.fifteen(bars), 1) + zone_sweep_test.signals(zone_sweep_test.fifteen(bars), -1)
    for s in sorted(found, key=lambda s: s["at"]):
        i, day = index.get(s["at"]), trade_date(s["at"])
        if i is None or not is_trading_day(day) or s["at"] >= windows(day)["new_york"][1] - timedelta(hours=1):
            continue
        out["Zone sweep"].append({"i": i, "sign": s["sign"], "stop": s["stop"], "own": s["target"], "day": day,
                                  "New York only": s["at"] >= windows(day)["new_york"][0]})
    return out


def follow(bars, e, target, to_entry, cost):
    """The result in R and the last bar, or None when the rules allow no trade."""
    sign, stop, entry = e["sign"], e["stop"], bars[e["i"]].open + e["sign"] * cost
    risk = (entry - stop) * sign + cost
    if risk <= cost or e["own"] is not None and (e["own"] - entry) * sign < risk - cost:
        return None
    goal = {"own": e["own"], "none": None}.get(target) if target in ("own", "none") else \
        entry + sign * int(target[0]) * risk
    end = windows(e["day"])["new_york"][1] - FIVE
    for j in range(e["i"], len(bars)):
        b = bars[j]
        if b.time >= end:
            return ((b.open - entry) * sign - cost) / risk, j
        if (b.low <= stop) if sign == 1 else (b.high >= stop):
            price = min(stop, b.open) if sign == 1 else max(stop, b.open)
            return ((price - entry) * sign - cost) / risk, j
        if goal is not None and ((b.high > goal) if sign == 1 else (b.low < goal)):
            return (goal - entry) * sign / risk, j
        if to_entry and ((b.high if sign == 1 else b.low) - entry) * sign >= risk:
            stop = max(stop, entry) if sign == 1 else min(stop, entry)
    return ((bars[-1].close - entry) * sign - cost) / risk, len(bars) - 1


def run(bars, chosen, target, to_entry, cost):
    """One trade at a time."""
    found, free = [], -1
    for e in chosen:
        if e["i"] <= free:
            continue
        result = follow(bars, e, target, to_entry, cost)
        if result:
            found.append((e["day"], result[0]))
            free = result[1]
    return found


def versions(name):
    filters = {"A": ("first hour",), "B": ("with trend", "gap only"), "Zone sweep": ("New York only",)}[name]
    targets = (("own",) if name == "Zone sweep" else ()) + TARGETS
    return [(f, t, m) for f in ("all",) + filters for t in targets for m in (False, True)]


def score(found):
    years, r = defaultdict(float), sorted(x for _, x in found)
    for day, x in found:
        years[day.year] += x
    total = peak = drop = 0
    for _, x in found:
        total += x
        peak = max(peak, total)
        drop = max(drop, peak - total)
    return {"trades": len(r), "winners": sum(x > 0 for x in r), "total": sum(r), "without best 5": sum(r[:-5]),
            "years": dict(years), "drop": drop, "qualifies": len(r) >= 100 and min(years.values(), default=0) > 0}


def table(bars, spreads):
    cost, out = new_york_spread(bars, spreads) / 2 + 0.25, {}
    for name, chosen in entries(bars, spreads).items():
        out[name] = {v: score(run(bars, [e for e in chosen if v[0] == "all" or e[v[0]]], v[1], v[2], cost))
                     for v in versions(name)}
    return out


def best(scores):
    ready = {v: s for v, s in scores.items() if s["qualifies"]}
    return max(ready, key=lambda v: ready[v]["without best 5"]) if ready else None


def main(argv=None):
    parser = argparse.ArgumentParser(description="Improvement study, stage 1")
    parser.add_argument("--data", required=True, help="the zip made by get_oanda_prices.sh")
    args = parser.parse_args(argv)
    try:
        bars, spreads = read(args.data)
    except (SafetyError, ValueError, KeyError, TypeError, OSError, zipfile.BadZipFile) as e:
        parser.exit(2, f"STOPPED: {e}\n")
    print("PRACTICE prices, already seen. A better number here is not proof.")
    for name, scores in table(bars, spreads).items():
        pick, first = best(scores), versions(name)[0]
        print(f"\n{name}: {len(scores)} versions")
        for v, s in scores.items():
            note = " <- original" if v == first else ""
            note += " <- CHOSEN" if v == pick else ""
            print(f"  {v[0]:13} target {v[1]:4} {'stop to entry' if v[2] else 'stop stays   '} {s['trades']:4} trades "
                  f"{s['winners']:3} winners {s['total']:+6.1f}R no best 5 {s['without best 5']:+6.1f}R drop {s['drop']:5.1f}R "
                  + " ".join(f"{x:+.1f}" for x in s["years"].values()) + note)


if __name__ == "__main__":
    main()
