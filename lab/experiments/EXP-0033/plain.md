# EXP-0033 in plain words

**Bottom line:** the benchmark no longer blocks a change for moving its coverage number. We found no way to keep that check honest with the small test suite it runs on, so it is gone, and for now no automatic check blocks a change on coverage; the scorecard still reports it.

## What we asked

Rematch gives each weakness an 80% range, and the benchmark counts how often 15 synthetic players' ranges hold the true rate: 48 of 60 today. Before a change merges, the check compared that count with the stored one and failed when it moved too far from 80%. How far is too far, so that a harmless change fails only one time in five?

## Why it matters to someone learning

A check that cries wolf gets ignored, and one that never fires protects nothing. Your ranges should be honest, and the checks on them should be too.

## What we found

It depends on how a change moves the ranges. If each player's ranges move on their own, a margin of about 14 points would do. But the three players who share a weakness share its detector, so a change can move all three at once. Then nothing tighter than about 21 points stays honest. That is looser than the plain band the scorecard already shows. Our one real example leans towards the second case, so the rule we wrote down in advance chose it.

## What changes in Rematch

Nothing you see. The benchmark still reports coverage, but a change that moves it no longer fails the check.

## How this helps us improve Rematch

It replaces a check that, we had shown, fired on harmless changes up to seven times in ten. It cost seconds of computer time.

## What we still don't know

How changes really move the ranges, player by player or weakness by weakness. If we learn they move one player at a time, the check could come back. And whether the ranges are well calibrated is a separate question, measured in the lab, not here.
