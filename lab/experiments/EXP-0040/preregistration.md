# EXP-0040: W5's false weaknesses on clean players

- Status: pre-registered
- Issue: #230
- Author: the maintainer, with Claude (lane `exp/0040-w5-clean-flags`)
- Kind: comparison: W5 under the champion's prior rule at its evaluation baseline, against today's flat prior, on one build, through the lab's two-row emulation (section 3)
- Follows: none. EXP-0039 decided "no floor on the grid" and names this as its next item, with its `math.md#Result 11`; it is not a "need more data" follow-up.
- Registered: the first commit that adds this file (`git log --diff-filter=A -- preregistration.md`).

## 0. Value case

- Decision it informs: whether W5 (failing to convert a winning position) is estimated with the prior every other key has, the champion's `{pooled_rate, n0}` worth at most two of the player's games (EXP-0006, ADR 0110), centred on W5's evaluation baseline, instead of today's flat `Beta(1, 1)`. In the product that is one line of `priority.rs`: `estimate_weakness_against_model` passes no prior override instead of `Some((0.5, 2.0))`. Every other key, the floor, the minimum evidence and `MIN_GAMES` stay as they are. EXP-0039 found W5 ranked for 52 of 1,536 clean players at 30 games (0.034), the same at every W1 and W9b floor, and for 222 at 60 games (0.145) (`lab/experiments/EXP-0039/results.json`).
- Why this lever (`math.md`, Result 1). At 30 games a clean player can be flagged on W5 only with at least 15 W5 chances, which about one in six has (0.1754). Of those, today's flat prior lets the 80% interval clear the baseline for about 0.147 on the planning model, against the 0.10 a calibrated test would allow. It adds a pseudo-event at 1/2 against a baseline of 0.15, with only 15 to 30 chances. The floor plays no part: any W5 estimate whose interval clears the baseline at 30 games already costs at least 0.068 points a game. So a W5 floor cannot move the 30-game share without hiding a 0.06 flaw. A larger minimum evidence only moves the false flags from the first report to the second (at 20 chances the model's 30-game share is 0.0004, but its 60-game share is still 0.1134). The prior is the cause, and the candidate removes it.
- If the result is "ship" (section 9: the candidate's W5 share of clean players at 30 games shown at most 0.02, and the recall at 2 of a W5 flaw costing 0.06 points a game in every band not shown to fall by 0.10 or more at 80 games), we will ship the candidate as a major algorithm version. That happens after a product branch's own cli reproduces this run's flags and top twos (section 3), with its `algorithm/CHANGELOG.md` entry and an ADR amending ADR 0101, which set W5's flat prior; `RANKING_VERSION` becomes `rank-v2`. D3 stays failed even then: W1 and W9b alone flag about 0.11 of clean players (EXP-0039, `math.md#Result 11`), which no W5 change moves (`math.md`, Result 2). What ships is about half of W5's false flags at the first report, and at the second. If it is "the prior costs detection", nothing ships. The record gives the cut in W5's clean share and the loss in recall at 2 at 80 games, with their intervals, and W5's false flags go to a lever that does not touch its estimate, the evidence an estimate needs (EXP-0010, #105). If it is "not enough", nothing ships. The record gives the candidate's share, and the prior is retired as W5's route to its part of D3.
- Can it reach the 0.01 that `math.md#Result 11` of EXP-0039 powers at 1,536 players? Not on the planning model. The candidate's 30-game share is 0.0121 on the model and 0.0160 calibrated to EXP-0039's measured W5 share: it about halves today's, it does not cut it to a third. At 1,536 players such a halving would be shown at most 0.02 with probability 0.15 (`math.md`, Result 4). So the clean arm is eight times EXP-0039's, 12,288 players, which shows a share of 0.016 at most 0.02 with probability 0.9113. Players are cheap here: two builds a player and checkpoint, not seventeen.
- Predicted outcome, from the planning model (`math.md`, Results 3 and 7). The candidate's W5 share at 30 games is shown at most 0.02 with probability about 0.91 to 1.0. The guard decides the rest. On the model the candidate loses 0.081 of the flaw's 80-game detections, inside the 0.10 margin but close to it. If the run's loss is the model's, "ship" has probability about 0.78 to 0.86, "the prior costs detection" about 0.14, and "not enough" 0 to 0.09. If the loss is 0.01 larger, "the prior costs detection" rises to about 0.59 to 0.64 and "ship" falls to about 0.32 to 0.36. These are a model's figures and one calibration sample's. The run measures what they only predict.
- Why run it. The outcome is open: the margin sits close to the modelled loss, and which side the run falls on decides whether W5 changes for every player. Either way the record says what in W5's estimate flags a clean player, which the issue asks for. It also measures today's W5 share at 30 and 60 games at eight times EXP-0039's precision.
- Expected cost: no engine, no database, no AI tokens. 12,288 clean players at 30 and 60 games and 1,536 W5-flawed players at 30 and 80, each built and ranked in both arms: 55,296 profile builds and 55,296 rankings through `cli lab profile` and `cli lab rank`. At EXP-0039's measured rate (64,464 of each in 882 seconds of one core), about 13 minutes of one core, under 1 GB. The feasibility run on scratch seeds is still due and will replace this estimate (section 6). About two days of maintainer time. No product branch is needed to run it (`math.md`, Result 2); one is built only to ship.
- If it goes live (decided with the decision, ADR 0121 G16), it runs at `rerun: release`: the estimate changes only with W5's prior, and EXP-0013 guards the 30-game share on every pull request.
- Value score: impact 3 × uncertainty 2 ÷ cost 1 = 6
- Why: impact 3, because W5 is ranked for about one clean player in seven at 60 games, the most common false weakness of all there (EXP-0039: W5 222 of 1,536, W4.missed 123, W1 112, W9b 95), and the change halves it for every player. Uncertainty 2: the criterion on the clean arm is likely met, but the guard's outcome turns on a loss the model puts just inside the margin. Cost 1: CPU minutes on synthetic counts.
- Cheaper alternative? None that decides. The planning model answers the clean arm closely, but it is a transcription of the estimate, not the product: it misses the top-two competition with the other keys, and it under-predicts EXP-0039's measured W5 share by a quarter and over-predicts EXP-0038's. A decision on the product's estimate that rests on it would rest on a re-implementation, which the lab forbids (`lab/experiments/README.md`). EXP-0038's and EXP-0039's records count W5's flags but test no W5 change.
- Kill rule: if W5's estimate changes before the run (another experiment ships a W5 prior, ADR 0101 replaces W5's evaluation baseline, or ADR 0119 drops D3), or if EXP-0010 (#105) or EXP-0026 (#127) registers a ranking quantity that replaces the 80% interval W5 is flagged by, the experiment is closed unrun with that reason in `summary.md` and `lab/findings.md`.
- Compute budget: 55,296 `profile_calls` and 55,296 `rank_calls` (one of each a player, checkpoint and arm); cap 150%

## 1. Question

A player with nothing wrong in converting won positions is told "you don't convert winning positions" at their first report about one time in thirty, and at their second about one time in seven (EXP-0039). Why does W5's estimate flag them, and does giving W5 the prior every other key has, centred on what the evaluation predicts, remove most of those flags without hiding real conversion failures?

A chess example: a club player reaches a winning position in about two games in five. Across 30 games that is about 12 winning positions, of which they let about two slip, the 15% the evaluation predicts of a position at +85 win percentage. W5 cannot judge 12 chances (it needs 15). At 60 games they have about 24 chances and let about four slip. Today's flat prior adds one imagined slip and one imagined conversion, a guess of 50%, to those 24, which lifts the estimate towards 50% and lets its interval clear 15% by chance more often than it should. The candidate adds the evaluation's 15% instead, worth about two games of their own play.

The candidate is the champion's prior rule (`prior_strength`, EXP-0006): the prior is W5's baseline rate with strength `min(n0[W5], 2 × n / games)`, where `n0[W5]` is 30 chances. W5's comparison, its excess, the floor and its minimum evidence are unchanged.

## 2. Hypotheses

- H0: under the candidate, W5's 30-game clean share is above 0.02, or the recall at 2 of a W5 flaw costing 0.06 points a game falls by 0.10 or more at 80 games.
- H1: the candidate brings W5's 30-game clean share to 0.02 or below, and the recall at 2 of that flaw falls by less than 0.10 at 80 games. The planning model puts the share at about 0.012 to 0.016 and the loss at about 0.08.

Rival explanations of each outcome, and what separates them:

- The evidence gate, not the prior, sets the 30-game share. Then the candidate moves the 30-game share little while the 60-game share, where the gate is open, falls. Separated by the 30- and 60-game paired W5 tables and the evidence counts (`w5_evidence_met`), reported.
- The model's calibration. EXP-0039's measured W5 share was 1.32 times the model's. The reference arm measures today's share at 12,288 players, which says whether the model or that sample was off.
- Competing flags hide the target. A clean W1 or W9b flag that outranks W5 lowers recall at 2 in both arms alike. The guard is paired, and each arm's recall is reported, by band.
- The emulation. The cli has no knob for W5's prior. The run serves W5's own baseline row as its benchmark row, which `compute_estimates` estimates with the champion's prior. `math.md`'s Result 2 proves that the ranking is then the product candidate's exactly. Every player is checked against it, and the run stops on a violation.
- Lab path against production: EXP-0013's bounds hold. In production W5's baseline is `0.15 / e`, from the player's own score lost per failure, while the generator fixes `e = 1`. A drawish player's baseline is higher, and the prior's centre moves with it.
- Sampling noise: the intervals of section 8.

## 3. Algorithm versions compared

| Role | algorithm_id | What differs |
|---|---|---|
| Reference | the build the registered run uses (`algo-7.1.1+1a3f62c8ec48` or a later one whose profile and ranking are byte-identical; `results.json` records it) | – |
| Candidate | the same build, with W5 estimated against its evaluation baseline under the champion's prior rule | W5's prior: `(0.5, 2.0)` (flat) → `{baseline rate, min(30, 2 n / games)}`; nothing else |

How the candidate is run without changing a product crate (`math.md`, Result 2). `compute_estimates` estimates a key with a row in `reference` by `estimate_weakness`, the champion's prior rule against that row, and only a key without one by `estimate_weakness_against_model`, the flat prior against its evaluation baseline. `candidate` in `analysis.py` copies W5's own baseline row from `model_reference` into `reference`, and changes nothing else. `cli lab profile` then gives W5 the estimate a product build with the one-line change would give, bit for bit, except the mark `model_baseline`, which the ranking never reads. Every other key's estimate is the reference arm's. `cli lab rank` ranks it. No number is scaled, so there is no floating-point boundary. Every estimate is one the cli returned; nothing of the estimate or the ranking is computed in Python.

`Identity` checks that on every player of the run: every other key's estimate is identical; W5's data, benchmark, evidence, trainability and reason are identical; the reference is marked `model_baseline` and the candidate is not; the reference's posterior is the flat prior updated by the counts, and the candidate's is `{0.15, min(30, 2 n / games)}` updated by the same counts, both to a relative 1e-12. Any violation stops the run, which is then a failed result.

Before a shipped change merges, a product branch's own cli (the override removed in `priority.rs`, the facts unchanged) runs this `analysis.py`'s reference arm on the registered seeds. Its W5 flags and every top two must equal this run's candidate arm, or the ship is void.

The version. The registered run uses an image built from the commit it runs on (`lab/README.md`), and `results.json` records the `algorithm_id` it used.

## 4. Primary metric and ground truth

- Primary metric (exactly one): the share of the 12,288 clean players whose ranked list at 30 games holds W5, in the candidate arm, with its two-sided 95% Clopper-Pearson interval. It decides through its upper end: at most 0.02, that is at most 215 of 12,288 (`math.md`, Result 4).
- Guarded KPI (non-inferiority, ADR 0104): recall at 2 of a W5 flaw at 80 games, the share of the 1,536 W5-flawed players whose ranked list has W5 first or second, candidate against reference on the same players. Results.json reports both recalls beside the difference and its interval, so a pass is read against the reference recall.
- Ground truth: a clean player has every key at the peers' rate and W5 at the evaluation baseline, 0.15, so any W5 flag is false. A guard player has W5 at 0.30, whose true excess over the baseline, `(0.30 − 0.15) × 0.4 chances a game × 1.0`, is 0.06 points a game in every band (W5's baseline does not depend on the band), and every other key at the peers' rate.
- The 30-game guard test is reported, not decided on. At 30 games no W5 flaw of any size is found more often than 0.1754, the share with 15 chances. On the model the reference recall is 0.117 and the candidate's loss 0.026, so it can fail only by losing most of what it can ever find (`math.md`, Result 5). `results.json` marks it `informative` when its reference recall is above 0.10, as EXP-0039 did, and the decision reports it as weak evidence either way.
- Secondary metrics, confirmatory (reported whatever they show, deciding nothing): the reference arm's W5 share at 30 games; both arms' W5 shares at 60 games; the paired W5 table on the clean players at 30 and 60 games, with its 95% Newcombe interval; each arm's share of clean players with any ranked key at 30 games (D3), and the share flagged by a key other than W5, which no W5 change moves.
- Secondary metrics, exploratory (uncorrected, deciding nothing): each key's ranked count per arm and checkpoint; the clean players meeting W5's evidence and W5's credible counts per arm; the guard's recall per band; the identity's diagnostics (players checked, the largest relative error of the posterior's shapes).
- From the roadmap issue, changed: the primary metric decides through a bar, 0.02, the one EXP-0039's Result 11 named, at a size that can show it (section 6); the guard's flaw is drawn with EXP-0002's primitives at the rate whose true excess is 0.06 in every band, as EXP-0039's were, not by EXP-0002's odds ratio; and the guard's margin is 0.10, EXP-0039's.

