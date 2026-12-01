# EXP-0013: review

## Part one: the pre-registration, before the run

A fresh critic (an agent with no part in the design) read `preregistration.md`, `analysis.py`, `power.py`, `power.json`, `feasibility.out`, `math.md`, `math_check.py`, `math_check.out` and the mutants, as committed in `be4fb565` and `84d3ae86`. It also read:
- issue #108;
- step 3 of `lab/experiments/README.md` and `docs/experiments/TEMPLATE.md`;
- the gate as the lab path reaches it: `bench::lab::rank_player`, and `claimable_weakness` and `ranked_weakness` in `backend/crates/profile/src/coaching/mapping.rs`;
- the production report path (`backend/crates/profile/src/coaching/builder.rs`);
- `MIN_GAMES` in `priority.rs`;
- EXP-0002's generator (`facts`, `peer_rate`);
- ADR 0121's G16 and G17, EXP-0002's and EXP-0015's `summary.md`, and `algorithm/CHANGELOG.md` (6.0.0 to 7.0.1).

This was on 2026-12-01, before any run was committed.

What it checked and found right:

- **The frozen code and its checks.** Section 10's hash matches `analysis.py` (`4ab45a3c…0202e7`). `math_check.py` in `rematch-lab:main` passes all 23 checks, and its output is byte-identical to `math_check.out`. Mutants (`python -m rematch_lab.mutants experiments/EXP-0013`): 5 mutants, 0 problems.
- **The design-time numbers, recomputed with scipy.** These are independent of `power.py`:
  - $B(26; 774, 0.05) = 0.0178$ and $1 - B(51; 774, 0.05) = 0.0208$;
  - $B(26; 774, 0.025) = 0.9446$ and $1 - B(51; 774, 0.075) = 0.8133$.

  All four are as stated.
- **The proofs.** Results 1 to 7, line by line:
  - Result 2's equivalence between the Clopper-Pearson bounds and the binomial tests is the standard identity, and its $c^\* < r^\*$ argument is right.
  - Result 4 uses Hoeffding (1956, Theorem 4) within its conditions. The checks are $27 \le 37.7$, $39.7 \le 51$, $20.35 \le 26$ and $52 \le 57.05$. Its one assumption, independence between players, holds: EXP-0002's `facts` takes each peer row from the constant `peer_rate(key, band)`, not from the other players. R4 also checks the inequalities on 40 exact Poisson-binomial laws. Cell-level heterogeneity is the only kind there is (players within a cell are i.i.d.), so "unequal cells only help" is proven, not assumed.
  - Result 7's minimum-evidence probabilities follow from (M3), which matches the generator.
- **The rule reads the real gate.** `analysis.py` calls `lab.profile` and `lab.rank` (`cli lab profile`, `cli lab rank`), and a flag is `bool(r.ranked)`. `rank_player` passes every estimate through `ranked_weakness`, which applies `claimable_weakness`:
  - `reason == Ok`, which carries `MIN_GAMES`;
  - `min_evidence_met`;
  - `priority > 0`, which carries the ADR 0101 floor;
  - a benchmark.

  Nothing is re-implemented. One difference from production is in concern 4.
- **The disclosure, against git.** Only the two commits touch `lab/experiments/EXP-0013`. No `results.json` or `figures/` exists anywhere in history (`git log --all`). `feasibility.out` holds exactly the four lines it describes: exit, compute, peak and seconds, with no share. `power.json` is binomial arithmetic, with no algorithm call. `math_check.out` prints no flag share; R7 is about the minimum evidence, from the generator's chances, not from a run. The freeze claims quote no share. The CHANGELOG confirms that 7.0.0 changed only the web's focus target and 7.0.1 only worker shutdown, both outside this path.
- **G16 and G17.** G16: EXP-0002 (0.44) and EXP-0015 (0.03) give 0.47 CPU-hours a pull request, as ADR 0121 says. This run's 62.5 s of one core adds about 0.017, so 0.49 against the cap of 1, and the release scope stays inside its 2.98 hours of room. G17: 284.5 MB is the measured VmHWM. It must be re-read from the registered run (on `algo-7.0.1`) before `summary.md` declares it, since a rerun above 1.1 times the declared figure fails.

