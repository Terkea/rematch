# EXP-0042: strong flaws in rare-chance keys go unranked

- Status: decided without a run (`decision.md`). It was a draft, never frozen: `analysis.py` holds only the rule and its constants, since the run needs a spec stage that does not exist yet (section 3), so section 10 has no hash.
- Issue: the roadmap entry "EXP-0042: strong flaws in rare-chance keys go unranked" (branch `chore/roadmap-exp-0042`)
- Author: the maintainer, with Claude (lane `exp/0042-rare-key-detection`)
- Kind: comparison. One candidate and a frontier of eight minimum-evidence values for W4.missed and W9b, against the champion, on one build, through `cli lab … --pipeline`.
- Follows: none. T2's first run (#243) stopped at its planted control P1, and the owner chose to investigate the champion's misses.
- Registered: the first commit that adds this file.

## 0. Value case

- Decision it informs: whether the champion (algo-8.0.1) gets a lower minimum evidence for missed mates (W4.missed) and low-clock blunders (W9b), so that a strong flaw in those keys can rank; or whether the gate stays and T2's P1 is redefined for them.
  - T2's first run (#243, `controls-3-plantable/results.json`) planted a flaw at three times the band's 75th percentile rate in one rankable key per player. The champion focused on the planted key, or on the player's own next-worst key, for W4.allowed 1.0, W9a 1.0, W7.traps 0.802, W5 0.734, W4.missed 0.473 and W9b 0.274; in all, 0.749 against P1's 0.95. The own-past ranker scored 1.0. NS-2 waits on P1.
