# AMD (Accumulation, Manipulation, Distribution)

Status: draft
Source: MISSING

The idea: price builds a range, makes a false break of one side, then moves the other way.
Our own first version is described in `STRATEGY.md` (Setup B) and coded in `bot/setups.py`. The questions below are what the original source must settle.

## Open questions
- Accumulation: which hours form the range, and how narrow must it be?
- Manipulation: how far past the range, and how quickly must price return?
- Entry: on the close back inside, or after a further confirmation?
- Where are the stop and target?
- Which market, timeframe and time zone?
