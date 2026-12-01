# EXP-0033: review

## Part one: the pre-registration, before the run

A fresh critic (an agent with no part in the design) read `preregistration.md`, `analysis.py`, `math.md`, `math_check.py` and its mutants as committed in `42d61073` and `9f6fc264`, step 3 of `lab/experiments/README.md`, `docs/experiments/TEMPLATE.md`, EXP-0001's registration (section 8 and Findings 1 and 2), its `analysis.py` (the coverage tolerance and `simulate_coverage`), its `math.md` Finding 2, the EXP-0001 rows of `lab/findings.md`, `bench/baseline.json`, the bench gate as CI runs it (`backend/crates/bench/src/results.rs` `score`, `THRESHOLDS` and `named_regressions`; `backend/crates/cli/src/bench_cmd.rs`; `.github/workflows/bench.yml`), `docs/ci/gates.json`, `docs/benchmark.md`, and ADRs 0119 and 0121, on 2026-12-01, before any run of `analysis.py`.

What it checked and found right:

- **The proofs.** Results 1 to 8 read line by line. Result 1's margin ($n\tau_k \in [k + 0.47, k + 0.53]$ for $n = 60$) is right, so the rounding to three decimals cannot move the pass set. Result 2's two branches and Result 3's generating functions are right. Result 4 follows from Result 3. Result 5's vertex argument is right. Result 6 is the standard Gaussian-binomial count. Result 7 holds because $D \le 48 < 61$. Result 8 holds in doubles because $39/60$ and $57/60$ round to the literals 0.65 and 0.95.
- **The rule against the code, not the prose.** `named_regressions` compares `(is - 0.8).abs() > (was - 0.8).abs() + t.coverage + 1e-9`, with `is` the mean of 0/1 flags (`score`, `mean`), so `is` is the correctly rounded $I/n$, and `was` is the JSON literal 0.8, the same double as $48/60$. `bench.yml` passes `bench/baseline.json` and the live waivers; `bench_cmd.rs` exits 2 only on an unwaived regression. So (M1) is what CI computes, with one caveat (concern 5).
- **An independent re-derivation of $k^\*$**, written without `analysis.py`: its own partition enumeration (34 splits of 48 over 15 players, at most 4 each), its own four-point player law, exact `Fraction` convolution. It gives $k^\* = 8$, worst-split rate $0.0988$ ($W_6 = W_7 = 0.2527$, $W_9 = 0.0730$), tolerance 0.142, and in IEEE doubles the rule at 0.142 passes exactly $I = 40, \dots, 56$. That agrees with the number the author disclosed seeing (section 6).
- **`math_check.py`** in the lab image (`rematch-lab:main`): 20 checks, all PASS (simulation gap 2.46 SE). **Mutants** (`python -m rematch_lab.mutants experiments/EXP-0033`): 4 mutants, 0 problems.
- **Section 10's hash** matches `analysis.py` (`f3dac5e1…51a3e`), unchanged between the two commits. **The budget**: $34 + 34 + 4 \times 34 + 10 \times 34 + 744 = 1{,}288$ laws, exactly the cap's base.

### The registered choices, and whether each was free

Because the answer is exact and the author saw it before registering, the risk is a choice fitted to it. Each choice that could move $k^\*$ or the outcome, recomputed by the critic at the alternatives:

| Choice | Fixed before this branch? | Would a defensible alternative change the outcome? |
|---|---|---|
| The rate 0.20 | Yes: EXP-0001 section 8 ("churn alone exceeds it 20% of the time"), `analysis.py` line 619 | No down to 0.0988: at 0.10, $k^\* = 8$ still (0.0988, on the edge); at 0.30, $k^\* = 6$. At 0.05, $k^\* = 12$, drop. |
| Churn 0.10 | Yes: EXP-0001 `PRIMARY_CHURN` | No: player flips give $k^\* = 5, 8, 8, 8$ at churn 0.05, 0.10, 0.15, 0.20. |
| Player flips, independent loss and gain | Yes: EXP-0001 lines 633 to 637 draw `ul` and `ug` per player, exactly (M2) | No against interval flips ($k^\* = 3$). **Yes against flaw-level flips** (concern 2). |
| Worst split over 34 | No: EXP-0001 resampled the pilot's players, an average over splits. A free choice. | No: the best split gives $k^\* = 5$, the worst 8. It moves the shipped tolerance (0.092 to 0.142), not ship against drop. It pushes towards drop, against the answer the author saw, which argues against tuning. |
| The threshold 9 and Result 8 | Yes: `THRESHOLDS` in `results.rs` predates the branch | The arithmetic is right; its reading is not (concern 1). |
| The rounding $(k + \tfrac12)/60$ | Cosmetic | No: by Result 1 any value strictly between $k/60$ and $(k+1)/60$ gives the same pass set, as does EXP-0001's $k/60$ convention, thanks to the $10^{-9}$. |
| `proven` | Yes: ADR 0121 defines it as a `math.md` result proving the false-alarm rate; recall at 2 uses it the same way | It is proven under (M2) only (concern 4). |

