---
id: EXP-0040
title: W5's false weaknesses on clean players
status: decided
algorithm: algo-7.1.0+655b988093e6
issue: 230
updated: 2026-12-04
live: false
retired: the candidate ships under #230 as rank-v2; its frozen analysis.py checks the flat W5 prior in the reference arm, so it cannot re-run on the new champion (preregistration.md, section 11, 2026-12-04); EXP-0013 guards D3 on every pull request
run_cpu_hours: 0.265
run_minutes: 16
run_peak_mem_mb: 427.7
---

- Ship: giving W5 (failing to convert a winning position) the prior every other key has, centred on its evaluation baseline, cut W5's false flags at 30 games from 322 to 154 of 12,288 clean players, 0.0125 [0.0106, 0.0147], inside the bar of 0.02.
- It costs some detection, and the loss is shown: recall at 2 of a W5 flaw costing 0.06 points a game fell from 0.821 to 0.736 at 80 games, −0.0849 [−0.0924, −0.0775], inside the 0.10 margin by 0.008. About one such player in twelve is no longer told of the flaw at 80 games.
- Why W5 flagged clean players: at 30 games only players with 15 W5 chances can be flagged, and the flat prior let the interval clear the baseline too often; the ranking floor played no part.
- D3 is not met: with the candidate, 0.134 of clean players are still shown a weakness at 30 games, 0.123 by keys other than W5.
- The run used `algo-7.1.0`, older than the registration named; the part-two review's rerun on `algo-7.1.1` was identical but for the version.
- What it cost: 64,512 profile builds and as many rankings, 953.5 seconds of one core, a peak of 427.7 MB; no engine and no AI tokens.
- Next: the product change ships as the next algorithm version under #230; for D3, EXP-0010 changes what the ranking reads.
