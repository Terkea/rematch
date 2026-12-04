# EXP-0039: review

## Part one: the pre-registration, before the run

A fresh critic (an agent with no part in the design) read every file in `lab/experiments/EXP-0039/` as committed in `fd9d879f`: `preregistration.md`, `math.md`, `analysis.py`, `power.py`, `power.json`, `math_check.py`, `math_check.mutants.json` and `inputs.sha256`. It also read:
- step 3 of `lab/experiments/README.md`;
- EXP-0038's `results.json` (`per_floor[].clean_by_key`, `guard_at_floor`, `decision`), and Result 9 of its `math.md`;
- EXP-0013's `load_generator`, and EXP-0002's `SEED_NS`, `true_rate` and `events`;
- `estimate_with_prior` and `rank_weaknesses` in `profile-core/src/stats/priority.rs`, `bench::lab::rank_player`, and `claimable_weakness` and `ranked_weakness` in `profile/src/coaching/mapping.rs`, plus a search of `backend/crates` for every other use of `RANK_MIN_EXCESS_PER_GAME`, `.credible` and `rank_weaknesses(`;
- `rematch_lab.experiments.seed`.

This was on 2026-12-03, before any registered run. The second round read `git diff fd9d879f..0332ff11` the same day. This part was written on 2026-12-04, after the registered run's commit (`b8c41e3d`) existed. The critic did not open that run's `results.json`, `decision.md` or any other output, and nothing here draws on them.

What it checked and found right:

- **Result 2, against the code.** The floor is read in one place, `credible` (`priority.rs:360`), and `priority` is 0 unless `credible`. `rank_weaknesses` sorts by priority, then by key. `rank_player` keeps an estimate only when `ranked_weakness` returns one, which needs `claimable_weakness` and so `priority > 0`. It stops at `LIMITS.weaknesses`, and with at most 17 estimates a player that cut never binds. No precedence, credit sharing, normalisation or cap links one key's floor to another key's ranking. `compose` keeps the reference profile's `outcomes` and other fields, and `Identity.player` stops the run if any field other than the estimates differs between the reference and the scaled build. So the composed profile ranks as a product per-key floor would. The one exception is an excess within a few ulps of the floor, which point 4 below covers.
- **The clean arm's numbers.** Recomputed in `rematch-lab:cl` (`--memory=2g`): $c^\* = 60$ at $N = 1{,}536$, and $B(60; 1536, p)$ = 1.0, 0.999, 0.9813, 0.8261, 0.4591, 0.1437 and 0.025 at $p$ = 0.021, 0.026, 0.03, 0.035, 0.04, 0.045 and 0.05, as `power.json` gives them.
- **The guard's error at the margin.** I re-simulated Newcombe's paired 90% interval at 180 a type, 20,000 tables each, with `rematch_lab.stats.newcombe_paired`. A pure loss of 0.10 passes 0.080 of the time at recall 0.5 and 0.081 at 0.3 (`power.json`: 0.0805 and 0.0838). With churn, the pass rate is lower: 0.060 for a loss of 0.15 against a gain of 0.05, and 0.056 for 0.20 against 0.10, at recall 0.5. At recalls of 0.10 to 0.15 it is 0.046 to 0.049. `power.py` simulates the margin with no gain only, but adding gains does not raise the error. So the rule's total error of about 0.025 + 0.084 ≈ 0.11 (Result 9) holds.
- **The guard's size change from 25 to 30 a cell (Disclosure 3).** The second condition was added after a `power.py` run, which draws simulated tables and calls no algorithm. It made the design more conservative. It is not a forking path on the data, and the disclosure is enough.
- **Seeds.** `seed` hashes `"{namespace}/{name}"`. The registered arms draw `players/…` and `guard/…` under `EXP-0039`, a feasibility run draws the same names under `EXP-0039/scratch`, and `power.py` and `math_check.py` draw `power/…` and `math_check/simulation` under `EXP-0039`. None of these strings collide. EXP-0013's loader sets `gen.SEED_NS`, `analysis.py` overrides it, and EXP-0002 reads it when it draws, so the override takes effect. I found nothing that had drawn the registered namespace.

Not checked by this critic: section 10's hash, `math_check.py` and its mutants, and the feasibility run (`00085a92`, after the second round).

### 1. The value case did not match data the author had read (blocking)

**Where.** Section 0, "Uncertainty 2", and section 6, Disclosure 1.

