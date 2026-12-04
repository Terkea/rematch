# EXP-0040: review

## Part one: the pre-registration, before the run

A fresh critic (an agent with no part in the design) read every file in `lab/experiments/EXP-0040/` as committed in `08be4f23`: `preregistration.md`, `math.md`, `analysis.py`, `power.py`, `power.json`, `math_check.py`, `math_check.mutants.json` and `inputs.sha256`. It also read:
- step 3 of `lab/experiments/README.md`, and its rule on scratch seeds;
- `model_baseline`, `estimate_weakness_against_model`, `estimate_with_prior`, `benchmark` and `rank_weaknesses` in `profile-core/src/stats/priority.rs`;
- `n0` and `min_evidence` in `profile-core/src/constants.rs`;
- `model_baselines`, `with_model_baselines` and `compute_estimates` in `profile/src/estimates.rs`;
- `PlayerFacts`, `profile_player`, `rank_player` and the facts loader in `bench/src/lab.rs`;
- `claimable_weakness` and `ranked_weakness` in `profile/src/coaching/mapping.rs`;
- every other use of `with_model_baselines`, `estimate_weakness_against_model` and `.model_baseline` in `backend/crates`: the timeline in `build_profile.rs`, the strengths filter in `coaching/builder.rs` and `bench/src/lab_rules.rs`;
- `rematch_lab.experiments.seed`, and EXP-0039's `analysis.py` (`CLEAN_PER_CELL`, `CHUNK`) and `feasibility.out`.

This was on 2026-12-04, before any registered run. The second round read `git diff 08be4f23..a9d5e154` the same day. This part was written later on 2026-12-04, after the registered run's commit (`3eb6b05c`) and the decision's (`16b26491`) existed. The critic did not open that run's `results.json`, `run.out`, `decision.md` or any other output, and nothing here draws on them.

What it checked and found right:

- **The diagnosis, against the code.** `min_evidence(W5)` is 15 and `n0(W5)` is 30 (`constants.rs`). `claimable_weakness` needs `min_evidence_met`, so a clean player at 30 games can be flagged on W5 only with at least 15 chances. Today W5 is estimated by `estimate_weakness_against_model`, which passes `Some((0.5, 2.0))`, the flat prior. The baseline is `0.15 / e`, which the generator fixes at 0.15 with `e = 1`. The smallest excess, $(5/18 - 3/20) \times 16/30 = 46/675 = 0.0681$ at $K_r = 4$, $N_r = 16$, is right.
- **Result 2, against the code.** `compute_estimates` (`estimates.rs`) takes a key's row from `reference` when one is there. `modelled` is then `None`, and it calls `estimate_weakness`, which is `estimate_with_prior(i, None, current())`. The product candidate calls the same function on the same `EstimateInput`, with the row in `reference` replaced by the same row in `model_reference`. The median, the quartiles behind the percentile, the confidence and the excess all come from that one row in both paths. `claimable_weakness`, `ranked_weakness`, `rank_weaknesses` and `rank_player` never read `model_baseline`. Outside the lab, only the strengths filter in `coaching/builder.rs` reads the mark, and a shipped change keeps it. The timeline merges the row through `with_model_baselines`, but the lab run does not read the timeline. `Identity` stops the run if any other key, or W5's data, benchmark, evidence or reason, differs between the arms, and it checks both posteriors' shapes. The emulation is exact, as Result 2 says.
- **`math_check.py`.** Run in `rematch-lab:cl` (`--memory=3g`, `--cpus=1`, no network) on `08be4f23`: 0 failures, including `R1`'s 5,400-estimate transcription check. Run again on `a9d5e154`: 0 failures.
- **The 30-game share's 1.32 ratio.** It comes from EXP-0039's measured W5 count, a different experiment's data, not from anything this run decides on. Using the largest of the measured ratios makes the clean arm larger, so it is conservative.
- **The clean power's change from 0.80 to 0.90 (disclosure 3).** It was made after `power.py` runs that call no algorithm, and it only enlarges the design. It is not a forking path on the data.
- **Seeds.** `seed` hashes `"{namespace}/{name}"`. A feasibility run draws `EXP-0040/scratch/players/…`, which no registered name collides with. `math_check.py` draws its synthetic facts in the scratch namespace, and it draws only `math_check/simulation` in `EXP-0040`. `power.py` draws only `power/…` there. I found nothing that had drawn an arm's registered name.

Not checked by this critic: section 10's hash against the frozen file, the mutants, and the feasibility run (`2be95b4b`, after the second round).

### 1. The guard was the weaker arm, but kept power 0.80 (blocking)

**Where.** Section 6, "The guard's size"; `math.md` Result 5(d); `GUARD_SIZES` and `GUARD_POWER` in `power.py`.

**What I saw.** The registration says the outcome turns on the guard, yet only the clean arm's power was raised to 0.90. At 256 a cell (1,536 players) the guard passed 0.869 of the time at the modelled loss, 0.081, and about 0.36 at 0.091. By a normal approximation (variance about $\pi_{01} - \Delta^2$), 6,144 players would pass about 1.0 at 0.081 and 0.83 at 0.091, for about a third more builds.

