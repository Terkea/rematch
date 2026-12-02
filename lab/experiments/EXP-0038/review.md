# EXP-0038: review

## Part one: the pre-registration, before the run

A fresh critic (an agent with no part in the design) read every file in `lab/experiments/EXP-0038/` as committed in `1861edf2` and `0a6210f3`. It also read:
- issue #218, and EXP-0013's record;
- ADR 0106 (point 1, "registered … before anything runs"), and step 3 of `lab/experiments/README.md`;
- `algorithm/CHANGELOG.md`'s version policy;
- every use of `epl_per_event` in `backend/crates`, `estimate_with_prior` and `rank_weaknesses` in `profile-core/src/stats/priority.rs`, `bench::lab::rank_player`, and `claimable_weakness` and `ranked_weakness`;
- `rematch_lab.experiments.seed` and the arena's `seed_namespace`.

This was on 2026-12-02, before any registered run.

What it checked and found right:

- **The frozen code and its checks.** Section 10's hash matches `analysis.py` (`71409484…ac021f`). `math_check.py` in `rematch-lab:st`, under `--memory=1g --cpus=1`, passes with output byte-identical to `math_check.out`. Mutants: 5, 0 problems.
- **Result 1, against the code.** I read every use of `epl_per_event`:
  - in `estimate_with_prior` it enters only `excess = max(0, mean - median) * per_game * epl` (`priority.rs:328`), after `benchmark` checks it lies in `[0, MAX_EPL_PER_EVENT]`;
  - the prior uses `pooled_rate` and `n0`, the confidence and the percentile use the quartiles, and W5's flat prior `(0.5, 2.0)` does not read it;
  - `model_baseline` derives W5's median from `e`, but only in production (`profile/src/estimates.rs`). The lab path's facts carry `model_reference` with its median fixed, so scaling the row's `epl_per_event` there moves only the excess, as the proof says;
  - the other uses are storage (`peer_benchmark.rs`, `refdata`), aggregation and a test colour.

  `credible` is `excess >= RANK_MIN_EXCESS_PER_GAME` (line 360), and `priority = excess × train × confidence × (1 − fatigue)`. `rank_weaknesses` sorts by priority, then by key. So scaling by $c_f \in [0.2, 1]$ multiplies every priority by $c_f$. That keeps the row usable, the credit set equal to the product's at $f$, and the order. Ties need care: two priorities that are equal in the product at $f$ are computed through differently rounded factors in the lab, so in principle an exact cross-key tie could break differently by an ulp. Exact ties between positive priorities of different keys do not arise in practice, and the product's reproduction check before a ship (section 3) would catch one. The `Identity` check on every estimate makes the run stop if the code ever departs from this.
- **Result 2(a) and Result 3: the monotonicity, and no correction across the grid.** Result 2(a) is proved for the real ranking.
  - The reason, the interval-above-median condition and the claimable conditions do not depend on the floor.
  - $E \ge f' > f$, so credit at $f'$ implies credit at $f$.
  - `rank_player` stops only after keeping `LIMITS.weaknesses` $\ge 1$, so a non-empty list at $f'$ is non-empty at $f$.
  - `analysis.py` also checks this on every clean player, and the run stops on a violation.

  Result 3's containment argument is right: a wrong candidate implies a hold at the highest floor whose true share is above $t$, and that is one test at level 0.0178. So reading 17 floors needs no correction. R3's simulation shows the bound is nearly reached by a shape sitting just above the target, and that it breaks with uncoupled flags.
- **Result 6.** The candidate is a function of the clean arm alone. The arms' seed names are disjoint and players are independent. So the guard read at the chosen floor is a test at a fixed floor, and the intersection-union argument holds. The selection does not bias the guard.
- **G16 and G17.** Release scope: 5.035 + 0.214 = 5.249 CPU-hours, against a cap of 8. Per pull request: 0.485 today. The 379.2 MB figure is the feasibility run's, and the declared figure will be the registered run's. Memory is modest.
- **The version.** Major is right under `algorithm/CHANGELOG.md`: a ranking constant changes layer-3 output. `RANKING_VERSION`'s doc comment also says that a change to the rule is "a new name" (`rank-v1`). *Required:* section 9 says a ship renames the ranking version (for example `rank-v2`) as well.

### 1. The full pre-registration run: it breaches ADR 0106, and fresh seeds are cheap

**What exists.** I found no output of the feasibility run anywhere:
- no `results.json` or `figures/` in the worktree or its untracked or ignored files;
- none in any branch's history (`git log --all -- lab/experiments/EXP-0038` shows the two registration commits only);
- none in this session's scratchpad;
- no stopped container from `rematch-lab:st` (`docker ps -a`).