## 5. The minimum effect that matters

- W5's bar: 0.02 at 30 games. D3 is 0.05 for every key together (ADR 0119). In EXP-0039 W4.missed and W7.traps flagged 4 of 1,536 at 30 games (0.003), so a W5 share of at most 0.02 leaves at least about 0.027 for W1 and W9b, whose change is another experiment's. A W5 share above 0.02 would take more than two fifths of D3 alone. EXP-0039's Result 11 set this bar for a W5 experiment before this design existed.
- Guard flaw: a W5 flaw whose true excess is 0.06 points a game, in every band, EXP-0039's guard size: the cost in band B2 of the suite's two smallest flaws, a missed mate and an early trap (EXP-0038 `math.md`, Result 5). The candidate's reach covers it: on the model it loses 0.081 of its 80-game detections. A smaller W5 flaw loses more (about 0.10 to 0.11 at 0.02 to 0.05 points a game, on the model) and is not protected.
- Guard margin: 0.10 in recall at 2, EXP-0001's, EXP-0038's and EXP-0039's: one flawed player in ten no longer told of their flaw in their first two.

## 6. Power analysis

- Method: the clean arm exactly, from the binomial law; the guard by simulating `decide` on paired multinomial tables; the predicted outcome by simulating `decide` on both (`power.py`, which calls `decide`; output `power.json`). The planning shares and the guard's table come from a model of W5's estimate on the lab path (`power.py`, `w5_flags`), which `math_check.py` checks against a per-player transcription of `priority.rs` on 5,400 estimates. No algorithm is called. Seeds: `power/model`, `power/simulation`, in the namespace `EXP-0040`.
- Inputs: the bar 0.02 and the margin 0.10 (section 5); the model's candidate share at 30 games, 0.0121, and today's, 0.0256; EXP-0039's measured W5 share, 52 of 1,536 (0.0339), whose ratio to the model's, 1.3224, gives the planning share 0.0160; the model's guard table at 80 games, recall 0.8163 today and 0.7354 with the candidate, a loss of 0.0810 and no gain.
- The clean arm's size. The smallest number a cell, in 6 equal cells and steps of 256 up to 3,072, at which the criterion holds with probability at least 0.90 at the planning share, for that size and every larger one on the list: 2,048 a cell, 12,288 players, where the criterion holds at counts up to 215. The 0.90 rather than 0.80 is because the planning share rests on one sample's calibration. At 12,288 players the criterion holds with probability 1.0, 0.9994, 0.9113 and 0.3533 at a true share of 0.012, 0.014, 0.016 and 0.018, and 0.0238 at 0.02. At EXP-0039's 1,536 it would hold 0.15 of the time at 0.016.
- The guard's size. The smallest of 64, 128, 192, 256, 320, 384 and 512 a cell at which the guard passes with probability at least 0.80 at the model's table and a pure loss of exactly the margin passes at most 0.10 of the time at reference recalls of 0.6, 0.7, 0.8 and 0.9: 256 a cell, 1,536 players. It passes the model's table 0.869 of the time and the margin at most 0.067. At 128 a cell it would pass the model's table 0.60 of the time: a guard that small would fail a candidate inside the margin often.
- The predicted outcome (`math.md`, Result 7): "ship" 0.78 to 0.86 and "the prior costs detection" 0.14 at the model's loss; "ship" 0.32 to 0.36 and "the prior costs detection" 0.59 to 0.64 at a loss 0.01 larger; "not enough" 0 to 0.09.

