# EXP-0013 in plain words

**Bottom line:** Rematch tells too many players a weakness they don't have. The fix belongs in the rule that decides when a weakness is big enough to mention, not in how many games it waits for.

## What we asked

Imagine a player who makes every kind of mistake exactly as often as other players of their rating. They have no weakness to speak of. After 30 games, the first point at which Rematch names one, how often does it name one anyway?

## Why it matters to someone learning

The first thing you read about your chess should be true. A weakness you don't have sends your practice the wrong way.

## What we found

We made 774 such players from simulated counts and ran them through Rematch's own ranking. At 30 games, 120 of them were told they had a weakness: about one in six, against our target of at most one in twenty. Most of those came from two mistakes, hanging pieces and blunders on a low clock. Rematch already has enough games to judge those two by then. Making it wait for more games would not fix it: at 60 games more than one in three were told. The waiting rule is not the problem. It already stops many false alarms on the rarer mistakes.

## What changes in Rematch

Nothing yet. A new experiment will raise the bar a weakness has to clear before it is shown, and check that real weaknesses are still found.

## How this helps us improve Rematch

We now know that the rule meant to keep false alarms out lets too many through, and where to look. The next ranking changes have to show they make this no worse.

## What we still don't know

How often real players see a false weakness. Our players had perfect comparisons with their peers and only five kinds of mistake, and the real report also needs an example position before it names a weakness. Some of those differences push the number up, some down.
