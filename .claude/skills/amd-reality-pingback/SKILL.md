---
name: amd-reality-pingback
description: Research, explain, tune or test the AMD liquidity-sweep reversal towards Bollinger reality (Setup B), including IFVG and displacement rules.
---
# AMD reality pingback (Setup B)
The rules are in `STRATEGY.md`; the code is `amd_reversal` in `bot/setups.py`.

- A sweep alone is never an entry: it can continue.
- Say "swept" and "closed back inside". Do not claim anyone manipulated price or that it must return.
- When explaining one case, list the level, the furthest point, and which of displacement, IFVG and structure shift were present.
- Judge each filter with `compare` on real data. Look at tuning and unseen results together, and count how many experiments were tried.
- The entry is the retest, never the first spike. Keep 5-minute bars; test 1-minute separately later.
- Structure shift: Jason chose to test both ways. Always report `baseline` and `add structure shift` together.
- Still open: which target rule works best.
