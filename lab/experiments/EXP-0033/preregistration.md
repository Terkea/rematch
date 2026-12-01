# EXP-0033: how wide must the bench's coverage tolerance be at the baseline it compares with?

- Status: pre-registered
- Issue: issue to be filed (owner approval pending)
- Author: the maintainer, with Claude (lane `exp/0033-coverage-tolerance`)
- Kind: measurement (one rule: the smoke suite's coverage comparison in `bench::results::regressions`; no algorithm version is compared)
- Follows: none. It answers EXP-0001's `math.md`, Findings 1 and 2.
- Registered: the first commit that adds this file (`git log --diff-filter=A -- preregistration.md`).

## 0. Value case

- Decision it informs: the coverage tolerance in `bench/baseline.json`, and the coverage part of the `bench` gate in `docs/ci/gates.json`, which is waived until this experiment decides. While it is waived, a coverage regression on a pull request that touches the pipeline only warns.
- If the result is a tolerance tighter than the absolute band (section 9, ship), we will write it to `bench/baseline.json`, mark the coverage part `proven` in `docs/ci/gates.json` with its exact false-alarm rate and `math.md#Result 7` as the proof, and let the waiver lapse, so a coverage regression fails the check again; if it is not (drop), we will take the paired coverage comparison out of the gate (the bench's `GATED` list and `docs/ci/gates.json`), because at the registered rate it could only catch what the scorecard's absolute band [0.65, 0.95] already shows, and keep coverage in the scorecard as a report.
- Expected cost: no engine, no database, no AI tokens. An exact enumeration in rational arithmetic in the lab container, seconds of one CPU (the same laws `math_check.py` convolves in its own run); about an hour of maintainer time to review.
- Value score: impact 2 × uncertainty 2 ÷ cost 1 = 4
- Cheaper alternative? This is the cheap design. The question is settled by maths: the null law of the CI statistic is a finite convolution, so nothing is simulated and there is no power to buy. Three alternatives were weighed and not taken. Measuring the baseline's own split of covered intervals over players with one smoke run (1,280 games) would give a tighter tolerance for that one split, but CI never sees the split, and the next re-baseline would need another run; the gap between the best and the worst split is reported (section 4), so a follow-up can judge whether that run is worth it. A sign-flip test on per-player differences would hold its level for any churn, but it is a different rule and needs per-player flags in `bench/baseline.json` (a schema change). Measuring the churn itself needs pairs of versions that change the estimates without changing their calibration, and there are none; the bench is deterministic, so a pull request that does not touch the estimates moves nothing.
- Compute budget: 1,288 `laws` (exact convolutions of 15 players); cap 150%

## 1. Question

The smoke suite's coverage is the share of 60 target intervals (15 flawed players, each with one interval at each of 4 checkpoints) that hold the injected rate. CI fails a pull request when the new coverage is further from 0.8 than the baseline's by more than the tolerance in `bench/baseline.json` (0.05). EXP-0001 calibrated that tolerance at its pilot's coverage, about 0.575, so that churn alone exceeds it 20% of the time. The baseline CI actually compares with has coverage 0.8, where the rule turns two-sided: under churn alone it trips 0.19 of the time with interval-by-interval flips and 0.40 to 0.70 with the player-by-player flips the tolerance was registered with, for two example splits (EXP-0001 `math.md`, Finding 2). And the committed 0.05 is the lower of the two lattice points the registered quantile can return (Finding 1).

So: at the installed baseline, 48 of 60 intervals covered, what is the narrowest tolerance at which an algorithm change that leaves expected coverage alone fails the comparison at most 20% of the time, whatever the baseline's split over players?

A chess example: a change to the prior that moves which of `bench-hang`'s four ranges hold the injected hang rate, without making the ranges better or worse on average, should stop the pull request at most one time in five. Today it can stop it more than half the time.

## 2. Hypotheses

- H0: under the registered null (section 7), some k below 9 keeps the worst split's false-alarm rate at or under 20%, so a paired tolerance tighter than the absolute band exists.
- H1: every k below 9 trips more than 20% of null comparisons at the worst split.

The answer is exact, so these are statements about a computed number, not tests. What could make it wrong is the model, not chance, and each rival is reported beside the primary:

- the split of the baseline's covered intervals over players, which CI does not store: the primary takes the worst split; the best split's rate is reported;
- the dependence: player-by-player flips are EXP-0001's registered model and the wider one; interval-by-interval flips, whose law does not depend on the split (`math.md`, Result 4), are reported;
- the churn: EXP-0001 assumed 0.10 and never measured it; 0.05 and 0.20 are reported;
- floating point at the lattice edges: `math.md`, Result 1 shows the Rust comparison equals the integer rule for every count.

## 3. Algorithm versions compared

| Role | algorithm_id | What differs |
|---|---|---|
| Measured | none | – |

The rule measured is the CI comparison `bench::results::regressions` (`backend/crates/bench/src/results.rs`), on the smoke suite as `bench::suite` defines it. It is not part of the algorithm manifest. `analysis.py` restates it on counts (`trips`), and `math_check.py` holds that statement and the scorecard's band to the Rust source. `results.json` records the build the run was made with, for the record only: no algorithm step is called.

## 4. Primary metric and ground truth

- Primary metric (exactly one): $k^\*$, the smallest slack in intervals at which the worst split's null false-alarm rate is at most 20%, at 48 of 60 covered, churn 0.10, player-by-player flips; with its tolerance $\operatorname{round}((k^\* + \tfrac12)/60, 3)$ and that false-alarm rate (`math.md`, section 3, (E5)).
- Ground truth: none is sampled. The law of the rule under the registered model is computed exactly (`math.md`, Results 3 and 9).
- Secondary metrics, all exploratory (they are reported whatever they show and decide nothing):
  - the best split's false-alarm rate at every k up to 12, beside the worst's;
  - interval-by-interval flips at churn 0.10;
  - churn 0.05 and 0.20, both flip models, with the $k^\*$ each would give;
  - detection: the lowest and highest chance over splits that the rule fails a run whose expected coverage moved by −0.15, −0.10, −0.05, +0.05 or +0.10, at $k^\*$ and at the band's k, both flip models;
  - the $k^\*$, tolerance and false-alarm rate for every other baseline count inside the band where the null exists (39 to 54 covered of 60), for the next re-baseline.

## 5. The minimum effect that matters

- Minimum effect: one interval, a sixtieth of coverage, the lattice step. The tolerance cannot be set more finely than that, and $k^\*$ is exact, so no smaller difference can be decided.
- Why this size: the rule counts intervals. The size the gate is for is EXP-0001's five points of coverage, the half-width of the target band [0.75, 0.85]; detection at that size is reported (section 4), not used to choose the tolerance.

## 6. Power analysis

- Method: none needed. The decision is a deterministic function of the registered constants, with no sampling or Monte Carlo error (`math.md`, Result 9).
- Inputs: the baseline count, the suite's shape, the churn and the rate, all in section 7.
- Result: one run of `analysis.py`.
- Sensitivity: the churn and the flip model, reported as secondaries (section 4).

Disclosure: while sizing the design, the author computed the same laws in a scratch script to check that the enumeration was small and the answer bounded. Every constant of the rule was fixed before that: churn 0.10, the player-by-player model and the 20% rate come from EXP-0001's registration, and the band's k from the scorecard's thresholds; taking the worst split follows from CI not storing the split. The critic should read the design as one whose answer its author has seen.

## 7. Design

- Unit of analysis: the suite's 60 target intervals, in 15 players of 4. The player is the unit of dependence: under the registered model a player's intervals flip together.
- Pairing and blocking: the null applies one change to the baseline's own intervals, which is how CI compares a run with the stored baseline.
- The registered null (EXP-0001's model (M5) at no change): each player loses all its covered intervals with probability 0.10 and, independently, gains all its missed ones with the probability that keeps the expected coverage at the baseline's (`math.md`, section 2).
- Seeds: `analysis.py` draws nothing. `math_check.py` draws only from `seed("EXP-0033", "math_check/simulation")`.
- Development and confirmatory data: none; the computation is exact.
- Held fixed: the baseline count (48 of 60, `bench/baseline.json`), the suite's shape (`bench::suite`: three players a flaw, checkpoints at 30, 45, 60 and 80 games, `docs/benchmark.md`), the rule's text and the band [0.65, 0.95] in `results.rs`. `math_check.py` fails if any of them changes.
- Data: no file is read (`inputs.sha256` lists none).
- Leakage controls: not applicable; nothing is predicted.
- Reuse: EXP-0001's model, churn and rate, by reference; its numbers are not inputs.

## 8. Analysis plan

- Model or test: the exact law of the covered count after the change, a convolution of the 15 players' laws in `fractions.Fraction`, for every split of 48 covered intervals over 15 players with at most 4 each (`math.md`, (E1) to (E4)); the false-alarm rate at each k is the law's mass on the rule's failing set.
- Effect size: $k^\*$, its tolerance and its false-alarm rate. No intervals: there is no sampling error.
- Multiple comparisons: none. One quantity decides; the secondaries decide nothing.
- Diagnostics: `math_check.py` passes, with its mutants killed; it compares the law with a seeded simulation of the model and with its own implementation, fraction for fraction.
- Exclusions and missing data: none at 48 of 60. Baseline counts above 54 are left out of the table, since no gain rate then keeps the expected coverage under churn 0.10.

## 9. Decision rule

The template's interval rules do not apply: the primary is exact. The rule is `decide` in `analysis.py`:

- Ship: $k^\* < 9$. The tolerance $\operatorname{round}((k^\* + \tfrac12)/60, 3)$ goes into `bench/baseline.json`; `docs/ci/gates.json` marks the coverage part `proven`, with `lab/experiments/EXP-0033/math.md#Result 7` and the worst split's false-alarm rate at $k^\*$, rounded to three decimals; the waiver lapses.
- Drop: $k^\* \ge 9$. At 48 of 60 the band [0.65, 0.95] passes exactly the runs the rule passes at k = 9 (`math.md`, Result 8), so the paired comparison would add nothing at the registered rate. It leaves the bench's `GATED` list and `docs/ci/gates.json`, and coverage stays in the scorecard as a report.
- There is no "need more data": nothing is sampled. A run that fails `math_check.py` or its budget is a failed result, reported as one.

The trade-offs this rule accepts, recorded rather than deferred: the worst split is conservative, so the installed baseline's real rate may be well under 20% and a real coverage drop may pass; the detection secondaries say how much. The guarantee holds only under the registered churn and model; the churn secondaries say how far it moves. A re-baseline at another count needs its own $k^\*$, which the table gives.

### Stopping rules

- Early stopping: none. One exact computation, with nothing to stop.
- Futility: none, for the same reason.
- Budget: the run aborts at the cap of section 0; an aborted run is a failed result, reported as one.

## 10. Analysis code

- Entry point: `lab/experiments/EXP-0033/analysis.py` (`python analysis.py --out DIR` writes `DIR/results.json`, with the `algorithm_id` of the build, and `DIR/figures/`)
- Analysis code sha256: `f3dac5e1335a75acd58879cb4bc0481c5081e380cf333375362aa0eaa0951a3e`

## 11. Deviations

None.
