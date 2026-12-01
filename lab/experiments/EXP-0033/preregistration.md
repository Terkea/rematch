# EXP-0033: how wide must the bench's coverage tolerance be at the baseline it compares with?

- Status: pre-registered
- Issue: issue to be filed (owner approval pending)
- Author: the maintainer, with Claude (lane `exp/0033-coverage-tolerance`)
- Kind: measurement (one rule: the smoke suite's coverage comparison in `bench::results::regressions`; no algorithm version is compared)
- Follows: none. It answers EXP-0001's `math.md`, Findings 1 and 2.
- Registered: the first commit that adds this file (`git log --diff-filter=A -- preregistration.md`).

## 0. Value case

- Decision it informs: the coverage tolerance in `bench/baseline.json`, and the coverage part of the `bench` gate in `docs/ci/gates.json`, which is waived until this experiment decides. While it is waived, a coverage regression on a pull request that touches the pipeline only warns. ADR 0119 already plans to retire this gate: "To retire later: the smoke coverage gate, after EXP-0033; coverage is then gated by EXP-0002 in the arena". So the tolerance installed here is expected to live only until that retirement. It is a tripwire for gross failures, not a measure of calibration, which EXP-0002 measures in the arena.
- If the result is a tolerance tighter than the absolute band (section 9, ship), we will write it to `bench/baseline.json`, mark the coverage part `proven` in `docs/ci/gates.json`, conditional on the registered churn model, with its exact false-alarm rate and `math.md#Result 7` as the proof, and let the waiver lapse, so a coverage regression fails the check again; if it is looser than the band but the rule can still fail a run (tripwire), we will install it the same way and file the retirement of ADR 0119 as the next item, since a gate that passes runs the scorecard's report-only band flags is worth keeping only until EXP-0002 gates coverage in the arena; if no tolerance the rule can reach holds the rate (drop), we will take the paired comparison out of the gate, and the smoke coverage then has no blocking gate in CI at all.
- What the gate can catch, from the author's scratch run (section 6): at the tolerance the player model alone gives, a real fall of 0.05 in coverage fails the comparison only 0.040 to 0.194 of the time across splits (interval and player flips); at the tolerance both registered models give, 0.036 to 0.148. Either way it catches gross failures, not the five points section 5 names: the smoke suite's move under `algo-2.0.0`, coverage 0.65 to 0.80 (`algorithm/CHANGELOG.md`), run the other way (a fall of nine intervals) would trip the first tolerance but not the second.
- Expected cost: no engine, no database, no AI tokens. An exact enumeration in rational arithmetic in the lab container, seconds of one CPU (the same laws `math_check.py` convolves in its own run); about an hour of maintainer time to review.
- Value score: impact 2 × uncertainty 1 ÷ cost 1 = 2
- Why uncertainty 1: the author has seen the number under each model (section 6), so what is uncertain is the model, which this design does not resolve. What the experiment buys is a registered rule that ends the waiver with a false-alarm rate proven under a stated model, in place of 0.05, whose rate at this baseline is unknown.
- Cheaper alternative? This is the cheap design. The question is settled by maths: the null law of the CI statistic is a finite convolution, so nothing is simulated and there is no power to buy. Three alternatives were weighed and not taken. Measuring the baseline's own split of covered intervals with one smoke run (1,280 games) would give a tighter tolerance for that one split, but CI never sees the split, and the next re-baseline would need another run; the gap between the best and the worst split is reported (section 4), so a follow-up can judge whether that run is worth it. A sign-flip test on per-player differences would hold its level for any churn, but it is a different rule and needs per-player flags in `bench/baseline.json` (a schema change). Measuring the churn itself needs pairs of versions that change the estimates without changing their calibration, and there are none (section 7).
- Compute budget: 2,782 `laws` (exact convolutions over a split's units); cap 150%

## 1. Question

The smoke suite's coverage is the share of 60 target intervals (15 flawed players, each with one interval at each of 4 checkpoints) that hold the injected rate. CI fails a pull request when the new coverage is further from 0.8 than the baseline's by more than the tolerance in `bench/baseline.json` (0.05). EXP-0001 calibrated that tolerance at its pilot's coverage, about 0.575, so that churn alone exceeds it 20% of the time. The baseline CI actually compares with has coverage 0.8, where the rule turns two-sided: under churn alone it trips 0.19 of the time with interval-by-interval flips and 0.40 to 0.70 with the player-by-player flips the tolerance was registered with, for two example splits (EXP-0001 `math.md`, Finding 2). And the committed 0.05 is the lower of the two lattice points the registered quantile can return (Finding 1).

So: at the installed baseline, 48 of 60 intervals covered, what is the narrowest tolerance at which an algorithm change that leaves expected coverage alone fails the comparison at most 20% of the time, whatever the baseline's split, whether a change moves a flaw's players one by one or together?

A chess example: a change to the prior that moves which of `bench-hang`'s four ranges hold the injected hang rate, without making the ranges better or worse on average, should stop the pull request at most one time in five. Today it can stop it more than half the time.

## 2. Hypotheses

- H0: under the registered null (section 7), some k below 9 keeps the false-alarm rate at or under 20% at the worst split under both registered models, so a paired tolerance tighter than the absolute band exists.
- H1: every k below 9 trips more than 20% of null comparisons at the worst split under one of the models.

The answer is exact, so these are statements about a computed number, not tests. What could make it wrong is the model, not chance, and each rival is reported beside the primary:

- the split of the baseline's covered intervals over units, which CI does not store: the primary takes the worst split; the best split's rate is reported;
- the dependence: the primary takes the worse of two registered models, player-by-player flips (EXP-0001's model) and flaw-by-flaw flips (a flaw's three players flip together); interval-by-interval flips, the narrowest, whose law does not depend on the split (`math.md`, Result 4), are reported; a dependence between flaws is in neither model;
- the churn: EXP-0001 assumed 0.10 and never measured it; 0.05 and 0.20 are reported;
- floating point at the lattice edges: `math.md`, Result 1 shows the Rust comparison equals the integer rule for every count.

## 3. Algorithm versions compared

| Role | algorithm_id | What differs |
|---|---|---|
| Measured | none | – |

The rule measured is the CI comparison `bench::results::regressions` (`backend/crates/bench/src/results.rs`), on the smoke suite as `bench::suite` defines it. It is not part of the algorithm manifest. `analysis.py` restates it on counts (`trips`), and `math_check.py` holds that statement and the scorecard's band to the Rust source. `results.json` records the build the run was made with, for the record only: no algorithm step is called.

## 4. Primary metric and ground truth

- Primary metric (exactly one): $k^\*$, the smallest slack in intervals at which the null false-alarm rate is at most 20% at the worst split under both registered models (player and flaw flips), at 48 of 60 covered, churn 0.10; with its tolerance $\operatorname{round}((k^\* + \tfrac12)/60, 3)$ and that false-alarm rate (`math.md`, section 3, (E5)).
- Ground truth: none is sampled. The law of the rule under the registered model is computed exactly (`math.md`, Results 3 and 9).
- Secondary metrics, all exploratory (they are reported whatever they show and decide nothing):
  - for each of the player, flaw and interval models, the worst and best split's false-alarm rate at every k up to 12, and the $k^\*$ that model alone would give;
  - churn 0.05 and 0.20, all three models, with the $k^\*$ each would give;
  - detection: the lowest and highest chance over splits that the rule fails a run whose expected coverage moved by −0.15, −0.10, −0.05, +0.05 or +0.10, at every k up to 12, all three models. The branch for a fall (the loss raised, the gain kept at the null's) is new to EXP-0033, not EXP-0001's; nothing is decided by it;
  - the $k^\*$, tolerance and false-alarm rate for every other baseline count inside the band where the null exists (39 to 54 covered of 60), under both registered models, for the next re-baseline.

## 5. The minimum effect that matters

- Minimum effect: one interval, a sixtieth of coverage, the lattice step. The tolerance cannot be set more finely than that, and $k^\*$ is exact, so no smaller difference can be decided.
- Why this size: the rule counts intervals. The size the gate is for is EXP-0001's five points of coverage, the half-width of the target band [0.75, 0.85]; detection at that size is reported (section 4), not used to choose the tolerance.

## 6. Power analysis

- Method: none needed. The decision is a deterministic function of the registered constants, with no sampling or Monte Carlo error (`math.md`, Result 9).
- Inputs: the baseline count, the suite's shape, the churn, the models and the rate, all in section 7.
- Result: one run of `analysis.py`.
- Sensitivity: the churn and the flip model, reported as secondaries (section 4).

Disclosure. While sizing the design, the author computed the same laws in a scratch script under player flips. It gave $k^\* = 8$, worst-split rate 0.0988, so the first registration expected a ship. A fresh critic then computed flaw flips, which give $k^\* = 12$, worst-split rate 0.0626. Both are recomputed by `math_check.py` (`D1`). The flaw model was added to the primary after that review, by the coordinator's rule for a model the evidence cannot settle: take the conservative choice (section 7). It moves the expected outcome from ship to tripwire, against the answer first seen. No other constant changed after either computation: churn 0.10, the player model and the 20% rate are EXP-0001's registration, and the band's k is the scorecard's thresholds. Taking the worst split follows from CI not storing the split. The critic should read the design as one whose answer is known under each model.

## 7. Design

- Unit of analysis: the suite's 60 target intervals, in 15 players of 4, in 5 flaws of 3 players.
- Pairing and blocking: the null applies one change to the baseline's own intervals, which is how CI compares a run with the stored baseline.
- The registered null (EXP-0001's model (M5) at no change, with two units): each unit loses all its covered intervals with probability 0.10 and, independently, gains all its missed ones with the probability that keeps the expected coverage at the baseline's. The unit is the player (EXP-0001) or the flaw; the primary takes the worse of the two at every k (`math.md`, section 2).
- The evidence on the unit, and why it does not settle it. EXP-0001's arena records (`lab/leaderboard.json`) hold each version's coverage flags for the same 30 pilot players (6 a flaw, 4 intervals up to 80 games), each version against the one before, `math_check.py` `E1`. Of 7 version pairs, one moved any flag: `algo-1.1.0` to `algo-2.0.0`, the prior change of EXP-0006. Players moved of 6 a flaw: hang 5, low_clock_blunder 3, opening_blunder 3, miss_mate 0, no_convert 0; 11 of 30 in all, and 3 of those gained only part of their misses. The moves cluster by flaw (two flaws untouched, one nearly whole), which a player-independent model does not produce. But within a moved flaw not every player moved, and some players moved in part, which a flaw-level model does not produce either. It is one version pair, and a real calibration change, not a null. So the evidence points to dependence within a flaw without fixing its form. The registered choice is the conservative one, the worse of the two models. The algorithm's history in `algorithm/CHANGELOG.md` agrees on the mechanism: its one change to the estimates, `algo-2.0.0`'s prior rule, reached every key at once, and changes reach detectors and priors, which a flaw's players share, never one player alone. A change that moves every flaw together is in neither model; section 9 names it.
- Seeds: `analysis.py` draws nothing. `math_check.py` draws only from `seed("EXP-0033", "math_check/simulation")`.
- Development and confirmatory data: none; the computation is exact.
- Held fixed:
  - the baseline count (48 of 60, `bench/baseline.json`);
  - the suite's shape (`bench::suite`: three players a flaw, checkpoints at 30, 45, 60 and 80 games, `docs/benchmark.md`);
  - the rule's text and the band [0.65, 0.95] in `results.rs`;
  - the number of samples, 60 on both sides of the comparison. In CI a change that drops some checkpoint estimates makes fewer samples (`score` flags only checkpoints with both a truth and an estimate). That is off the calibrated lattice and not modelled; dropping every estimate is caught separately.

  `math_check.py` fails if the first three change.
- Data: no file is read (`inputs.sha256` lists none).
- Leakage controls: not applicable; nothing is predicted.
- Reuse: EXP-0001's model, churn and rate, by reference; its numbers are not inputs.

## 8. Analysis plan

- Model or test: the exact law of the covered count after the change, a convolution of the units' laws in `fractions.Fraction`, for every split of 48 covered intervals over 15 players with at most 4 each, and over 5 flaws with at most 12 each (`math.md`, (E1) to (E4)). The false-alarm rate at each k is the law's mass on the rule's failing set, and the primary takes the larger of the two models' worst rates.
- Effect size: $k^\*$, its tolerance and its false-alarm rate. No intervals: there is no sampling error.
- Multiple comparisons: none. One quantity decides; the secondaries decide nothing.
- Diagnostics: `math_check.py` passes, with its mutants killed; it compares the law with a seeded simulation of each model and with its own implementation, fraction for fraction.
- Exclusions and missing data: none at 48 of 60. Baseline counts above 54 are left out of the table, since no gain rate then keeps the expected coverage under churn 0.10.

## 9. Decision rule

The template's interval rules do not apply: the primary is exact. The rule is `decide` in `analysis.py`:

- Ship: $k^\* < 9$, a tolerance tighter than the band. The tolerance $\operatorname{round}((k^\* + \tfrac12)/60, 3)$ goes into `bench/baseline.json`. `docs/ci/gates.json` marks the coverage part `proven`, with `lab/experiments/EXP-0033/math.md#Result 7` and the worst false-alarm rate at $k^\*$, rounded to three decimals, and its text says the rate is proven under EXP-0001's churn model (churn 0.10, player or flaw flips), which no experiment has measured. The waiver lapses.
- Tripwire: $9 \le k^\* < 48$. The rule at that slack still holds the registered rate and can still fail a run, though only one further from 0.8 than the band allows. It is installed exactly as for a ship, with the same conditional `proven` entry. The decision's next item is the retirement ADR 0119 plans, coverage gated by EXP-0002 in the arena.
- Drop: $k^\* \ge 48$. At 48 of 60 no run is more than 48 intervals further from 0.8 than the baseline, so no tolerance the rule can reach both holds the rate and fails anything. The paired comparison leaves the bench's `GATED` list and `docs/ci/gates.json`, and the smoke coverage then has no blocking gate in CI. The scorecard's band [0.65, 0.95] stays report-only (`bench_cmd.rs` exits on `named_regressions` only).
- Why not make the band blocking in place of a loose tolerance: at 48 of 60 the band passes exactly the runs the rule passes at k = 9 (`math.md`, Result 8). So whenever $k^\* > 9$ its null false-alarm rate is above 20% under the registered model, and it would not be the honest equivalent.
- There is no "need more data": nothing is sampled. A run that fails `math_check.py` or its budget is a failed result, reported as one.

The trade-offs this rule accepts, recorded rather than deferred:

- The ship and tripwire outcomes rest on the assumption section 7 names: a version change reaches the suite's coverage player by player or flaw by flaw, not across all flaws together, at churn 0.10. The one estimate change on record reached every key at once, so this assumption is the weakest part of the proof. Under player flips alone the author saw a ship; under flaw flips a tripwire. Taking the worse of the two follows the evidence's lean, and it costs detection.
- The worst split is conservative, so the installed baseline's real rate may be well under 20%.
- A real coverage drop may pass, often. Section 0 gives the size, and the detection secondaries give the full table.
- The guarantee holds only under the registered churn; the churn secondaries say how far it moves.
- A re-baseline at another count needs its own $k^\*$, which the table gives.
- A change that drops some checkpoint estimates changes the number of samples, which the calibration does not cover.

### Stopping rules

- Early stopping: none. One exact computation, with nothing to stop.
- Futility: none, for the same reason.
- Budget: the run aborts at the cap of section 0; an aborted run is a failed result, reported as one.

## 10. Analysis code

- Entry point: `lab/experiments/EXP-0033/analysis.py` (`python analysis.py --out DIR` writes `DIR/results.json`, with the `algorithm_id` of the build, and `DIR/figures/`)
- Analysis code sha256: `b214b788ecab43f3e2e30689c280d278acefbba243dce9497bbe758f6c562086`

## 11. Deviations

None.