So the outcome is robust to every free or inherited choice but one, and that one (concern 2) is inherited, not chosen. The choices look fixed by prior commitments, not by the known answer.

### Concerns, and what is required

1. **The drop branch misreads Result 8: the band is not a gate.** Sections 0 and 9 say that at $k^\* \ge 9$ the paired comparison "could only catch what the scorecard's absolute band already shows" and "would add nothing". But the band is report-only: `bench_cmd.rs` exits 2 only on `named_regressions`, the band's verdict only prints "Thresholds: not all met" in the Markdown, and `docs/benchmark.md` says "The absolute thresholds are reported, not enforced, because the first baseline does not meet them" (recall at 2 is 0.6 against 0.8). Result 8 shows the two pass sets are equal, not that the band fails anything. Why it matters: drop does not swap one gate for an equivalent one; it leaves coverage with no gate in CI at all. *Required:* sections 0 and 9 say plainly that drop leaves the smoke coverage ungated in CI, and either keep that (with the reason) or register a different drop branch now (for example, the paired rule at $\tau_{k^\*}$ whatever $k^\*$ is). Whichever is registered, say it before the run.

2. **Player independence within a flaw carries the ship outcome, and "the wider model" is not the widest.** Section 2 calls player flips "the wider one", and (M2) makes players independent. The smoke suite's 15 flawed players are 3 seeds of each of 5 flaws at one rate, scored on one target key, so a change to a detector or its prior moves the three together. Under flaw-level flips (5 blocks of 12 intervals, the same independent loss and gain, churn 0.10), the critic's exact computation over the 47 splits of 48 gives a worst-split $k^\* = 12$ (rate 0.063), which is drop, and a best-split $k^\* = 8$. At churn 0.05 the worst is again 12. The known gap in `bench/baseline.json` (W1's intervals still under-read for `bench-hang`) makes the packed split, a whole flaw missed, plausible. The model is EXP-0001's, so changing the primary now would be the post hoc choice; keep it. *Required:* add flaw-level flips as a reported secondary (exploratory, deciding nothing), correct "the wider one" in section 2, and name in section 9's trade-offs that the ship outcome rests on independence between the three players of a flaw, and that flaw-level dependence gives drop.

3. **The value case.** (a) Uncertainty 2 overstates it: the author has seen $k^\* = 8$, so what is uncertain is the model, not the number. Score it on that, or say why 2 stands. (b) ADR 0119, step 3, already says "To retire later: the smoke coverage gate, after EXP-0033; coverage is then gated by EXP-0002 in the arena". Section 0 must cite it and say how a shipped tolerance fits that plan: how long the gate is expected to live and what retires it. (c) Say what the gate can catch. At $k = 8$ a ship passes $0.667 \le c' \le 0.933$, one interval inside the band on each side. By the critic's computation, it fails a real fall of 0.05 (the size section 5 says the gate is for) 0.13 to 0.19 of the time under player flips and 0.04 under interval flips; a fall of 0.10, 0.23 to 0.35; a fall of 0.15, 0.44 to 0.55. It is a tripwire for gross failure. The value case should say so instead of leaving it to the detection secondaries.

4. **`proven` is conditional on the model.** Result 7 says "whatever its unknown split" without naming (M2), $b = 0.10$ or player flips, and section 9 links `docs/ci/gates.json` to it as the proof. *Required:* Result 7's statement names (M2) with $b = 0.10$ and player flips; section 9 says the `proven` entry proves the rate under EXP-0001's churn model, which no experiment has measured, and the entry's text says so too.

5. **$n$ is not fixed in CI.** `score` pushes a coverage flag only when a checkpoint has both a truth and an estimate, so a change can alter `coverage_samples`. Then $I/n'$ is off the 60-lattice and Result 1 does not apply. A change that removes every estimate is caught separately (`(Some(_), None)`), but a partial loss is not modelled. *Required:* list it in section 7's held-fixed items (the rule is calibrated at $n = 60$) and in `math.md` section 6 when it is written.

6. **The negative-change branch is not EXP-0001's.** For $\Delta < 0$, (M2) keeps the null's gain $bc_0/(1 - c_0)$ and raises the loss. EXP-0001's recall model keeps the gain at the churn and raises the loss instead. The detection rows are exploratory, so nothing is decided by it. *Required:* one sentence in section 4 saying this branch is new to EXP-0033.

7. **Result 5's closing sentence can be misread.** The variance is largest at the packed split, but the worst trip rate at $k = 8$ is at $(4^{11}, 1^4)$, not the packed $(4^{12}, 0^3)$, which is worst at $k = 6$ and 7. *Required:* say the variance motivates the worst split, and the enumeration, not Result 5, finds it.

8. **The issue.** The template needs `Issue: #<number>`; section 0 says "to be filed (owner approval pending)". *Required:* file it before the run.

Minor, not required: the claims sidecar is named `preregistration.md.freeze.claims.json`; check that `scripts/claims/check.mjs` reads that name.

### The scratch run

The disclosure is honest and in the right place, and the critic's checks bear it out: the rate, churn and flip model are EXP-0001's, the band's $k$ is `THRESHOLDS`', the rounding is cosmetic, and the one free choice (the worst split) works against the ship outcome the author saw. It is too vague, though. "To check that the enumeration was small and the answer bounded" does not say what the answer was. *Required:* section 6 says what the scratch run showed ($k^\* = 8$ at the worst split, rate about 0.099) and that no constant changed after it. A reader should not need the critic to find out.

No leakage (nothing is predicted). No pseudoreplication in the computation. Concern 2 is the dependence the model leaves out, which is the same issue at the level of flaws. No p-hacking room in the run: one exact computation, one quantity, no stopping. The decision rule can fail: drop is reachable under defensible inputs (α at 0.05, or flaw-level flips), just not under the registered ones, which is now known.

### Verdict

Accept with changes: concerns 1 to 8 and the disclosure, each in the pre-registration (and Result 7 in `math.md`), in their own commit before the run, with each edit listed under this part. None changes a registered constant or the primary, so the hash in section 10 does not move unless `analysis.py` gains the flaw-level secondary of concern 2, in which case it is recomputed in the same commit.

### Edits made in answer, before any run

Made in one commit after this review. The coordinator's instructions settled concern 2 differently from the critic's suggestion, as recorded below.

1. **Drop branch (concern 1).** Section 9 now has three outcomes. Ship ($k^\* < 9$) is as before. Tripwire ($9 \le k^\* < 48$) installs the tolerance the same way and files ADR 0119's retirement as the next item. Drop ($k^\* \ge 48$, when no tolerance the rule can reach holds the rate) says plainly that the smoke coverage is then ungated in CI. Making the band blocking was considered and refused: at 48 of 60 it is the rule at $k = 9$, so its null rate is above 20% whenever $k^\* > 9$. `decide` gains `REACH`.
2. **The unit of dependence (concern 2).** The coordinator asked for the model to be registered on evidence. Section 7 now reads EXP-0001's arena records (`math_check.py` `E1`). Of 7 version pairs, only `algo-1.1.0` to `algo-2.0.0` moved any flag. It moved hang 5, low_clock_blunder 3, opening_blunder 3, miss_mate 0 and no_convert 0 players of 6, so the moves cluster by flaw, but not every player in a moved flaw moved. That is one real calibration change, not a null, so it cannot settle the model. The conservative choice is registered: the primary takes the worse of player and flaw flips at every $k$, and interval flips stay reported. Section 2 no longer calls player flips "the wider one". Section 9 names the assumption, including that the one estimate change on record reached every key at once. `analysis.py` gains the flaw unit (`MODELS`, `REGISTERED`, `registered_worst`), and the budget rises to 2,782 laws.
3. **Value case (concern 3).** Uncertainty is now 1, with the reason, so the score is 2. Section 0 cites ADR 0119's retirement and gives what the gate can catch: a fall of 0.05 is caught 0.040 to 0.194 of the time at $k = 8$ and 0.036 to 0.148 at $k = 12$ (`D2`). It also notes that `algo-2.0.0`'s move, run backwards, would pass at $k = 12$.
4. **`proven` (concern 4).** Result 7 names (M2), $b = 0.10$ and the two units. Section 9 says the `proven` entry and its text are conditional on EXP-0001's unmeasured churn model.
5. **$n$ (concern 5).** It is now in section 7's held-fixed items, in (M1), and in `math.md` section 6's list for the decision.
6. **The negative-change branch (concern 6).** Section 4 and (M2) now say it is new to EXP-0033.
7. **Result 5 (concern 7).** It now says the variance motivates taking the worst split, and that the enumeration, not Result 5, finds which split is worst.
8. **The issue (concern 8).** It stays "to be filed (owner approval pending)". The coordinator's instruction is that it is filed before the run.
9. **The disclosure.** Section 6 states the scratch run's $k^\* = 8$ (0.0988) under player flips, the critic's $k^\* = 12$ (0.0626) under flaw flips, recomputed by `D1`, and that the flaw model joined the primary after the review, by the conservative rule. That moves the expected outcome from ship to tripwire.
10. **Checks.** `math_check.py` covers the flaw unit (R3, R6, R7, R9, the simulation) and adds `E1`, `D1` and `D2`, with its output committed as `math_check.out` for the claims. A fifth mutant cuts the flaw splits short. The claims sidecar is the name `check.mjs` reads (`freezeSidecar`).

### Second round: the answer in `5e63a7a1`

The same critic read the commit that answers part one: `preregistration.md`, `analysis.py` (section 10's hash, `b214b788…62086`, matches), `math.md`, `math_check.py`, `math_check.out` and the edits listed above. It reran `math_check.py` in the lab image (all checks PASS, `E1`, `D1` and `D2` included) and the mutants (5 mutants, 0 problems), and recomputed the numbers below without `analysis.py`.

**The tripwire branch: not accepted.** The rule registered in `42d61073` had two outcomes, ship at $k^\* < 9$ and drop at $k^\* \ge 9$, and was registered before anyone had computed flaw flips. The new rule was written after the author knew that the conservative model gives $k^\* = 12$. It keeps ship, moves drop to $k^\* \ge 48$, and calls everything between a tripwire that is "installed exactly as for a ship".

- **Drop can no longer happen.** $k^\* \ge 48$ needs $W_{47} > 0.20$, and $T_{47}$ is the single run $I = 0$. Its worst probability is $6 \times 10^{-5}$ under flaw flips and $2 \times 10^{-13}$ under player flips. So at 48 of 60 the three-way rule installs a gate whatever the computation returns, and the threshold 9 now only picks a label, since both installing outcomes do the same thing. That is a decision rule that cannot fail, which step 3 asks the critic to reject.
- **Nothing committed before this branch defines a tripwire.** ADR 0119 plans to retire the gate after EXP-0033, which fits either branch as the next item. It does not say a looser-than-band gate should be installed. ADR 0121's `proven` says what a gate's false-alarm rate is, not whether the gate is worth keeping. EXP-0001 asked for a recalibration at the baseline, not for a fallback.
- **I would not have accepted it blind.** Without knowing $k^\*$, I would have accepted ship/drop at 9 with drop's text corrected, which is what concern 1 asked for. I would not have accepted a third branch whose only effect is to make drop unreachable. In fairness to the author, concern 1's example ("the paired rule at $\tau_{k^\*}$ whatever $k^\*$ is") invited this. That example was mine, and it was wrong for the same reason: it removes the outcome in which the experiment says no.
- **What the tripwire would install.** At $k = 12$ (tolerance 0.208) the rule passes $36 \le I \le 60$. It can never fail a rise, and it fails a fall only to coverage 0.583 or below. That may be worth having until EXP-0002 gates coverage, but it is a new policy question. Deciding it with a branch fitted to a known answer is the forking path this review exists to stop.

*Required:* restore the two-way rule as first registered: ship at $k^\* < 9$; drop at $k^\* \ge 9$, keeping the corrected text (no blocking coverage gate in CI, the band stays report-only, ADR 0119's retirement and EXP-0002 next). `decide` loses `REACH`, R9's cases follow, and section 10's hash is recomputed. Section 6's disclosure records that a tripwire branch was added after $k^\* = 12$ was known and was removed on review. Section 9's trade-offs say that the expected outcome, drop, gives up a gate that would catch coverage falling to 0.583 or below. If the owner wants that gate, it goes in its own ADR, not this experiment's rule.

**The worse of player and flaw flips: accepted.** The arena evidence (`E1`: 5, 3, 3, 0 and 0 players moved of 6 a flaw, 11 of 30) rejects player independence within a flaw. Against one common rate of 11/30 its dispersion statistic is 13.5 on 4 degrees of freedom, a Monte Carlo p of about 0.006. It also rejects whole-flaw flips, since three flaws moved in part. The truth lies between the two models, and with one version pair, a real change rather than a null, the evidence cannot say where. Registering the worse of the two extremes is the right conservative choice, and it was made for a reason the evidence supplies, not for the answer. Two qualifications:
- the maximum of the two extremes is not proven to bound an intermediate model, such as a flaw-level rate with players flipping independently within it, at every $k$: the lattice can make a mixture trip more at a given $k$;
- the change on record moved three of five flaws together, a between-flaw dependence that neither model holds, as Result 7 now says.

*Required:* one sentence in section 9's trade-offs giving the first qualification. The second is already there.

**The other changes.**
- Concern 1: the corrected drop text is right and stays.
- Concern 3: done. Uncertainty 1, ADR 0119 cited, and the detection figures (0.040 to 0.194 at $k = 8$, 0.036 to 0.148 at $k = 12$) match `D2`. The paragraph must be rewritten for the two-way rule, since its "tripwire" clause goes.
- Concern 4: done. Result 7 and section 9 make `proven` conditional, and Result 8 now says the equality is of pass sets, not of gates.
- Concerns 5 to 7: done as asked.
- Concern 8: still open. The issue must be filed before the run.
- The disclosure: done, apart from the tripwire episode above.

**Verdict: accept with changes**: the two-way rule restored, the intermediate-model sentence, the issue filed, and the disclosure completed, in their own commit before the run. Under the registered model the expected outcome is then drop.

### Edits made in answer to the second round, before any run

1. The two-way rule is restored in `decide` and section 9: ship at $k^\* < 9$, drop at $k^\* \ge 9$. The drop text keeps the correction of round one: the smoke coverage is then ungated in CI. The tripwire branch and `REACH` are removed.
2. The worse-of-both model stays. Section 7 adds that it is not proven to bound a model in between.
3. Section 6's disclosure now records the tripwire episode: the branch was added after the answer was known, and this round rejected it. Under the registered model the expected outcome is drop.

## Part two: the result, after the run

The same critic, again with no part in the design, read the frozen registration at the tag `exp-0033-freeze` (`838a41ec`), the commits since (`df30afc6`), `results.json`, the figure, `docs/ci/gates.json` and EXP-0002's summary, on 2026-12-01, after the confirmatory run.

**The run.**
- `git diff exp-0033-freeze..HEAD` touches only `results.json` and `figures/null-trip-rate.png`, and `analysis.py` is byte-for-byte the frozen file. Its sha256, `05669836…2a35`, is the one in section 10.
- A rerun of the frozen `analysis.py` in the lab image (`rematch-lab:main`) gives a `results.json` identical to the committed one. `algorithm_id` is `algo-6.0.0+f40a2b27677a` in both. `math_check.py` passes at HEAD, so the held-fixed items (the baseline, the suite's shape, the rule and the band in `results.rs`) are unchanged after the rebase.
- The critic's own computation, again without `analysis.py` (its own enumeration of the 34 player splits and 47 flaw splits, its own unit law, exact fractions), gives the worst of the two models at $k = 0, \dots, 12$ equal to `primary.worst` to six decimals. It also gives $k^\* = 12$, a rate of 0.062602 and a tolerance of 0.208.
- `decide` follows from the registered rule: $12 \ge 9$, so drop. Each model alone gives player 8, flaw 12 and interval 3, the numbers disclosed in section 6.
- The budget: 2,782 laws spent, exactly as budgeted, under the 150% cap. Nothing aborted.

**Deviations.** None of substance. The branch was rebased onto a newer `main` after part one and part two of the pre-run review, so the commit hashes cited above (`42d61073`, `9f6fc264`, `14c23b29`, `5e63a7a1`, `e7acafa3`) are now `e323efe8`, `5a2c6fd5`, `42a9565d`, `f3fc1257` and `300600db`. The critic checked that each pair has an identical `lab/experiments/EXP-0033` tree, and section 11's "None" stands. The issue (#204) was filed in the freeze commit, as the second round required. `decision.md` should name the hash mapping in one line, so the review's citations can be followed.

**Diagnostics.**
- `math_check.py` passes, and its mutants were killed before the freeze.
- The figure's steps are drawn at half-integers (`where="mid"`), but $k$ is an integer. That is cosmetic, and the frozen code is not changed.
- The secondaries agree with the registered answer. The drop does not depend on the churn: flaw flips give $k^\* = 12$ at churn 0.05, 0.10 and 0.20. Player flips alone (5, 8, 8) and interval flips (3, 3, 4) would ship. So the drop rests entirely on the unit of dependence, which section 7's evidence leans towards but does not settle. `decision.md` must say that plainly: the drop holds under the conservative model chosen because the evidence could not settle the unit, and under EXP-0001's original player model the result would have been a ship at 0.142.

**Overclaiming: what "drop" must not be read as.**
1. **Drop is not "coverage is fine".** Nothing here measures the suite's coverage or the algorithm's calibration. The result says only that no paired tolerance tighter than the band holds a 20% false-alarm rate under the conservative model. Coverage stays at 0.8 in the baseline because nothing was changed, not because anything was checked.
2. **After the drop, nothing in CI blocks a pull request on smoke coverage.** The paired rule leaves `GATED` and `docs/ci/gates.json`, and the scorecard's band [0.65, 0.95] stays report-only. ADR 0119's replacement, "gated by EXP-0002 in the arena", is not a gate today: `docs/ci/gates.json` waives the `lab` check's `arena` part until EXP-0034, because no `math.md` proves the arena's false-alarm rate. So `decision.md`, `summary.md`, `plain.md` and the findings row must say coverage is ungated in CI with no date set, not "gated by EXP-0002". Saying it will be gated "once EXP-0034 proves the arena's rate and EXP-0002's coverage verdict is made blocking" is accurate.
3. **What is given up.** The rule at $k = 12$ (0.208), which holds the rate under the registered model, would have failed a fall to coverage 0.583 or below. Dropping the rule gives that up. Section 9 names this trade-off and the decision should repeat it. A real fall of 0.05 to 0.15 was mostly passing under any tolerance considered, so the loss is in gross failures only.
4. **The CI change has to land in one pull request.** By ADR 0121, the `coverage` waiver ends when this experiment's `decision.md` exists. So the same pull request must take `coverage` out of `bench::results::GATED`, `named_regressions` and `docs/ci/gates.json`. Otherwise `gate-liveness` fails on an expired waiver, or the old 0.05 rule, whose false-alarm rate EXP-0001 Finding 2 showed is 0.40 to 0.70, becomes blocking. `bench/baseline.json`'s `tolerance.coverage` and `tolerance_source` should say the rule is retired by EXP-0033, not derived by EXP-0001.
5. **"Proven" is not to be claimed.** A drop installs no `proven` entry, and no part of the decision should call the coverage of the smoke suite proven or calibrated.

**Verdict: the result stands.** Drop follows from the registered rule, on a run that reproduces byte for byte, from the frozen code, and matches an independent computation. `decision.md` and the records must carry points 1 to 5 above, the dependence caveat under Diagnostics, and the hash mapping under Deviations.
