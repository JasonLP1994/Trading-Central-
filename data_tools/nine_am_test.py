"""New Setup C, the 9 a.m. model: research only. Nothing in the bot or the demo uses this file.

Logic from MassimoTSR's TikTok video, which Jason sent for Setup C on 29 December 2026. Written BEFORE any result was
seen. The video enters on 1-minute candles. Our prices are 5-minute, so this tests the idea, not the exact method.
Short shown; long is the mirror. All times are New York (9:00 is normally 14:00 UK).
From the video:
1. Mark the high and low of the 8:00 to 9:00 candle.
2. In the next hour (9:00 to 10:00) price goes above the 8:00 high, and has not touched the 8:00 low.
3. Reversal: a falling candle closes below the open of the last rising candle at or before the top ("order block").
   The video also wants a close back through the gap left by the rise ("IFVG"). One 5-minute candle holds five of the
   video's, so the MAIN version needs only the order block; needing both is one of the other versions.
4. Enter at the next open. Stop 4 ticks above the highest price since 9:00. Target: the 8:00 low.
Chosen here:
5. No entry after 11:00. No trade if the 8:00 low is hit before the entry, or both sides are hit in one candle.
6. The target is at least as far as the stop, and the stop at least half an average candle (last 14) away.
7. One trade a day. Out 5 minutes before New York closes.
8. Costs: half the spread (the larger of the average and the one before the entry) plus 0.25 points for each market fill.
   If one candle reaches both the stop and the target, the stop counts.

MAIN has to pass the same four marks as the other setups. The 15 other versions change the signal (both signs), the last
entry (10:00), the target (2 times the risk) or the stop (moves to the entry after 1 times the risk). One is chosen on
2024 and 2025 only, by the rule in data_tools/fake_move_improve.py, and must then make a profit in 2026.
"""
import argparse
import zipfile
from collections import defaultdict
from datetime import datetime, time, timedelta
from itertools import product
from statistics import fmean

from bot.config import SafetyError
from bot.sessions import NEW_YORK, UTC, is_trading_day, windows
from data_tools.fake_move_improve import choose
from data_tools.improve import follow, score
from data_tools.oanda_backtest import read
from data_tools.setup_a_test import summary
from data_tools.setup_c_test import marks

FIVE, TICKS, ATR = timedelta(minutes=5), 1.0, 14
VERSIONS = list(product(("order block", "both signs"), (11, 10), ("own", "2R"), (False, True)))
MAIN = VERSIONS[0]


def at(day, hour):
    return datetime.combine(day, time(hour), NEW_YORK).astimezone(UTC)


def signals(bars, spreads, step=FIVE):
    """({day: [entry]}, reasons for no signal). Longs are the chart turned upside down."""
    index, average = {b.time: i for i, b in enumerate(bars)}, fmean(spreads.values())
    out, skipped = {}, defaultdict(int)
    for day in sorted({b.time.astimezone(NEW_YORK).date() for b in bars}):
        if not is_trading_day(day):
            continue
        a, s = index.get(at(day, 8)), index.get(at(day, 9))
        if a is None or s is None or s - a != timedelta(hours=1) // step or a < ATR:
            skipped["candles missing"] += 1
            continue
        top, bottom = max(b.high for b in bars[a:s]), min(b.low for b in bars[a:s])
        found = _reversals(bars, a, s, top, bottom, at(day, 10), at(day, 11), skipped, step)
        for e in found:
            i = e["i"]
            e.update(day=day, cost=max(average, spreads[bars[i - 1].time]) / 2 + 0.25)
        near = [e for e in found if (e["stop"] - bars[e["i"]].open) * -e["sign"]
                >= fmean(b.high - b.low for b in bars[e["i"] - ATR:e["i"]]) / 2]
        if near:
            out[day] = near
        elif found:
            skipped["stop too near"] += 1
    return out, dict(skipped)