**What I saw.** The uncertainty score rested on "whether a floor below 0.06 leaves few enough is open". EXP-0038's counts, which the author had read, already answer much of that. A W1 or W9b estimate's credit depends only on its own excess and floor, so EXP-0038's per-key counts under its global floor are what a W1 and W9b floor would leave. At 0.06, W1 and W9b ranked 18 and 18 of 774 clean players, so up to 0.047 on their own. W5's 16 and W4.missed's 4 (about 0.026) are added whatever the floor. A power of 0.8 needs a true share of about 0.035 or less, which leaves W1 and W9b about 0.009. EXP-0038 reaches that only at about 0.08 (6 and 4), above the guard flaw's true excess in every band. "The floor costs detection" was therefore likely, and the registration did not say so.

**Why it mattered.** Experiments must earn their cost, and a value case that overstates what is open misleads the reader about what the run can change.

**What was done** (`0332ff11`). Section 0 now gives a predicted outcome from those counts (`math.md` Result 10, `math_check.py` `R10`): "the floor costs detection" about 0.75 to 0.97, "no floor on the grid" 0.03 to 0.20, "ship" at most about 0.05. Uncertainty is rescored to 1 (value score 3). The run is justified as closing the lever on the record, and the kill rule now also closes it if EXP-0010 or EXP-0026 registers a ranking quantity that replaces the excess.

**Second round.** I recomputed Result 10 from EXP-0038's `per_floor[].clean_by_key` in `rematch-lab:cl` (`--memory=1g`). The bounds (42 to 68 at 0.055, 34 to 56 at 0.06, 19 to 25 at 0.10) and the averaged holds (0.0 to 0.0522, 0.0004 to 0.2988, 0.8019 to 0.9702) match exactly. Two wording notes, not blocking:
- "16 + max(W1, W9b)" is not a strict lower bound, because a clean player flagged on W5 can also be flagged on W1 or W9b. Only 6 players overlapped in EXP-0038 (114 flagged against 120 ranked keys at 0.02), so the figure is an approximation, and the text should say "about".
- "Ship at most about 0.05" is a judgment, not computed: it assumes a candidate at 0.06 fails the guard.

### 2. The guard flaw did not match its stated size (blocking)

**Where.** Section 5, "Guard flaw"; `math.md` Result 6; `guard_rho` in `analysis.py`.

**What I saw.** The flaw's odds were solved in band B2 and kept in every band, so its true excess was 0.075 in B1 and 0.048 in B3. Section 5 says a flaw below 0.06 is "not protected", yet a third of the guard's players carried one.

**Why it mattered.** Any floor above 0.048 hides the B3 flaws by design, so the guard was biased towards "the floor costs detection" by flaws the registration says it does not protect.

**What was done** (`0332ff11`). `guard_theta(gen, key, band)` solves the flawed rate band by band, and `simulate_guard` draws the flawed key at that rate. Sections 4, 5, 7 and 9 and `math.md` Result 6 now say the flaw costs 0.06 in every band. `R6` checks it.

**Second round.** I checked the rates by hand: the peer rate plus $0.06 / (\bar q \times 0.3)$ gives 0.008769, 0.007774 and 0.006976 for W1, and 0.043744, 0.038868 and 0.034932 for W9b, each with a true excess of 0.06. The odds over the peers, 1.76 to 2.22, are right. EXP-0002's `true_rate` only applies the odds, so drawing at `guard_theta` directly changes nothing else. `power.py`'s tables do not depend on the flaw, so `power.json` is unaffected.

### 3. The 30-game tests might be unable to fail (not blocking)

**Where.** Section 4, the guard.

**What I saw.** The margin is absolute, so a test whose reference recall is 0.10 or less cannot show a loss beyond it. In EXP-0038 two 30-game tests had reference recalls of 0.067 and 0.0.

**Why it mattered.** Such a test would read as a pass and protect nothing.

**What was done** (`0332ff11`). `summarise` marks each guard test `informative`: true when the reference recall is above the margin. Section 4 says the decision reports an uninformative test as uninformative, not as evidence that the floor keeps the flaw. The rule and the margin are unchanged.

### 4. Result 2 claimed exact equality (not blocking)

**Where.** `math.md` Result 2, and section 3.

**What I saw.** `Identity` counts an estimate whose excess lies within $10^{-9}$ of the floor (`boundary_estimates`) and does not stop on it. `compose` takes the scaled build's `credible` there, which in doubles may not match a product per-key floor. So "exactly" was too strong.

**What was done** (`0332ff11`). Result 2, its summary line and section 3 say the equality holds in exact arithmetic, and in doubles away from those counted boundary estimates. A shipped floor is checked on the product branch's own cli.

### Verdict

