---
id: EXP-0041
title: can any flagging threshold bring D3 to 0.05 in the lab
status: decided
algorithm: algo-8.0.1+f5133b5aceb1
issue: 236
updated: 2026-12-06
live: false
retired: decided out of reach and nothing ships, so there is no candidate for the arena to compare; the owner stopped moving flagging thresholds on this lab (2026-12-06), and EXP-0013 guards D3 on every pull request
run_cpu_hours: 0.362
run_minutes: 22
run_peak_mem_mb: 403.2
---

- Out of reach: no flagging threshold on the grid of 17 rules brings D3, the share of clean players shown a weakness at 30 games, to 0.05 in the lab while keeping every flaw type's recall at 2 within 0.10 of the champion's.
- The best within the margin flags 0.1015 [0.0962, 0.1070] of clean players. The best at 0.05 or below loses 0.1927 [0.1729, 0.2123] of a flaw type's recall at 2, and W5 always binds.
- Without W5 it is too close to call: `per_key-0.92` flags 0.0522, just above 0.05, with a worst loss of 0.0775; `per_key-0.94` flags 0.0398 but loses 0.1042 on W9b.
- Lab only: with five live keys, Holm and BH act as per-key thresholds, so nothing here speaks to family rules in production.
- The champion flagged 1,686 of 12,288 clean players at 30 games, 0.1372 [0.1312, 0.1434].
- The owner kept D3's target at 0.05 and stopped moving thresholds; next comes a lab with every weakness key live, then per-key priors and evidence, then gravity (EXP-0010) on real games.
- What it cost: 32,256 profile builds and 364,032 rankings, 1,302.9 seconds of one core, a peak of 403.2 MB; no engine and no AI tokens.
