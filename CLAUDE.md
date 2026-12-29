# Trading Lab: working rules

The user is a beginner. Before each step, say in one short sentence what you're doing and why.

## Safety (always wins)
- **Paper trading only.** There is no live broker connection. Do not add one unless the user explicitly asks for it.
- Never put API keys, passwords, account numbers or real trade records in tracked files. Keys go in `.env`, which is ignored.
- Never weaken a limit in `bot/risk_manager.py` to make a result look better.
- Never promise profit. Report losing results as plainly as winning ones.

## Path of a strategy
`draft` -> `reviewed` -> `backtested` -> `paper`

1. Put the source in `research/`.
2. `strategy-extractor` turns it into `strategies/<name>/strategy.md`.
3. `strategy-reviewer` looks for vague, missing or contradictory rules.
4. Code the agreed rules in `strategies/<name>/rules.py`.
5. `backtesting` tests them, with costs, on data not used for tuning.
6. `performance-analysis` explains the results.

The status is written at the top of each `strategy.md`. Do not skip a step.

## Honesty
- Never invent a rule and credit it to a trader. Quote the source with its timestamp, or mark it `MISSING`.
- Our own assumptions are labelled `ASSUMPTION`.
- Data from `sample-data` is random and fake. It proves the code runs and says nothing about a strategy.

## Code
- Python standard library only, for now. Ask before adding packages.
- `rules.py` has `LOOKBACK` and `generate(bars, params)`. `bars` ends at the bar that just closed; return a `Signal` or `None`.
- Signals are filled at the next bar's open, never on the signal bar.
- Run `python -m unittest` after every code change.