Disclosure: what the author ran or read before this registration.

1. Read EXP-0039's and EXP-0038's committed records, including the W5 counts above (EXP-0039 `per_floor[].clean_by_key`: 52 at 30 games and 222 at 60, the same at every floor; EXP-0038: 16 of 774), both experiments' guard tables, EXP-0038's review of W5's prior and median, and EXP-0013's. They are the reason for this experiment and the source of the calibration. No W5 share under any change was in them.
2. A model of W5's estimate, in the lab image, in scripts outside the repository, on the scratch namespace `EXP-0040/scratch` (names under `diagnosis/`), calling no algorithm. It printed the model's W5 flag shares for clean players at 30, 60 and 80 games under today's rule, the candidate, Jeffreys' prior, the baseline at an uncapped `n0`, the flat prior without the dispersion, floors of 0.03 to 0.06 and minimum evidence of 20 and 25; the evidence share; the smallest excess of a flagged estimate, and of any estimate on the raw counts by enumeration; and the flag shares of W5 flaws at true rates 0.20 to 0.40 under today's rule and the candidate. This is the diagnosis of Result 1 and the choice of the lever. The guard flaw's size was not chosen from it: it is EXP-0039's 0.06, fixed by section 5's precedent. The margin is EXP-0039's.
3. `power.py`, three times. The first chose the clean size with a power of 0.80, 1,792 a cell. The criterion was then raised to 0.90, because the planning share rests on one calibration sample, which made the design larger, 2,048 a cell. The guard's criterion was not changed. The third run, after a fix of how the model floors a posterior shape of exactly 0, gave a byte-identical `power.json`.
4. `math_check.py`, several times while it was written, and its five mutants (`python -m rematch_lab.mutants experiments/EXP-0040`: no problems). They print no share and no recall of the run, since nothing there calls the algorithm.
5. A smoke run of `analysis.py`, not the feasibility run: 2 players a cell in both arms, one player a cli call, on the scratch namespace `EXP-0040/scratch`, its output written to a container's temporary directory and discarded, printing only its exit status, 0. Exit 0 says the identity of section 3 held on those few players. Nothing else was learnt. The registered namespace `EXP-0040` was drawn by nothing.

