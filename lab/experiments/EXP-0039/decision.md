# EXP-0039: decision

- Decision (section 9): **no floor on the grid.** No floor for W1 and W9b from 0.02 to 0.10 points a game brings the 30-game clean count to at most 60 of 1,536, the count EXP-0013's rule holds at. At the grid's top, 0.10, 64 of 1,536 clean players were flagged, 0.042, 95% Clopper-Pearson interval [0.032, 0.053]: 4 above the rule's 60. At today's floor, 0.02, 231 were flagged, 0.150 [0.133, 0.169]. `decide` named no candidate, so it read no guard test.
- **Nothing ships. Every key's floor stays at 0.02, and D3 stays failed.** The scorecard's D3 is unchanged.
- **Why the grid's top missed.** The floor did what it could for W1 and W9b. At 0.10 they flagged 8 clean players that no other key flagged (W1 7, W9b 1), against 175 at today's floor. The rest of the 64 were the 56 players flagged by keys no W1 and W9b floor moves: W5 (failing to convert a winning position) 52, W4.missed 4, W7.traps 0. That unmoved share is 0.036 [0.028, 0.047], and its upper end is below 0.05: those 56 alone would have passed. So the unmoved flags took 56 of the rule's 60 places, and W1 and W9b kept 8 for the 4 that were left. W5's 52 were the same at every floor, as `math.md`'s Result 4 says they must be.
- **The prediction in section 0 failed, and why.** The registration predicted "the floor costs detection" with probability about 0.75 to 0.97 and "no floor on the grid" 0.03 to 0.20. It took the unmoved share from EXP-0038: W5's 16 and W4.missed's 4 of 774, 0.021 to 0.026. Here the unmoved share is 0.036, and EXP-0038's 0.021 to 0.026 lies below its interval. Almost all of it is W5: 52 of 1,536 (0.034) against EXP-0038's 16 of 774 (0.021). W1's and W9b's own counts behaved as EXP-0038's suggested. The prediction failed on one sample's W5 count, used as if it were the population's.
- **The guard, exploratory.** The rule did not read the guard, so these figures decide nothing. They say a candidate anywhere on the grid would have failed it, so "the floor costs detection" would have followed wherever the clean arm stopped. A test's lower end is already below −0.10 at 0.03: W9b's recall at 2 at 80 games falls from 0.917 to 0.850, lower end −0.101. At 0.10, W1's recall at 80 games falls from 0.928 to 0.044 and W9b's from 0.917 to 0.061. The guard flaws cost 0.06 points a game in every band, so a floor near or above that hides them, as `math.md`'s Result 6 says.
- **What is retired.** A floor for W1 and W9b is retired as a route to D3: on this design it cannot meet D3 inside the grid, and wherever it would, it hides W1 and W9b flaws as costly as the suite's smallest. Per-key floors in general are not retired. A W5 floor, or any change to W5, was not tested.
- **D3's room.** The 0.05 target leaves 0.014 above the share no W1 and W9b floor moves. W5 is the next lever, but not on its own: with W1 and W9b at today's floor, 175 players are flagged by them alone, so no change to W5 alone meets D3 on this design (`math.md#Result 11`).
- **60 games, secondary.** At 60 games 530 of 1,536 were flagged at 0.02, 0.345, and the unmoved share is 0.248 (381 players). It decides nothing; it says W5's false flags grow with the games.
- **What is not measured,** as in EXP-0013 and EXP-0038: real peer rows, more keys than five, production's exemplar rule, and W5 under any change.
- **Not live.** A decision that ships nothing leaves no champion constant to re-check, and EXP-0013 already guards the 30-game D3 share on every pull request, so `summary.md` says `live: false` with the reason.
- Algorithm: `algo-7.1.0+655b988093e6`. Results: one run of the frozen `analysis.py` (the freeze tag, at `00085a92`) in `rematch-lab:cl`, on the namespace `EXP-0039`. The part-two critic found that only `results.json`, `figures/floor-grid.png` and `run.out` changed after the freeze, confirmed the outcome and its numbers, and reproduced `results.json` and the figure byte for byte (`review.md`, part two).
- Compute: 64,464 profile calls and 64,464 rank calls, of a budget of 64,464 each (cap 150%). It took 882.0 seconds of one core and peaked at 568.1 MB (`run.out`). The identity held on every estimate: no excess fell within 1e-9 of a floor, and the largest relative error of the scaled excess was 3.0e-16. No engine, no database, no AI tokens.

## The clean arm at the grid's ends

| Floor for W1 and W9b | Flagged of 1,536 | Share [95% interval] | W1 alone or W9b alone | Unmoved |
|---|---|---|---|---|
| 0.02 (today's) | 231 | 0.150 [0.133, 0.169] | 175 | 56 |
| 0.10 (the grid's top) | 64 | 0.042 [0.032, 0.053] | 8 | 56 |

## Deviations

None. One run, on the registered version and namespace, within budget, with no early look. Two scratch feasibility runs were stopped before the freeze and one completed, all on the namespace `EXP-0039/scratch` (pre-registration, section 6).

## Next

1. A follow-up experiment on W5's false flags (`Issue: "EXP-0040: W5's false weaknesses on clean players"`): what in W5's estimate flags a clean player, and a change that cuts W5's clean share, with a detection guard on W5 flaws. It can be run and powered on this design's 1,536 clean players if the change brings W5's share to about 0.01, under a third of today's; a smaller cut needs more players (`math.md#Result 11`). It cannot meet D3 alone, since W1 and W9b flag 175 players alone at today's floor.
2. EXP-0010 (#105): register its D3 guard against the champion's measured 0.150 at 30 games on these seeds, and report W1's and W9b's flags apart from the unmoved ones, which a ranking quantity that W5 does not share cannot move (`math.md#Result 4`).
3. EXP-0026 (#127): read its D3 guard the same way; at 1,536 players EXP-0013's rule holds a share of 0.03 with probability 0.9813 and 0.035 with 0.8261 (`math.md#Result 5`).
