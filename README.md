# Trading Lab

Jason's system for studying traders, turning ideas into exact rules, and testing them on simulated money.
**Paper trading only: nothing here can place a real order.** For education, not financial advice.

Markets: Nasdaq 100 futures (NQ, MNQ) first, then S&P 500 (ES, MES).

## Start here
You need Python 3.11 or newer (`python3 --version`), from python.org. There is nothing else to install. Run commands from this folder.

Check everything works:

```bash
python3 -m unittest
```

Make fake practice data:

```bash
python3 -m bot.main fake-futures
```

Test both setups and every filter on it:

```bash
python3 -m bot.main compare --data data/fake-futures.csv
```

Open the dashboard (add `--lan` to reach it from an iPad on the same trusted Wi-Fi):

```bash
python3 -m bot.main dashboard
```

## Using real prices
1. Save 5-minute bars as a CSV in `data/`, with columns `time, open, high, low, close, volume`. Include overnight trading and at least five days.
2. Say exactly what the file is (use `CONTINUOUS` as the contract for a joined-up backtest file):

```bash
python3 -m bot.main label-data --data data/mnq.csv --instrument MNQ --contract MNQH2027 --source "TradingView export" --delay 10
```

3. Backtest it with `compare`, or use it for paper trading:

```bash
python3 -m bot.main dashboard --data data/mnq.csv
```

If the file's times have no time zone, add `--timezone America/New_York` (or the right zone).

## Real history from Databento
Databento needs an account **and a payment card**. New accounts get $125 of credit for 6 months; using more than the credit is charged to the card.

Check a price. This is free and downloads nothing:

```bash
python3 -m data_tools.databento_history cost --instrument MNQ --start 2024-12-01 --end 2026-12-01
```

`download` needs `--approve-cost` with the most you agree to spend, and never goes above $25 in one request. It then makes a labelled 5-minute file for `compare`. On your own Mac, put the key in the `DATABENTO_API_KEY` environment variable. Never write it in a file here.

## Rough test with OANDA practice prices
OANDA's Nasdaq product is a CFD, **not the NQ/MNQ future**, so this is only a rough check of the price patterns. It can never be used for paper trades.

1. On your Mac, download prices with a **demo-account** key. Type the key only into the Terminal, never into a chat or a file:

```bash
bash data_tools/get_oanda_prices.sh
```

2. Put the zip in `data/`, then test it:

```bash
python3 -m data_tools.oanda_backtest --data data/YOUR-FILE.zip
```

## A paper-trading day
1. Write the briefing: `python3 -m bot.main brief --data data/mnq.csv`.
2. On the dashboard, record today's market story and major event times.
3. After the first 15 minutes of New York, export a fresh file and press **Check price file again**.
4. If a setup is waiting, look at Bookmap and record what you see. You have 30 minutes from the setup.
5. A trade can only start on the first bar that opens *after* you recorded your checks.
6. Export again later to see the result, then write the lesson.

## Folders
| Folder | What it holds |
|---|---|
| `bot/` | sessions, data checks, indicators, regime, setups, checklist, risk, simulated orders |
| `backtesting/` | the replay engine and performance measures |
| `data_tools/` | the Databento cost check and download, and the OANDA practice prices |
| `config/` | settings, holiday calendar, approved rule version and change history |
| `dashboard/` | the private web page |
| `database/` | the journal (kept on your computer) |
| `strategies/`, `.claude/skills/` | strategy notes and Claude's working guides |
| `research/`, `reports/`, `data/` | your material and results (contents kept off GitHub) |
| `tests/` | automated checks |

More: [STRATEGY.md](STRATEGY.md), [RISK_MANAGEMENT.md](RISK_MANAGEMENT.md), [RESEARCH_LOG.md](RESEARCH_LOG.md), [ROADMAP.md](ROADMAP.md)