### The questions put to this review

**1. The dropped "lower" branch: sound, and it does not tilt the rule.** The issue's "lower" branch needs two things this design cannot give:
- flags below 30 games, where `MIN_GAMES` lets nothing rank;
- detection, which is Tier 1's.

Dropping it changes no outcome's probability. `decide` is symmetric at 0.05 (errors 0.0178 and 0.0208), and the two remaining outcomes are the issue's other two. The exploratory credible-but-below-minimum shares keep the information a later "lower" proposal would need. Section 0 says so. No change required.

**2. What the rule reads: coherent, but one consequence is unstated.** The primary is unambiguous (30 games, one interval, no correction needed), and the issue itself made 60 and 120 games secondaries. The Bonferroni 97.5% on the two secondaries is sound by Result 6. It costs nothing, since they decide nothing. "Confirmatory" is the template's word for secondaries named in `decision.md` whatever they show, not a second decision.

But Result 7 shows what the 30-game primary measures. At 30 games:
- W7.traps can never rank;
- W4.missed reaches its minimum 4.6% of the time and W5 17.5%;
- so the share is almost entirely W1's and W9b's floor error.

Two things follow.
- **(a)** A raise driven by W1 and W9b is a floor problem, which the first rival says, while section 0's raise branch proposes raising "the minimums of the keys that flag".
- **(b)** Section 0 makes this the guard for EXP-0026, whose purpose is to make W4.missed and W7.traps rank more often. The 30-game share is nearly blind to both.

*Required* (concern 1).

**3. The clean model: fair as a definition, with three biases, one not named.**
- $\rho = 1$ on all five keys, at exact peer rows, is the sharpest "no weakness", and every flag is false by construction. As a definition that is right.
- The peer row's noise and the number of keys are named, each as making the measured share a lower bound.
- Two bounds pull the other way, and only one is in the registration.
  - Real rows can be low-sample, and then no key ranks ("no peer benchmark"). That suppresses flags, so "lower bound in this respect" holds for a row's noise, not for its sample size.
  - `rank_player` passes `Vec::new()` exemplars and never applies the production builder's rule (`builder.rs`: "an item without an exemplar cannot be cited", `continue`). So the lab flags estimates that production could drop for want of an exemplar, which makes the measured share an upper bound in that respect.

  The measured share is therefore not a clean lower bound for real profiles. *Required* (concern 4).

**4. "Need more data", then hold: defensible as a status-quo default, but its error is not what section 9 says.** I computed the two-stage procedure exactly: a follow-up of another 774, the pooled rule at $N = 1{,}548$ (hold at $\le 60$, raise at $\ge 96$), and a second "need more data" read as hold.

| True share | Hold (by the rule) | Raise | Hold by default |
|---|---|---|---|
| 0.04 | 0.468 | 0.000 | 0.532 |
| 0.05 | 0.033 | 0.034 | 0.933 |
| 0.055 | 0.005 | 0.159 | 0.836 |
| 0.06 | 0.001 | 0.427 | 0.573 |
| 0.065 | 0.000 | 0.726 | 0.274 |
| 0.075 | 0.000 | 0.982 | 0.018 |

Two problems follow.
- **(a)** Two looks raise each side's error at the target to about 0.033 to 0.034. Section 9's "each outcome's error is at most 0.025" holds for one run, not for the procedure it registers.
- **(b)** At a true share of 0.06, a fifth above D3, the procedure ends with the minimums kept 57% of the time. So the default hold is not evidence that D3 is met. "Within about the minimum effect of the target" is right only loosely: the pooled interval's half-width is about 0.011, but a hold by default happens up to about 0.065.

The fallback does not postpone the decision indefinitely: it ends after two runs. That is defensible if it is labelled for what it is. *Required* (concern 2).

