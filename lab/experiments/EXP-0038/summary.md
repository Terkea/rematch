---
id: EXP-0038
title: The ranking floor that keeps a clean player unflagged
status: decided
algorithm: algo-7.1.0+655b988093e6
issue: 218
updated: 2026-12-02
live: false
retired: it shipped nothing, so there is no champion constant to re-check; EXP-0013 guards the 30-game D3 share on every pull request, and the floor question moves to EXP-0039, per key
run_cpu_hours: 0.207
run_minutes: 13
run_peak_mem_mb: 378.1
---

- The floor costs detection: the smallest floor that meets D3 at 30 games is 0.075 points a game (21 of 774 clean players flagged, 0.027 [0.017, 0.041]), and at it three guard tests fail. Nothing ships; the floor stays at 0.02, and D3 stays failed.
- At 0.075, missed mates and early traps lose about four in five detections at 80 games: W4.missed 0.950 to 0.142, W7.traps 0.983 to 0.192. W5 loses 0.075.
- A global floor trades W1's and W9b's false flags (44 to 7 and 56 to 5) against flaws whose true cost is 0.052 to 0.068 points a game.
- The champion's D3 replicates on fresh seeds: 114 of 774, 0.147 [0.123, 0.174].
- What it cost: 46,716 profile builds and as many rankings, 745.6 seconds of one core; no engine and no AI tokens.
- Next: EXP-0039 tried a floor for W1 and W9b only and found none that meets D3, since W5's false flags take most of the room; EXP-0010 and EXP-0026 read their guards against 0.147 and, for EXP-0026, at 80 games.
