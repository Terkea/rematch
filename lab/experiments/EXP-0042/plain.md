# EXP-0042 in plain words

**Bottom line:** we found why Rematch is slow to name missed mates and blunders on a low clock, and we decided not to change it yet.

## What we asked

We gave real Lichess players a planted habit: missing most of the mates they get, or blundering most of the time their clock runs low. Would Rematch name it? For other habits it nearly always did. For missed mates it did 0.473 of the time, and for low-clock blunders 0.274.

## Why it matters to someone learning

A missed mate is one of the most teachable mistakes there is. If you miss them, you should hear about it.

## What we found

Rematch waits for 40 chances before it will name these two habits. A typical player gets a mate chance about once in two games and a low-clock chance far less often, so most players hadn't had 40 yet: 34 and 17 was typical. Low-clock blunders also cost few points a game, because the chances are rare, so a costlier habit is named first.

## What changed in Rematch

Nothing. Lowering the 40 would find more of these habits, but our model says it would also tell about one player in 17 with no such habit that they have one. We accept at most one in a hundred.

## How this helps us improve Rematch

It tells us where the limit is, and why. The next step is to make that waiting rule something we can tune key by key and test against everything else at once, not alone.

## What we still don't know

How many clean players a lower limit would really mislead: that figure comes from a model, not from Rematch itself.
