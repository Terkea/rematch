---
id: EXP-0033
title: How wide must the bench's coverage tolerance be at the baseline it compares with?
status: decided
algorithm: algo-6.0.0+f40a2b27677a
issue: 204
updated: 2026-12-01
live: false
retired: the rule it calibrated left CI with the decision, and the computation calls no algorithm step, so a new version cannot change its answer; a measured unit of dependence or churn (#123) would reopen it
run_cpu_hours: 0.005
run_minutes: 1
---

- Drop: no tolerance tighter than the scorecard's band holds a 20% false-alarm rate under the registered model ($k^\*$ 12, tolerance 0.208, rate 0.063), so the smoke suite's paired coverage comparison leaves the `bench` gate. Nothing in CI fails a pull request on coverage any more, and no date is set for that to change.
- Drop is not "coverage is fine". It gives up a tripwire that would have failed any run at coverage 0.583 or below.
- It rests on one model. EXP-0001's own model, players moving one by one, would have shipped 0.142; flaws moving together give the drop, at every churn tried.
- What it cost: an exact computation, 2,782 convolutions in rational arithmetic, seconds of one CPU; no engine and no AI tokens.
- Next: the churn measurement (#123) should record which players' coverage moves together, the one thing that could reopen it.
