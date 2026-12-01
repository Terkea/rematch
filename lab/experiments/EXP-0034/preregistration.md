# EXP-0034: the false-alarm rate of the three underived bench tolerances

- Status: pre-registered
- Issue: issue to be filed, from `.github/settings/roadmap-issues.json` ("EXP-0034: the false-alarm rate of the waived bench tolerances and the arena's verdicts")
- Author: the maintainer, with Claude (lane `exp/0034-gate-false-alarms`)
- Kind: measurement (three rules: the smoke suite's comparisons of `top1_precision`, `plan_hit_rate` and `top2_agreement` in `bench::results::named_regressions`; no algorithm version is compared)
- Follows: none. It answers the waivers ADR 0121 left on four gate parts until this experiment decides.
- Registered: the first commit that adds this file (`git log --diff-filter=A -- preregistration.md`).

## 0. Value case

- Decision it informs: three of the four gate parts waived until EXP-0034 (`docs/ci/gates.json`): the `bench` parts `top1_precision`, `plan_hit_rate` and `top2_agreement`, whose tolerances `bench/baseline.json` calls "not derived". While a part is waived, its regression on a pull request that touches the pipeline only warns (`bench.yml`, `--waive`). Each part is decided on its own. The fourth part, the arena's verdicts in `lab`, is scoped out to its own experiment, for the reasons under "Cheaper alternative?" below.
- If the result is ship for a part, we will write its calibrated tolerance to `bench/baseline.json`, mark the part `proven` in `docs/ci/gates.json` with `lab/experiments/EXP-0034/math.md#Result 6` and its worst false-alarm rate, conditional on the registered churn model, and let the waiver lapse, so a regression of that metric fails `bench` again. Ship can tighten a tolerance, up to the registered rate for that part: the critic's computation at churn 0.10 (`review.md`) has two parts shipping tighter, `top1_precision` from 0.2 to about 0.126 and `top2_agreement` from 0.25 to about 0.057, and the union bound on the three parts tripping goes from about 0.216 at the installed tolerances to about 0.436, roughly double. If it is drop, we will take the part out of the bench's `GATED` list, its comparison out of `named_regressions` and its entry out of `docs/ci/gates.json`, and the metric stays in the scorecard, reported and not gated.
- Expected cost: no engine, no database, no AI tokens. An exact enumeration in rational arithmetic in the lab container, seconds of one CPU; about an hour of maintainer time to review.
- Value score: impact 2 × uncertainty 2 ÷ cost 1 = 4
- Why: impact 2, because these are three of the seven gated parts of `bench`, run on every pull request that touches the pipeline. Uncertainty 2, because when this was registered nobody had computed the false-alarm rate of these rules at the installed baseline, and the author had not seen it. The critic has since computed the outcome under the model (section 6), so what remains uncertain is the model.
- Cheaper alternative? This is the cheap design for the three bench parts: the null law of each rule is a finite convolution, so nothing is simulated and there is no power to buy. Three alternatives were weighed. Dropping the three parts without computing would throw away a tripwire that may be sound. A smoke run (its 1,280 games) would fix the baseline's split of states over flaws, but CI never sees the split and the next re-baseline would need another run; the worst split is taken instead and the best reported. A sign-flip test on per-player states would hold its level for any churn, but it is a different rule and needs per-player states in `bench/baseline.json`, a schema change.
- The arena's verdicts are not decided here, because they need a different method at a higher cost. The arena's gate is a disjunction over every live experiment in the scope and each of its primary and guarded metrics, each with its own registered rule: on a pull request, EXP-0002 (a MOVER interval of the change in the worst of its Bonferroni coverage intervals, unpaired, from coverages only, since its `results.json` keeps no per-player flags) and EXP-0015 (three paired Newcombe intervals at a Bonferroni level, and an absolute floor on detection that is not a comparison at all); at release, five more. None of these has an exact null law under churn: each needs a model of its own data and a seeded simulation, and the family's rate needs their joint law. Feasibility: the per-pull-request pair could be simulated from their committed records in CPU minutes, but the design is one model a rule and one critic's read of each, about a day of maintainer time, which this experiment's value does not cover. It goes to its own experiment, EXP-0037 (EXP-0035 and EXP-0036 are taken by ADR 0119 and the site). Before this experiment's `decision.md` is committed, the arena part's `until` in `docs/ci/gates.json` moves from EXP-0034 to EXP-0037, with a line in ADR 0121's G6 list, or `gate-liveness` reports the waiver expired. That is a coordinator's change, outside this experiment. A finding made while scoping, reported to the coordinator and not changed here: `lab.yml` does not apply the arena's waiver. Its arena step fails the job on any clear regression (`rematch_lab.arena` exits 1 on a worse verdict) whatever `docs/ci/gates.json` says, unlike `bench.yml`, which passes its live waivers to `--waive`.
- Kill rule: if the three bench parts leave the gate, or move to the arena, before the run, the experiment is closed unrun with that reason.
- Compute budget: 72 `laws` (exact convolutions over a split's units); cap 150%

## 1. Question

The smoke suite has 15 flawed players, three for each of five flaws, and one clean control. CI fails a pull request when a gated metric falls below the baseline's by more than its tolerance in `bench/baseline.json`:

- `plan_hit_rate`, the share of flawed players whose top weakness's drills train their flaw: 9 of 15 at the baseline, tolerance 0.2, so the rule fails 5 hits or fewer (`math.md`, Result 7);
- `top1_precision`, the share of players with a ranked weakness whose top weakness is their flaw: 9 of 14 at the baseline (the clean control has none), tolerance 0.2;
- `top2_agreement`, the mean over the 16 players of the overlap of the top two with and without a tenth of the games: 14 players overlap fully, one by a half and one by a third at the baseline, tolerance 0.25.

Nobody derived these tolerances, so nobody knows how often an algorithm change that does not make these metrics worse on average still fails the comparison. So, for each part: at the installed baseline, what is the smallest fall at which the rule can fail so that such a change fails it at most 20% of the time, whatever the baseline's split of states over the flaws, whether a change moves players one by one or a flaw's players together? And is that fall no larger than the one the installed tolerance fails?

A chess example: a change to the hang detector's prior that moves which of the three `bench-hang` players has hanging pieces as their top weakness, without making the ranking better or worse on average, should stop the pull request at most one time in five.

## 2. Hypotheses

- H0, for each part: some threshold no larger than the installed one keeps the null false-alarm rate at or under 20% at the worst split under both registered models, so a calibrated tolerance at least as tight as the installed one exists.
- H1, for each part: every threshold up to the installed one trips more than 20% of null comparisons at the worst split under one of the models.

The answer is exact, so these are statements about computed numbers, not tests. What could make it wrong is the model, not chance. The rivals, each reported beside the primary or named:

- the split of the baseline's states over flaws, which CI does not store: the primary takes the worst split; the best split's rate is reported;
- the dependence: the primary takes the worse of two registered units, the player and the flaw (`math.md`, Result 3: for plan hits these are EXP-0033's pair of models, with the flaw unit at least as dispersed); a dependence between flaws is in neither;
- the churn: EXP-0001 assumed 0.10 and never measured it; 0.05 and 0.20 are reported (0.20 has no null for `top2_agreement`: no redraw rate keeps its expectation, `math.md`, Result 2);
- the redraw draws only states the baseline has, so for `top2_agreement` an overlap of 0 is outside the model and the rate is understated; an exploratory variant that can draw 0 is reported (section 4);
- the clean control is held unflagged for `top1_precision`, since flagging it fails the exact `clean_false_alarms` part anyway;
- floating point at the lattice edges: `math.md`, Result 1 shows the Rust comparison equals the exact rule for every state.

## 3. Algorithm versions compared

| Role | algorithm_id | What differs |
|---|---|---|
| Measured | none | – |

The rules measured are the CI comparisons in `bench::results::named_regressions` (`backend/crates/bench/src/results.rs`, `fell`), on the smoke suite as `bench::suite` defines it. They are not part of the algorithm manifest. `analysis.py` restates them (`metric`, `fails`), and `math_check.py` holds that statement to the Rust source and to IEEE doubles. `results.json` records the build the run was made with, for the record only: no algorithm step is called.

## 4. Primary metric and ground truth

- Primary metric (exactly one, computed for each part): $t^\*$, the smallest fall in the part's lattice at which the null false-alarm rate is at most 20% at the worst split under both registered units (player and flaw), at churn 0.10; with its tolerance and that false-alarm rate (`math.md`, (E6)).
- Ground truth: none is sampled. The law of each rule under the registered model is computed exactly (`math.md`, Results 4 and 8).
- Secondary metrics, all exploratory (reported whatever they show, deciding nothing):
  - for each part, the worst false-alarm rate of the installed tolerance, overall and for each unit: the false-alarm rate of the rule as CI runs it today;
  - for each part and unit, the worst and best split's rate at every fall up to one half, and the $t^\*$ that unit alone would give;
  - churn 0.05 and 0.20, the $t^\*$ each would give, or that it has no null;
  - the union bound on the chance that at least one of the three parts trips on a null change, at the installed tolerances and at the decided ones;
  - `top2_agreement` with an overlap of 0: a redrawn unit takes 0 with probability one sixteenth, taken from the full overlap, and the half and third overlaps give way so that the expected mean stays the baseline's, at the registered redraw rate (`math.md`, Result 9). Its $t^\*$, tolerance and rate, and the installed tolerance's rate, are reported. The variant changes two things at once: it adds overlap 0, and at the registered redraw rate of four fifths it lowers the churn, since a unit at full overlap leaves it with probability about 0.064, not 0.10 (keeping 0.10 would need a redraw rate above one). So its rate can come out below the registered one. It checks the direction of the effect of overlap 0 under a lower churn; it does not measure how much the registered model understates the rate.
- Not measured: detection, the chance a gate catches a real fall. These tolerances are tripwires for gross failures; what each catches is a question for whoever proposes tightening one further.

## 5. The minimum effect that matters

- Minimum effect: one lattice step of each metric: a fifteenth of `plan_hit_rate`, the gap between neighbouring precisions of at most 15 players, a ninety-sixth of `top2_agreement`. The tolerance cannot be set more finely than that, and $t^\*$ is exact.
- Why this size: the rule compares counts. The size a gate is for is the fall it was installed to catch; the decision compares with that (section 9).

## 6. Power analysis

- Method: none needed. The decision is a deterministic function of the registered constants, with no sampling or Monte Carlo error (`math.md`, Result 8).
- Inputs: the baseline's states, the suite's shape, the churn, the units and the rate, all in section 7.
- Result: one run of `analysis.py`.
- Sensitivity: the churn and the unit, reported as secondaries (section 4).

Disclosure: what the author ran before this registration, all in the lab image, none of which shows a false-alarm rate, a threshold or an outcome.

1. A script that imported `analysis.py` and printed, for each part and churn, whether a redraw rate exists and the number of splits over both units, and their total: 7, 12 and 5 splits at each feasible churn, no null for `top2_agreement` at 0.20, 67 in all. That total is the compute budget. Before it, `BUDGET` held a placeholder, the only constant changed after any run.
2. `analysis.py --out`, at its first registered version, into a temporary directory inside the container, printing only its exit status, the `compute` record and the top-level keys of `results.json`: exit 0, 67 laws of 67. The results were not read, and the directory went with the container.
3. `math_check.py`, whose checks print no trip rate. Its `R8` check computes every law at churn 0.10 to compare the two implementations, and prints only PASS or FAIL.

After registration, the critic's review (`review.md`, part one) computed every part's outcome at churn 0.10 with its own code and recorded it: all three ship, with the tolerances quoted in section 0. So the edits made in answer to that review (listed there) were made with the answer in the record. None of them changes a registered constant, the primary or the line between ship and drop. Two touched `analysis.py`: a tie branch, described below, and the exploratory zero-overlap variant, which decides nothing and raised the budget from 67 to 72 laws (its 5 splits). Before committing them, the author ran `math_check.py` again (no rate printed) and `analysis.py` once more into a temporary directory inside the container, printing only its exit status and `compute` record (exit 0, 72 laws of 72); its results were not read.

The tie branch made `decide` keep the installed tolerance when $t^\*$ equals $t^\text{inst}$, though the registration said to write $\tau(t^\*)$. The critic had already computed that the case occurs only for `plan_hit_rate`, where $\tau(t^\*)$ is 0.233, so the branch was added after that case was known. The critic's second round rejected it as tuned to the answer. It is removed, and `decide` writes $\tau(t^\*)$ whenever it ships, as first registered.

No constant changed after the runs above except the budget. The churn 0.10 and the rate 0.20 are EXP-0001's and EXP-0033's; the worst split and the worse of the two units follow EXP-0033's review; the line between ship and drop, the installed tolerance, was in `bench/baseline.json` before this branch.

## 7. Design

- Unit of analysis: the player (a part's state is per player), in five flaws of three; the clean control is a unit of `top2_agreement` and is held fixed for `top1_precision`.
- Pairing and blocking: the null applies one change to the baseline's own states, which is how CI compares a run with the stored baseline.
- The baseline's states, derived from `bench/baseline.json` (`math_check.py` `R0`): for `plan_hit_rate`, 9 hits and 6 misses; for `top1_precision`, 9 players with their flaw first (`recall_at_1`), 5 with another weakness first and 1 with none ranked, since 9 of 14 is the precision and the clean control ranks nothing; for `top2_agreement`, 14 players at 1, one at a half and one at a third, the only overlaps of top-two sets whose mean over 16 players is the baseline's.
- The registered null (a redraw, `math.md`, (M2)): each unit is redrawn independently with probability $\rho$; a redrawn unit's players take one common state drawn from the baseline's own distribution of states. $\rho$ is set so that a unit in the best state leaves it with probability 0.10, EXP-0001's churn, which keeps the expected count of every state (`math.md`, Result 2). The unit is the player or the flaw (a flaw's three players together); the primary takes the worse of the two at every threshold. For two states this is EXP-0001's model at the player unit, and at the flaw unit at least as dispersed as EXP-0033's flaw flips (`math.md`, Result 3).
- Why both units, and not one: EXP-0033's evidence (its `math_check.py` `E1`, EXP-0001's arena records) is that the one estimate change on record moved coverage flags clustered by flaw, though not whole flaws. A flaw's three players share one detector, one prior and one target key. The evidence cannot settle the form of the dependence, so the conservative choice is registered, as EXP-0033's critic asked: the worse of the two. The worse of the two is not proven to bound a model in between.
- Seeds: `analysis.py` draws nothing. `math_check.py` draws only from `seed("EXP-0034", "math_check/simulation")`.
- Development and confirmatory data: none; the computation is exact.
- Held fixed: the baseline's metrics and tolerances (`bench/baseline.json`); the suite's shape (`bench::suite`); the rules' text in `results.rs`; the number of players on both sides. `math_check.py` fails if the first three change.
- Data: no file is read (`inputs.sha256` lists none).
- Leakage controls: not applicable; nothing is predicted.
- Reuse: EXP-0001's churn and rate and EXP-0033's method and dependence evidence, by reference; their numbers are not inputs.

## 8. Analysis plan

- Model or test: for each part, the exact law of the state counts after the change, a convolution of the units' laws in `fractions.Fraction`, for every split of the baseline's states over the units (`math.md`, (E1) to (E5)). The false-alarm rate at each threshold is the law's mass on the falls at or above it, and the primary takes the larger of the two units' worst rates.
- Effect size: $t^\*$, its tolerance and its false-alarm rate, for each part. No intervals: there is no sampling error.
- Multiple comparisons: none in the decision; each part has one quantity and its own outcome. The union bound across the three parts is reported (section 4) and named among the trade-offs (section 9).
- Diagnostics: `math_check.py` passes, with its mutants killed; it compares the law with a seeded simulation of each part under both units, and with its own implementation, fraction for fraction.
- Exclusions and missing data: none.

## 9. Decision rule

The template's interval rules do not apply: the primary is exact. The rule is `decide` in `analysis.py`, applied to each part on its own:

- Ship: the installed tolerance already holds the registered rate, that is, its worst null false-alarm rate is at most 0.20. Since the worst rate is non-increasing in the fall (`math.md`, Result 6), this is exactly $t^\*$ at most $t^\text{inst}$ (`math.md`, Result 7), the form `decide` computes. No number in this line is free: the rate is EXP-0001's and the tolerance is the one CI runs today. The tolerance for $t^\*$ (`math.md`, section 1) goes into `bench/baseline.json`: a tighter gate when $t^\*$ is below $t^\text{inst}$, the same pass set when they are equal. `docs/ci/gates.json` marks the part `proven`, with `lab/experiments/EXP-0034/math.md#Result 6` and the worst false-alarm rate at $t^\*$, rounded to three decimals, and its text says the rate is proven under the redraw model at churn 0.10, player or flaw units, which no experiment has measured. The waiver lapses.
- Drop: anything else, that is, no threshold as tight as the installed one holds the registered rate. The part leaves the bench's `GATED` list, `named_regressions` and `docs/ci/gates.json`; the metric stays in the scorecard, reported, and no longer gated in CI.
- Why the installed tolerance is the line: the rule asks whether the gate CI runs today holds the registered rate, which needs no further choice. Read the other way, the installed tolerance is the only statement, made before this experiment, of how large a fall each gate is there to catch. A gate that can hold the rate only by tolerating a larger fall than that does not do the job it was installed for, and installing it anyway would be a new policy chosen after seeing the answer, the branch EXP-0033's review rejected. If the owner wants a looser tripwire for a dropped part, it goes in its own ADR.
- There is no "need more data": nothing is sampled. A run that fails `math_check.py` or its budget is a failed result, reported as one.

The trade-offs this rule accepts, recorded rather than deferred:

- Each guarantee rests on the redraw model at churn 0.10, with the player or the flaw as the unit. A change that moves several flaws together is in neither unit, and the worse of the two is not proven to bound a model in between.
- When $t^\*$ equals $t^\text{inst}$, the written figure can read looser than the installed one with the same pass set: for `plan_hit_rate`, the critic computed about 0.233 against 0.2.
- `top1_precision`'s outcome is the one that depends on the churn, which no experiment has measured. At the critic's count its installed rate is about 0.166 against the 0.20, so it drops at churn 0.20 (reported as a secondary), and a modest dependence between flaws would push it over too.
- Ship can tighten a gate to the edge of the rate. Under the critic's count it tightens two (section 0), and the union bound on the three parts about doubles, before `recall_at_2` is added. The alternative, prove and keep, would mark a holding tolerance `proven` and never tighten it: the same parts ship and drop, with looser gates and a lower family rate. It was not registered because EXP-0001 and EXP-0033 install the calibrated tolerance, and changing that after the answer is known would be the post-hoc choice this rule exists to avoid. If the owner wants the looser gates, they go in their own ADR.
- The worst split is conservative, so the installed baseline's real rate may be well under the bound.
- Each part is held to 20% on its own. A null change to the pipeline can trip any of the bench's gated parts, so the chance that `bench` fails it is larger than each part's; the union bound is reported and is not held to any rate here.
- `plan_hit_rate` and `top1_precision` share the "flaw ranked first" state, so their trips are correlated; the model treats each part on its own.
- For `top2_agreement` the redraw draws only the overlaps the baseline has, so a change that gives some player no overlap at all is outside the model, and its rate is understated. The zero-overlap variant (section 4) also lowers the churn, to about 0.064, so it checks the direction of the effect, not the size of the understatement, and decides nothing.
- What a shipped gate catches is not measured (section 4).
- A re-baseline changes the states and needs its own computation.

### Stopping rules

- Early stopping: none. One exact computation, with nothing to stop.
- Futility: none, for the same reason.
- Budget: the run aborts at the cap of section 0; an aborted run is a failed result, reported as one.

## 10. Analysis code

- Entry point: `lab/experiments/EXP-0034/analysis.py` (`python analysis.py --out DIR` writes `DIR/results.json`, with the `algorithm_id` of the build, and `DIR/figures/`)
- Analysis code sha256: `33f543c41e4bd13b5c8830e556a02a51c2fd5e83412d1d3eef6a444360de16a2`

## 11. Deviations

None.
