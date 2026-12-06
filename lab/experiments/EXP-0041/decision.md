# EXP-0041: decision

- **Decision (section 9): out of reach.** No flagging threshold on the grid brings D3 to 0.05 in the lab within the detection guard over all five flaw types. Without W5 none does either, but on the point estimates that reading is too close to call at `per_key-0.92` and `per_key-0.94`. `decide`, re-applied by `math_check` to the committed tables, gives the same outcome and both frontiers exactly.
- **The two close rules miss on different axes.**
  - `per_key-0.92` misses on the share: 0.0522 [0.0483, 0.0562] of clean players at 30 games, just above 0.05. Its worst loss without W5 is within the margin, 0.0775, with W1 and W9b tied at 0.0775.
  - `per_key-0.94` misses on the loss: its share is 0.0398, but W9b's recall at 2 falls by 0.1042 [0.0893, 0.1200], just past 0.10.

  Both intervals reach the other side of their line, which is why the call is close (`math.md`, Result 9). Neither rule meets D3 without W5, and nothing here says either one would.
- **The frontier over five types.**
  - The least clean share within the margin, x†, is 0.1015 [0.0962, 0.1070], at `per_key-0.85`, with a worst loss of 0.0469.
  - The least worst loss at 0.05 or below, y†, is 0.1927 [0.1729, 0.2123], at `per_key-0.94`, with a share of 0.0398 [0.0364, 0.0434].
  - W5 binds every time. At `per_key-0.92` it loses 0.1504.
- **The frontier without W5.** x† is 0.0522 [0.0483, 0.0562] at `per_key-0.92`, and y† is 0.1042 [0.0893, 0.1200] at `per_key-0.94`.
- **The scope: the lab only.** A lab clean player has five live keys, and about two of them can be ranked at 30 games. Holm and Benjamini–Hochberg (BH) at a level λ therefore act as per-key thresholds near λ/17 (`math.md`, Result 2), and they sit on the same frontier as `per_key`.
  - `flag_family` counts all seventeen rankable estimates as the family size m on every profile, the ones without a benchmark at the largest surrogate, which is never selected. So in production too a family rule pays the divisor of 17. But a production profile on the default peer benchmark (ADR 0080) can rank seven keys: the lab's five, plus W4.allowed and W9a. W6 and W7.prep are mirrors with no peer row (ADR 0081), and the other eight need enrichment that opponent sides never get. All seventeen can be live only on the opt-in lichess-bands benchmark. Nothing here measures Holm or BH on either.
  - The lab's share is a lower bound on a production player's under every rule (Result 10). It is not a measurement of production.
- **The pro forma candidate, BH at 0.3.**
  - It flagged 274 of 12,288 clean players, 0.0223, with an upper end of 0.0251. That passes the primary, but it means nothing beyond the lab: there it is a per-key threshold near 0.3/17.
  - Its guard fails on W5, W1 and W9b. The paired change in recall at 2 at 80 games was −0.2734 [−0.2954, −0.2509] on W5, −0.1556 on W1 and −0.1504 on W9b.
  - It does not ship.
- **D3's target went back to the owner** with the whole frontier: x† and y† with their intervals, with and without W5. **The owner's decision, 2026-12-06:** keep D3's target at 0.05 and attack the cause. Every flagging threshold on the registered grid misses D3 in the lab, so **we stop moving thresholds**: no further experiment on the grid's levels, the per_key level or a family level, is registered on this lab. The order of work is:
  1. a lab in which every key production can rank is live (seven on the default peer benchmark), so D3 can be measured as production would see it (the first Next item);
  2. per-key priors and evidence, as EXP-0040 did for W5;
  3. gravity (EXP-0010, #105), judged on real games.
- **The champion here.** 1,686 of 12,288 clean players were flagged at 30 games, 0.1372 [0.1312, 0.1434]. EXP-0040's 1,645 is a different count only because these are new draws. At 60 games the share is 0.3035.
- **The prediction.** `power.json` gave "out of reach" 0.415 and "out of reach but for W5" 0.585, and the registration stated about 0.4 and 0.55. "Out of reach" happened. The model was close: `per_key-0.92`'s share was planned at 0.0498 and measured at 0.0522, and its W5 loss was planned at 0.1568 and measured at 0.1504. The split between the two outcomes turned on that share, 0.0022 above D3.
- **A design flaw for any future family candidate.** `flag_family` takes the family size m to be every rankable estimate on the profile, 17 always. That counts the ten keys that can never have a benchmark on the default peer benchmark, each at the largest surrogate. In production that makes any family rule needlessly strict: Holm's first step tests against α/17, where only seven keys can ever be flagged. The family should count only the keys with a benchmark for that profile. This does not change EXP-0041's lab result: its outcome was set by the `per_key` arm, which has no family size, and the family rules sat on the same frontier.
- **What not to read into it.**
  - D3 is not shown impossible. Only thresholds on this lab's estimates are ruled out.
  - "Family rules fail" is not a finding, for the scope reason above.
  - `per_key-0.92` does not meet D3 without W5: its share is above 0.05.
  - BH-0.3's passing primary is not evidence for anything outside the lab.
- **Integrity.**
  - The run was launched from the frozen commit (the freeze tag, at a6666d9e), on algo-8.0.1+f5133b5aceb1, with one CPU, no network and the repository read-only.
  - Between the freeze tag and the run commit, only `results.json`, `figures/frontier.png` and `run.out` were added.
  - The part-two review reran it under `run_measured`, and `results.json` and the figure were byte-identical.
  - No seed name in the registered namespace `EXP-0041` was drawn before the run.
- **Compute.** 32,256 profile calls and 364,032 rank calls, of a budget of the same (cap 150%). It took 1,302.9 seconds of one core, 21.7 minutes, and peaked at 403.2 MB. No engine, no database, no AI tokens.

## Deviations

None.

## Next

1. A lab in which every key production can rank is live for clean players (seven on the default peer benchmark, all seventeen on lichess-bands), so D3 is measured as production would see it (`Issue: "Lab: clean players with every weakness key live, so D3 is measured as production sees it"`). Before any family rule is a candidate again, `flag_family`'s family size should count only the keys with a benchmark on the profile, not all seventeen. Holm and BH can only be judged as family rules there, and per-key priors and evidence are measured against it.
2. EXP-0010 (#105), gravity: rank by points lost per game, judged on real games, with its D3 guard read against this run's champion at 0.137. On this lab at 12,288 clean players, such a change can be shown to meet D3 with probability 0.9996 if it brings the share to 0.04, and 0.7236 if it brings it to 0.045 (`math.md#Result 11`).
