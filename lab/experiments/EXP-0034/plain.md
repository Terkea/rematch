# EXP-0034 in plain words

**Bottom line:** three of the benchmark's checks now have limits backed by maths, not guesses. Two of them got stricter, so the benchmark will stop harmless changes more often than before.

## What we asked

Before a change to Rematch's analysis merges, the benchmark runs 16 synthetic players and compares three scores with the stored ones: how often the top weakness is the real flaw, how often the training plan fits it, and whether the top two weaknesses stay put when a tenth of the games is removed. Each check failed when its score fell past a limit nobody had worked out. How far can a score fall before the check should fail, so that a harmless change is stopped at most one time in five?

## Why it matters to someone learning

A check that cries wolf gets ignored, and one that never fires protects nothing. The weaknesses Rematch shows you should stay right between versions, and the checks on them should be honest.

## What we found

All three limits could be set by maths. The plan check stays where it was. The other two get much stricter: the top-weakness check now fails at half right, where it used to fail at three in seven, and the stability check fails once the average overlap drops to about 86%. The price: a harmless change will be stopped more often, up to about four times in ten on these three checks together, and each false stop means updating the stored scores.

## What changes in Rematch

Nothing you see. The benchmark's limits change.

## How this helps us improve Rematch

A real drop in how well Rematch finds your weakness is caught sooner. It cost seconds of computer time.

## What we still don't know

How much versions really change these scores; we assumed one player in ten. The top-weakness check is right at its limit, and would not hold if changes were twice as large. The stability check may be too strict, because our model never lets two top-two lists share nothing. We will check both.
