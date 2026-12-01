---
id: EXP-0034
title: The false-alarm rate of the three underived bench tolerances
status: decided
algorithm: algo-6.0.0+f40a2b27677a
issue: 205
updated: 2026-12-01
live: false
retired: the rules it calibrated are now proven in CI, and the computation calls no algorithm step, so a new version cannot change its answer; a re-baseline, a measured churn (#123) or a model that admits an overlap of 0 would reopen it
run_cpu_hours: 0.001
run_minutes: 1
---

- Ship, all three parts: the bench gate's tolerances become `top1_precision` 0.126, `plan_hit_rate` 0.233 and `top2_agreement` 0.057, each proven to trip at most 20% of neutral changes under the registered churn model.
- Two gates tighten, from 0.2 and 0.25. The bound on the three parts tripping on a neutral change goes from 0.216 to 0.436, and each such failure costs a re-baseline.
- Precision ships at the line, 0.198, and would drop at churn 0.20. Agreement's rate is understated: with an overlap of 0 allowed, its new tolerance trips 0.248.
- Plan's 0.233 has the same pass set as the 0.2 it replaces.
- What it cost: an exact computation, 72 convolutions in rational arithmetic, seconds of one CPU; no engine and no AI tokens.
- Next: widen agreement's model to admit an overlap of 0, and measure the churn (#123).
