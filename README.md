# Trading Lab

Jason's system for studying traders, turning ideas into exact rules, and testing them on simulated money.
**Pretend money only: nothing here can place a real-money order.** For education, not financial advice.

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
OANDA's Nasdaq product is a CFD, **not the NQ/MNQ future**, so this is only a rough check of the price patterns. It never enters the futures paper journal.

1. On your Mac, download prices with a **demo-account** key. Type the key only into the Terminal, never into a chat or a file:

```bash
bash data_tools/get_oanda_prices.sh
```

Add the word `minute` at the end for 1-minute candles. Add the word `older` for 2018 to 2023, then check Setups A and B on them with `python3 -m data_tools.older_test --data <the zip>`. That check was run on 29 December 2026 with free prices from histdata.com, so the older download is not needed.

2. Put the zip in `data/`, then test it:

```bash
python3 -m data_tools.oanda_backtest --data data/YOUR-FILE.zip
```

## Demo bot: OANDA practice account
Run it yourself in Terminal on your Mac. It connects only to OANDA's practice address. Paste the demo key only when it asks; it is hidden and never saved.

First connect and look, without trading:

```bash
python3 -m demo.trader check
```

Then watch the New York session on the bot's own screen. **Double-click `Start Trading Bot.command`** in the project folder, or type:

```bash
caffeinate -i python3 -m demo.trader screen
```

Paste the key in Terminal, then your browser opens a page with a status light, both markets, open trades, the next look of each setup and past results. It asks nothing at the start. Leave the Terminal window open: the bot runs in it. The page works only on that Mac, needs the private link, and never receives the OANDA key. To do everything in Terminal instead:

```bash
python3 -m demo.trader run
```

Choose how it trades with the switch on the screen. The bot remembers it for the next days:
- **Ask me first** (until you change it): it shows each plan and places the trade only if you say yes within 4 minutes.
- **Automatic**: the bot places trades by itself when a setup passes every check.

**Pause new trades today** stops new trades for that day. Open trades are still looked after. The bot no longer knows about news, so use this button on days you want to stay out.

It waits for three setups. A and B trade the Nasdaq, C the S&P 500:

| Setup | When it looks (New York time) | How the trade ends |
|---|---|---|
| **A**: momentum | every half hour, 10:00 to 15:30 | stop, or the bot closes it at a half-hourly check |
| **B**: candle range theory | every hour, 10:00 to 15:00, once a day | stop, target, or after one hour |
| **C**: RSI(2), on the S&P 500 | once a day, just after the 9:30 open | stop, or sold at a later open, usually within a week |

The opening range breakout and the gap or retest, called A and B before, were taken out on 29 December 2026: they lost on 2010 to 2017 prices.

Before every order it checks everything again at the current price. OANDA holds the stop, and B's target. **The bot makes the other exits itself, and only while it is running**, so keep the Mac on and the window open while a trade is open. If it is restarted, it finds its open trade and carries on.

**Setup C is different.** Its trade stays open overnight and at weekends, next to any trade of A or B. OANDA holds its stop, also while the Mac is off, but a price jump can lose more than planned. Start the bot before 14:30 UK time on every trading day (13:30 in the weeks when the US and UK clocks differ), so that C can buy and sell at the New York open. If a day is missed, C sells the next time the bot runs. When you stop the bot, C's trade stays open on purpose.

See what each setup has made so far (no key needed):

```bash
python3 -m demo.trader score
```

After an update to the rules, the bot refuses to start until you approve them:

```bash
python3 -m bot.main approve-rules --note "why I agree"
```

Watch it in Terminal, in the OANDA app or website (switched to the demo account), or in `data/demo-journal.jsonl`.

If you have **live** NQ or MNQ data on Bookmap, it also asks, when you approve each trade, who made the big bubbles and what price did next. Your answer is saved as a note, to see later whether it helps. It never passes or blocks a trade.

Bookmap shows futures orders, not OANDA's CFD, so BOOKMAP is always NOT TESTED here. Judge these results separately from futures results.

## Practice mode
Judge real past setups with the future hidden, or draw Little RZY lines yourself. It has no broker connection and places no orders.

```bash
python3 -m data_tools.practice --data data/YOUR-FILE.zip
```

Then double-click `data/practice.html`. Your answers stay in that browser; **Save my answers as a file** makes a copy. The page contains your price data, so keep it off GitHub.

Setup scores come from the backtests. Drawn trades include costs but not overnight charges, and if one candle touches both the stop and the target, the stop counts. Do not change a setup's rules because of these charts: they are the prices it was tested on.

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
| `demo/` | the OANDA practice bot and its setups (`demo/setups.py`) |
| `data_tools/` | the Databento cost check and download, and the OANDA practice prices |
| `config/` | settings, holiday calendar, approved rule version and change history |
| `dashboard/` | the private web page |
| `database/` | the journal (kept on your computer) |
| `strategies/`, `.claude/skills/` | strategy notes and Claude's working guides |
| `research/`, `reports/`, `data/` | your material and results (contents kept off GitHub) |
| `tests/` | automated checks |

More: [STRATEGY.md](STRATEGY.md), [RISK_MANAGEMENT.md](RISK_MANAGEMENT.md), [RESEARCH_LOG.md](RESEARCH_LOG.md), [ROADMAP.md](ROADMAP.md)
