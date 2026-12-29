"""Measure closed trades in R (profit or loss divided by the amount risked)."""
import copy

from backtesting.futures import run
from bot.config import variant
from bot.market import Market

EXPERIMENTS = {
    "baseline": {},
    "3:1 minimum": {"risk.min_reward_to_risk": 3.0},
    "break-even after 1R": {"risk.break_even_after_1r": True},
    "no DIRECTION check": {"disabled_checks": ["DIRECTION"]},
    "no REALITY check": {"disabled_checks": ["REALITY"]},
    "enter without retest": {"setups.amd_reversal.entry": "inversion"},
    "target Bollinger middle": {"setups.amd_reversal.target_rule": "bollinger"},
    "target VWAP": {"setups.amd_reversal.target_rule": "vwap"},
    "nearest target": {"setups.amd_reversal.target_rule": "nearest"},
    "no displacement": {"setups.amd_reversal.required_confirmations": ["ifvg"]},
    "no IFVG": {"setups.amd_reversal.required_confirmations": ["displacement"]},
    "add structure shift": {"setups.amd_reversal.required_confirmations":
                            ["displacement", "ifvg", "structure_shift"]},
}
AMD_ONLY = {name for name, changes in EXPERIMENTS.items()
            if any(path.startswith("setups.amd_reversal") for path in changes)}
SETUPS = ("amd_reversal", "trend_pullback_proxy")


def closed(records):
    return sorted((r for r in records if r["status"] == "CLOSED"), key=lambda r: r["exit_time"])


def summarise(trades):
    rs = [t["r"] for t in trades]
    wins, losses = [r for r in rs if r > 0], [r for r in rs if r <= 0]
    total = peak = drawdown = 0.0
    streak = worst = 0
    for r in rs:
        total += r
        peak = max(peak, total)
        drawdown = max(drawdown, peak - total)
        streak = streak + 1 if r <= 0 else 0
        worst = max(worst, streak)

    def mean(v): return sum(v) / len(v) if v else None
    return {"trades": len(rs), "win_rate": len(wins) / len(rs) if rs else None,
            "average_winner_r": mean(wins), "average_loser_r": mean(losses), "expectancy_r": mean(rs),
            "profit_factor": sum(wins) / -sum(losses) if sum(losses) else None,
            "total_r": total, "max_drawdown_r": drawdown, "consecutive_losses": worst}


def split(trades, days):
    """First 70% of days for tuning, last 30% kept as unseen."""
    cut = sorted(set(days))[int(len(set(days)) * 0.7)]
    return [t for t in trades if t["day"] < cut], [t for t in trades if t["day"] >= cut]


def compare(data, config, setups=SETUPS, experiments=EXPERIMENTS):
    """Each setup on its own, under each experiment. Returns rows plus the baseline records."""
    rows, baseline = [], {}
    base = Market(data, config)      # no experiment changes indicators, so they are worked out once
    for setup in setups:
        for name, changes in experiments.items():
            if name in AMD_ONLY and setup != "amd_reversal":
                continue
            only = {f"setups.{s}.enabled": s == setup for s in SETUPS}
            market = copy.copy(base)
            market.config = variant(config, name.replace(" ", "_"), {**only, **changes})
            records = run(market)
            tuning, unseen = split(closed(records), market.days)
            rows.append({"setup": setup, "experiment": name,
                         "tuning": summarise(tuning), "unseen": summarise(unseen)})
            if name == "baseline":
                baseline[setup] = records
    return rows, baseline


def breakdown(trades, key):
    return {str(k): summarise([t for t in trades if t[key] == k]) for k in sorted({t[key] for t in trades})}


def show(value, percent=False):
    return "n/a" if value is None else f"{value:.0%}" if percent else \
        str(value) if isinstance(value, int) else f"{value:.2f}"


def report(data, rows, baseline, version):
    d = data.label
    out = [f"# Setup comparison ({version})", ""]
    if d.fake:
        out += ["> **FAKE RANDOM DATA.** This proves the code runs. It says nothing about the strategies.", ""]
    out += [f"Data: {d.source}, {d.contract} {d.instrument}, {data.bars[0].time:%Y-%m-%d} to "
            f"{data.bars[-1].time:%Y-%m-%d}", "",
            "Mechanical rules only: MACRO and BOOKMAP were **not tested**. After commission and slippage.", "",
            "| Setup | Experiment | Trades (tuning / unseen) | Win rate | Expectancy R | Profit factor | Max drawdown R |",
            "|---|---|---|---|---|---|---|"]
    for row in rows:
        a, b = row["tuning"], row["unseen"]
        cells = [f"{show(a[k], k == 'win_rate')} / {show(b[k], k == 'win_rate')}" for k in
                 ("trades", "win_rate", "expectancy_r", "profit_factor", "max_drawdown_r")]
        out.append(f"| {row['setup']} | {row['experiment']} | " + " | ".join(cells) + " |")
    for setup, records in baseline.items():
        trades = closed(records)
        s = summarise(trades)
        out += ["", f"## {setup} baseline, all days", "",
                f"{len(records)} opportunities logged, {len(trades)} traded. Average winner "
                f"{show(s['average_winner_r'])}R, average loser {show(s['average_loser_r'])}R, "
                f"longest losing run {s['consecutive_losses']}.", "",
                "| Regime | Trades | Expectancy R |", "|---|---|---|"]
        out += [f"| {k} | {v['trades']} | {show(v['expectancy_r'])} |" for k, v in breakdown(trades, "regime").items()]
    out += ["", "Trying many experiments makes a lucky one likely. Under 100 trades per setup is weak evidence, "
                "and 100 is still not proof."]
    return "\n".join(out) + "\n"
