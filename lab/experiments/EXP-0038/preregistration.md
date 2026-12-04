# EXP-0038: the ranking floor that keeps a clean player unflagged

- Status: pre-registered
- Issue: #218
- Author: the maintainer, with Claude (lane `exp/0038-ranking-floor`)
- Kind: comparison: a registered grid of ranking floors against the champion's, on one build, through the lab's floor identity (section 3)
- Follows: none. EXP-0013 decided raise and names this as its next item; it is not a follow-up under EXP-0013's own rule.
- Registered: the first commit that adds this file (`git log --diff-filter=A -- preregistration.md`).

## 0. Value case

- Decision it informs: the ranking floor of ADR 0101, `RANK_MIN_EXCESS_PER_GAME` (0.02 points a game, `backend/crates/profile-core/src/stats/priority.rs`). EXP-0013 found that on the champion 0.155 [0.130, 0.182] of clean synthetic players are shown a ranked weakness at 30 games, against D3's 0.05 (ADR 0119), and that the floor, not the minimum evidence, lets them through: W1 and W9b are past their minimums at 30 games and carry 92 of the 124 flags (`lab/experiments/EXP-0013/math.md`, Result 9).
- If the result is ship (section 9: the smallest grid floor whose 30-game clean share is shown to be at most 0.05, with no flaw type's detection shown to fall by 0.10 or more), we will ship that floor as a major algorithm version, after its own cli reproduces this run's flags at that floor (section 9), and D3 is met on the lab path at 30 games. The guard protects the two small flaws, W4.missed and W7.traps, at 80 games only: their 30-game tests are nearly vacuous (section 4). If it is "the floor costs detection" (the guard fails at that floor), the floor stays at 0.02, D3 stays failed on the scorecard, and the record gives the floor D3 would need and what it costs each flaw type in recall at 2, with intervals. If it is "no floor on the grid" (no floor up to 0.10 is shown to meet D3), the floor stays, D3 stays failed, and the record says the floor alone cannot meet D3 without hiding flaws that cost a player a game in ten. If it is "keep" (today's floor already meets D3 on these seeds, against EXP-0013), nothing ships and the disagreement goes to the decision.
- Expected cost: no engine, no database, no AI tokens. 17 floors, each a profile build and a ranking of 774 clean players at 30 and 60 games and of 600 flawed players at 30 and 80 games: 46,716 profile builds and 46,716 rankings through `cli lab profile` and `cli lab rank`. One run of this `analysis.py` took 771.9 seconds (12.9 minutes, 0.214 CPU-hours) of one core and peaked at 379.2 MB (section 6, `feasibility.out`). About two days of maintainer time.
- If it goes live (decided with the decision, ADR 0121 G16), it runs at `rerun: release`: the release arena re-runs 5.035 CPU-hours of live experiments today against its cap of 8, and 5.249 with this one. `per-pr` would also fit (0.485 of 1 today), but a constant that changes only with the ranking does not need a re-run on every pull request, and EXP-0013 already guards the 30-game share there. Its peak memory (G17) is provisional: 379.2 MB on the feasibility run, under the image's `algo-7.0.1` cli; the `run_peak_mem_mb` that `summary.md` declares is the registered run's own.
- Value score: impact 3 × uncertainty 2 ÷ cost 1 = 6
- Why: impact 3, because the floor decides what every new player reads first, and a floor that hides real flaws costs every flawed player. Uncertainty 2: EXP-0013 says the floor is the lever, but not where on the scale D3 is met, nor whether the benchmark's smaller flaws survive there. Cost 1: CPU minutes on synthetic counts.
- Cheaper alternative? None that decides. A floor read off EXP-0013's committed per-key counts would be picked after seeing them and would say nothing about detection. EXP-0001's flawed players (the issue's guard) are 6 a type, too few for any guard on a type to hold even when nothing changes (section 6, MATH.md K2); rebuilding them with more players needs the engine. The minimums are not the lever: EXP-0013, Result 9.
- Kill rule: if the floor is decided before the run (another experiment changes the ranking rule, or ADR 0119 drops D3), the experiment is closed unrun with that reason in `summary.md` and `lab/findings.md`.
- Compute budget: 46,716 `profile_calls` and 46,716 `rank_calls` (one of each a player, checkpoint and floor); cap 150%

## 1. Question

A player with no weakness beyond their peers' is told of one at their first report about one time in six on the lab path (EXP-0013). Which ranking floor, the smallest that does the job, keeps them unflagged at 30 games without hiding the flaws the benchmark is built to find?

A chess example: a club player who misses a short mate about half the time they have one, where their peers miss three in ten (the bench suite's `miss_mate` player), costs themselves about 0.06 points a game (`math.md`, Result 5). A floor above that would almost never rank the flaw for them, however many games they play; a floor well below it would, once the evidence is in. Somewhere between, the floor stops clean players' noise without stopping that player's real flaw, or it does not.

The floor is ADR 0101's: an estimate ranks only when its excess, `max(0, mean - median) × chances a game × points lost an event`, is at least the floor. Raising it removes the flags of estimates whose excess is small, whether that excess is noise (a clean player) or a real but small flaw.

## 2. Hypotheses

- H0: no floor on the grid both brings the 30-game clean share to 0.05 or below and keeps every flaw type's recall at 2 within 0.10 of today's.
- H1: some floor on the grid does both, and the smallest such floor is the one `decide` names.

The author wrote no expectation of the shares and computed none (section 6). Rival explanations of each outcome, and what separates them:

- The floor's noise for clean players is the whole story (EXP-0013's reading). Then the 30-game clean share falls steadily as the floor rises, W1's and W9b's flags fall with it, and the 60-game share falls too. Separated by the per-floor, per-key flags at 30 games (exploratory).
- The guard's binding flaws are the small ones by construction. The suite's W4.missed and W7.traps flaws cost 0.052 to 0.068 points a game across the bands (`math.md`, Result 5), inside the grid; W1, W9b and W5 cost 0.14 or more, above it. A floor near 0.06 must hide the two small flaws often; that is the trade-off this experiment measures, not a defect of the guard. Separated by the per-type differences at the chosen floor.
- Competing flags hide the target. Raising the floor also removes clean keys' false flags that outrank a flawed player's real one, which can raise recall at 2 (`math.md`, Result 2). The guard is paired, so a gain and a loss on the same type are both counted; the per-type tables give each.
- The emulation of the floor. The cli has no knob for the floor; the run varies it by scaling the benchmark rows' points lost an event (section 3, `math.md` Result 1). If the identity failed, the flags would not be the product's. Every estimate is checked against it at every floor, and the run stops on a violation.
- Lab path against production: EXP-0013's bounds hold here too. Exact peer rows and five keys push the clean share down against real profiles; the lab path's lack of the exemplar rule pushes it up (EXP-0013, section 2). A floor shown to meet D3 here meets it on the lab path, not for every real profile.
- Sampling noise: the intervals of section 8.

## 3. Algorithm versions compared

| Role | algorithm_id | What differs |
|---|---|---|
| Reference | `algo-7.1.0+655b988093e6` | – |
| Candidates | the same build at each grid floor | `recommendation.rank_min_excess_per_game` 0.02 → `f`, for `f` in 0.025, 0.030, ..., 0.100 (every 0.005) |

The grid: 0.020 (today's floor, the reference) and every 0.005 to 0.100, 17 floors, fixed here and never extended. Its bottom is today's floor, since the question is how far to raise it. Its top, 0.10 points a game, is five times today's, one game's result every ten games: it lies above the true excess of the suite's two small flaws (0.052 to 0.068) and below that of its W5 flaw (0.14), so the guard can fail inside the grid and the grid stops before it would hide a flaw of a game in seven. The step, 0.005, is about 3.5 Elo by ADR 0101's conversion (0.02 is about 14), finer than any difference a player would notice.

One value for every key, not one per key. The floor is in points a game, the one unit every key shares, and ADR 0101 sets it as the smallest cost worth a player's attention whatever the key; that W1 and W9b carry most of EXP-0013's flags says where the noise is, not that a point lost to W1 matters less. A per-key floor also cannot be emulated faithfully: scaling one key's rows changes the order of priorities between keys, which a product per-key floor would not (`math.md`, Result 1), so its recall at 2 would not be the product's. And it would be a search over a grid in several dimensions, whose selection error section 8's argument does not cover.

How the floor is varied without re-implementing the ranking. The cli has no knob for `RANK_MIN_EXCESS_PER_GAME`, and adding one would change `profile-core`, a product crate. The floor's only use is `excess >= RANK_MIN_EXCESS_PER_GAME` in `estimate_with_prior`, and `epl_per_event` of the benchmark row is used on the lab path only to compute the excess, which then scales the priority. So `analysis.py` `at_floor` multiplies every benchmark row's `epl_per_event` in a player's facts by `c = F / f`, where `F` is the cli's own floor, read from its manifest (`recommendation.rank_min_excess_per_game`). The production profile and ranking (`cli lab profile`, `cli lab rank`) then credit exactly the estimates whose unscaled excess is at least `f`, with every priority multiplied by `c`, so in the same order (`math.md`, Result 1). Nothing of the rule is computed in Python. The override is lab-only and covered on every estimate of the run: `Identity` compares each build at a floor with the reference build, unscaled. The posterior, its interval, the reason and the minimum evidence must be identical; the excess must be the reference's times `c` to a relative 1e-12; and `credible` must be the reference's `credible` and an unscaled excess of at least `f`. An estimate whose excess lies within 1e-9 of `f` may round either way and is counted (`identity.boundary_estimates`); any other violation stops the run, which is then a failed result. A clean player's flag must also be non-increasing across the grid (`math.md`, Result 2), or the run stops.

Before a shipped floor merges, its branch's own cli (the floor changed in `priority.rs`, the rows unscaled) runs this `analysis.py`'s arms at that floor on the registered seeds, and every flag and every top two must equal this run's at that floor; any difference voids the ship. That is the product's check of Result 1, not a new analysis.

The version. `main` is at `algo-7.1.0+655b988093e6`, which changed only `language.validator_digest` from `algo-7.0.1+e90f85190426` (`algorithm/CHANGELOG.md`): the profile and ranking are byte-identical, as the lab's golden responses show. The feasibility run used the image `rematch-lab:st`, whose cli is `algo-7.0.1`. The registered run uses an image built from the commit it runs on (`lab/README.md`), and `results.json` records the `algorithm_id` it used.

## 4. Primary metric and ground truth

- Primary metric (exactly one): at each grid floor, the share of the 774 clean players with a ranked weakness at 30 games, with its two-sided 95% Clopper-Pearson interval. What decides is the smallest floor whose interval's upper end is at most 0.05, by EXP-0013's own rule (its `decide`, imported: "hold").
- Guarded KPI (non-inferiority, ADR 0104): recall at 2 per flaw type, at 30 and at 80 games: the share of a type's flawed players whose flawed key is first or second in the ranked list. At the chosen floor, each of the ten (five types, two checkpoints) is compared with the reference floor on the same players. Ten tests guard less than ten things. At 30 games W7.traps can never rank, since its chances are fewer than its minimum evidence, and W4.missed seldom reaches its minimum (EXP-0013, `math.md`, Result 7): their 30-game tables are nearly all "found at neither", and those two tests pass whatever the floor does. The small flaws are protected by their 80-game tests. W1, W9b and W5 cost more than any floor on the grid (`math.md`, Result 5), so their tests mostly read the side-effects of competing flags. `results.json` reports each type's recall at the reference beside its difference and interval, at the chosen floor (`guard_at_floor`) and at every floor, so that a pass is read against it: the margin is absolute, and a loss just inside it is a large part of a type whose recall is low.
- Ground truth: the clean players have every key at the peers' rate, so any ranked weakness is false. A flawed player has one key at the odds over its peers of the bench suite's injected rate (`bench::suite::FLAWS`: hang 0.05 on W1, miss_mate 0.5 on W4.missed, opening_blunder 0.3 on W7.traps, low_clock_blunder 0.25 on W9b, no_convert 0.5 on W5), read against band B2's peers, and every other key at the peers' rate.
- Secondary metrics, confirmatory (reported whatever they show, deciding nothing): the 60-game clean share at every floor, with its 95% Clopper-Pearson interval, beside the primary, as the issue asks; the macro recall at 2 (the mean over the five types) at every floor and checkpoint.
- Secondary metrics, exploratory (uncorrected, deciding nothing): each key's ranked count at 30 games at every floor; the guard's paired tables and intervals at every floor, not only the chosen one; the identity's diagnostics (`boundary_estimates`, the largest relative error of the scaled excess).
- From the issue, changed: the guard reads 30 games as well as 80, since the first report is where the floor is chosen; and it uses EXP-0002's generator, not EXP-0001's engine-built players, whose 6 a type cannot hold a guard (section 6).

## 5. The minimum effect that matters

- Clean share: 0.025 either side of D3's 0.05, EXP-0013's. A floor whose share is 0.025 is one this design should show meets D3, and one at 0.075 is one it should not, as in EXP-0013.
- Guard margin: 0.10 in recall at 2, for each flaw type. It is EXP-0001's minimum effect: one flawed player in ten of a type no longer told of their flaw in their first two. Per type, not pooled, because the floor's risk falls on the small flaws (section 2): a pooled margin of 0.10 would let a floor hide half of one type.
- Grid step: 0.005 points a game, about 3.5 Elo (section 3).

## 6. Power analysis

- Method: the clean arm exactly, from the binomial law at one floor, and by simulating `decide` across the grid with flags coupled across floors as Result 2 makes them; the guard by simulating `decide` on paired multinomial tables (`power.py`, which calls `decide`; output `power.json`). No algorithm is called. Seeds: `power/clean`, `power/guard`.
- Inputs: the target 0.05 (ADR 0119); 774 clean players in 6 equal cells (EXP-0013's size); EXP-0013's measured 0.155 at today's floor as the start of each hypothetical shape of the clean share along the grid; the guard margin 0.10, its interval two-sided 90%; flaw-type recall at the reference 0.3 to 0.95, and 0.5 (the widest) for sizing.
- The clean arm. At one floor EXP-0013's rule holds with probability 0.9446 when the true share is 0.025, 0.7607 at 0.03, 0.2092 at 0.04 and 0.0178 at 0.05 (`power.json`). Across the grid, the chance that the chosen floor's true share is above 0.05 is at most 0.025 whatever the shape (`math.md`, Result 3); simulated, it is 0.0025 (linear from 0.155 to 0.01), 0.0 (halving every step), 0.0032 (linear to 0.04, where no floor is chosen 0.785 of the time) and 0.012 when the share sits at 0.051 from the third floor on. When some floor has a true share at most 0.025, the chosen floor is at or below it with probability 0.9982 and 0.9948 in the first two shapes.
- The guard. Players a type: the smallest multiple of the 6 cells at which the guard passes with probability at least 0.90 when the two flaws inside the grid's reach (W4.missed and W7.traps at 80 games) each churn by 0.10, 0.05 lost and 0.05 gained, with recall 0.5. That is 20 a cell, 120 a type, 600 flawed players: the guard then passes with probability 0.9267. A type that loses 0.10 (the margin) passes 0.0437 to 0.0875 of the time over recalls 0.3 to 0.95; at recall 0.5 a loss of 0.15 passes 0.0008 of the time and one of 0.20, 0.0003.
- Why 90% and not the template's 80%. Newcombe's paired interval is approximate, and with every discordant player a loss it is too narrow. At 80% and 120 a type, a type at the margin passes 0.084 to 0.145 of the time over recalls 0.3 to 0.95, above the 0.10 an 80% interval promises; at 90% it passes at most 0.0875. The first draft of `power.py`, at 80%, showed this, and the level was set from it before any run of `analysis.py`.
- Sensitivity at 120 a type: churn of 0.20 with no net loss on the two flaws, pass 0.6288; a net loss of 0.05 on both (0.075 lost, 0.025 gained), pass 0.3265; churn of 0.10 on all ten tests at recall 0.5, pass 0.6815. At 90 a type the pass rate with the registered churn is 0.814, and the margin's false pass reaches 0.108.
- K2's limit. With EXP-0001's 6 players a type, 5 of 6 found and nothing changed, the guard's 90% interval is [-0.2072, 0.2072]: it fails the 0.10 margin with no change at all. EXP-0001's suite can only run this guard by never passing it, which is why the guard uses the generator.

Disclosure: what the author ran or read before this registration.

1. Read EXP-0013's committed results, which the issue quotes: 0.155 at 30 games, W1 and W9b's 92 of 124 flags, 0.350 at 60 games. They are the reason for this experiment and the start of `power.py`'s shapes; they are of today's floor only.
2. While choosing the grid, the author reasoned roughly that a clean W1 or W9b estimate whose 80% range clears the peers' median has an excess of about 0.03 points a game at 30 games (the posterior's spread times the chances a game times 0.3). No share, at any floor, was computed from it. The grid's ends were set by today's floor and by the guard flaws' true excesses (section 3), which are computed from EXP-0002's constants and the suite's rates in `math.md`, Result 5.
3. `power.py`, three times: with the guard at 80% (it showed the excess passes at the margin above); then at 90% with the scenarios as registered; then once more, after the feasibility run, with the 80% comparison added and a key renamed, giving the committed `power.json` (the figures it shares with the second run are identical). Between the first and second, a scratch script outside the repository simulated the Newcombe interval's pass rate at the margin at 80% and 90% on a grid of players and recalls; it calls no algorithm. The guard's size, 20 a cell, was in `analysis.py` before the first `power.py` run and is what the registered criterion picks.
4. An import of `analysis.py` in the lab image that printed the grid, the budget, the guard's odds per key, the seed names and `decide` on all-zero counts ("keep"); no algorithm call.
5. `analysis.py` once, through `rematch_lab.experiments.run_measured`, into a temporary directory inside the container, printing only its exit status, the `compute` record, the peak memory and the wall time, which `feasibility.out` keeps as printed: exit 0, every budgeted call spent and none more, 379.2 MB, 771.9 seconds. Exit 0 also says the identity and the monotonicity held on every estimate and clean player, since either failing stops the run; nothing else was learnt. It drew the seeds then registered, in the namespace `EXP-0038`, so the results of the whole selection existed once, unread, in that directory, and went with it. Those seeds are retired: a run of the full rule on them before registration breaches ADR 0106's order however its output was handled, and for a rule that chooses among the grid's floors the realised counts near the boundary are what decide (`review.md`, part one, concern 1). The registered run draws from the namespace `EXP-0038/registered`, which nothing drew before the freeze. Any further run of `analysis.py` before the freeze prints only its exit status, budget and memory, and draws from a scratch namespace, never the registered one. It used `rematch-lab:st` (cli `algo-7.0.1+e90f85190426`), whose profile and ranking are those of `algo-7.1.0` (section 3).
6. `math_check.py`, several times while it was written, and its mutants (`math.md`); they print no share and no recall of the run, since nothing there calls the algorithm.

No constant of `analysis.py` changed after the feasibility run. After the runs the Python files were formatted (`ruff format`) and their line endings normalised to LF, which changes no behaviour.

## 7. Design

- Unit of analysis: the player. A clean player gives one flag a checkpoint and floor; a flawed player one hit a checkpoint and floor. A player's floors are the same games, so they are paired, never pooled as independent; a player's checkpoints are nested (the first 30 of 60 or 80 games) and never pooled.
- The clean arm: EXP-0013's design unchanged, through its frozen `analysis.py` (`load_generator`, `cells`, `clopper_pearson`, `decide`): EXP-0002's generator at $\rho = 1$, bands B1, B2 and B3, dispersion none or a design effect of 1.5 for W1 and W9b, two games a day, 129 players a cell, 774 in all.
- The guard arm: the same six cells, 20 players a cell for each of the five flaw types (100 a cell, 600 in all), drawn with EXP-0002's own `chances` and `events` (`simulate_guard`): the flawed key at odds $\rho_k$ over its band's peers, $\rho_k$ = the odds of the suite's rate over the odds of band B2's peer rate (W1 13.105, W4.missed 2.333, W7.traps 3.857, W9b 16.333, W5 5.667), every other key at $\rho = 1$. 80 games are drawn, built at 30 and 80.
- Pairing and blocking: every floor sees the same players, and the guard's comparison is paired per player. The cells are equal strata in both arms.
- Seeds: the clean arm draws through EXP-0002's `simulate_cell` with `SEED_NS` set to `EXP-0038/registered`: `players/B1/1.0/none`, `players/B1/1.0/de1.5`, `players/B2/1.0/none`, `players/B2/1.0/de1.5`, `players/B3/1.0/none` and `players/B3/1.0/de1.5`, in the `EXP-0038/registered` namespace, new draws (EXP-0013's were in its own; the namespace `EXP-0038`, which the feasibility run drew, is retired, section 6). The guard draws, in the same namespace, from `guard/B1/none`, `guard/B1/de1.5`, `guard/B2/none`, `guard/B2/de1.5`, `guard/B3/none` and `guard/B3/de1.5`. `power.py` draws only from `power/clean` and `power/guard`, and `math_check.py` only from `math_check/simulation`, both in the namespace `EXP-0038`; they call no algorithm and share no name with the arms. No other randomness.
- Development and confirmatory data: none to develop on. The floor is not tuned on any seed: the grid is fixed and `decide` picks from it once.
- Held fixed: `min_evidence`, `n0` and `MIN_GAMES` (the issue's scope); the 80% credible range of the floor; EXP-0002's chances a game, peer rates, exact peer rows (40 players, not low-sample) and W5's evaluation baseline; the schedule and the build's clock.
- Data: no file but code. `inputs.sha256` lists `../EXP-0013/analysis.py` and `../EXP-0002/analysis.py`, which this imports. No real player's games.
- Leakage controls: not a predictive question.
- Reuse: EXP-0013's runner pieces and rule, and EXP-0002's generator, by checksum. No draws are reused.

## 8. Analysis plan

- Model or test: none fitted. At each floor and checkpoint, the count of clean players flagged out of 774, and for each flaw type and checkpoint the paired table (found at the floor and at the reference, at one only, at neither) of its 120 players.
- Effect size: the clean share at 30 games with its 95% Clopper-Pearson interval at every floor, which decides through the smallest floor whose upper end is at most 0.05, and its Wilson 95% interval, reported. The 60-game share likewise, reported. For the guard, each type's paired difference in recall at 2 (floor minus reference) with its two-sided 90% Newcombe interval (method 10, `rematch_lab.stats.newcombe_paired`); a type holds when the lower end lies above -0.10.
- Multiple comparisons. The clean criterion is read at 17 floors without correction, and that is valid: a clean player's flag can only switch off as the floor rises (Result 2), so the counts are non-increasing along the grid on the same players, and choosing a floor whose true share is above 0.05 requires the single test at the highest such floor to hold. Its probability is at most 0.025 (`math.md`, Result 3). The guard is tested once, at the chosen floor: the clean players who choose it are independent of the flawed players who test it, so conditional on the choice it is a test at a fixed floor (Result 6). Its ten tests must all hold (an intersection-union test, Berger 1982), so the chance of passing when some type loses the margin is at most one test's, not ten times it. The guard is not searched upward from a failed floor: each further floor tried would spend the guard's error again. The exploratory per-floor guard figures are uncorrected and decide nothing.
- Diagnostics: the run stops if the `algorithm_id` changes between calls, a response is out of order, the identity is violated away from a floor's own value, or a clean player's flag rises with the floor; it aborts at the budget's cap.
- Exclusions and missing data: none. Every player is in every denominator.

## 9. Decision rule

The rule is `decide` in `analysis.py`. Let the candidate be the smallest grid floor whose 30-game clean count EXP-0013's rule holds (95% Clopper-Pearson upper end at most 0.05).

- Ship the candidate: a candidate exists, it is above today's 0.02, and at it all ten guard tests hold (each type's 90% Newcombe lower end above -0.10 at 30 and at 80 games). The floor ships as a major algorithm version once its own cli reproduces this run's flags and top twos at that floor (section 3), with its `algorithm/CHANGELOG.md` entry and an ADR amending ADR 0101. Since the ranking rule changes, the ship also renames `RANKING_VERSION` in `priority.rs` from `rank-v1` to `rank-v2`, as its doc comment requires ("a change to the rule is a new name"): the constant and the floor change in one commit, `cli algo manifest --write` regenerates `algorithm/manifest.json` (both are manifest components), `algo::VERSION` takes the major bump with the entry, and the replay goldens are regenerated, as the changelog's policy says for a major version.
- The floor costs detection: a candidate exists above 0.02 and some guard test fails. Nothing ships; the floor stays at 0.02 and D3 stays failed. The decision reports the candidate and each type's difference with its interval, and says whether the loss is shown (the upper end below zero) or only not ruled out.
- No floor on the grid: no floor up to 0.10 is held. Nothing ships; D3 stays failed; the floor alone cannot meet D3 without hiding flaws of a game in ten, and the next lever is not the floor.
- Keep: the candidate is 0.02 itself. Nothing ships, D3 is shown met on these seeds, and the decision records the disagreement with EXP-0013.

There is no "need more data" and no follow-up: each outcome is an action. Ties are settled now: the clean criterion is EXP-0013's (upper end at most 0.05, so equal holds), a guard test holds only when its lower end is strictly above -0.10, and the smallest floor wins.

Errors (`math.md`, Results 3, 6 and 7). A floor whose true 30-game clean share is above 0.05 is shipped with probability at most 0.025. A floor at which some type's true recall falls by 0.10 or more is shipped with probability at most about 0.09 (the simulated pass rate at the margin; Newcombe's interval is approximate). Together, at most about 0.11.

The trade-offs this rule accepts, recorded now:

- The chosen floor is the smallest shown to meet D3, not the smallest that does: with 774 players a floor whose true share is 0.04 is held only 0.21 of the time, so the rule tends to choose a step or two above the true smallest. That is the price of the 0.025 error.
- The guard tolerates a loss of up to 0.10 a type, and it is tested only where it is needed. A floor above a failed candidate could pass it (competing flags removed), but the rule does not look, and "the floor costs detection" can stand for a floor that a wider search would have shipped.
- The guard's binding flaws are the suite's two small ones (W4.missed and W7.traps, 0.052 to 0.068 points a game), and only their 80-game tests can bind: at 30 games W7.traps cannot rank and W4.missed seldom does, so those two tests are nearly vacuous (section 4). The margin is absolute: a type whose recall is low at the reference can lose much of it within the margin, which is why the decision reads each pass against the reference recall. A shipped floor below them can still hide some of their players at 30 or 80 games, within the margin. Flaws smaller than the suite's are not in the guard: a floor of `f` hides any flaw whose cost is below `f` by design.
- The 60-game clean share may stay above 0.05 at a floor that meets D3 at 30 games. It is reported and decides nothing.
- All of EXP-0013's lab-path bounds carry over (section 2).

### Stopping rules

- Early stopping: none. One run costs about 13 minutes of one core; a look would save little and would complicate the selection argument.
- Futility: none, for the same reason.
- Budget: the run aborts at the cap of section 0; an aborted run is a failed result, reported as one.

## 10. Analysis code

- Entry point: `lab/experiments/EXP-0038/analysis.py` (`python analysis.py --out DIR` writes `DIR/results.json`, with the `algorithm_id` it ran on, and `DIR/figures/`)
- Analysis code sha256: `ea7f3584f3527fdab5876063b5bdb5b3b047c33fd44d493be960b0354454f134`

## 11. Deviations

None.

- 2026-12-04, a later correction, not a deviation: EXP-0039 tried a floor for W1 and W9b only, under the three conditions of `math.md`, Result 9, and found none that meets D3 (`lab/experiments/EXP-0039/decision.md`). Result 9a's figure for the share no such floor moves, 0.021 to 0.026, was one sample's: EXP-0039 measured 0.036 [0.028, 0.047], almost all of it W5. Where `summary.md` and `decision.md` name EXP-0039 as next, read that it has run.
