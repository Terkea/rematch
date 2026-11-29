# EXP-0029 in plain words

**Bottom line:** need more data, for the second time. No weakness whose rate fell over three months came before further climbing, but our sanity check failed again, so we still have no data-driven teaching order. This was the last follow-up, and the question now goes to the experiments that test teaching directly.

## What we asked

Does a fall in one of eight weaknesses over three months come before further climbing? Take a 1400 player whose early blunders fell between October–December 2025 and January–March 2026. Are they rated higher at the end of June 2026 than at the end of April, by more than a similar player whose rate didn't fall? We followed 19,117 anonymised Lichess rapid players below 2000, none of them in EXP-0009.

## Why it matters to someone learning

Rematch orders what you work on partly by how much fixing it should help. Today that order comes from research notes, not from players.

## What we found

No weakness's fall came before further climbing. Five of them (W4.allowed, W5, W6, W7.traps and W9a) even read as having no link of the size we decided would matter. But that only counts if the sanity check holds, and it didn't. A better accuracy should have come before climbing too, and it didn't: −0.24 Elo per SD, anywhere from −1.19 to +0.70. That range is narrow, so this isn't a matter of too few players.

There are two possible reasons, and this run can't tell them apart. Either something the month's gap doesn't remove, leftover luck or a slower catch-up, still pulls the rating down by about 5 to 8 times what we estimated, or accuracy's lasting effect, once the rating has had a month to catch up, is much smaller than the earlier data suggested. Leaving out players with fewer than 30 games in April didn't change it. Splitting players by how much they played in April showed no clear rise in any third, even among those with 188 or more games. Those splits are too noisy to settle it either way, though even the heaviest players, where almost no luck should be left, don't show the climb a lasting effect would give, so plain leftover luck can't be the whole story.

## What changes in Rematch

Nothing. The teaching order stays as the research notes set it, and the site keeps saying it isn't data-driven yet. There's no third try at this question by this route.

## How this helps us improve Rematch

It ends this way of asking the question, and it cost little: about 3.4 million games measured with Lichess's own evaluations, 3.45 CPU-hours a run and about 11.9 in all, with almost no engine time. It doesn't re-run on each release: it changes nothing in the algorithm, so there's no rule to re-check, and its 3.45 CPU-hours would take the release arena past its 8 CPU-hour budget. EXP-0009, which re-runs on every release, keeps measuring the same question on its own players. It also tells the next experiment that uses ratings what to watch for. Measuring the other nine weaknesses with our own engine would cost about 13,400 CPU-hours, so that doesn't run.

## What we still don't know

Whether any weakness's improvement leads to climbing, and which of the two reasons broke the sanity check. How much luck is left in the rating was assumed, not measured. A direct measurement on the same players, with no new download, could tell, for the luck part, "big enough to explain the failure" from "about what we assumed" (a good chance, though not a sure one, at the size that matters). It couldn't tell our estimate from twice it. This is observational and makes no causal claims either way.
