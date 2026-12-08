# EXP-0041 in plain words

**Bottom line:** No setting of how sure Rematch must be before it names a weakness gets false alarms down to our target in our test lab without hiding too many real weaknesses. So we stop turning that dial and fix what feeds it instead.

## What we asked

Rematch sometimes tells a player with nothing wrong that they have a weakness. Our target is one such player in twenty at their first report. Could stricter tests, one weakness at a time or all together, reach it without hiding real problems?

## Why it matters to someone learning

A false weakness sends your practice the wrong way. A hidden real one leaves you repeating the same mistake.

## What we found

We tried 17 settings on 12,288 simulated players with nothing wrong and 7,680 with one planted weakness. Today about one clean player in seven is shown a weakness. Every setting strict enough to reach one in twenty hid too many real weaknesses. The worst hit was failing to convert won positions, because a player meets few of those in 80 games. Leaving that one aside, two settings came within a whisker but neither made it. The settings that test all weaknesses together behaved like the one-at-a-time ones here, because our simulated players only have five weaknesses that can be measured, where real players compared with their own opponents have seven.

## What changes in Rematch

Nothing in the product. We stop trying stricter tests and keep the target of one in twenty.

## How this helps us improve Rematch

It closes one route, so effort goes where the cause is. Next we build simulated players with every weakness Rematch can rank live, so the false-alarm rate matches what real players see. Then we improve how each weakness is estimated, as we did for converting won positions, and test ranking by points lost on real games.

## What we still don't know

How tests across all the weaknesses would behave for real players, and how often real players see a false weakness: these were simulated players.
