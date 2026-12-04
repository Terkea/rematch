---
id: EXP-0039
title: A ranking floor for W1 and W9b only
status: decided
algorithm: algo-7.1.0+655b988093e6
issue: 228
updated: 2026-12-04
live: false
retired: it shipped nothing, so there is no champion constant to re-check; EXP-0013 guards the 30-game D3 share on every pull request, and D3's next lever is W5
run_cpu_hours: 0.245
run_minutes: 15
run_peak_mem_mb: 568.1
---

- No floor on the grid: no floor for W1 and W9b up to 0.10 points a game meets D3 at 30 games. At 0.10, 64 of 1,536 clean players are flagged, 0.042 [0.032, 0.053], 4 above the 60 the rule allows. Nothing ships; the floor stays at 0.02 for every key, and D3 stays failed.
- The floor removes W1's and W9b's own false flags (175 players at 0.02, 8 at 0.10), but 56 of 1,536 are flagged by keys it cannot move, 0.036 [0.028, 0.047], 52 of them by W5.
- The registration's prediction failed: it took the unmoved share from EXP-0038's 0.021 to 0.026, below this run's interval.
- Exploratory: the guard would have failed at any candidate. At 0.10, recall at 2 at 80 games falls from 0.928 to 0.044 for W1 and from 0.917 to 0.061 for W9b.
- What it cost: 64,464 profile builds and as many rankings, 882.0 seconds of one core; no engine and no AI tokens.
- Next: a W5 experiment (EXP-0040, to be filed), since W5 takes most of D3's room; EXP-0010 and EXP-0026 read their D3 guards against 0.150.