**5. Design-time numbers: correct.** 0.9446 and 0.8133 are recomputed above. The Hoeffding claim for unequal cells is proven within its conditions and checked numerically, and the simulation's 0.9411 and 0.8107 match their bounds within its error. The saw-tooth statement (744 the first, 774 the first stable) is checked by R5. One caveat: the power is for the one-run rule, and the two-stage figures above are not in `power.json`.

**6. Disclosure: honest and checkable.** No share was printed or committed. One point to state:
- The feasibility run used the registered seed namespace, so the results the registered run will produce existed once, unread, in a discarded directory. That is the same practice EXP-0034 accepted, and the run's profile path is unchanged by 7.0.x, so the flags would be identical.
- The half-finished hand count of W1's flag chance, dropped before any number was reached, is disclosed.

*Required:* one sentence in section 6 saying the feasibility run used the registered seeds.

**7. The usual.**
- **Leakage:** none. Nothing is predicted, and the seeds are new.
- **Pseudoreplication:** none. The player is the unit, the checkpoints are never pooled (M2), and peer rows don't depend on other players.
- **p-hacking room:** small. There is one count and one interval, no early stopping, and the cells are fixed. The per-key and per-cell shares are exploratory and uncorrected, and they cannot move the outcome.
- **A rule that cannot fail:** both decisive outcomes are reachable with high power at the minimum effect.
- **The value case:** honest on cost. On impact, see concern 1(b): the "guard" value applies only if the guard reads a checkpoint where the guarded keys can rank.

### Concerns, and what is required

1. **What the 30-game primary can see.**
   - *Required:* section 0's raise branch says its next item is a change to whichever gate the per-key secondaries implicate. That is the minimums when keys held back at 30 games flag at 60. It is the floor when W1 or W9b flag at 30, as the first rival already says. Hold "the minimums" as the only lever, and the raise outcome cannot fix the case the primary mostly measures.
   - *Required:* section 0's paragraph on EXP-0010 and EXP-0026 says that the 30-game share cannot see W7.traps and seldom sees W4.missed or W5. So this experiment's `arena.py`, when it goes live, must compare the 60-game share as well, and that guard's sample size is set by those registrations. This is text, and it changes no decision here.
2. **The two-stage rule's operating characteristics.**
   - *Required:* section 9 says the 0.025 bound is per run. It gives the procedure's error at the target (about 0.034 a side, assuming a follow-up of 774) and the chance of a hold by default at 0.055, 0.06 and 0.065, or states that the follow-up's registration must compute them for its $N$.
   - *Required:* a second "need more data" is recorded as **hold by default: D3 not shown to be exceeded**, not as "hold" or "D3 met". `decision.md` and the D3 KPI must use that wording. The table above may be quoted, or recomputed in `math_check.py`.
3. **D3's "first measured value".** A hold at 30 games is D3 for five keys, exact peer rows and the lab path, at 30 games. *Required:* section 0's hold branch says so, and does not present it as D3 for real profiles.
4. **The bounds go both ways.** *Required:* section 2's rivals and section 9's trade-offs add two items:
   - the exemplar requirement the lab path skips, which makes the share an upper bound in that respect;
   - low-sample peer rows, which suppress flags.

   They correct "a lower bound in this respect" to apply to row noise and key count only.
5. **The disclosure** (question 6): one sentence on the seeds.
6. **G17:** section 0 says the declared `run_peak_mem_mb` will be the registered run's figure, not the feasibility run's (`algo-6.0.0`).

### Verdict

**Accept with changes:** concerns 1 to 6, in their own commit before the run, with each edit listed under this part. All of them are text: none changes `decide`, a constant, the primary or the sample size, so section 10's hash does not move. If the author chooses to recompute concern 2's table in `math_check.py`, it is a new check with its output committed.

### Edits made in answer, before any run

Made in one commit after this review. `analysis.py` is unchanged, so section 10's hash stands.