The feasibility run (`analysis.py --scratch` through `rematch_lab.experiments.run_measured`, printing only its exit status, budget, memory and wall time to `feasibility.out`) is still due, before the freeze.

## 7. Design

- Unit of analysis: the player. A clean player gives one W5 flag an arm and checkpoint; a flawed player one hit an arm and checkpoint. A player's arms are the same games, so they are paired, never pooled as independent; a player's checkpoints are nested (the first 30 of 60 or 80 games) and never pooled.
- The clean arm: EXP-0013's design, through its frozen `analysis.py` (`load_generator`, `cells`, `clopper_pearson`), at eight times EXP-0039's size: EXP-0002's generator at $\rho = 1$, bands B1, B2 and B3, dispersion none or a design effect of 1.5 for W1 and W9b, two games a day, 2,048 players a cell, 12,288 in all, built at 30 and 60 games.
- The guard arm: the same six cells, 256 players a cell, 1,536 in all, drawn with EXP-0002's own `chances` and `events` (`simulate_guard`): W5 at 0.30 (`guard_theta`), every other key at $\rho = 1$. 80 games are drawn, built at 30 and 80.
- Pairing and blocking: both arms see the same players, and every comparison is paired per player. The cells are equal strata in both arms.
- Seeds: the registered namespace is `EXP-0040`, drawn by nothing before the freeze. The clean arm draws through EXP-0002's `simulate_cell` with `SEED_NS` set to it: `players/B1/1.0/none`, `players/B1/1.0/de1.5`, `players/B2/1.0/none`, `players/B2/1.0/de1.5`, `players/B3/1.0/none` and `players/B3/1.0/de1.5`. The guard draws, in the same namespace, from `guard/B1/none`, `guard/B1/de1.5`, `guard/B2/none`, `guard/B2/de1.5`, `guard/B3/none` and `guard/B3/de1.5`. A feasibility run (`--scratch`) draws the same names in the namespace `EXP-0040/scratch`, that is under `scratch/`, and never the registered ones. `power.py` draws only from `power/model` and `power/simulation`, and `math_check.py` only from `math_check/simulation`, all in the namespace `EXP-0040`; they call no algorithm and share no name with the arms. No other randomness.
- Development and confirmatory data: the lever was chosen on the planning model alone (section 6, disclosure 2), never on the cli's output. There is one candidate and nothing is tuned.
- Held fixed: every key but W5, with its row and prior; W5's evaluation baseline, its excess, its minimum evidence and `n0`; the floor, `MIN_GAMES` and the 80% credible range; the champion's prior rule; EXP-0002's chances a game, peer rates and exact peer rows; the schedule and the build's clock.
- Data: no file but code. `inputs.sha256` lists `../EXP-0013/analysis.py` and `../EXP-0002/analysis.py`, which this imports. No real player's games.
- Leakage controls: not a predictive question.
- Reuse: EXP-0013's runner pieces and interval, EXP-0002's generator, by checksum, and EXP-0039's guard shape, margin and paired test. No draws are reused.

