# EXP-0013: decision

- Decision (section 9): **raise.** At 30 games, the first build at which anything can rank, 120 of 774 clean players were shown a ranked weakness: 0.155, two-sided 95% Clopper-Pearson interval [0.130, 0.182]. The interval lies wholly above D3's 0.05, so `decide` says raise. On the champion, `algo-7.0.1+e90f85190426`, the gate fails D3 at its first eligible build, by about 3.1 times the target. D3 is not met. It is not "awaiting measurement": the scorecard and the site should show this value and its interval.
- **The raise points at the ranking floor, not the minimums.** The floor is ADR 0101's rule: the 80% range above the peers' median, and an excess of at least `RANK_MIN_EXCESS_PER_GAME = 0.02` points a game (`backend/crates/profile-core/src/stats/priority.rs`).
  - At 30 games, W1 and W9b are already past their minimum evidence. They carry 92 of the 124 ranked weaknesses, and each flags more than D3 allows on its own: W1 0.056 and W9b 0.063 of clean players.
  - Removing every flag of the three keys the minimums hold back would still leave at least 0.114 flagged (`math.md#Result 9`). So raising the minimums cannot meet D3. It would only postpone flags to 60 games, where the share is 0.350.
  - The minimums do their job and stay. At 30 games they held back 208 credible estimates (W5 87, W4.missed 66, W7.traps 55); with any credible estimate counted, the share would be about 0.363.
  - The issue's "raise the minimums" would be the wrong conclusion. Section 0's branch for "W1 or W9b flag at 30 games" applies: the next item is an experiment on the floor (the first item under Next).
- **What 0.155 is.** It is the lab path's share on five keys with perfect benchmarks, not production's, and not a share of real players who see a false weakness. The lab path skips the report's rule that drops a weakness with no exemplar to cite, which pushes it up. Exact peer rows and only five keys push it down, and low-sample real rows push real flags down. None of these is measured. The direction of D3's failure is not in doubt: the interval's lower end is 0.130.
- **The secondaries decide nothing.** At 60 games the share is 0.350 [0.312, 0.390], at 120 games 0.279 [0.243, 0.317] (97.5% intervals). The share ever flagged at one of the three builds, 0.532, is exploratory, as is every per-key and per-cell figure. In this model a player who keeps playing is more likely than not to be told of a false weakness at one of the three builds. The rise to 60 games and the fall to 120 fit keys clearing their minimums and then the floor binding as intervals narrow, but that reading is exploratory and untested.
- **What follows for the ranking experiments.** D3 is a guard the champion already fails. EXP-0010 (#105) and EXP-0026 (#127) set their non-inferiority margins against the measured 0.155 at 30 games and, for EXP-0026, 0.350 at 60 games, not against 0.05. EXP-0026 aims to make W4.missed and W7.traps rank more often; at 60 games they already flag 0.107 and 0.061 of clean players alone, so its guard is likely to bind.
- **No algorithm change ships here.** The floor's new value is EXP-0038's to decide.
- **Live, per pull request.** `arena.py` compares a challenger with the champion on these clean players at 30 games (primary) and 60 games (guard), lower being better. It uses EXP-0002's rule for a share without per-player flags: Wilson intervals, and the MOVER interval of the difference at the 97.5% level, worse when it lies wholly above zero. The champion's record on the leaderboard is this committed run, so no rerun was needed. One run costs about 0.015 CPU-hours, so the per-pull-request arena, at 0.47 CPU-hours before it, stays inside its cap of 1 (ADR 0121, G16). EXP-0010 and EXP-0026 set their own margins against it. How small a change it can see: the unpaired MOVER interval at 97.5% is about ±0.041 at 30 games and ±0.054 at 60, as the champion's comparison with itself on the leaderboard shows, so a challenger that moves either share by less reads "no clear difference". EXP-0010 and EXP-0026 may therefore need their own paired rule.
- Algorithm: `algo-7.0.1+e90f85190426`. Results: one run of the frozen `analysis.py` (the freeze tag, at `5be2fc6a`), in `rematch-lab:st`. The critic's rerun gave a byte-identical `results.json` (`review.md`, part two).
- Compute: 2,322 profile calls and 2,322 rank calls of a budget of 2,322 each (cap 150%). 51.8 seconds of one core, peak 287.0 MB (`run.out`). No engine, no database, no AI tokens.

## The primary

| Checkpoint | Flagged of 774 | Share | Interval | Role |
|---|---|---|---|---|
| 30 games | 120 | 0.155 | [0.130, 0.182], 95% | primary: raise |
| 60 games | 271 | 0.350 | [0.312, 0.390], 97.5% | confirmatory, decides nothing |
| 120 games | 216 | 0.279 | [0.243, 0.317], 97.5% | confirmatory, decides nothing |

At 30 games, the six cells (band and dispersion) run from 0.116 to 0.202, all above the target.

## Deviations

None. The registered run used `rematch-lab:st`, whose cli is the registered `algo-7.0.1+e90f85190426`. `rematch-lab:main`'s older `algo-6.0.0` cli was used only for the feasibility run (`review.md`, part two). After the run, `math_check.py` gained its `numbers` checks (N1 to N9) and `math.md` gained sections 5 and 6, with Result 9.

## Next

1. EXP-0038 (roadmap issue "EXP-0038: the ranking floor that keeps a clean player unflagged"): the smallest `RANK_MIN_EXCESS_PER_GAME`, per key if justified, that brings the 30-game clean share to 0.05 or below, with detection on EXP-0001's flawed players held by a stated guard and the minimums unchanged. It reuses this design, and can be run and powered as it stands (`math.md#Result 9`).
2. EXP-0010 (#105): register its D3 guard against the measured champion, 0.155 at 30 games, sized on this design (`math.md#Result 5`).
3. EXP-0026 (#127): register its D3 guard against 0.155 at 30 games and 0.350 at 60 games, since the keys it targets cannot rank at 30 (`math.md#Result 7`), sized on this design (`math.md#Result 5`).