1. **What the primary can see (concern 1).** Section 0's raise branch now names the part of the gate the per-key secondaries implicate: the minimums when keys held back at 30 games flag at 60, the ranking floor when W1 or W9b flag at 30. Section 0's paragraph on EXP-0010 and EXP-0026 says the 30-game share cannot see W7.traps, so the live `arena.py` compares the 60-game share too, with the guard's size set by those registrations. Section 9's trade-offs say the same.
2. **Two looks (concern 2).** `math.md` gains Result 8 and `math_check.py` gains `R8` (with a sixth mutant): at a true 0.05 the procedure holds 0.033 and raises 0.034; a hold by default has probability 0.836, 0.573 and 0.274 at 0.055, 0.06 and 0.065, matching the table above. Section 9 says the 0.025 bound is per run, quotes these, and records a second need more data as "hold by default: D3 not shown exceeded", never as hold or D3 met. Section 0 uses the same words.
3. **D3's first value (concern 3).** Section 0's hold branch says it is D3 for five keys, exact peer rows and the lab path, at 30 games, not for real profiles.
4. **Bounds both ways (concern 4).** Section 2 adds low-sample peer rows (which suppress flags) and the exemplar requirement the lab path skips (an upper bound in that respect), and narrows "lower bound" to the rows' noise and the key count. Section 9's trade-offs say the bounds run both ways.
5. **The seeds (concern 5).** Section 6 says the feasibility run drew the registered seeds.
6. **G17 (concern 6).** Section 0 marks 284.5 MB as provisional; `summary.md` will declare the registered run's figure.

The freeze claims were regenerated (`check.mjs --prereg EXP-0013`: 0 failures).

### Second round: `0bd4e0e2`

Accepted for freeze. Concerns 1 to 6 are addressed:
- the raise branch now names the floor or the minimums, as the per-key shares point;
- the arena guard reads the 60-game share too;
- the hold branch scopes D3;
- the bounds run both ways (low-sample rows and the exemplar rule);
- section 6 says the feasibility run used the registered seeds;
- `run_peak_mem_mb` will be the registered run's figure.

The new Result 8 agrees with this review's independent computation: 0.0331 hold and 0.0339 raise at 0.05, and hold by default 0.836, 0.573 and 0.274 at 0.055, 0.06 and 0.065. The pooled cut points are 60 and 96. A second "need more data" is recorded as "hold by default: D3 not shown exceeded".

`analysis.py` is untouched, and section 10's hash (`4ab45a3c…0202e7`) matches. `math_check.py` passes, identical to `math_check.out`. Mutants: 6, 0 problems.

## Part two: the result

The same critic read `results.json`, `figures/false-flags.png` and `run.out`, as committed in `c185dce4`, against the registration frozen at `exp-0013-freeze` (`5be2fc6a`).

What it checked and found right:

- **The frozen code.** Between the tag and the results commit, only `results.json`, `figures/` and `run.out` are added. `analysis.py`'s sha256 is still `4ab45a3c…0202e7`, the hash in section 10.
- **Reproduction.** I ran it once in `rematch-lab:st` under `--memory=1g`. The image's cli reports `algo-7.0.1+e90f85190426`, the `algorithm_id` registered in section 3 and recorded in `results.json`. The run exits 0, and its `results.json` is byte-identical to the committed one. The compute is 2,322 profile calls and 2,322 rank calls of a 2,322 budget each.
- **The primary, recomputed.** 120 of 774 is 0.1550. Beta quantiles give Clopper-Pearson [0.1302, 0.1825]. 120 is well past $r^\* = 52$ (`math.md`, Result 2), and $L = 0.130 > 0.05$, so `decide` says **raise**. Wilson [0.131, 0.182] agrees. No cell is near the line: the six cells run from 0.116 to 0.202.
- **The image.** Using `rematch-lab:st` rather than `:main` is not a deviation. Section 3 registers the version measured, not an image, and says the run uses the cli of the commit it runs on. `:main`'s cli was the older `algo-6.0.0`, which the feasibility run used. Running on `:main` would have been the deviation. `run.out` should name the commit `:st` was built from (a nit; the `algorithm_id` already pins the cli's manifest).
- **Deviations.** None. One run, no early look, no exclusion, and the budget was spent exactly. `run.out` is an extra record (G17's peak, 287.0 MB), not a change to the analysis.

### What the numbers say, and what the decision record must say

At 30 games the 120 flagged players carry 124 ranked weaknesses:

| Key | Ranked | Credible but held back by the minimum |
|---|---|---|
| W1 | 43 | 0 |
| W9b | 49 | 0 |
| W5 | 27 | 87 |
| W4.missed | 5 | 66 |
| W7.traps | 0 | 55 |

The share with any credible estimate is 0.363. At 60 games, once nearly every key clears its minimum, each key ranks on its own at between 47 and 94 of 774 players (W7.traps 47, W1 50, W9b 51, W4.missed 83, W5 93), and the share is 0.350.

1. **Which raise.** The rule says raise. The figures say that raising the minimums cannot meet D3.
   - At 30 games, W1 and W9b are already past their minimums, and they carry 92 of the 124 flags. They are 0.056 and 0.063 of clean players each, more than D3's 0.05 on their own.
   - Removing every flag from the three keys the minimums hold back would remove at most 32 flags. That leaves the share near 0.12.
   - At 60 games, every key clears its minimum and flags 6% to 12% of clean players on its own.

   So the false flags come from the ranking floor (ADR 0101: the 80% range above the peers' median, and 0.02 points a game). This is the first rival of section 2, and section 0's branch for "W1 or W9b flag at 30 games".
   - The minimums do work: they held back 208 credible estimates at 30 games, and the share would be about 0.36 without them.
   - *The decision must say* that the next item is a comparison experiment on the floor (its interval level or its excess threshold), not on the minimums, and why. Raising the minimums can only postpone flags to 60 games, where the share is 0.350. "Raise the minimums", the issue's wording, would be the wrong conclusion. Keeping the minimums is supported.
2. **Upper and lower bounds.** The lab path skips production's exemplar requirement, so 0.155 overstates what production shows, by an unmeasured amount. Exact peer rows and only five keys pull the other way. *The decision must say* that 0.155 is the lab path's share on five keys with perfect benchmarks. It must not be quoted as "15% of real players see a false weakness". The direction of D3's failure is not in doubt, though: the interval's lower end is 0.130, and the 60-game share is 0.350.
3. **60 and 120 games.** Both are confirmatory secondaries at 97.5%, deciding nothing: 0.350 [0.312, 0.390] and 0.279 [0.243, 0.317]. The share ever flagged over the three checkpoints (0.532) and every per-key and per-cell figure are exploratory and uncorrected.
   - *The decision must say* that a player who keeps playing is more likely than not to be told of a false weakness at one of the three builds in this model. It must not attach a precise or causal reading to the rise to 60 and the fall to 120, which is consistent with keys clearing their minimums and then with the 0.02-points floor binding as intervals narrow. That reading is exploratory.
4. **D3 on the champion, and what follows.** This is D3's first measurement with enough players: on `algo-7.0.1`, the champion, the gate fails D3 at its first eligible build by about three times the target.
   - For EXP-0010 and EXP-0026, D3 is a guard the champion already fails. Their registrations must set a non-inferiority margin against 0.155 at 30 games, and against 0.350 at 60 games for EXP-0026, as this registration requires. They must not set it against 0.05.
   - EXP-0026 aims to make W4.missed and W7.traps rank more often. Those two keys already flag 11% and 6% of clean players at 60 games, so its guard is likely to bind.
   - *The decision must say* that D3 is not met. It is not "awaiting measurement", and the KPI and the site should show the measured value and its interval.
5. **What is not measured.** Detection: what a stricter floor costs flawed players is Tier 1's question, and the floor experiment's guard. Real peer rows, more keys, and production's exemplar filter are all also unmeasured.

### Verdict, part two

**The result stands: raise.** It is reproduced byte for byte on the registered `algorithm_id`, recomputed, and has no deviation. The decision record (`decision.md`, `plain.md`, the findings line, the D3 KPI) must state points 1 to 4:
- the raise points at the ranking floor, not the minimums, which stay;
- 0.155 is the lab path's figure on five keys, not production's;
- the 60- and 120-game and ever-flagged figures are secondary or exploratory;
- the champion fails D3, so EXP-0010 and EXP-0026 set their margins against the measured value.
