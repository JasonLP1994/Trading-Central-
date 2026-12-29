---
name: little-rzy
description: Research, define or test the Little RZY measured-move trend continuation (Setup A). Use for Marci Silfrain material, trendline pullbacks or measured moves.
---
# Little RZY (Setup A)
Status: **basic geometry matches the written playbook; not yet checked on marked charts.** Read the Little RZY part of `RESEARCH_LOG.md`.

1. Add to the video transcript, with timestamps, chart screenshots of at least ten examples, including failed ones.
2. Fill every MISSING item with a quote and timestamp. Leave it MISSING if the source is silent.
3. Mark the examples by hand and agree them with Jason.
4. Add the strong first move, the structure count and the Bollinger location. Then replace `trend_pullback_proxy` in `bot/setups.py`, with those examples as tests.
5. Set `verified_little_rzy_geometry` to true only when Jason agrees the detector matches the examples.
6. Backtest it alone with `compare`.

If patterns stop forming, note possible weakness or transition. Never reverse automatically.
