# EXP-0033: decision

- Decision (section 9): **drop.** Under the registered model, the smallest slack whose worst-split false-alarm rate is at most 20% is $k^\* = 12$ intervals of 60, tolerance 0.208, rate 0.063. That is not below the band's 9, so the paired coverage comparison leaves the `bench` gate: it is out of `bench::results::GATED` and `named_regressions`, and out of `docs/ci/gates.json`, in the same pull request as this record.
- **What that means in CI.** Nothing in CI fails a pull request on smoke coverage any more, and no date is set for that to change. The scorecard still reports coverage and its band [0.65, 0.95], but the band only reports. ADR 0119 planned that coverage would be "gated by EXP-0002 in the arena" once this gate retired. That is not a gate today: `docs/ci/gates.json` waives the arena's verdicts in the `lab` check until EXP-0034 decides.
- **What drop is not.** It is not "coverage is fine". Nothing here measured the suite's coverage or the algorithm's calibration: the baseline still reads 0.8 because nothing changed it, not because anything checked it. Drop gives up something real. The rule at $k = 12$, which holds the registered rate, would have failed any run at coverage 0.583 or below. Under drop such a run passes CI. Under the rule as registered, a fall of 0.05 to 0.15 would mostly have passed, so what is given up is the catch of a gross failure; a tighter tolerance, such as the player model's, would have caught more of those falls. No part of this record calls the suite's coverage proven or calibrated, and no `proven` entry is installed.
- **Drop rests on one model.** The registered rule takes the worse of two units of dependence at every k. Under EXP-0001's own model, players flipping one by one, $k^\* = 8$ and the rule would have shipped a tolerance of 0.142 (rate 0.099). Under flaw flips, a flaw's three players moving together, $k^\* = 12$. The drop comes from the flaw model alone. The evidence in section 7 leans towards dependence within a flaw without fixing its form, and the worse of the two is not proven to bound a model in between. The churn does not change it: the registered $k^\* = 12$ at churn 0.05, 0.10 and 0.20.
- Algorithm: none is called. `results.json` records the build the run used, `algo-6.0.0+f40a2b27677a`, for the record only. Results: one run of the frozen `analysis.py` at the freeze tag (`838a41ec`). The critic's rerun gave a byte-identical `results.json`, and an independent computation agreed to six decimals (`review.md`, part two).
- Compute: 2,782 `laws` of a budget of 2,782 (cap 150%). One run took seconds of one CPU. No engine, no database, no AI tokens.

## The primary

| Model | Splits | $k^\*$ | Tolerance | Worst-split rate at $k^\*$ |
|---|---|---|---|---|
| player flips (EXP-0001's model) | 34 | 8 | 0.142 | 0.099 |
| flaw flips | 47 | 12 | 0.208 | 0.063 |
| registered: the worse of the two | – | 12 | 0.208 | 0.063 |
| interval flips (reported) | 34 | 3 | 0.058 | 0.189 |

The flaw model's worst rate stays at 0.49 from $k = 6$ to 11. Its worst split, four flaws fully covered and one with nothing, can jump by 12 intervals when that flaw gains all its misses, so no slack below 12 holds the rate (`math.md`, section 6).

## Detection

What the rule would have caught, as the lowest and highest chance over the three models and every split, from `results.json` `detection`:

| A fall in expected coverage of | At $k = 8$ (the player model's tolerance) | At $k = 12$ (the registered one) |
|---|---|---|
| 0.05 | 0.040 to 0.552 | 0.002 to 0.148 |
| 0.10 | 0.225 to 0.616 | 0.029 to 0.254 |
| 0.15 | 0.435 to 0.679 | 0.163 to 0.369 |

## Deviations

None of substance. After part one of the review, the branch was rebased onto a newer `main`, so commits cited there have new hashes (`review.md`, part two, lists each pair; their `lab/experiments/EXP-0033` trees are identical). After the decision, `math_check.py`'s check that the rule is in `results.rs` accepts its removal once `results.json` says drop and coverage is out of `GATED`. Every other held-fixed item is still checked.

## Next

1. EXP-0024 (#123), the churn between versions on the first detector or ranking candidate: when it runs, have it record which players' coverage flags move together, by flaw. A measured unit of dependence and churn is the one thing that could reopen this calibration: the bound of `math.md#Result 7` holds only under the unit model, and under player flips it would have shipped. EXP-0024 must be re-sized before it is registered, as #123 says.
2. #205, the false-alarm rate of the waived bench tolerances: the arena's verdicts are waived with it, so until it decides, nothing in CI gates coverage. EXP-0002 (#92), live on each release, keeps measuring calibration in the arena as a report.

A re-baseline of `bench/baseline.json` at another coverage count changes nothing in CI now. The table in `results.json` gives what a re-registration would have to start from: $k^\*$ from 6 to 11 for counts 39 to 54.
