---
id: EXP-0013
title: How often is a player with no weakness shown one?
status: decided
algorithm: algo-7.0.1+e90f85190426
issue: 108
updated: 2026-12-02
live: false
retired: not live yet; its arena rule (the 30- and 60-game clean shares, champion against challenger on the same seeds) is written with the first experiment it guards, EXP-0010 or EXP-0026, which registers its margin
run_cpu_hours: 0.015
run_minutes: 1
run_peak_mem_mb: 287
---

- Raise: at 30 games 120 of 774 clean players were shown a ranked weakness, 0.155 [0.130, 0.182], about 3.1 times D3's target of 0.05. The champion fails D3.
- The raise points at the ranking floor, not the minimums: W1 and W9b, already past their minimums, carry 92 of the 124 flags, and without any flag the minimums could stop at least 0.114 stay flagged. The minimums held back 208 credible estimates and stay.
- 0.155 is the lab path's share on five keys with perfect benchmarks, not a rate for real players.
- At 60 and 120 games the share is 0.350 and 0.279; they decide nothing.
- What it cost: 2,322 profile builds and as many rankings, 51.8 seconds of one core; no engine and no AI tokens.
- Next: EXP-0038 tunes the floor; EXP-0010 and EXP-0026 set their D3 guards against 0.155 and 0.350.