First round: accept with changes (findings 1 and 2 blocking). Second round, on `0332ff11`: **accept for freeze**, with the two wording notes under finding 1. `analysis.py` changed in answer, so the feasibility run must be repeated on the new hash.

## Part two: the result

The same critic read `results.json`, `figures/floor-grid.png` and `run.out`, as committed in `b8c41e3d`, against the registration frozen at `exp-0039-freeze` (`00085a92`).

What it checked and found right:

- **The frozen code.** Between the tag and the results commit, only `results.json`, `figures/floor-grid.png` and `run.out` are added. `analysis.py`'s sha256 is still `d41cf5d7…e49e472e`, the hash in section 10. The pre-registration is unchanged.
- **Reproduction.** I ran it once with `run_measured` in `rematch-lab:cl` under `--memory=3g --cpus=1 --network none`, with the worktree mounted read-only and the outputs written to a scratch directory. The shell that launched it was stopped by the host's memory pressure, but the container ran to completion. Its `results.json` (sha256 `38a3a31d…`) and `figures/floor-grid.png` are byte-identical to the committed ones (`cmp`). The compute is 64,464 profile calls and 64,464 rank calls of a 64,464 budget each. The identity held: 0 boundary estimates, and the largest relative error of the scaled excess was 3.0e-16.
- **The rule, applied literally.** `decide` takes the smallest grid floor whose 30-game count EXP-0013's rule holds (95% Clopper-Pearson upper end at most 0.05). No floor qualifies. The lowest upper end is 0.0529, at 0.095 and 0.10 (64 of 1,536). The point share drops below 0.05 from 0.08 (73, 0.0475), but the rule reads the upper end, not the point share. So **"no floor on the grid"** is the literal outcome, and `guard_at_floor` is correctly `{}`.
- **The numbers.** All the author's figures match `results.json`:
  - 231 of 1,536 at 0.02 (0.150, [0.133, 0.169]);
  - 64 at 0.10 (0.042, [0.032, 0.053]);
  - 8 flagged only by W1 or W9b at 0.10 (W1 7, W9b 1), against 175 at 0.02;
  - 56 unmoved (0.036, [0.028, 0.047]): W5 52, W4.missed 4, W7.traps 0, the same at every floor;
  - 530 at 60 games at 0.02 (0.345), and 381 unmoved at 60 games (0.248).
- **The guard,** reported per floor in `per_floor[].guard` though the rule read none of it. W9b's 80-game lower end is −0.1015 at 0.03, so its first failure is at 0.03. From 0.035, W1's 80-game test fails too, with its upper end below zero. At 0.10, recall at 80 games is 0.928 → 0.044 (W1) and 0.917 → 0.061 (W9b). Every test is informative.
- **Deviations.** None found. One run, on the registered namespace and version, within budget.

### What the decision record must say plainly

1. **The grid's top missed by 4.** It flagged 64 against the rule's 60. The unmoved 56 alone would pass (upper end 0.047). Section 9 asks which share stands between the grid's top and D3. Literally, it is the residual 8 flagged by W1 or W9b alone. But the unmoved flags use 56 of the 60 places.
2. **The prediction failed on its input.** The unmoved share is 0.036 [0.028, 0.047]. EXP-0038's 0.021 to 0.026 lies below that interval, and the difference is almost all W5: 52 of 1,536 (0.034) against 16 of 774 (0.021). The predicted 0.75 to 0.97 for "costs detection" rested on that one sample.
3. **The guard is reported as exploratory.** It decides nothing, but a candidate anywhere from 0.03 up would have failed it.
4. **What is retired.** The W1 and W9b floor is retired as a route to D3. Per-key floors in general are not: no floor on W5 was tested.
5. **D3's room.** The 0.05 target leaves about 0.014 above the share no W1 and W9b floor moves. W5 is the next lever.
6. **60 games is secondary.** The unmoved share there is 0.248 (381 players). It decides nothing.

### The decision against these points

`decision.md` (at `dedb6ef6`) states all six:
1. is its "Why the grid's top missed";
2. is "The prediction in section 0 failed, and why";
3. is "The guard, exploratory", with the same figures as mine;
4. is "What is retired", which keeps per-key floors in general open;
5. is "D3's room";
6. is "60 games, secondary".

I found no overclaim. Its "W5 is the next lever, but not on its own" is a more careful reading than my point 5, and it rests on `math.md#Result 11`, which I did not check.

### Verdict, part two

**The result stands: "no floor on the grid."** It is reproduced byte for byte, the rule is applied literally, and every quoted number matches `results.json`. The decision states points 1 to 6.
