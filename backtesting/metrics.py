"""Measure a list of trades."""


def summarise(trades, curve, cash):
    wins = [t.pnl for t in trades if t.pnl > 0]
    losses = [-t.pnl for t in trades if t.pnl < 0]
    peak, drawdown = cash, 0.0
    for value in curve:
        peak = max(peak, value)
        drawdown = max(drawdown, (peak - value) / peak)
    n = len(trades)
    return {
        "trades": n,
        "win_rate": len(wins) / n if n else None,
        "average_r": sum(t.r for t in trades) / n if n else None,
        "profit_factor": sum(wins) / sum(losses) if losses else None,
        "net_return": sum(t.pnl for t in trades) / cash,
        "max_drawdown": drawdown,
    }


def as_table(columns):
    """Markdown table from {column name: summary}."""
    def pct(v): return "n/a" if v is None else f"{v:.1%}"
    def num(v): return "n/a" if v is None else f"{v:.2f}"
    rows = [("Trades", "trades", str), ("Win rate", "win_rate", pct),
            ("Average R per trade", "average_r", num), ("Profit factor", "profit_factor", num),
            ("Net return", "net_return", pct), ("Biggest drop", "max_drawdown", pct)]
    lines = ["| | " + " | ".join(columns) + " |", "|---" * (len(columns) + 1) + "|"]
    for label, key, fmt in rows:
        lines.append(f"| {label} | " + " | ".join(fmt(s[key]) for s in columns.values()) + " |")
    return "\n".join(lines)
