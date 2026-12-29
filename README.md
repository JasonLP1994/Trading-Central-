# Trading Lab

Study traders, turn their ideas into exact rules, and test those rules before risking money.
**Paper trading only: nothing here can place a real order.** For education, not financial advice.

## Try it
Needs Python 3.10 or newer, with nothing else to install. Run from this folder.

Make fake practice data:

```bash
python -m bot.main sample-data
```

Test a strategy on it:

```bash
python -m bot.main backtest --strategy bollinger --data data/sample.csv
```

Run the checks:

```bash
python -m unittest
```

Real price data is a CSV in `data/` with the columns `timestamp,open,high,low,close,volume`
(timestamps like `2026-01-05T09:30:00`, oldest first). Add `--save` to record the trades in the local database.

## Strategies
| Strategy | Status | Code |
|---|---|---|
| bollinger | draft | starter rules |
| vwap | draft | starter rules |
| amd | draft | waiting for exact rules |
| market-structure | draft | waiting for exact rules |
| fabio | draft | waiting for source material |

## Folders
- `research/`: transcripts and screenshots (kept local, not uploaded) and trader profiles
- `strategies/`: one folder per strategy, with its rules in words and in code
- `bot/`: price data, signals, risk limits and simulated orders
- `backtesting/`: runs a strategy over past prices and measures it
- `database/`: local trade record
- `dashboard/`: not built yet
- `reports/`: backtest results (kept local)
- `tests/`: checks that the code behaves
