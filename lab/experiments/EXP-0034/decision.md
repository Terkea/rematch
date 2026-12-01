# EXP-0034: decision

- Decision (section 9): **ship, for all three parts.** For each one the installed tolerance already holds the registered rate, so `decide` writes the smallest tolerance whose worst-split false-alarm rate is at most 0.20 under the registered model. `bench/baseline.json` now holds `top1_precision` 0.126, `plan_hit_rate` 0.233 and `top2_agreement` 0.057. Each part is `proven` in `docs/ci/gates.json` with `math.md#Result 6` and its rate, and its waiver is gone, in the same pull request as this record. So a fall past these tolerances fails `bench` again.
- **Shipping is not free.** Two gates get tighter. `top1_precision` goes from 0.2 to 0.126: it used to fail at a precision of 3/7 or lower, and now fails at 1/2 or lower. `top2_agreement` goes from 0.25 to 0.057: it used to fail at a mean overlap of about 0.667 or lower, and now at about 0.865 or lower. Under the model, agreement's gate used to trip on 0.006 of neutral changes and now trips on up to 0.194. The union bound on the three parts tripping goes from 0.216 to 0.436, before `recall_at_2`'s 0.116 is added. So `bench` will fail more neutral pipeline changes than it did, and each such failure costs a re-baseline. That is the cost of the registered rule, which installs the calibrated tolerance as EXP-0001 did. Prove-and-keep would have shipped the same three parts with the looser installed gates.
- **Precision ships at the line.** Its rate at its new tolerance is 0.198, against 0.20. It rests on the unmeasured churn of 0.10 and on no dependence between flaws. At churn 0.20 it would drop: its smallest threshold that holds the rate would be 19/84, above the installed 18/84. Of the three parts, it is the one most likely to fail neutral changes and the one a measured churn could overturn.
- **Agreement's rate is understated.** The registered model draws only the overlaps the baseline has: 1, a half and a third. The exploratory variant also allows an overlap of 0, at a lower churn (about 0.064). Under it, the shipped threshold of 1/16 trips 0.248 of neutral changes at the worst split under the flaw unit (0.148 under the player unit). That is above 0.20. The variant decides nothing, as registered, and the ship stands. But agreement's proven 0.194 holds only under a model that cannot produce overlap 0. Widening that model is item 2 below.
- **`proven` is conditional.** Each rate is proven under the redraw model at churn 0.10, with the player or the flaw as the unit, at the worst split of the baseline's states. No experiment has measured the churn. Dependence between flaws, a model between the two units and, for agreement, an overlap of 0 are all outside the model. The `docs/ci/gates.json` entries say so.
- **Plan's 0.233 is not a loosened gate.** At this baseline it has the same pass set as the 0.2 it replaces: both fail at 5 hits of 15 or fewer. Its rate, 0.044, is the same either way.
- **What is not measured.** Detection, meaning what each tightened gate catches, was not measured (pre-registration, section 4). A re-baseline changes the baseline's states and needs its own computation.
- **The arena.** EXP-0034 did not decide the arena's verdicts (section 0). They were listed as waived until EXP-0034, but `lab.yml` never applied that waiver: a worse verdict fails `lab` (`review.md`, part one). The owner chose to keep the arena blocking. So in this pull request `docs/ci/gates.json` lists it as `blocking`, not waived: it blocks, its false-alarm rate as a CI gate is not proven, and EXP-0037 will measure it (ADR 0121, G6, 2026-12-01). CI's behaviour does not change. `gate-liveness` checks only that the entry names an experiment and that the experiment has no `decision.md`; until EXP-0037 is registered, it names a number with no folder.
- Algorithm: none is called. `results.json` records the build the run used, `algo-6.0.0+f40a2b27677a`, for the record only. Results: one run of the frozen `analysis.py` at the freeze tag (`478a5a8d`). The critic's rerun gave a byte-identical `results.json`, and an independent computation agreed (`review.md`, part two).
- Compute: 72 `laws` of a budget of 72 (cap 150%). One run takes seconds of one CPU. No engine, no database and no AI tokens.

## The primary

| Part | Installed tolerance (fails a fall of at least) | Its worst rate | $t^\*$ | Written tolerance | Worst rate at $t^\*$ | Rate one step below $t^\*$ | Outcome |
|---|---|---|---|---|---|---|---|
| `plan_hit_rate` | 0.2 (4/15) | 0.044 | 4/15 | 0.233 | 0.044 | 0.203 | ship |
| `top1_precision` | 0.2 (3/14) | 0.166 | 1/7 | 0.126 | 0.198 | 0.231 | ship |
| `top2_agreement` | 0.25 (25/96) | 0.006 | 1/16 | 0.057 | 0.194 | 0.315 | ship |

The flaw unit gives the worst rate at every $t^\*$. The player unit alone gives 0.004, 0.078 and 0.121 there.

## Deviations

None. After the freeze, `math_check.py` gained its `numbers` checks. Its check that `bench/baseline.json` holds the registered tolerances now also accepts the tolerance `results.json` decided for a part that ships. Every other held-fixed item is still checked.

## Next

1. EXP-0024 (#123), the churn between versions: when it runs, have it record how the three parts' per-player states move, by flaw. Precision's `proven` rate turns on the churn, and the bound of `math.md#Result 6` holds only under the registered churn model. EXP-0024 must be re-sized before it is registered, as #123 says.
2. Issue: "Widen top2_agreement's null model to admit an overlap of 0": a redraw that can give a player no overlap at the registered churn of 0.10. Under the exploratory variant, the shipped tolerance already trips 0.248, so the result may be a looser tolerance or a drop.
3. Issue: "The false-alarm rate of the arena's verdicts as a CI gate": the experiment the arena's `blocking` entry now names, to be registered with its own simulation of each live rule (pre-registration, section 0).
