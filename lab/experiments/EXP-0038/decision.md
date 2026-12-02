# EXP-0038: decision

- Decision (section 9): **the floor costs detection.** The candidate is 0.075 points a game, the smallest grid floor whose 30-game clean count EXP-0013's rule holds: 21 of 774 clean players flagged, 0.027, 95% Clopper-Pearson interval [0.017, 0.041]. At 0.070, 36 were flagged and the upper end is 0.064. At 0.075, three of the ten guard tests fail, so `decide` says the floor costs detection.
- **Nothing ships. The floor stays at 0.02, and D3 stays failed.** The scorecard's D3 is unchanged. On fresh seeds the champion's 30-game share replicates EXP-0013's: 114 of 774 at 0.02, 0.147 [0.123, 0.174], against EXP-0013's 0.155 [0.130, 0.182].
- **What 0.075 would cost.** Each type's recall at 2, at the reference floor and at 0.075, with the difference and its 90% Newcombe interval:
  - W4.missed at 80 games: 0.950 to 0.142, −0.808 [−0.857, −0.737];
  - W7.traps at 80 games: 0.983 to 0.192, −0.792 [−0.844, −0.720];
  - W5 at 80 games: 1.000 to 0.925, −0.075 [−0.125, −0.037].

  Missed mates and early traps lose about four in five of their detections at 80 games: the loss is shown, far beyond the 0.10 margin. W5's loss is shown too, since its upper end is below zero. A loss as large as the margin is not shown for W5, only not ruled out.
- **A single global floor trades W1's and W9b's false flags against missed mates and traps.** From 0.02 to 0.075, the ranked weaknesses of clean players at 30 games fall from 44 to 7 for W1 and from 56 to 5 for W9b. The guard flaws 0.075 hides are W4.missed's and W7.traps': their true excess is 0.052 to 0.068 points a game (`math.md`, Result 5), below the candidate. W5's flaw, whose true excess is 0.14, also lost 9 of its 120 players at 80 games (above). The suite's W1 and W9b flaws cost 0.59 to 0.90 and were never at risk; their four tests did not move. This follows from where the suite's flaws sit, and it is bounded by the guard's two small flaws. Smaller real flaws in the other keys were not in the guard.
- **The 30-game tests of W7.traps and W4.missed carried no information,** as registered. W7.traps cannot rank at 30 games and was in no player's top two at either floor. W4.missed was in the top two for 8 of 120 at today's floor. All the evidence on detection is at 80 games.
- **A per-key floor is the next question, with three cautions.** G11 needs them in `math.md`, and Result 9 gives them (`math.md#Result 9`):
  - *The flags a W1 and W9b floor cannot move.* At today's floor W5 ranked 16 clean players at 30 games and W4.missed 4, and W5's 16 did not move until 0.075. A W1 and W9b floor leaves them all: at least 16 of 774, 0.021, and up to 0.026. At 774 players EXP-0013's rule holds with probability 0.9931 at 0.021, 0.9248 at 0.026 and 0.7607 at 0.03. So power is marginal unless the floor leaves W1 and W9b almost no flags. 0.80 at 0.03 needs 852 players.
  - *A guard that can fail.* No floor below 0.59 can hide this suite's W1 and W9b flaws, so on them alone a W1 and W9b floor's guard could never fail. The follow-up needs smaller W1 and W9b flaws whose true excess spans its grid. Result 9 gives their rates in band B2.
  - *Emulation.* Scaling only W1's and W9b's rows emulates a clean player's flag exactly, but not the order across keys, so not recall at 2. The guard must run on a product candidate branch, a cli whose `priority.rs` holds the per-key floor.
- **What this means for EXP-0010 and EXP-0026.** Both set their D3 margins against the measured champion, now 0.147 on fresh seeds, not 0.05, as EXP-0013's review required. For EXP-0026, missed mates' and early traps' real flaws sit at 0.05 to 0.07 points a game, so a ranking change that lifts their effective threshold there removes most of their detections. Its guard must read 80 games, since at 30 those keys barely rank. EXP-0010 changes the ranking's quantity. If it ranks by frequency, points a game no longer orders the keys, and its registration must restate what the floor means.
- **What is not measured,** as in EXP-0013: real peer rows, more keys than five, production's exemplar rule, and flaws smaller than the suite's.
- **Not live.** A decision that ships nothing leaves no champion constant to re-check. EXP-0013 already guards the 30-game D3 share on every pull request, and the floor question moves to EXP-0039, so `summary.md` says `live: false` with the reason.
- Algorithm: `algo-7.1.0+655b988093e6`, the registered reference. Results: one run of the frozen `analysis.py` (the freeze tag, at `5cc41484`) in `rematch-lab:cl`, on the namespace `EXP-0038/registered`. The part-two critic reproduced `results.json` byte for byte and recomputed the share and the ten intervals independently (`review.md`, part two).
- Compute: 46,716 profile calls and 46,716 rank calls, of a budget of 46,716 each (cap 150%). It took 745.6 seconds of one core and peaked at 378.1 MB (`run.out`). The identity held on every estimate: no excess fell within 1e-9 of a floor, and the largest relative error of the scaled excess was 3.0e-16. No engine, no database, no AI tokens.

## The guard at 0.075

| Test | Recall at 0.02 | Recall at 0.075 | Difference [90% interval] | Holds |
|---|---|---|---|---|
| W4.missed, 80 games | 0.950 | 0.142 | −0.808 [−0.857, −0.737] | no |
| W7.traps, 80 games | 0.983 | 0.192 | −0.792 [−0.844, −0.720] | no |
| W5, 80 games | 1.000 | 0.925 | −0.075 [−0.125, −0.037] | no |
| W4.missed, 30 games | 0.067 | 0.050 | −0.017 [−0.047, 0.007] | yes |
| W1, W9b (30 and 80 games), W5 and W7.traps (30 games) | unchanged | unchanged | 0, within ±0.022 | yes |

## Deviations

None. One run, on the registered version and namespace, within budget, with no early look. The feasibility run's namespace, `EXP-0038`, was retired before the freeze (`review.md`, part one).

## Next

1. EXP-0039 (roadmap issue "EXP-0039: a per-key ranking floor for W1 and W9b"): a floor for W1 and W9b only, with every other key at 0.02. It can be run and powered under the three conditions of `math.md#Result 9`. It must bound W5's and W4.missed's flags, which no W1 and W9b floor moves, use a guard with smaller W1 and W9b flaws, and run that guard on a product candidate branch.
2. EXP-0010 (#105): register its D3 guard against the champion's measured share, 0.147 at 30 games on fresh seeds, and restate the floor's meaning if it ranks by frequency. This design sizes that guard: 774 clean players hold a share of 0.025 with probability 0.9446 (`math.md#Result 4`).
3. EXP-0026 (#127): read its detection guard at 80 games, where missed mates and early traps can rank, and its D3 guard against the measured share, not 0.05. Only flaws whose true cost lies inside a candidate's reach can lose detection (`math.md#Result 5`), and the clean arm's power is that of `math.md#Result 4`.
