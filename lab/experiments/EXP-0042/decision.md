# EXP-0042: decision

- Decision: **decided without a run** (ADR 0107, the kill rule's first item, section 0 of the pre-registration). The owner chose to record the diagnosis and not to build the spec stage the run needs. The value score is 1, and the planning model predicts "out of reach" with a stated probability of about 0.9.
- **Nothing ships.** W4.missed and W9b keep their minimum evidence of 40 chances, and T2's P1 stays failed for them.
- Algorithm: none ran. The diagnosis transcribes `algo-8.0.1+f5133b5aceb1`, the champion of T2's first run (#243).
- Compute: none of the registered budget. The diagnosis (`dev/diagnosis.py`, host Python) and the planning model (`power.py`, lab image) are all that ran.

## What the diagnosis found

`dev/diagnosis.py` re-runs #243's P1 on its own 2,000 units through a Python transcription of the champion. It reproduces #243's six per-key counts and shares exactly, and P1's value of 0.749065 (`math_check` N6). It reads no unit P1 did not already use.

- **The minimum evidence stops the planted flaw.** The champion ranks W4.missed and W9b only after 40 chances in the window. P1's W4.missed players had a median of 34 chances (0.57 a game), and the gate passed 0.435 of them; its W9b players had a median of 17 (0.23 a game), and the gate passed 0.236. The champion's published shares for the two keys were 0.473 and 0.274.
- **The interval and the prior do not.** The 80% interval passed every W4.missed plant and 0.959 of the W9b plants. The prior weighs at most 0.0625 of the posterior mean at 30 games, whatever the key (`math.md`).
- **The floor is a second wall for W9b.** W9b's points a game are at most (one minus the median) × chances a game × points an event (`math.md`). In B2, at 0.2070 chances a game, a W9b rate of one costs 0.0620 points a game, and the rate must reach 0.4008 to clear the 0.02 floor; in B1, at 0.0934 chances a game, a rate of one costs 0.0284. The floor passed 0.621 of the W9b plants, and every plant it stopped, the gate had stopped too.
- **The ranking is a third wall, by design.** With the gate removed for the two keys, 0.939 of W4.missed plants and 0.621 of W9b plants would be flagged, but the planted key would be the focus for 0.633 and 0.400, against 0.358 and 0.195 today. The rest are outranked, mostly by W9a: a key with few chances a game costs few points a game, so a real time-trouble habit ranks first. P1's plants are strong in rate, not in points a game.
- **How the window bounds it.** At B2's average rates 40 chances take 61 games for W4.missed and 194 for W9b (`math.md`). At 30 games a player meets the gate only with at least 1.3333 chances a game.
- **The same gate is W5's and W7.traps' only stop.** It passed 0.695 and 0.793 of their plants, exactly their claimable shares.
- **The fix would cost clean players.** In the planning model (`power.py`), removing the gate newly flags 0.0574 of clean players at 30 games, against the pre-registered margin of 0.01. At 30 chances the rise falls to 0.0097, but the planted focus gains are only 0.0767 (W4.missed) and 0.0513 (W9b), below the 0.10 that matters. No grid value reaches both (`math_check` N10). Even with the gate removed, P1 would be 0.813, below its 0.95.

## Deviations

None: nothing ran. The pre-registration was a draft, never frozen, and its section 11 records the closure.

## Next

1. **A per-key minimum evidence, screened on T2** (Issue: "EXP-0043: a per-key minimum evidence for rare-chance keys, screened on T2"). First a spec stage, `PipelineSpec.min_evidence`, read by the ranking gate and the timeline's state gate alike. Then T2's P1 is redefined for W4.missed and W9b (`lab/benchmarks/ns2/DESIGN.md`, section 5): plant by points a game rather than by rate, or take the champion's measured shares as P1's bar for these keys; NS-2 waits on it. Then the stage's values are screened in a tournament on T2 (ADR 0120, section 2) against the champion, with D3 as the guard, rather than registered one by one. The planning model says no value reaches both keys within the margin (`math.md#Result 4`), so the screen's first job is to measure the clean rise on the product.
