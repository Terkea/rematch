# EXP-0041: review

## Part one: the pre-registration, before the run

A fresh critic (an agent with no part in the design) read every file in `lab/experiments/EXP-0041/` as committed in `a5e7df27`: `preregistration.md`, `math.md`, `analysis.py`, `power.py`, `math_check.py`, `math_check.mutants.json`, `math_check.out` and `inputs.sha256`. It also read:

- `CLAUDE.md`, and step 3 of `lab/experiments/README.md`;
- `newcombe_paired` and `wilson` in `lab/rematch_lab/stats.py`;
- issue #236.

There were three rounds, all on 2026-12-06 and all before the registered run:

1. the first review, on `a5e7df27`;
2. a re-review of `git diff a5e7df27..e6983335`;
3. a check of `git diff e4ca3613..c3a55c37`, which adds `power.json`.

This part was written later on 2026-12-06, after the registered run's commit (`1991a621`) existed. The critic did not open that run's `results.json`, `run.out` or `figures/`, and nothing here draws on them. It also read the `e4ca3613` and `5b6c4e35` diffs, which make the wording fixes asked for in rounds 2 and 3.

The host's memory was held by another run. So `power.py` and `analysis.py` were not run by the critic, and the only container was `math_check.py`'s, at `--memory=1g`. Host arithmetic used Python's standard library and `stats.py`.

What it checked and found right:

- **`math_check.py`.** It was run in `rematch-lab:pa` (`--memory=1g`, no network, the repository read-only) on `a5e7df27` and again on `e6983335`. Both exited 0, with every check `PASS`, including R5's four outcomes and the new R9 and R10 checks on `e6983335`.
- **The primary's cut, recomputed by exact binomial sums.**
  - At `a5e7df27` (K = 2, one-sided 0.0125): $x^* = 560$, with $P_{0.05}(X \le 560) = 0.01201$ and $P(X \le 561) = 0.0134$. The primary holds with probability 0.9991 at a true share of 0.04 and 0.6308 at 0.045.
  - The 0.90 power at 0.04 already holds at 1,024 a cell (0.937). So the standard-error criterion, at most 0.002 at a share of 0.05, sets 2,048: 1,536 a cell gives 0.00227.
- **The guard, by an independent simulation** with `newcombe_paired` on pure one-way paired tables, using the model's champion recalls:
  - with every type at a loss of 0.05, the guard passes 0.9985 of the time at 128 a cell (2,000 simulations) and 0.835 at 64;
  - with one type at a loss of exactly 0.10, it passes 0.018 (W7.traps) to 0.031 (W5) of the time at 1,536 a type (4,000 simulations each). The registration said 0.021 to 0.034, which is within simulation error.
- **The model.** `math_check.py`'s R8 Python model put the champion share at 0.1378, about one standard error from the measured 0.1339. It gave W5 losses of 0.168, 0.292 and 0.282 at `per_key-0.92`, `holm-0.3` and `bh-0.3`, against the Node port's 0.153, 0.282 and 0.270, within about 1.6 standard errors. The registration quoted the Node figures, so I asked that `power.json` replace them (round 3 confirms it did).
- **Seeds and hashes.** Section 10's sha256 matched `analysis.py` on `a5e7df27` (`80fa2974…`) and on `e6983335` (`ad3dd42e…`), and every line of `inputs.sha256` matched its file. There was no `results.json` in any of the three rounds. `power.py` and `math_check.py` draw only in `EXP-0041/scratch`, and nothing had drawn an arm's registered name.

### 1. Five live keys against seventeen (blocking)

**Where.** The title, section 1, H1 and the race (section 3); `math.md` Results 2 and 10.

**What I saw.**

- On a lab profile only five keys have a series, and about two can be claimed at 30 games. Twelve keys sit at $p = 1$.
- Holm and BH therefore test fixed cut-offs, $\alpha/17$ down to $\alpha/13$. In the lab, `holm-0.3` is a per-key threshold at a one-sided level of about 0.018.
- The race tested nothing family-wise. It was biased against the family rules: they pay the 17-key divisor and get none of the relief from testing many keys.
- A "ship" would not carry over to production, where Holm at 0.3 bounds the share only at 0.3.
- Result 10 called the lab's share a lower bound, but its proof cited the union bound, which gives an upper bound.
- The guard axis carries over in neither direction.

**Why it mattered.** The design could not answer the question in its title, and a ship would have claimed a production property the lab cannot show.

**What was done** (`e6983335`).

- The question is re-scoped to "can any flagging threshold bring D3 to 0.05 in the lab" (section 0's "What this does not decide", section 1 and section 9's trade-offs).
- A 17-key generator is a Next follow-up, named as the only design that can judge Holm or BH as family rules.
- Result 10 is re-proved by monotonicity: lowering any surrogate never removes a selection under `per_key`, Holm or BH with $m$ fixed. R10 checks it on 20,000 families. The prereg says a lab "reachable" is necessary for production, not sufficient.

**Second round.** I checked the new proof.

- Holm: let $j$ keys be selected on $p$, with $u = p_{(j)}$. Lowering the surrogates gives $c \ge j$ keys at or below $u$. Every rank up to $c$ passes, since $u \le \alpha/(m - j + 1) \le \alpha/(m - r + 1)$ for $r > j$.
- BH: $p'_{(c)} \le u \le jq/m \le cq/m$.

Both are sound. The transfer it supports is to a player with the same five keys' data and the other twelve live, which the text states.

### 2. The candidate level of 0.3 was chosen on the model (not blocking)

