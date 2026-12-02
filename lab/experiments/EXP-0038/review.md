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