- **The diagnosis** (`math.md`, Results 1 to 3 and 8; `dev/diagnosis.json`, P1's own 2,000 units only). A Python transcription of the champion reproduces #243's per-key counts and shares exactly: 313, 329, 364, 334, 336 and 195 planted players, and P1's 0.749065.
  - **The minimum evidence stops the planted flaw.** W4.missed and W9b need 40 chances in the window before they can be ranked (`constants.rs` `min_evidence`, read by `claimable_weakness` and by the timeline's state gate). P1's W4.missed players had a median of 0.5745 chances a game, 34 chances in their window; W9b's had 0.2289 a game, 17 chances. The gate passed 0.434505 of the W4.missed plants and 0.235897 of the W9b plants. The 80% interval passed 1.0 and 0.958974. The floor passed 0.939297 and 0.620513, and every plant the floor stopped, the gate had stopped too.
  - **The prior does not.** It weighs at most two games, so at most 2/(G + 2) of the posterior mean, 0.0625 at 30 games, whatever the key (Result 3).
  - **The floor is a second wall for W9b.** The excess is at most (1 − median) × chances a game × EPL per event (Result 1). At B2's 0.2070 W9b chances a game that is 0.062 points a game at a rate of 1. A W9b rate must reach 0.4008 in B2 to clear 0.02, and in B1, at 0.0934 chances a game, it can barely clear it at any rate.
  - **How the window bounds it.** 40 chances take 61 games at B2's W4.missed rate and 194 at its W9b rate (Result 2). So at 30 games W4.missed is gated unless a player has at least 1.33 chances a game, and at 80 games W9b is still gated for a typical player.
  - **The ranking is a third wall, by design.** With no gate, 0.939297 of W4.missed plants would be flagged, but the planted key would be the focus for 0.632588: the rest are outranked, mostly by W9a, because a mate missed in one game of four costs fewer points a game than a real time-trouble habit. For W9b the same figures are 0.620513 and 0.4. P1's plants are strong in rate, not in points a game.
  - The same gate explains W5's and W7.traps' misses: their gates passed 0.695055 and 0.793413 of their plants.
- **The lever.** The smallest one the diagnosis supports is the minimum evidence of W4.missed and W9b, nothing else. It is not a field of `PipelineSpec` today (`pipeline.rs` has the prior, a global flag level and floor, and the excess). So it needs Rust work first: a per-key `min_evidence` override in the spec, read both by the ranking gate (`min_evidence_met`) and by the timeline's state gate (`series_setup`). Without the timeline half a newly ranked key keeps a neutral state and can never be the focus (A3).
- **The trade, as the planning model puts it** (`power.json`, Result 9). Removing the gate (the candidate, 0 chances) would lift the planted key's focus share from 0.357827 to 0.632588 for W4.missed and from 0.194872 to 0.4 for W9b. It would also newly flag about 0.0574 of clean players at 30 games, against a margin of 0.01. At 30 chances the model's increase is 0.0097, but the gains are 0.0767 and 0.0513. No grid value gives both keys a gain of 0.10 within the margin.
- If the result is any one of the three outcomes below (`decide` gives exactly one), we act as follows.
  - **"ship"**: the candidate gains at least 0.10 on both keys (Newcombe lower ends) and adds fewer than 0.01 clean flags (Clopper–Pearson upper end). It ships as a new algorithm version, and T2 reruns P1.
  - **"reachable, not by the candidate"**: some grid value reaches on its point estimates. Nothing ships. One follow-up registers that value on another month's dev tables.
  - **"out of reach"**: no value reaches. Nothing ships, and the gate stays at 40. T2's P1 goes back to the owner with the measured frontier: plant by points a game rather than by rate, or accept the champion's measured W4.missed and W9b shares as P1's bar for them.
- **Predicted outcome** (Result 9, `power.json`): "out of reach". Simulated through `decide` at the planning model it is 1.0, and with the model's clean shares halved 0.9704 against "reachable" 0.0296. Our stated probabilities, allowing for model error the simulation does not carry: "out of reach" about 0.9, "reachable, not by the candidate" about 0.1, "ship" below 0.01.
- **Why run it when the model predicts it.** Two parts of the model are untested on the product. The clean arm's chance structure is modelled from T2's band rows, not observed. And the timeline's states under a lower minimum evidence are assumed to be focus states. The lab does not decide on a transcription. But see the kill rule's first item: the model's answer may be enough for the owner.
- Expected cost: no engine, no database, no AI tokens.
  - Rust first: the spec field, its tests, its manifest entry. About a day.
  - 119,601 profile calls and 119,601 rank calls: 9 specs on about 7,657 planted units (68,913), 9 specs on 4,608 clean players at 30 games (41,472), and the champion and the candidate at 60 games (9,216). And 68,913 timeline calls.
  - #243's controls took 93.3 seconds for 2,000 planted units under one spec. At that rate this run is about 70 minutes of one core.
  - About three days of maintainer time in all.
- Value score: impact 2 × uncertainty 1 ÷ cost 2 = 1.
  - Impact 2: it decides the gate for two keys and how T2's P1 treats them; NS-2 waits on it.
  - Uncertainty 1: the model puts "out of reach" near certain.
  - Cost 2: a Rust stage before the run.
- Cheaper alternative? Yes, and it may be enough: take this registration's planning frontier to the owner now. If the owner moves P1 to points a game, or accepts the champion's shares as P1's bar for these keys, no algorithm change is sought and the experiment closes unrun (kill rule). It runs only if the owner wants the gate's trade measured on the product.
- Kill rule. The experiment is closed unrun, with the reason in `summary.md` and `lab/findings.md`, if any of these happens:
  - the owner, shown the planning frontier, decides no change to the minimum evidence is wanted;
  - the spec field is not built, or it reads the gate in only one of the ranking and the timeline;
  - #243 does not merge, or the dev tables' `reference.json` or `units.jsonl.gz` change (their sha256 are in `inputs.sha256`);
  - the seven-key generator (`feat/lab-17-key-generator`) does not merge;
  - ADR 0119 drops or changes D3;
  - the product's champion arm on P1's units does not reproduce #243's per-key counts (a check the run makes first);
  - `power.json` contradicts the design: a guard size above 768 a cell, or "out of reach" below 0.5 at the model. Then the design is revised and reviewed before any freeze.
- Compute budget: 119,601 `profile_calls`, 119,601 `rank_calls` and 68,913 `timeline_calls`; cap 150%

## 1. Question

A player who misses a mate in one game of four, and misses most of the mates they get, has a real and teachable flaw. Rematch does not tell them for their first 60 games or so, because missed mates need 40 chances before they can be ranked, and such a player gets one chance in about two games. Low-clock blunders are rarer still. Can a lower minimum evidence for those two keys find such flaws sooner without telling clean players about flaws they do not have?

## 2. Hypotheses

- H0 (the candidate): with no minimum evidence for W4.missed and W9b, either key's planted focus share gains less than 0.10, or the 30-game clean share rises by 0.01 or more.
- H1: both keys gain at least 0.10, and the clean share rises by less than 0.01.
- The frontier: some value of the grid gains at least 0.10 on both keys with a clean rise of at most 0.01 (point estimates), or none does.

Rival explanations, and what separates them:

- **The ranking, not the gate.** A flagged planted key can still be outranked (section 0). The hit share counts the focus, and the flag share is reported beside it, so the two walls are told apart.
- **The timeline's state.** A key with a neutral state cannot be the focus. The spec field moves the timeline's gate with the ranking's, and the run reports the planted key's state.
- **The floor.** The floor is held fixed; W9b plants it stops are counted apart.
- **The clean model.** The guard is measured on synthetic clean players whose W4.missed and W9b follow T2's measured band rows. The rival, EXP-0002's structure (W9b at 10.6 chances a game), would make the W9b gate irrelevant and the guard blind (section 7).

## 3. Algorithm versions compared

| Role | Spec | What differs |
|---|---|---|
| Champion | `algorithm/pipelines/champion.json` (no override: W4.missed and W9b at 40 chances) | – |
| Candidate | `algorithm/pipelines/exp42-evidence-0.json`: W4.missed and W9b at 0 chances | the minimum evidence of two keys |
| Frontier only | W4.missed and W9b at 5, 10, 15, 20, 25, 30 and 35 chances | the same, built in `analysis.py` from `champion.json` |

**The spec stage this needs** (Rust, before anything runs): `PipelineSpec.min_evidence`, a map from key to chances, empty in the champion. Where a key is in it, its value replaces `constants::min_evidence(key)` in two places only: `min_evidence_met` in the estimate (so `claimable_weakness`), and the timeline's `series_setup`, so the key's state can leave `not_an_issue`. The strengths and colours keep the table. A value must be finite and at least 0, and only rankable keys may appear. The manifest gives each spec its own id (`algo::with_spec`). Its pull request carries a test that the champion's outputs are byte-identical with and without an empty map.

The run uses one build with that stage, and `analysis.specs` stops it if any spec differs from the champion in anything but its name and `min_evidence`.

## 4. Primary metric and ground truth

- Primary metric (exactly one, read per key): the share of planted units whose focus is the planted key (`ns2.focus_key` equals it), paired unit by unit, challenger minus champion, with its two-sided 95% Newcombe interval.
- Ground truth: T2's planting (#243, `ns2_tables.plant_series`): the planted key's events in every series point raised to ceil(min(1, 3 × the band's p75) × chances), at least one, and the unit's timeline recomputed by `cli lab timeline` under the same spec. A planted unit has a strong flaw in that key by construction.
- Guarded KPI (non-inferiority, ADR 0104): D3, the share of clean players with any ranked key at 30 games. The guard reads the clean players flagged under the challenger and not the champion, whose share bounds the D3 increase (Result 4), with its two-sided 95% Clopper–Pearson upper end.
- Secondary, confirmatory: each grid value's point gains and clean rise, with intervals (the frontier); the planted key's flag share (any rank); P1-style credit (#243's scorer); the 60-game clean rise of the candidate.
- Secondary, exploratory: which key outranks the planted one; the planted key's timeline state; the clean rise by band and dispersion.

## 5. The minimum effect that matters

- Gain: 0.10 in the planted key's focus share, per key. One player in ten with a strong flaw in that key would newly hear of it first. It is the house's margin (EXP-0001 to EXP-0041) on the other side.
- Guard margin: 0.01 in the 30-game clean share, set before any model figure was computed. D3's target is 0.05 (ADR 0119) and the champion is far above it (0.134 in EXP-0040's lab), so a change that adds a fifth of the target is not acceptable for this gain.
- The trade it prices: at most one clean player in a hundred newly told of a false weakness, for at least one in ten planted players in each key newly told of a true one.

## 6. Power analysis

- Method (`power.py`, output `power.json`, namespace `EXP-0042/scratch`): a transcription of the champion's estimate for W4.missed and W9b on modelled clean players; the guard's size exactly from the binomial law; the primary on paired multinomial tables drawn from the diagnosis's shares; the predicted outcome by simulating `analysis.decide` over the whole grid. No algorithm is called.
- Inputs: T2's dev reference rows for B1 to B3 (share of games with a chance, mean chances in such a game, median, pooled rate, EPL per event; sha256 in `power.py`); P1's per-key shares from `dev/diagnosis.json`; the fresh units expected from P1's eligible shares: 4,780 for W4.missed and 2,877 for W9b (the pool of 6,780 less P1's 2,000).
- The guard's size: 768 clean players a cell, 4,608 in all. It is the smallest of 256 to 4,096 at which the guard holds with probability at least 0.90 at a true rise of 0.005, half the margin: 0.9708. Its error at a rise of exactly 0.01 is 0.018, within 0.025.
- The primary: at the candidate's planning gains, and at a gain of 0.15 with 0.01 lost each way, both keys' primaries hold with probability 1.0 at the expected unit counts.
- The frontier at the model (30 games): the clean rise is 0.0574 at 0, 0.0437 at 10, 0.0264 at 20, 0.0097 at 30 and 0.0035 at 35. The planted focus gains (from 0.357827 and 0.194872) are 0.2748 and 0.2051 at 0, 0.0767 and 0.0513 at 30.
- Sensitivity: at the pooled rate instead of the median, the candidate's rise is 0.0712; at 60 games it is 0.0128.
- The predicted outcome: section 0.

Disclosure: what the author ran or read before this draft.

1. #243's committed results (`runs/dev-2026-02-2026-03/*`) and EXP-0038's decision.
2. `dev/diagnosis.py` on P1's 2,000 units, several times while it was written. It reads only units #243 already used. It reproduced #243 exactly before any challenger figure was read. Its frontier (`hit_by_min_evidence`) was computed after the candidate and the margin were set.
3. `power.py`, run three times in the lab image under `--memory=1g`. The first run had the candidate alone and stopped on the guard's size check. The second showed the candidate's predicted guard failure. The third added the frontier, the "reachable" and "out of reach" outcomes, and the halved-model sensitivity. The design moved from a lone candidate to a frontier because of the second run. The candidate, the gain and the margin did not move.
4. Nothing has read the fresh units. No seed in the namespace `EXP-0042` has been drawn.

## 7. Design

- Unit of analysis: the planted unit for the primary, the clean player for the guard. Every spec sees the same units and players, so every comparison is paired.
- The primary arm: T2's dev tables (#243, `data/t2-ns2/dev/2026-02-2026-03/27b5dbe56ca7a4f3`). The units are the pool less the 2,000 `ns2.select(pool, "T2/dev/first-run", 2000)` that P1 used. Every remaining unit is planted twice, once in W4.missed and once in W9b, by `plant_series`'s rule with the key fixed. A copy whose key has no series point or no band row is not plantable, is counted and left out, as in P1. The planting draws nothing, so the primary has no seed. The two copies of a unit are analysed in separate tables, never pooled.
- The guard arm: the seven-key generator (`rematch_lab.generators`, `feat/lab-17-key-generator`), with W4.missed's and W9b's chances and rates replaced by T2's dev band rows: a game has a chance with probability nGames / games, then 1 + Poisson(oppsPerGame − 1) chances; the rate is the band's median; the benchmark is the measured row. The generator's own W9b (10.6 chances a game) would meet 40 chances in four games and could not see the lever. Bands B1, B2 and B3, dispersion none or a design effect of 1.5, two games a day, 768 players a cell. Each player's 60 games are built at 30 (every spec) and at 60 (the champion and the candidate).
- Seeds: the guard draws `clean/<band>/<dispersion>`, six names in the namespace `EXP-0042`. A feasibility run draws the same names in `EXP-0042/scratch`. `power.py` draws only `power/…` and `math_check.py` only `math_check/…`, both in `EXP-0042/scratch`.
- Development and confirmatory data: P1's 2,000 units (development, already used) and the fresh units (confirmatory). The grid, the candidate, the gain and the margin were set on the development units and the model.
- Held fixed: the detectors, the band reference, every other key's minimum evidence, the prior, the 80% interval, the 0.02 floor, `MIN_GAMES`, the trainability, the focus gate.
- Data: `inputs.sha256`. No real player's identity is read; the tables hold pseudonyms.
- Leakage controls: the planted series are the units' games before t only (`ns2.check_facts`); the post window is read only for the secondary credit.
- Reuse: #243's tables, planting rule and focus; EXP-0002's generator through the seven-key generator.

## 8. Analysis plan

- Per spec: each key's paired hit table against the champion, and the count of clean players flagged under the spec and not under the champion.
- Effect sizes: per key, the paired gain with its 95% Newcombe interval; the clean rise with its 95% Clopper–Pearson interval.
- Multiple comparisons: one candidate. Its two primaries and its guard form an intersection–union test (Berger 1982), so its chance of shipping while failing one standard is at most the largest single error. The seven frontier-only values ship nothing; they classify, on point estimates, what a follow-up would confirm.
- Diagnostics: the run stops if an `algorithm_id` changes between calls, if a spec fails `analysis.specs`, or if the champion arm on P1's units does not reproduce #243's per-key counts. It reports any clean player the champion flags and the candidate does not, which Result 4 says cannot happen.
- Exclusions: unplantable copies (above), counted. Nothing else.

## 9. Decision rule

The rule is `decide` in `analysis.py`.

- **Ship**: for both W4.missed and W9b, the candidate's 95% Newcombe lower end of the paired gain lies strictly above 0.10, and the 95% Clopper–Pearson upper end of its newly flagged clean share lies strictly below 0.01.
- **Reachable, not by the candidate**: the candidate does not ship, and some grid value has point gains of at least 0.10 on both keys and a point clean rise of at most 0.01. Nothing ships; one follow-up confirms that value on another month's dev tables.
- **Out of reach**: neither. Nothing ships; the gate stays at 40, and P1's treatment of W4.missed and W9b goes to the owner with the frontier.

The three outcomes partition the sample space (Result 7). Errors: a candidate whose clean rise is at least 0.01 ships with probability at most 0.025 (Result 5); one whose gain is exactly 0.10 on a key passes that key's primary with probability about 0.025 (Newcombe is approximate, Result 6).

The trade-offs this rule accepts: the worse key decides; the frontier reads point estimates; and the guard is a bound, so it can only overstate the D3 rise (Result 4).

### Stopping rules

- Early stopping and futility: none; one run is about 70 minutes of one core.
- Budget: the run aborts at the cap of section 0. An aborted run is a failed result.

## 10. Analysis code

- Entry point: `lab/experiments/EXP-0042/analysis.py` (`python analysis.py --out DIR`). Today it holds the rule and its constants only and refuses to run.
- Analysis code sha256: none yet. It is computed when the run body is written, after the spec stage merges, and before the freeze.

## 11. Deviations

None. The experiment was closed before any run, by the kill rule's first item: the owner, shown the planning frontier, chose to record the diagnosis and not to build the spec stage (`decision.md`). The draft above is kept as it stood.
