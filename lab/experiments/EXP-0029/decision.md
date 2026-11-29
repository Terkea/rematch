# EXP-0029: decision

- Decision (section 9, outcome 3): **need more data, for the second time; the trainability rows stay, and there is no third follow-up.** No key's fall from October–December 2025 to January–March 2026 came before further climbing from the end of April to the end of June 2026. All five keys of outcome 2's list (W4.allowed, W5, W6, W7.traps, W9a) read "below the minimum effect". But the positive control failed: accuracy read −0.24 Elo per observed SD (95% [−1.19, 0.70], p 0.61), where the rule needs a positive estimate significant at 0.05. Without the control, the five "below" reads do not count (below, "Why the control decides"). The site keeps "no data-driven teaching order yet", and the question goes to the learning experiments (v0.6, #99).
- The registered bias's size is assumed, not measured (deviation 2). For light April players it may be about twice the registered size or more (deviation 4.2). The result is reported by tercile of April's games below, as deviation 4.2 requires. The tercile reading does not show the bias shrinking with April's games, and its intervals are too wide to show it either way.
- Stage 2 (the nine enriched keys at 1 million nodes) does not run: the median eval-only key would need about 5,130 players at 240 games and 39.1 CPU-seconds a game, about 13,400 CPU-hours, about 670 times its ceiling of 20 (`results.json`, `stage2`).
- Algorithm: `algo-6.0.0+f40a2b27677a`. Results: `results.json` (pass a), byte-identical to the determinism rerun (pass b), sha256 `163fed77b176b5134b73d0a1893ca67b2c1664127349801d62d953a9fa344efb`. No figures: `analysis.py` writes none.
- Cohort (ADR 0114): the Lichess standard rated dumps of 2025-09 to 2026-04 and 2026-06 (CC0, many thanks to Lichess and its players), each streamed once and checked against Lichess's checksums, players followed by EXP-0009's salt, with hash fractions in [0.3, 0.9) only. In that range 154,609 players had 20 or more rapid games in September 2025. 41,177 of them had 30 analysed rapid games in October–December, and 23,848 (57.9%) also had 30 in January–March. 23,845 kept 30 observed games in both windows (B0 350, B1 4,437, B2 10,955, B3 8,103), and 19,117 of those (80.2%) played 5 rapid games in both April and June. The outcome's SD is 61.7 Elo.
- Games: 3,365,927 read and sent to `cli lab observe`, 3,365,555 observed, 372 failed, none non-standard. 256,095 were between two observed players of the slice, whose two rows then share a game (the standard errors ignore it), and 1,080,987 had an opponent outside the slice.
- Compute: 3,365,927 `observe_games` of a budget of 3,700,000 (91%), and 1,000,000 `engine_nodes` (the start position once). One run took 3.45 CPU-hours and 3.86 hours of wall time, peaking at 5.9 GB of memory (pass a; pass b took the remaining 3.345 of 6.795 CPU-hours and 3.56 hours; wall time, memory and CPU are from the run log, which is not committed). In all, with the streaming (2.9 CPU-hours), the stopped start of deviation 1 (13 CPU-minutes) and the killed run of deviation 3 (2.04 CPU-hours), about 11.9 CPU-hours of the 25-hour cap. From the sizing commit (11:54 UTC) to pass a's `results.json` (18:54 UTC) was 7.0 hours of the 24-hour cap. No AI tokens.

## The primary: does a fall over three months come before further climbing?

The rating change from the end of April to the end of June 2026, per observed SD of the improvement from F1 to F2, with the window-mean level and the terms of section 8. The minimum effect is 14 Elo per true SD, so 14 × √r_L per observed SD, with r_L the run's own lower 95% bound of the change's split-half reliability, floored at 0.01.

| Quantity | Players | Elo per observed SD | 95% | Simultaneous (99.375%) | Reliability (point / lower) | Minimum | Reads |
|---|---|---|---|---|---|---|---|
| W4.allowed | 19,117 | 0.28 | [−0.62, 1.18] | [−0.98, 1.54] | 0.042 / 0.014 | 1.67 | below the minimum effect |
| W4.missed | 17,997 | 0.92 | [0.01, 1.83] | [−0.35, 2.19] | 0.01 / 0.01 (floor) | 1.40 | undetermined |
| W5 | 18,605 | 0.13 | [−0.76, 1.02] | [−1.12, 1.37] | 0.080 / 0.046 | 3.02 | below the minimum effect |
| W6 | 18,066 | −0.25 | [−1.12, 0.61] | [−1.46, 0.96] | 0.054 / 0.022 | 2.07 | below the minimum effect |
| W7.prep | 19,117 | 0.32 | [−0.56, 1.20] | [−0.91, 1.54] | 0.097 / 0.071 | 3.74 | below the minimum effect (not in outcome 2's list) |
| W7.traps | 19,117 | 0.15 | [−0.73, 1.04] | [−1.08, 1.39] | 0.126 / 0.101 | 4.45 | below the minimum effect |
| W9a | 19,117 | 0.58 | [−0.26, 1.42] | [−0.59, 1.75] | 0.286 / 0.265 | 7.21 | below the minimum effect |
| W9b | 6,872 | −0.88 | [−2.31, 0.55] | [−2.88, 1.12] | 0.01 / 0.01 (floor) | 1.40 | undetermined |
| accuracy (control) | 19,117 | −0.24 | [−1.19, 0.70] | [−1.56, 1.07] | 0.186 / 0.163 | 5.65 | the control fails (p 0.61) |

W4.missed's and W9b's split-half correlations were below zero (−0.0006 and −0.023, on 11,676 and 2,935 players with both halves). So their change over three months has no measurable reliability, and the floor sets their minimum. Against EXP-0009's one-month values, some are higher (accuracy 0.186 against 0.067, W7.traps 0.126 against 0.048, W9a 0.286 against 0.131), W5 and W6 about the same, and W4.allowed (0.042 against 0.051), W4.missed (the floor against 0.035) and W9b (the floor against 0.040) lower. Spearman-Brown's projection (section 6) held for accuracy, W7.traps and W9a but missed W4.allowed, W5, W6, W4.missed and W9b by a factor of about 2.7 or more (planned 0.134, 0.213, 0.145, 0.095 and 0.105 at the sizing's k of 2.85); section 0 named that form as an assumption. All are still low: most of a player's change in a rate over 30 to 120 games is noise.

Holm across the eight keys stops at the first step, so no key reads "precedes climbing" or "precedes falling":

| Step | Key | p | Holm threshold | Holm p |
|---|---|---|---|---|
| 1 | W4.missed | 0.047 | 0.00625 | 0.38 |
| 2 | W9a | 0.175 | 0.0071 | 1.00 |
| 3 | W9b | 0.229 | 0.0083 | 1.00 |
| 4 | W7.prep | 0.482 | 0.0100 | 1.00 |
| 5 | W4.allowed | 0.544 | 0.0125 | 1.00 |
| 6 | W6 | 0.566 | 0.0167 | 1.00 |
| 7 | W7.traps | 0.733 | 0.0250 | 1.00 |
| 8 | W5 | 0.781 | 0.0500 | 1.00 |

The F1-level sensitivity has no key climbing either (its smallest Holm p is W4.missed's 0.19), so there is no level artefact to set aside.

## Why the control decides

The control is in the rule so that a design that cannot see a lasting link does not read as "no link". Accuracy is the one quantity the plan expected to show a lasting link, 5 to 10 Elo per true SD over May and June. It is read on the same model and under the same kind of luck bias as the keys. If it holds, the five keys' "below" reads say their links are small. If it fails, they may only say that this design pulls every link down. The rule cannot tell those apart, so a failed control is outcome 3, whatever the keys read (section 4; `math.md`, Result 13 (c)).

The control did not fail for want of precision. Its 95% interval is about ±0.94 Elo per observed SD, and per true SD of the improvement (dividing by √0.186) the estimate is −0.57, with a 95% upper end of 1.62, or 1.73 at the lower reliability. The plan's lowest case was 5. The sizing step gave the control a 0.9985 chance to hold if the link were 7 and the bias as registered.

Two readings fit this, and the run cannot separate them:

1. **A bias the gap month does not remove is much larger than registered** (the registered luck, or a catch-up of another form, deviation 2). For a lasting link of 5 Elo per true SD to be there, the bias on accuracy would have to be about −2.40 Elo per observed SD to give this estimate, or −1.46 to give the upper end of its 95% interval: 8.0 and 4.8 times the registered −0.30. Deviation 2 says the registered size is not identified, so this cannot be ruled out. Deviation 4.2's case, about twice the registered size or more for light April players (about −1.7 at 20 games), reaches it for those players, but across the cohort it comes nowhere near it, because light players are a minority. Even at twice the registered bias across the cohort and a link of 5 per true SD, the estimate would be expected near +1.56, and −0.24 is 3.7 standard errors below that.
2. **Accuracy's lasting link, once the rating has had a month to catch up, is smaller than the plan assumed.** Both development readings behind the 5 to 10 came from EXP-0009 outcomes that began straight after the measured games: its adjusted model over one month (about 11.7 per true SD) and its level family over two months (7.3 per true SD of the level). So they include the next month's catch-up, which this design's gap month puts into the baseline. Section 4 warned that the gap shrinks the catch-up still to come by the same factor as the bias, and the outcome sees only a change that keeps going after April. If that change is small for accuracy, a control built on it cannot vouch for the keys at 14 Elo per true SD.

The sensitivities point both ways, each weakly; none of them decides:

- Players with 30 or more rapid games in April (17,279), where less luck is left: accuracy −0.14 [−1.12, 0.85]. Leaving out the lightest April players does not bring the control back, which weighs against a bias that shrinks with April's games (reading 1 in its registered form), though not against one of another form.
- The adjusted sensitivity, which adds R_end(F2) − R_end(F1), R_end(April) − R_end(F2) and the opponent gap change: accuracy +1.46 [0.54, 2.37] holds, and W7.traps (+1.34 [0.49, 2.19], Holm p 0.016) and W4.missed (+1.17 [0.33, 2.02], Holm p 0.046) read "precedes climbing". This leans mildly towards reading 1, since taking out April's own rating change is what restores the control, but those terms come after the exposure and carry its effect, so it may be a mediator artefact. Section 4 registered that this reading decides nothing: it would show that the data can see a link without the luck, not that the keys' model can. W7.traps' simultaneous interval there, [0.15, 2.53], lies inside its minimum of ±4.45, so even this non-deciding reading puts its link below 14 Elo per true SD.
- The no-gap outcome, R_end(April) − R_end(F2), on 21,594 players (EXP-0009's flawed baseline on this cohort): accuracy −0.79 [−1.51, −0.07], and W6 reads "precedes falling" (Holm p 0.011). The gap moved accuracy up by about 0.55, the direction the luck model predicts, which leans mildly towards a luck bias that the gap only partly removes. It is not a clean difference, because the no-gap model also keeps players without June's games.

## By how much players played in April

Deviation 4.2 found that the 1/√3 dilution holds only if January's and February's luck is forgotten, so for players with about 20 April games the bias could be about twice the registered one, and it asked for the primary by tercile of April's rapid games (`results.json`, `by_april_games`, exploratory). The terciles are cut among the players with a June end rating (in effect the 19,117 with an outcome) at 85 and 188 rapid games in April. The 1,838 players with 5 to 29 April games (19,117 less the 17,279 with 30 or more) are all in the lowest tercile, 29% of its 6,323; the other 71% played 30 or more. Elo per observed SD, 95% interval:

| Quantity | Fewer than 85 (6,323) | 85 to 187 (6,408) | 188 or more (6,386) |
|---|---|---|---|
| accuracy (control) | −0.46 [−2.02, 1.11] | 0.21 [−1.40, 1.83] | −0.76 [−2.50, 0.98] |
| W4.allowed | −0.33 [−1.86, 1.20] | 0.69 [−0.85, 2.22] | 0.33 [−1.32, 1.98] |
| W5 | 0.19 [−1.22, 1.59] | −0.36 [−1.89, 1.18] | 0.55 [−1.10, 2.21] |
| W6 | −0.49 [−1.86, 0.88] | −0.23 [−1.79, 1.33] | 0.02 [−1.66, 1.70] |
| W7.traps | 0.91 [−0.57, 2.40] | −0.40 [−1.92, 1.13] | −0.02 [−1.63, 1.58] |
| W9a | 0.68 [−0.69, 2.06] | 0.66 [−0.82, 2.14] | 0.38 [−1.19, 1.95] |
| W4.missed | 0.15 [−1.28, 1.59] | 1.63 [0.06, 3.21] | 0.80 [−0.89, 2.49] |
| W7.prep | 0.71 [−0.74, 2.16] | 0.85 [−0.65, 2.36] | −0.77 [−2.41, 0.87] |
| W9b | 0.12 [−1.95, 2.19] | −0.07 [−2.71, 2.58] | −2.86 [−5.72, −0.01] |

Player counts are those in accuracy's fit; the keys' fits have slightly fewer (W9b about 2,100 to 2,600). If the registered luck were what failed the control, accuracy should rise with April's games. It does not: the heaviest tercile, where the registered model leaves almost no luck, reads lowest. But each tercile's interval is about ±1.6 to ±1.7, so a difference between the lightest and the heaviest tercile smaller than about 2.3 Elo per observed SD could not be told from chance. The registered bias for a player with 20 April games is −0.84, and twice that is −1.7 (deviation 4.5 and 4.2), both inside that margin. (A difference of about 3.3 would be needed for an 80% chance of seeing it.) So the tercile reading neither supports nor rules out a bias concentrated in light players. It does limit reading 1 in one way: in the heaviest tercile the memory model leaves almost no luck, yet a link of 5 Elo per true SD would give about +2.16 per observed SD at the cohort's reliability, against an estimate of −0.76 and an upper end of 0.98. So reading 1 needs a bias of at least about 1.2 Elo per observed SD that survives heavy April play: not the luck the gap month was built to remove, but a bias of another form, such as deviation 2's catch-up term. This is exploratory and does not decide. Two of the 27 exploratory intervals exclude 0, W4.missed in the middle tercile and W9b in the heaviest (only just); neither is read.

## What the rest shows (secondaries, none decides)

- Within the same months, everything but W9a and W9b moves with the rating (the contemporaneous change, R_end(F2) − R_end(F1)): accuracy +15.5 Elo per observed SD [14.4, 16.6], W7.traps +8.5, W5 +7.2, W4.allowed +5.9, W7.prep +4.7, W6 +3.2, W4.missed +1.5; W9a −0.5 [−1.45, 0.48] and W9b +0.8 [−0.69, 2.28]. The rating change and the rates come from the same games, so this is descriptive only.
- The F1 level predicts the change to the end of June (the level family, confirmatory): per SD of a better level, W7.prep +8.2 [6.7, 9.6], accuracy +7.9 [5.7, 10.0], W7.traps +4.9 [3.0, 6.8], W4.missed +3.3 [2.1, 4.6] and W5 +2.9 [1.5, 4.3] (Holm); W4.allowed, W6 and W9a below the minimum. As in EXP-0009, this is the rating catching up with a level of play, not evidence that teaching a key helps.
- Weighting the window mean by each window's inverse binomial variance changes nothing (accuracy −0.25 [−1.19, 0.70]; the same reads).
- Attrition: 57.9% of the F1-eligible stayed into F2, 74.5% of the most active tercile in F1 against 45.5% of the least, and 44.3% in B0 against 62.5% in B3. 80.2% of the cohort had an outcome. No change in any quantity moved the chance of an outcome by more than 0.9 points per SD (accuracy, −0.89). The inverse-probability-weighted primary matches the unweighted one (accuracy +0.11 [−0.91, 1.13]).
- By band (exploratory): accuracy +7.0 [−1.8, 15.9] in B0 (272 players), −0.42, −0.80 and −0.22 in B1 to B3; no key's 95% interval excludes 0 in B0, B1 or B3, and in B2 only W4.missed's (+1.83 [0.48, 3.17]).
- Blunder rate (exploratory): +0.27 [−0.64, 1.19].

## What this does not show

- No causal claim either way. These are anonymised Lichess players who ask for server analyses and stayed active for six months. The result is no candidates to teach. It is not evidence that teaching any key is useless.
- The five "below" reads are not a result. They would say "a fall in these five weaknesses over three months did not come before further climbing of 14 Elo per SD" only if the control had held. Reported here, they are what the design saw under a bias of unknown size.
- A one-off improvement that the rating had caught up with by the end of April reads zero by construction (section 1). W4.missed and W9b have no measurable reliability over three months at these game counts.
- Confounders the design does not remove: which games a player has analysed, rating deviation (a returning account's rating moves more), second accounts and sandbagging.
- The nine keys that need the enrichment, W1 "Leaving pieces hanging" and the tactics among them, are not measured; at this design they would cost about 13,400 CPU-hours.

## Deviations, and what they mean for the reading

1. **An unplanned start, stopped unread** (11:09 to 11:47 UTC, before the sizing commit; read from the container at the time, not logged). No output was read. Its 13 CPU-minutes count against the cap. No effect on the reading. The tooling fix is ADR 0118, decision 5: `check` now reruns only committed results.
2. **The size of the expected luck bias is not identified.** EXP-0009's primary-minus-adjusted shift measures catch-up and luck together, so the registered bias (−0.30 for accuracy) can be too small or too large by an unknown factor. The rule subtracts no bias, so this cannot turn a null into a candidate. A larger true bias pulls the control down with the keys, which leads to outcome 3, not to a false outcome 2. Outcome 3 is consistent with that path but does not show it: what the result cannot say is whether the bias is the cause. Reading 1 above needs a bias 4.8 to 8 times the registered one, which nothing measured here excludes; the heaviest tercile suggests that if it is there, it is not the luck the gap month was built to remove.
3. **The out-of-memory run and the slotted record.** The killed run (2.04 CPU-hours) wrote nothing and nobody read anything. The fix changes no selection, order or computation (byte-identical on the synthetic cohort under all three truths). The run used the file whose sha256 section 10 states (`59ae1000…`). No effect on the reading.
4. **The maths audit's findings, registered before any result.**
   1. The level leak's sizes: the F1-level sensitivity, which carries the larger leak, has no key climbing, so neither model's leak is behind any read.
   2. The dilution: the bias for players with about 20 April games could be about twice the registered one. Reported by tercile above. The terciles are cut at 85 and 188 games, and 29% of the lowest tercile (1,838 players) played 5 to 29 April games; players with 30 or more April games give the same failed control.
   3. Outcome 3 at the lower-bound reliabilities is 0.81 to 0.93, not 0.82 to 0.93. Not used by the reading.
   4. Under `analysis.py`'s reading, the planned chance of outcome 3 with no key linked was about 7.5% averaged over a control of 5, 7 and 10 Elo per true SD, and about a third (0.32) at twice the registered bias with the control at 5. The result is the outcome the audit put at about one in three if the bias is about ×2, but the estimate sits 3.7 standard errors below what even that case predicts (reading 1).
   5. Section 2's −1.5 and −0.7 used stage 1's ratio. The plan's −0.31 is right; the sizing step's −0.30 is the value this reading uses. Not otherwise used by the reading.

## What changes

- Nothing in the product. `trainability` (`backend/crates/profile-core/src/constants.rs`) keeps its rows from the research notes.
- The site keeps "no data-driven teaching order yet".
- No third follow-up. EXP-0009's section 9 allowed one, this was it, and a second "need more data" keeps the rows. Whether a weakness is worth teaching first now goes to the learning experiments (v0.6), which test teaching directly instead of reading it off natural change.
- Stage 2 is not filed: its price, about 13,400 CPU-hours, is for a design whose control failed twice.

## Next

1. **The luck share, measured directly on this cohort (an issue to be filed under #94; not a follow-up of the trainability question).** It informs the design of the next observational experiment that reads a rating outcome, EXP-0004 (#94, the Tier 2 design on real players), not the trainability rows. The question is whether the luck part of reading 1 is large enough to explain why EXP-0029's control failed. If the bias on accuracy is at least 1.46 Elo per observed SD, the size reading 1 needs, then a gap month is not enough, and #94 needs a measured luck term or an outcome that is not an end rating. If not, reading 2 or a bias of another form remains, and #94 then needs a control whose lasting link is measured before it is relied on. Design: on the 19,117 players with an outcome, add to the primary model each player's F2 luck, the score their January to March games gave beyond what both sides' play in those games predicts (F2 because the exposure comes from those games), and read the change in accuracy's coefficient as the bias. It needs both sides' accuracy per game, which has to be checked in `cli lab observe`'s output before registering. The result is one-sided: a luck term built that way is noisy and nearly orthogonal to accuracy, so it pulls the change towards zero, and a small result shows reading 2 only if the measured luck is close to the rating's luck, which the registration must argue. Its result will not be used to re-read EXP-0029's keys; that would be the third follow-up the rule forbids. Cost: no streaming (the cohort is on disk), about 3.5 CPU-hours a pass and two passes, and about a day of maintainer time. Value score: impact 1 (a design, not the product) × uncertainty 3 ÷ cost 1 = 3.0. Feasibility at the available n (`math.md`, section 5, `N-results`): if the measurement's standard error is no larger than the primary's for accuracy, 0.48, the chance of detecting a bias of −1.46 against none at 0.05 is 0.86, and of telling it from the registered −0.30 about 0.67. The registered −0.30 itself is detected 0.10 of the time and twice it 0.24, so it cannot tell ×1 from ×2. Kill rule: it closes unrun if #94 is registered without a rating outcome.
2. **The learning experiments (#99; their sizing, EXP-0017, #112):** the question of which weakness to teach first moves there, tested by teaching, not by natural change.