**Where.** Section 3, "Why 0.3"; disclosure 2; `math.md` Result 4.

**What I saw.** The level was chosen on a planning model, before any cli output, and it is disclosed. The focus gate bounds it, and Result 4's tightness argument holds. But the model predicted the race would fail, with "ship" below 0.01.

**What was done** (`e6983335`). The race is called pro forma in `analysis.py`, `math.md` Result 4 and section 0.

### 3. The worst type decides, and W5 decides it (not blocking)

**Where.** Section 9's trade-offs; `decide`.

**What I saw.** A per-type guard is principled, since every type has the same excess of 0.06 points a game, and the guard is powered: the standard error is 0.0099 at a loss of 0.15. On the model, W5 alone flips the verdict: without W5, `per_key-0.92` loses 0.075. The registration did not say what follows if only the frontier without W5 is in reach.

**What was done** (`e6983335`). "Out of reach but for W5" is its own outcome of `decide`. The owner is asked to accept W5's measured loss, to keep D3 unmet in the lab, or to wait for a per-key level by key, which is filed as a Next issue. R5 checks that all four outcomes occur and that "but for W5" happens only when the frontier without W5 is in reach.

### 4. The frontier's verdict had no error control (not blocking)

**Where.** `math.md` Results 6(d) and 9; `frontier`.

**What I saw.** "Out of reach" stops all threshold work on point estimates.

**What was done** (`e6983335`).

- `frontier` reports $x^\dagger$ and $y^\dagger$ with their rules' 95% intervals.
- It computes a `too_close_to_call` flag in two cases: a rule out of reach could reach at its interval ends, or every reaching rule could fail at its interval ends.
- The flag changes the wording, never the outcome. R9 checks it on four constructed grids.

### 5. Holm and BH were nearly the same test (not blocking)

**Where.** Section 3; `CANDIDATES`.

**What I saw.** On one-flaw lab players, Holm and BH at the same level differ only when two or more surrogates are small. Two candidates cost a Bonferroni split for a near-duplicate test.

**What was done** (`e6983335`).

- There is one candidate, `bh-0.3`, so K = 1, and `exp41-holm.json` is deleted. Nothing in the repository references it.
- The primary's one-sided level is 0.025. I recomputed the new cut: $x^* = 566$, $P_{0.05}(X \le 566) = 0.02266$, and $P(X \le 567) = 0.02505$ is over 0.025. The primary holds with probability 0.9996 at 0.04 and 0.7236 at 0.045.
- The guard stays Newcombe at 95%.
- Result 3(a), Holm's selection within BH's at the same level, rests on $i(m - i + 1) - m = (i - 1)(m - i) \ge 0$, and it is right.

**Second round.** The text said BH "loses the least detection the gate allows". The superset bounds BH's flags, not its loss, because recall at 2 is not monotone. `e4ca3613` rewords it in `math.md`, the preregistration and the `analysis.py` comment, and updates section 10's hash.

### 6. The kill rule had no condition on `power.json` (not blocking)

**Where.** Section 0, "Kill rule".

**What was done** (`e6983335`). The kill rule now applies if `power.json` chooses a larger clean or guard size than the registered one, puts the two "out of reach" outcomes together below 0.5, or puts "ship" above 0.05.

### Third round: `power.json` (`c3a55c37`)

The coordinator ran `power.py` in `rematch-lab:pa`. I read `power.json` and compared it with the diff.

- **The sizes agree.**
  - Clean: 2,048 a cell, with the cut at 566 and power 0.9996 at 0.04.
  - Guard: 256 a cell, power 0.9985 at 128, and a pass rate of 0.022 to 0.030 at the margin, W5 highest.
  - The calibration ratio is 1.0038.
- **Every figure in the diff matches `power.json`:**
  - the model's clean shares (`per_key-0.92` 0.0496, 0.0498 calibrated; `bh-0.3` 0.0228, 0.0229 calibrated);
  - the per-key champion shares;
  - the W5, W1 and W9b losses (for example `per_key-0.92`: 0.1568, 0.0737 and 0.0773; `holm-0.3`: W5 0.2873);
  - the champion recalls;
  - the predicted split.

  W5 is the worst type at every rule but the champion.
- **The revised prediction is legitimate.** `power.json`'s calibrated simulation gives "out of reach but for W5" 0.585, "out of reach" 0.415, and nothing for "reachable" or "ship". It is a scratch-namespace computation that calls no algorithm. The sizes and the constants of `analysis.py` did not change, and no registered seed had been drawn.
- **The kill rule's thresholds were not met:** the two "out of reach" outcomes total 1.0, and "ship" is 0. My note that disclosure 5 had called this the kill rule's condition was fixed in `5b6c4e35`, which also restores the `\dagger` and `\approx` symbols in `math.md`.
- **The 0.05 allowance for "reachable" is a judgement, and is stated as one** ("It is not simulated"). The outcome turns on `per_key-0.92`'s share, 0.0498 against D3's 0.05, within one standard error. A W5 loss about a third smaller than modelled would put the five-type frontier in reach. So a small allowance is reasonable.
- **The disclosure is honest.** The Node port is called retired, none of its figures remain, and the revision from "out of reach about 0.9" is listed in disclosure 5.

Verdict after three rounds: accept for the freeze.

Not checked by this critic:

- the mutants (`python -m rematch_lab.mutants`);
- `power.py` and `analysis.py` themselves (no smoke or feasibility run);
- the freeze commit `a6666d9e` and its claims.

## Part two: the result
