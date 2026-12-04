# EXP-0013: how often is a player with no weakness shown one?

- Status: pre-registered
- Issue: #108
- Author: the maintainer, with Claude (lane `exp/0013-clean-false-weakness`)
- Kind: measurement (one version)
- Follows: none
- Registered: the first commit that adds this file (`git log --diff-filter=A -- preregistration.md`).

## 0. Value case

- Decision it informs: the minimum evidence before a weakness can rank. That is `min_evidence` in `backend/crates/profile-core/src/constants.rs` (1,000 chances for W1, 15 for W5, and the key's prior strength `n0` where none is listed, which is 40 for W4.missed, W7.traps and W9b, the keys measured here), and `MIN_GAMES` in `backend/crates/profile-core/src/stats/priority.rs` (30 games). Both are read by `claimable_weakness` (`backend/crates/profile/src/coaching/mapping.rs`), the gate a weakness passes before it is ranked. The same measurement is ADR 0119's D3 ("false weakness on clean players: at most 0.05, which needs 32 clean controls (EXP-0013)"), which no run has yet measured with enough players to show.
- If the result is raise (section 9: the share of clean players shown a weakness at 30 games is above 0.05, its whole interval above it), we will register a comparison experiment whose candidate changes the part of the gate the per-key secondaries (section 4) implicate: the minimums, when keys held back at 30 games flag once they clear them at 60; the ranking floor (ADR 0101), when W1 or W9b, the keys already past their minimums, flag at 30 games, which is most of what the 30-game share can see (`math.md`, Result 7). Its primary is this experiment's primary and its guard Tier 1 detection. If it is hold (the whole interval at or below 0.05), the minimums stay, and D3 has a first measured value: for these five keys, exact peer rows and the lab path, at 30 games, not for real profiles (section 2). If it is need more data, one follow-up on fresh seeds, pooled with this run, under the same rule; a second need more data is recorded as "hold by default: D3 not shown exceeded", never as hold (section 9).
- The issue also names a third outcome, lower minimums "if they almost never do while Tier 1 finds flawed players late". It is not a branch here. Lowering `MIN_GAMES` would rank players below 30 games, where this design cannot look, because nothing ranks there. And whether a lower `min_evidence` costs false flags is only half the question: the other half is detection, which Tier 1 measures (D5) and this design does not. The exploratory share of estimates that pass the credible rule but are held back by `min_evidence` (section 4) says what lowering would add to the false flags; a proposal to lower needs a detection experiment as well.
- How this feeds the next experiments. EXP-0010 (#105: rank by points lost per game or by frequency) and EXP-0026 (#127: rank missed mates and early traps) will both change which estimates rank, and EXP-0026 aims to make W4.missed and W7.traps rank more often, two of the five keys here. D3 is their guard. Once decided, this experiment goes live in the arena (ADR 0109), so each of their candidates is run on these clean players beside the champion; its `arena.py` will compare the two shares on the same seeds, and each of those registrations sets its own non-inferiority margin on D3. The 30-game share cannot see W7.traps and seldom sees W4.missed or W5, which are held back by their minimums at 30 games (`math.md`, Result 7), so the guard must read the 60-game share as well: this experiment's `arena.py`, when it goes live, compares both, and the guard's sample size is set by those registrations. This run gives that guard its champion values.
- Expected cost: no engine, no database, no AI tokens. 774 clean players at three checkpoints is 2,322 profile builds through `cli lab profile` and as many rankings through `cli lab rank`. EXP-0002's run record (`decision.md`) measured 49,600 profile computations in 1,592 seconds on one core. One run of this `analysis.py` took 62.5 seconds of one core and peaked at 284.5 MB (section 6, `feasibility.out`); about a day of maintainer time.
- If it goes live, the arena budget (ADR 0121, G16) holds: at `rerun: per-pr` the live experiments re-run 0.47 CPU-hours a pull request today (EXP-0002 and EXP-0015), against a cap of 1. Its peak memory is provisional: 284.5 MB on the run above, under the image's older cli. The `run_peak_mem_mb` that `summary.md` declares when it goes live (G17) is the registered run's own figure, not this one.
- Value score: impact 3 × uncertainty 2 ÷ cost 1 = 6
- Why: impact 3, because a false flag is the first thing a player with nothing wrong reads, and the next two ranking experiments are guarded by this number. Uncertainty 2: the ranking floor (ADR 0101) removed the smoke suite's one clean false alarm, but no run has had enough clean players to say how often it fails. Cost 1: CPU minutes on synthetic counts.
- Cheaper alternative? Tier 1's clean controls answer it for nothing, but too few exist: one in the smoke suite, two in the full suite, two in EXP-0001's pilot, and 20 added in EXP-0006's Tier 1 run. ADR 0119 says D3 needs 32 to show 0.05 even when none is flagged. EXP-0006 also reports a `false_credible` guard at the peers' rate, but it is a share of estimates pooled over two rates, not of players, and it does not pass the minimum-evidence gate, so it cannot give this primary; its value was not read for this design. This reuses EXP-0002's generator instead of running games.
- Kill rule: if the decision on the minimums is taken before the run (another experiment or a change to the gate settles it), the experiment is closed unrun with that reason in `summary.md` and `lab/findings.md`.
- Compute budget: 2,322 `profile_calls` and 2,322 `rank_calls` (one of each a player and checkpoint); cap 150%

## 1. Question

A new player has no weakness beyond their peers': every rate Rematch measures is exactly the peers' rate. At 30 games, the first build at which anything can rank, how often does Rematch tell them they have one? And at 60 and 120 games?

A chess example: a club player who hangs pieces, blunders on a low clock, misses mates, falls into early traps and throws away won positions exactly as often as other players of their rating opens their first report and reads that hanging pieces are their biggest weakness.

The gate a weakness passes has three parts, and they bind differently at 30 games for the five keys of EXP-0002's generator:

- the games: at least `MIN_GAMES` (30) in the window, so 30 games is the first eligible build;
- the minimum evidence: W7.traps has one chance a game against a minimum of 40, so it cannot rank at 30 games; W4.missed (about one chance a game, minimum 40) and W5 (a chance in about two games in five, minimum 15) usually cannot. W1 (about 53 chances a game, minimum 1,000) and W9b (about 10.6 a game, minimum 40) are past their minimums by 30 games. By 60 games nearly every key is (`math.md`, Result 7);
- the ranking floor (ADR 0101, `credible`): the 80% range lies above the peers' median, and the excess costs at least 0.02 points a game.

## 2. Hypotheses

- H0: at 30 games, more than 0.05 of clean players are shown a ranked weakness (the minimums and the floor let too many clean players through at the first eligible build).
- H1: at most 0.05 are.

The author wrote no expectation of the share, and computed none (section 6). The rival explanations of a flag, and the result that separates each:

- The ranking floor's own error. The 80% range of a player at the peers' rate can lie wholly above the peers' median by chance, and the excess floor then has to stop it. If this is what flags clean players, the flags at 30 games come from W1 and W9b, the keys past their minimums, and raising the other keys' minimums changes nothing. Separated by the per-key ranked shares at 30 games.
- The minimum evidence holding back what the floor would pass. If it is what keeps flags rare, the share of W4.missed, W7.traps and W5 estimates that are credible but below their minimum is above zero at 30 games, and the flag share rises at 60 games, once those keys clear their minimums. Separated by the per-key credible-below-minimum shares and the 60-game secondary.
- The peer row's own noise. Not in this design: each peer row is exact (its median and pooled rate are the player's true rate, 40 players, not low-sample, as in EXP-0002). A real row is an estimate, and a median that came out low flags players at the true rate. So the measured share is what the gate does with a perfect benchmark, a lower bound in respect of the rows' noise. Named in section 9; a follow-up would need a model of the rows' sampling.
- The number of keys. The generator has five of the rankable keys; a real profile has more, each a further chance to flag. Also a lower bound in this respect; the per-key shares show which keys contribute.
- Low-sample peer rows. A real row with too few players is marked low-sample and no key ranks against it, which suppresses flags. The rows here are never low-sample, so in this respect the measured share is above what such players see.
- The exemplar requirement. Production's report drops a ranked weakness that has no exemplar position to cite (`backend/crates/profile/src/coaching/builder.rs`); the lab path (`bench::lab::rank_player`) passes none and does not apply that rule. So the lab can flag an estimate production would drop, and the measured share is an upper bound in this respect. The bounds therefore run both ways: the share is not a lower bound for real profiles overall.
- Overdispersion. Half the players have game-to-game dispersion in W1 and W9b (EXP-0002's design effect of 1.5). The per-cell shares (exploratory) show whether it moves the share.
- Several looks. A player is built at every checkpoint; the share ever flagged over the three is reported (exploratory), since a player who is told once has been told.
- Sampling noise: the interval of section 8.

## 3. Algorithm versions compared

| Role | algorithm_id | What differs |
|---|---|---|
| Measured | `algo-7.0.1+e90f85190426` | – |

From `algorithm/manifest.json` on this branch. The gate is `claimable_weakness` and `ranked_weakness` (`backend/crates/profile/src/coaching/mapping.rs`) over `estimate_weakness` (`backend/crates/profile-core/src/stats/priority.rs`, `rank-v1`, the prior rule of EXP-0006), reached through `cli lab profile` and `cli lab rank` (`bench::lab::rank_player`). `results.json` records the `algorithm_id` the run used; if the algorithm moves before the run, that is the version measured.

## 4. Primary metric and ground truth

- Primary metric (exactly one): the share of the 774 clean players with at least one ranked weakness (a non-empty ranked list from `cli lab rank`) at 30 games, with its two-sided 95% Clopper-Pearson interval. The issue named a Wilson interval. The Clopper-Pearson interval decides instead, because the rule makes a one-sided claim at 0.05 in each direction and its error there is at most 0.025 for every true share (`math.md`, Result 3), where Wilson's oscillates around it. The Wilson 95% interval is reported beside it, the form the bench's D3 KPI uses.
- Ground truth: every key is drawn at the peers' rate, so any ranked weakness is a false flag.
- Secondary metrics, confirmatory (reported whatever they show, deciding nothing, named in `decision.md`): the same share at 60 and at 120 games, each with its two-sided 97.5% Clopper-Pearson interval (Bonferroni over the two).
- Secondary metrics, exploratory (uncorrected, deciding nothing):
  - the share ever flagged at any of the three checkpoints;
  - the share by cell (band and dispersion) at each checkpoint;
  - for each key at each checkpoint: the share ranked, the share `credible`, the share `credible` but below its minimum evidence (`min_evidence_met` false), the share at its minimum, and the count of each `reason`;
  - the share of players with any `credible` estimate at each checkpoint (what the floor alone would pass);
  - the number of ranked weaknesses a player is shown.
- Dropped from the issue: 250 games. The decision is about the minimums, which bind at the first builds (section 1); by 120 games every key here clears its minimum, so a fourth checkpoint would add the floor's error at more data, at a third more cost.

## 5. The minimum effect that matters

- Minimum effect: 0.025 either side of the target 0.05.
- Why this size: a share of 0.025, half the target, is a gate that meets D3 with room to spare for the ranking changes it guards (section 0); 0.075 misses it by half the target again. The rule must tell those apart. It need not tell apart shares a hundredth either side of the target: a player sees one report, and a gap that small does not change what the minimums should be. The target itself is ADR 0119's.

## 6. Power analysis

- Method: exact. With $N$ players each flagged with probability $p$, the count at 30 games is binomial and `decide` is a function of the count, so each outcome's probability is a sum of the binomial law over the counts it covers (`math.md`, Results 2 and 3). `power.py` calls `decide` at every count; `power.json` is its output. A seeded simulation (`power/simulation`) checks it with the six cells at unequal rates.
- Inputs: the target 0.05 (ADR 0119); the minimum effect 0.025 (section 5); power 0.80 at both ends; equal cells of a multiple of 6 players; two-sided intervals.
- Result: 774 players, 129 a cell. The rule holds at most 26 flagged players and raises from 52. At a true share of 0.025 it holds with probability 0.9446; at 0.075 it raises with probability 0.8133. At 0.05 it holds with probability 0.0178 and raises with 0.0208, each at most 0.025 (`math.md`, Result 3). Power is saw-toothed in $N$, because the counts are whole numbers: 744 is the smallest $N$ on the grid that reaches 0.80 at both ends, but some larger $N$ do not; 774 is the smallest from which every larger $N$ on the grid does.
- Unequal cells: with the cells' rates in the ratio 0.5 to 1.5 around the mean, the simulation holds 0.9482 of the time at 0.025 and raises 0.81 of the time at 0.075 (20,000 draws, standard errors under 0.003), against 0.9446 and 0.8133 for the binomial: within the simulation's error of it or above it, as `math.md`, Result 4 says they must be.
- Sensitivity: a minimum effect of 0.02 would need 1,158 players, and 0.03 would need 552.
- Several checkpoints: the power of the confirmatory secondaries at 97.5% is not computed; they decide nothing.

Disclosure: what the author ran before this registration, all in the lab image, none of which printed a share of flagged players, per key or overall.

1. The exact computation of `power.py`, in a scratch script on a coarser grid of $N$, which pointed to a slightly larger $N$; then `power.py` itself, twice: with that $N$, and with 774, the smallest stable $N$ it found. None of them calls an algorithm.
2. `analysis.py` once, into a temporary directory inside the container, through `rematch_lab.experiments.run_measured`, printing only its exit status, the `compute` record, the peak memory and the wall time, which `feasibility.out` keeps as printed: exit 0, every budgeted call spent and none more, 284.5 MB, 62.5 seconds. It drew the registered seeds (the `EXP-0013` namespace), so the results the registered run will produce existed once, unread, in that directory. The results were not read, and the directory went with the container. That run used the image's cli, `algo-6.0.0+f40a2b27677a`; the registered run uses the cli of the commit it runs on. Between the two versions only the web's focus target and the worker changed (`algorithm/CHANGELOG.md`), neither of which this reads.
3. `math_check.py` (section 8), whose checks print no share.

While reading the code the author began a count by hand of W1's chance of flagging under the old prior strength of 300 chances, and dropped it unfinished on finding that production caps the prior at two of the player's games; no estimate of any key's flag rate was reached. EXP-0006's registration says its development runs found its false-weakness guard "close"; that is the only statement about this question the author read, and it gives no number for this primary. No constant was changed after any run above except the player count and the budget that follows from it, between the two runs of `power.py`, before `analysis.py` ran. After the runs the Python files were reformatted (`ruff format`), which changes no behaviour; `power.py` was run again and wrote the same `power.json`, byte for byte.

## 7. Design

- Unit of analysis: the player, one flag (ranked or not) at each checkpoint. A player's three checkpoints are the first 30, 60 and 120 of the same games, so they are not independent and are never pooled.
- The players: EXP-0002's design at $\rho = 1$ only, all five keys at the peers' rate (`theta = peer_rate`): bands B1, B2 and B3 (the peers' odds times 1.25, 1 and 0.8), dispersion none or a design effect of 1.5 for W1 and W9b, on its two-games-a-day schedule. Six cells of 129 players.
- Pairing and blocking: none; one version. The cells are strata of equal size.
- Seeds: through EXP-0002's `simulate_cell`, which draws each cell from `seed(SEED_NS, "players/<band>/<rho>/<dispersion>")`, with `SEED_NS` set to `EXP-0013`: the six names `players/B1/1.0/none`, `players/B1/1.0/de1.5`, `players/B2/1.0/none`, `players/B2/1.0/de1.5`, `players/B3/1.0/none` and `players/B3/1.0/de1.5`, in the `EXP-0013` namespace, so the draws are new. `power.py` draws only from `power/simulation` and `math_check.py` only from `math_check/simulation`. No other randomness.
- Development and confirmatory data: none to develop; the seeds are new and used once.
- Held fixed: EXP-0002's chances per game, peer rates, peer rows (exact, 40 players, not low-sample) and W5's evaluation baseline; the schedule and the build's clock (one hour after the checkpoint's last game); `games_in_window` equal to the checkpoint.
- Data: no file but EXP-0002's generator. `inputs.sha256` lists `../EXP-0002/analysis.py`, which this imports. No real player's games.
- Leakage controls: not a predictive question.
- Reuse: EXP-0002's generator and seed scheme (its frozen `analysis.py`, by checksum), as EXP-0006 reused it. EXP-0002's draws are not reused: its seeds are its own namespace's.

## 8. Analysis plan

- Model or test: none fitted. At each checkpoint, the count of flagged players out of 774 and its share. The decision reads the 30-game count through `decide` (section 9).
- Effect size: the share at 30 games with its two-sided 95% Clopper-Pearson interval, which decides, and its Wilson 95% interval, reported. The 60- and 120-game shares with 97.5% Clopper-Pearson intervals. The exploratory shares with 95% Clopper-Pearson and Wilson intervals.
- Multiple comparisons: the decision reads one interval, so it needs no correction. Across weaknesses none is needed either: the primary counts a player once whichever key flags them, so it is itself the chance that any of the five keys does. The two confirmatory secondaries are corrected by Bonferroni over the two. The exploratory shares, per key, per cell and the rest, are uncorrected and decide nothing.
- Diagnostics: the run stops if the `algorithm_id` changes between calls or a response is out of order; it aborts at the budget's cap.
- Exclusions and missing data: none. Every player is in every denominator, including those with no event for some key (their estimate cannot rank, which is part of what is measured).

## 9. Decision rule

Measurement (one version). The rule is `decide` in `analysis.py`, on the 30-game count, against ADR 0119's D3 target of 0.05:

- Raise: the two-sided 95% Clopper-Pearson interval lies wholly above 0.05. The minimums let more clean players than D3 allows see a weakness at the first eligible build. The next item is the comparison experiment of section 0.
- Hold: its upper end is at most 0.05. The minimums stay.
- Need more data: anything else. One follow-up, registered with `Follows: EXP-0013` on a new seed namespace, its own power analysis, and this rule on the pooled players. If it also ends in need more data, the minimums stay, and the outcome is recorded as "hold by default: D3 not shown exceeded", never as hold or as D3 met, in `decision.md` and in the D3 KPI. It is a status-quo default, not evidence (below).

Each outcome's error is at most 0.025 at the boundary for one run (`math.md`, Results 3 and 4). The procedure with its follow-up spends more: with a follow-up of another 774 players, it holds with probability 0.033 and raises with 0.034 at a true share of 0.05. And it can end with the minimums kept when D3 is exceeded: at a true share of 0.06 a hold by default has probability 0.573, at 0.055 0.836 and at 0.065 0.274 (`math.md`, Result 8). A follow-up of another size computes these for its own $N$ in its registration. The 60- and 120-game secondaries and the per-key shares are named in `decision.md` whatever they show; they can motivate an experiment, never move this outcome.

The trade-offs this rule accepts, recorded now:

- The share is measured with exact peer rows and five keys, which make it a lower bound for real profiles, and without low-sample rows or the exemplar requirement, which make it an upper bound (section 2). A hold says the gate meets D3 for these keys, with a perfect benchmark, on the lab path, at 30 games, not for every profile.
- The 30-game primary mostly measures W1's and W9b's floor error; it cannot see W7.traps (`math.md`, Result 7). A raise may therefore point at the floor rather than the minimums, and section 0's next item follows the per-key secondaries.
- A second need more data keeps the minimums by default, even when D3 is exceeded: at a share a fifth above it, more often than not (above).
- The primary is at 30 games. A gate that holds at 30 and fails at 60 or 120 is not a problem with the minimums; the secondaries show it, and it goes to its own experiment on the floor.
- Clopper-Pearson is conservative: at a share near 0.05 the rule ends in need more data more often than a Wilson rule would.

### Stopping rules

- Early stopping: none. One run costs about a minute; a look would save nothing.
- Futility: none, for the same reason.
- Budget: the run aborts at the cap of section 0; an aborted run is a failed result, reported as one.

## 10. Analysis code

- Entry point: `lab/experiments/EXP-0013/analysis.py` (`python analysis.py --out DIR` writes `DIR/results.json`, with the `algorithm_id` it ran on, and `DIR/figures/`)
- Analysis code sha256: `4ab45a3c228ae1d68302487dfc772e421f5f4402026b707a1906e54c280202e7`

## 11. Deviations

None.

- 2026-12-02, a later correction, not a deviation: EXP-0038 tried one floor for every key and found none that meets D3 without hiding missed mates and early traps, so the floor stays at 0.02 (`lab/experiments/EXP-0038/decision.md`). Where `decision.md` leaves the floor's new value to EXP-0038 and `plain.md` says a new experiment will raise the bar, read that the bar was not raised, and that a floor for W1 and W9b alone is EXP-0039's.
- 2026-12-04, a later correction, not a deviation: EXP-0039 tried a floor for W1 and W9b alone and found none that meets D3, since W5's false flags take most of its room (`lab/experiments/EXP-0039/decision.md`). Where this record points to EXP-0039, read that it has run.