`feasibility.out` holds only the exit status, the compute record, the peak and the wall time. `analysis.py` prints nothing else. So no decision quantity was printed or written outside the discarded container. Exit 0 does carry information: the identity and the monotonicity held on every estimate. That is a diagnostic of the method, not of the outcome, and it is fair to know.

**Does it breach the principle?** Yes, in letter and in substance. ADR 0106 requires the experiment to be "registered … before anything runs". This run was the whole decision computation: all 17 floors, the selection and the guard, on the registered seeds. The outcome existed before registration, and that it went unread can only be taken on trust. EXP-0013 and EXP-0034 did the same, with disclosure, and I accepted it. That made it a practice it should not be, and the fault is partly mine. For a measurement with one interval the harm is small. For a rule that selects among 17 candidates, where the realised counts near the boundary decide which floor ships, it is not.

**What to do.** Destroying the outputs has already happened, and the disclosure is honest, but neither restores the order. A fresh draw does, and here it costs one constant and 13 minutes. `seed(exp_id, name)` hashes any string, and the arena records `seed_namespace` as a free string, so a namespace distinct from the feasibility run's is legitimate.

*Required:*
- the registered run draws both arms from a namespace the feasibility run never used (for example `SEED_NS = "EXP-0038/registered"`, with the guard's `seed(…)` calls under the same prefix);
- sections 6 and 7 name it, and section 10's hash is recomputed;
- section 6 keeps the disclosure, and adds that the first run's seeds are retired and why.

*Recommended,* outside this experiment: a line in `lab/experiments/README.md` saying a pre-registration feasibility run must use a scratch namespace and must never draw the registered seeds.

Fresh seeds do not remove what an author might have learnt about the distribution. But no constant changed after the run, as disclosed, and the grid and the rule are fixed. So the remaining risk is the specific realisation, and that is what fresh seeds remove.

### 3. The guard

- **Does it detect a real loss?** For W1, W9b and W5 (true excess 0.14 to 0.90, Result 5), no floor on the grid can hide the flaw, so those six tests mostly measure the side-effects of competing flags. The binding flaws are W4.missed and W7.traps (0.052 to 0.068). But at 30 games:
  - W7.traps has exactly 30 chances against its minimum of 40, so it can never rank (EXP-0013, Result 7);
  - W4.missed reaches its minimum about 5% of the time.

  So their 30-game tables are nearly all "found at neither", and those two tests pass whatever the floor does. The real protection for the small flaws is the two 80-game tests. *Required:* section 4 and section 9's trade-offs say this, and section 0 says the guard protects the small flaws at 80 games only. Ten tests guard less than ten things.
- **The sizes were set before the data.** 120 a type is the smallest multiple of 6 that passes 0.90 under the registered churn. The margin of 0.10 is EXP-0001's minimum effect. The level of 0.90 was chosen because Newcombe's paired interval at 80% passes the margin 0.084 to 0.145 of the time, above its nominal 0.10. That reasoning is sound and is reproduced by R7. Git cannot order the steps: `power.py`'s runs, the scratch simulation and the feasibility run all precede the one registration commit. But the disclosure says the level was set from the first `power.py` run, which calls no algorithm, before `analysis.py` ran. Nothing in the committed files contradicts that, and fresh seeds (above) make it moot for the outcome.
- **Testing only at the selected floor** does not bias the selection (Result 6, independent arms). It is conservative in one direction, as section 9 records: a failed candidate is not followed by a search upward.
- **A margin of 0.10 is absolute.** If W4.missed's recall at 80 games is about 0.3 at the reference, a loss of 0.09 is nearly a third of its detections and passes. *Required:* the decision must report each type's reference recall beside its difference, so that a pass is read against it. This is text.

### 4. Monotonicity: proved, and true for the real ranking

See above. Result 2(a) depends only on (M1) and (M2), both read from the code, and the run checks it on every clean player.

### 5. The usual

- **Leakage, pseudoreplication:** none. The player is the unit, floors are paired, and checkpoints are nested and never pooled.
- **p-hacking room:** the grid, its step, the guard's size, level and margin, and the tie-breaks are all fixed in section 9. There is one selection and one guard read. The only exposure is the pre-registration run (point 1).
- **A rule that cannot fail:** all four outcomes are reachable, and the power for each is stated.
- **The value case:** honest. "Keep" would contradict EXP-0013 on new seeds, and the record would say so.

### Verdict

**Accept with changes:**
1. fresh seeds for the registered run, with the hash recomputed and the disclosure kept;
2. the version: a major bump and a renamed ranking version;
3. the 30-game guard tests for W7.traps and W4.missed named as nearly vacuous;
4. reference recalls reported beside the guard's differences.

These go in one commit before the run, listed under this part. Only point 1 touches `analysis.py`.

### Edits made in answer, before any run

1. **Fresh seeds (concern 1).** `analysis.py` gains `SEED_NS = "EXP-0038/registered"`: the clean arm's generator and the guard's `seed(...)` calls draw from it, and `results.json` records it as `seed_namespace`. The seed names are unchanged. Nothing else in `analysis.py` changed for this, and section 10's hash is recomputed. Section 6 keeps the disclosure of the feasibility run and adds that its namespace, `EXP-0038`, is retired and why. Any further run of `analysis.py` before the freeze prints only its exit status, budget and memory, and draws from a scratch namespace. Section 7 names the registered namespace. `power.py` and `math_check.py` keep drawing from `EXP-0038`; they call no algorithm.
2. **The version.** Section 9's ship now renames `RANKING_VERSION` from `rank-v1` to `rank-v2` in the same commit as the floor, regenerates the manifest (`cli algo manifest --write`), takes the major bump of `algo::VERSION` with its changelog entry, and regenerates the replay goldens.
3. **The near-vacuous 30-game tests (concern 3).** Sections 0, 4 and 9 say that at 30 games W7.traps cannot rank and W4.missed seldom does, so those two tests pass whatever the floor does, and the small flaws are protected by their 80-game tests only. W1, W9b and W5 cost more than any floor on the grid. The decision rule is unchanged.
4. **Reference recalls (concern 3).** `analysis.py`'s `guard_at_floor` now reports each test's recall at the chosen floor and at the reference beside its interval. They were already reported at every floor. Section 4 says the decision reads a pass against the reference recall, because the margin is absolute. This is reporting only: `decide` is unchanged.

The freeze claims were regenerated for the edited sentences. `math_check.py` with its mutants, `node scripts/claims/check.mjs --prereg EXP-0038`, the full claims check and `experiments check` were rerun. `analysis.py` was not run.

### Second round: `49fc7e13`

Accepted for freeze. These checks all hold:

- **The only logic change is the seed namespace.** `git diff a094e65d 49fc7e13 -- analysis.py` shows only that change: `SEED_NS = "EXP-0038/registered"` for both arms, plus its record in `design`.
- **The reporting addition cannot touch `decide`.** It adds `recall` and `recall_reference` to `guard_at_floor`, read from `per_floor` after `decide` has returned. Their keys are the same `tables` names, and the comprehension is empty when there is no candidate.
- **Section 10's hash matches.** It is `ea7f3584…454f134`.
- **The checks pass.** `math_check.py` passes, identical to `math_check.out`. Mutants: 5, 0 problems.
- **No run since the review.** There is no `results.json` or `figures/` in the folder or in any branch's history.
- **The text changes are as required.** The ship text renames `rank-v1` to `rank-v2` under a major bump. The nearly vacuous 30-game guard tests are named in sections 0, 4 and 9.

## Part two: the result

The same critic read `results.json`, `figures/floor-grid.png` and `run.out`, as committed in `e1852029`, against the registration frozen at `exp-0038-freeze` (`5cc41484`).

What it checked and found right:

- **The frozen code.** Between the tag and the results commit, only `results.json`, `figures/` and `run.out` are added. `analysis.py`'s sha256 is still `ea7f3584…454f134`, the hash in section 10.
- **Reproduction.** I ran it once in `rematch-lab:cl` under `--memory=1g --cpus=1`. The image's cli reports `algo-7.1.0+655b988093e6`. The run exits 0, and its `results.json` is byte-identical to the committed one. The compute is 46,716 profile calls and 46,716 rank calls of a 46,716 budget each. The identity held on every estimate: no estimate fell within 1e-9 of a floor, and the largest relative error of the scaled excess was 3.0e-16. The monotonicity check did not stop the run.
- **The image is not a deviation.** `algo-7.1.0+655b988093e6` is exactly the reference registered in section 3. The feasibility run's `:st` (`algo-7.0.1`) was the off-version one, and it is retired with its seeds.
- **The clean arm, recomputed** with my own Clopper-Pearson code (binomial bisection, not scipy): 21 of 774 is 0.0271, interval [0.0169, 0.0412]. The counts fall monotonically along the grid, as Result 2(a) requires. 0.070 flags 36 players (upper end 0.0638), above EXP-0013's $c^\* = 26$. 0.075 flags 21. So **0.075 is the smallest grid floor that meets the clean criterion**, and it is the candidate.
- **The reference floor replicates EXP-0013 on fresh seeds.** At 0.02, 114 of 774 is 0.147 [0.123, 0.174], against EXP-0013's 0.155 [0.130, 0.182].
- **The guard, recomputed** with my own Newcombe method-10 code from the committed paired tables at 0.075:

| Test | Table $(n_{11}, n_{10}, n_{01}, n_{00})$ | Recall, reference → 0.075 | Difference | 90% interval | Holds |
|---|---|---|---|---|---|
| W4.missed at 80 | (17, 0, 97, 6) | 0.950 → 0.142 | −0.808 | [−0.857, −0.737] | no |
| W7.traps at 80 | (23, 0, 95, 2) | 0.983 → 0.192 | −0.792 | [−0.844, −0.720] | no |
| W5 at 80 | (111, 0, 9, 0) | 1.000 → 0.925 | −0.075 | [−0.125, −0.037] | no |
| W4.missed at 30 | (6, 0, 2, 112) | 0.067 → 0.050 | −0.017 | [−0.047, 0.007] | yes |
| W1, W9b (30, 80), W5 at 30, W7.traps at 30 | no discordant player | unchanged | 0 | about ±0.02 | yes |

  All agree with `results.json` to six decimals. Three tests fail, so `decide` says **"the floor costs detection"** at 0.075.
- **Deviations.** None. One run, on the registered namespace and the registered version, within budget, with no early look.

### What the decision record must say plainly

1. **The floor stays at 0.02, and D3 stays failed.** Nothing ships. The record gives the candidate, 0.075, and the cost of each type with its interval:
   - W4.missed and W7.traps lose about four in five of their detections at 80 games, and that loss is shown, far beyond the 0.10 margin;
   - W5's loss of 0.075 is shown (its upper end is below 0), but a loss as large as the margin is not shown, only not ruled out.
2. **No single global floor fixes D3 without hiding missed mates and early traps.** The false flags and the real detections pull in opposite directions on this grid.
   - The clean flags that 0.075 removes are mostly W1's and W9b's: 44 to 7 and 56 to 5.
   - The guard flaws it hides are W4.missed's and W7.traps', whose true excess is 0.052 to 0.068 (Result 5), below the candidate.
   - W1 and W9b flaws (true excess 0.59 to 0.90) were never at risk, and their tests were unchanged.

   The record must say this follows from where the suite's flaws sit, and that it is bounded by the guard's two small flaws. Smaller real flaws in the other keys were not in the guard.
3. **The 30-game tests of W7.traps and W4.missed carried no information,** as registered. All the detection evidence is at 80 games.
4. **A per-key floor, as a follow-up.** The data support it as the next question, with two cautions the record must carry, and G11 needs a `math.md` result before `decision.md` can name it.
   - **The clean arm can be computed exactly; the guard cannot.** A clean player's flag depends only on which keys are credited, so scaling one key's rows emulates a per-key floor exactly for the clean arm (Result 1, for each key on its own). The guard's recall at 2 depends on the order across keys, and section 3 already says it cannot be emulated that way. So the follow-up needs a product candidate branch for the guard, or a proof that the cross-key order cannot change the top two for the suite's flaws.
   - **W1 and W9b alone may not be enough.** At 30 games, at today's floor for the other keys, W5 still flags 16 clean players and W4.missed 4, whatever W1's and W9b's floor (`clean_by_key`). W5's 16 do not move at all until 0.070. Even if W1 and W9b flagged no one, the share would be at least 16 of 774, 0.021, and could reach 20 of 774. At a true share of 0.025 to 0.03 the rule holds only 0.94 to 0.76 of the time (Result 4). So the follow-up's `math.md` result must bound its clean share from these committed counts and give its power. It should consider W5 as well, whose own guard lost 0.075 at 0.075.
   - **A W1 and W9b floor cannot fail this guard.** Raising it to any value below 0.59 costs the suite's W1 and W9b flaws nothing, so the guard cannot fail. A rule that cannot fail is what step 3 rejects. The follow-up must add smaller W1 and W9b flaws to its guard (rates whose true excess spans its grid), or its guard proves nothing.
5. **EXP-0010 and EXP-0026.** The champion's D3 is replicated on fresh seeds: 0.147 at 30 games. Both experiments set their D3 margins against the measured value, not 0.05, as EXP-0013's review required.
   - For EXP-0026, this run shows that W4.missed's and W7.traps' real flaws sit at 0.05 to 0.07 points a game. Any floor or ranking change that lifts their effective threshold to there removes most of their detections. Its guard must read 80 games, since at 30 those keys barely rank.
   - EXP-0010 changes the ranking's quantity. If it ranks by frequency, the floor's unit, points a game, no longer orders keys, so the floor's meaning must be restated in its registration.
6. **What is not measured,** carried from part one and EXP-0013: real peer rows, more keys, production's exemplar rule, and flaws smaller than the suite's.

### Verdict, part two

**The result stands: "the floor costs detection" at 0.075.** It is reproduced byte for byte on the registered version and namespace, the share and the ten intervals are recomputed independently, and there is no deviation. The decision must state points 1 to 6:
- the floor stays and D3 stays failed;
- a global floor trades the false flags of W1 and W9b against the detection of missed mates and traps;
- a per-key follow-up needs its own G11 result, which must cover W5's floor-insensitive flags and a guard that can fail;
- what this means for EXP-0010 and EXP-0026.