## 8. Analysis plan

- Model or test: none fitted. The candidate's W5 count of 12,288 clean players at 30 games, and the guard's paired table at 80 games of its 1,536 players.
- Effect size: the candidate's W5 share at 30 games with its 95% Clopper-Pearson interval, which decides through its upper end, and its Wilson 95% interval, reported. For the guard, the paired difference in recall at 2 (candidate minus reference) with its two-sided 90% Newcombe interval (method 10, `rematch_lab.stats.newcombe_paired`); it holds when the lower end lies above −0.10.
- Multiple comparisons: one primary test and one guard test, both of which must hold (an intersection-union test, Berger 1982), so the chance of shipping when either fails its standard is at most the larger of the two tests' errors (`math.md`, Result 6). There is no grid and no search. The secondary and exploratory figures are uncorrected and decide nothing.
- Diagnostics: the run stops if the `algorithm_id` changes between calls, a response is out of order, or the identity of section 3 fails on any player; it aborts at the budget's cap.
- Exclusions and missing data: none. Every player is in every denominator.

## 9. Decision rule

The rule is `decide` in `analysis.py`.

- Not enough: the candidate's W5 share of clean players at 30 games has a 95% Clopper-Pearson upper end above 0.02 (more than 215 of 12,288). The guard is not read. Nothing ships; W5 keeps its flat prior; the decision reports the candidate's share and the reference's, with their intervals, and retires the prior as W5's route to its part of D3.
- Ship: the upper end is at most 0.02, and the guard holds at 80 games (the 90% Newcombe lower end of the paired difference in W5's recall at 2 is above −0.10). The candidate ships as a major algorithm version once a product branch's cli reproduces this run's candidate flags and top twos (section 3), with its `algorithm/CHANGELOG.md` entry and an ADR amending ADR 0101. The ranking rule changes, so `RANKING_VERSION` in `priority.rs` goes from `rank-v1` to `rank-v2`; `cli algo manifest --write` regenerates `algorithm/manifest.json`, `algo::VERSION` takes the major bump with the entry, and the replay goldens are regenerated.
- The prior costs detection: the upper end is at most 0.02 and the guard fails. Nothing ships. The decision reports the cut and the loss with their intervals, and says whether the loss is shown (the upper end below zero) or only not ruled out.

There is no "need more data": each outcome is an action. Ties are settled now: the primary holds when its upper end equals 0.02, and the guard holds only when its lower end is strictly above −0.10.

Errors (`math.md`, Results 4 to 6). A candidate whose true W5 share is 0.02 or more passes the primary with probability at most 0.0238. One whose true loss is 0.10 or more passes the guard with probability at most about 0.067 (the simulated pass rate at the margin; Newcombe's interval is approximate). Together, at most about 0.091.

The trade-offs this rule accepts, recorded now:

- D3 is not met by a ship. W1 and W9b flag about 0.11 of clean players on their own, which no W5 change moves. The ship buys W5's part of D3, and halves W5's false flags at 60 games.
- The guard tolerates a loss of up to 0.10 of a 0.06 flaw's recall at 80 games, and the model puts the candidate's loss at about 0.08. A ship accepts that real conversion failures are found somewhat later. That is the price of the prior's 0.07 test size against today's 0.13 to 0.15. A smaller W5 flaw loses more, and is not protected.
- The 30-game guard decides nothing, since W5 finds little at 30 games in either arm.
- The candidate's prior is worth at most two of the player's games, as for every key. In production W5's baseline moves with the player's score lost per failure, and so does the candidate's prior centre; the lab fixes it at 0.15.
- All of EXP-0013's lab-path bounds carry over (section 2).

### Stopping rules

- Early stopping: none. One run costs minutes of one core (section 0).
- Futility: none, for the same reason.
- Budget: the run aborts at the cap of section 0; an aborted run is a failed result, reported as one.

## 10. Analysis code

- Entry point: `lab/experiments/EXP-0040/analysis.py` (`python analysis.py --out DIR` writes `DIR/results.json`, with the `algorithm_id` it ran on, and `DIR/figures/`)
- Analysis code sha256: `ac4fdcf2547f607935845144c89c9babf1d48fb15c4a19dc7b54288857f9df19`

## 11. Deviations

None.
