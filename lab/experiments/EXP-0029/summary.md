---
id: EXP-0029
title: Does a fall in a weakness over three months come before further climbing?
status: decided
algorithm: algo-6.0.0+f40a2b27677a
issue: 131
updated: 2026-11-28
live: false
retired: outcome 3 changes nothing in the algorithm, so there is no rule to re-check on each version; its re-run (3.45 CPU-hours) would take the release arena to 8.47 of its 8 CPU-hour budget and stop every release; EXP-0009, live on each release, re-measures the same question on its own cohort
run_cpu_hours: 3.45
run_minutes: 232
---

- Need more data, for the second time, and the teaching order stays as it is: we have no data-driven teaching order yet, and this was the last follow-up. Among 19,117 anonymised Lichess rapid players below 2000 followed from September 2025 to June 2026, no weakness whose rate fell from October–December to January–March came before further climbing from the end of April to the end of June.
- The check that the design can see such a link failed: a rise in accuracy did not come before climbing (−0.24 Elo per SD, 95% −1.19 to 0.70), though the interval was narrow. So the five weaknesses whose links read below the minimum (W4.allowed, W5, W6, W7.traps, W9a) do not count as a result.
- Why it failed is open. Either a bias the month's gap does not remove (leftover luck, or a slower catch-up) is about 5 to 8 times the size we registered, or accuracy's lasting link, once the rating has caught up, is much smaller than the earlier data suggested. The run cannot tell which. Split by how much people played in April, accuracy shows no clear rise in any third, even among the heaviest players, but those intervals are too wide to settle it.
- What it cost: about 3.4 million games measured with Lichess's own evaluations, 3.45 CPU-hours a run, about 11.9 CPU-hours in all with the streaming and two stopped runs, almost no engine time (the start position once) and no AI tokens.
- Next: the question of what to teach first goes to the learning experiments, which test teaching directly. A direct measurement of the luck on this cohort, which needs no new download, would show whether leftover luck is large enough to explain the failure, for the design of the next experiment that uses ratings.