def _reversals(bars, a, s, top, bottom, hit_by, last, skipped, step):
    way = 0
    for i in range(s, len(bars) - 1):
        b = bars[i]
        if i > s and b.time != bars[i - 1].time + step:
            skipped["candles missing"] += 1
            return []
        up, down = b.high > top, b.low < bottom
        if b.time >= hit_by or up and down:
            skipped["both sides in one candle" if up and down else "neither side hit"] += 1
            return []
        if up or down:
            way = -1 if up else 1                                   # -1 is a short
            break
    if not way:
        return []
    o, c = (lambda k: way * bars[k].open), (lambda k: way * bars[k].close)      # now always looking for a long
    high = lambda k: max(way * bars[k].high, way * bars[k].low)
    low = lambda k: min(way * bars[k].high, way * bars[k].low)
    target, hit, gap, closed, found = way * (top if way == 1 else bottom), i, None, False, []
    for i in range(a + 2, len(bars) - 1):
        if bars[i + 1].time != bars[i].time + step or bars[i + 1].time > last:
            break
        if gap is not None and c(i) > gap:
            closed, gap = closed or i >= hit, None
        elif high(i) < low(i - 2):                                  # a gap left by the move
            gap, closed = low(i - 2), False
        if i < hit:
            continue
        if high(i) >= target:
            break
        worst = min(range(s, i + 1), key=low)
        block = next((k for k in range(worst, a - 1, -1) if c(k) < o(k)), None)
        if block is not None and i > block and c(i) > o(i) and c(i) > o(block):
            found.append({"i": i + 1, "sign": way, "stop": way * (low(worst) - TICKS), "own": way * target,
                          "both signs": closed, "block": block, "hit": hit, "8am": (bottom, top)})
    if not found:
        skipped["no reversal"] += 1
    return found


def run(bars, days, version, keep=None):
    signal, last, target, to_entry = version
    found = []
    for day, group in days.items():
        for e in group:
            if signal == "both signs" and not e["both signs"] or bars[e["i"]].time > at(day, last):
                continue
            result = follow(bars, e if target == "own" else {**e, "own": None}, target, to_entry, e["cost"])
            if result:
                found.append((day, result[0]))
                if keep is not None:
                    keep.append({**e, "r": result[0], "to": result[1]})
                break
    return found


def main(argv=None):
    parser = argparse.ArgumentParser(description="9 a.m. model research test")
    parser.add_argument("--data", required=True, help="the zip made by get_oanda_prices.sh")
    args = parser.parse_args(argv)
    try:
        bars, spreads = read(args.data)
        days, skipped = signals(bars, spreads)
    except (SafetyError, ValueError, KeyError, TypeError, OSError, zipfile.BadZipFile) as e:
        parser.exit(2, f"STOPPED: {e}\n")
    detail, results = [], {}
    for v in VERSIONS:
        results[v] = run(bars, days, v, detail if v == MAIN else None)
    rows = [{"r": r, "day": d} for d, r in results[MAIN]]
    ok = marks(rows)
    print("OANDA CFD, not futures. MACRO, news and BOOKMAP not tested. After spread and slippage.")
    print("MAIN", "PASS" if all(ok.values()) else "FAIL", ok)
    print(summary(rows))
    print("days without a signal:", skipped)
    for label, key in (("side", lambda t: "long" if t["sign"] == 1 else "short"),
                       ("entry", lambda t: "before New York opens" if bars[t["i"]].time < windows(t["day"])["new_york"][0] else "after")):
        parts = defaultdict(list)
        for t in detail:
            parts[key(t)].append(t["r"])
        print(f"by {label}: " + ", ".join(f"{k}: {len(x)} trades {sum(x):+.1f}R" for k, x in sorted(parts.items())))
    pick, ready = choose(results)
    last = {v: sum(r for d, r in found if d.year == 2026) for v, found in results.items()}
    print(f"\n{ready} of {len(VERSIONS)} versions qualified on 2024 and 2025. {sum(x > 0 for x in last.values())} made a profit in 2026.")
    print("CHOSEN", pick, "" if pick is None else "2026 check: " + ("PASS" if last[pick] > 0 else "FAIL"))
    for v in VERSIONS:
        s = score(results[v])
        print(f"{v[0]:11} by {v[1]}:00 target {v[2]:3} {'to entry' if v[3] else 'stays':8} {s['trades']:4} trades {s['winners']:3} winners "
              f"{s['total']:+6.1f}R no best 5 {s['without best 5']:+6.1f}R drop {s['drop']:5.1f}R "
              + " ".join(f"{y}:{x:+.1f}" for y, x in s["years"].items()) + (" <- MAIN" if v == MAIN else "") + (" <- CHOSEN" if v == pick else ""))


if __name__ == "__main__":
    main()