**Why it mattered.** With the clean arm near certain to pass, the guard's sampling noise, not the candidate's true loss, would largely decide whether W5 changes for every player.

**What was done** (`a9d5e154`). The guard gets power 0.90 at a loss of 0.086, 0.005 above the model's, on a longer list of sizes: 640 a cell, 3,840 players. It passes 0.995 at 0.081, 0.911 at 0.086 and 0.617 at 0.091. A margin-sized loss passes at most 0.0575, and the rule's total error falls to about 0.081. The budget is 64,512 calls of each kind.

**Second round.** My normal approximation at 3,840 players gives 0.996, 0.926 and 0.615 at 0.081, 0.086 and 0.091, in line with `power.json`, and about 0.91 at 0.091 for 1,536 a cell. The 0.005 is a judgment ("halfway to +0.01"), not a derived bound. The 0.091 I had used was the registration's own "+0.01" scenario, not an upper bound I computed. So 0.086 is defensible, and 1,536 a cell is not required. The two `power.py` runs that chose 384, then 640, a cell called no algorithm and are disclosed.

### 2. The guard's modelled loss is a lower bound (not blocking)

**Where.** `math.md` Results 3 and 7; section 0's predicted outcome.

**What I saw.** The planning model counts a W5 flag, while the guard reads recall at 2. The candidate only lowers W5's posterior, and so its priority, while every other key is unchanged. So W5 can drop to third under the candidate, but not rise. The top-two loss is at least the flag loss, and the predictions at 0.081 were optimistic. The margin (0.10) and the flaw (0.06) are inherited from EXP-0039. But disclosure 2 shows the author had seen that flaws of 0.02 to 0.05 lose 0.10 to 0.11 before fixing 0.06.

**Why it mattered.** The prediction leaned towards "ship", and a reader would not see that smaller real flaws fail the margin.

**What was done** (`a9d5e154`). Result 3, Result 7 and section 0 say the loss is a lower bound, and Result 7 treats the rows at 0.091 as as likely a guide. Section 9 now states, as a trade-off, that flaws of 0.02 to 0.05 lose 0.10 to 0.11 on the model. It also says the author saw those figures before keeping 0.06. In the second round I asked for the gap to be measured. `9b77120e` adds `w5_flagged`, an exploratory paired table of W5 anywhere in the list at 30 and 80 games, which `decide` never reads. Its arms are passed in the order `paired` expects.

### 3. The 30-game guard would be marked informative (not blocking)

**Where.** `summarise` in `analysis.py` (the `informative` mark); section 4.

**What I saw.** The mark was true when the reference recall was above the margin, 0.10. The model's 30-game reference recall is 0.117, so the test would be marked informative, although Result 5(c) says it cannot fail usefully.

**Why it mattered.** The record would call evidence informative that the registration itself says is not.

**What was done** (`a9d5e154`). The mark needs a reference recall above twice the margin, 0.20. Section 4 says the model's 0.117 gives false, and the decision reports the test as uninformative.

### 4. The 1.32 calibration rested on one sample (not blocking)

**Where.** Section 6, "Inputs"; `math.md` Result 3.

**What I saw.** The ratio is EXP-0039's 52 of 1,536 against the model's 0.0256, $z \approx 2$. EXP-0038's 16 of 774 gives 0.81, and the two pooled give about 1.15.

**Why it mattered.** The text read as if the model under-predicts by a quarter. The data are as consistent with noise in one sample.

**What was done** (`a9d5e154`). Section 6, section 2 and Result 3 give EXP-0038's ratio, the pooled 1.1499 (a planning share of 0.0139) and EXP-0039's $z = 2.05$. They say the largest ratio is used because it is conservative for the clean arm. `power.py` prints all three.

### 5. Memory was estimated, not measured (not blocking)

**Where.** `arm_rows` in `analysis.py`; section 0, "Expected cost" and the kill rule.

**What I saw.** `arm_rows` built all of a cell's facts at once, 2,048 players. EXP-0039 held 256, and peaked at 568 MB in its run (845 MB in its feasibility run). "Under 1 GB" had no support, and the host is short of memory. The kill rule had no cost trigger.

**Why it mattered.** A run that runs out of memory is a failed result.

**What was done** (`a9d5e154`). The facts are built one `CHUNK` (100 players) at a time. Section 0 says memory is not yet measured. If the feasibility run peaks above 2 GB or takes more than an hour of one core, the design is re-scoped before the freeze instead of being run as registered. The smoke run was repeated after the change and disclosed.

### 6. "The registered namespace was drawn by nothing" (wording)

**Where.** Section 6, disclosure 5; section 7, "Seeds".

**What I saw.** `power.py` and `math_check.py` draw `power/…` and `math_check/simulation` in the namespace `EXP-0040`. No arm name was drawn, but the sentence as written was false.

**What was done** (`a9d5e154`). Both places now say that no arm's name in `EXP-0040` was drawn before the freeze, and that only `power.py` and `math_check.py` draw there, under their own names.

### Verdict

First round, on `08be4f23`: accept with changes (finding 1 blocking). Second round, on `a9d5e154`: **accept for freeze**, with the exploratory W5-flags table that `9b77120e` added. `analysis.py` changed in answer, so the feasibility run must be on the new hash.

## Part two: the result
