# EXP-0041: can any flagging threshold bring D3 to 0.05 in the lab

- Status: pre-registered
- Issue: #236
- Author: the maintainer, with Claude (lane `exp/0041-family-flags`)
- Kind: comparison. A bound (a frontier over seventeen flagging rules), and one pro forma candidate against the champion, on one build. Both run through `cli lab rank` with the spec in the request's `pipeline` (ADR 0120, #237), and no input is edited.
- Follows: none. EXP-0040's decision names D3 as still open (`lab/experiments/EXP-0040/decision.md`, "D3 is still not met"), and ADR 0120's order of work names this experiment third. It is not a "need more data" follow-up.
- Registered: the first commit that adds this file (`git log --diff-filter=A -- preregistration.md`).

## 0. Value case

- Decision it informs: whether D3, as the KPI is measured in this lab (EXP-0013's synthetic clean players), can reach 0.05 at an acceptable detection cost by any flagging threshold, and what the least cost is.
  - D3 asks that a clean player be shown a weakness at 30 games at most 0.05 of the time (ADR 0119).
  - On the current champion (rank-v2), 1,645 of EXP-0040's 12,288 clean players were flagged at 30 games, 0.134, and keys other than W5 flagged 0.123. EXP-0038 and EXP-0039 moved the floor and EXP-0040 moved W5's prior. None of them asked how strict the flagging test itself must be.
  - The flagging seam of algo-8.0.1 makes that test a stage of the spec. The registered run ranks the same players under seventeen rules: `per_key` at nine levels, and Holm and Benjamini–Hochberg (BH) at four each. Each rule gives two numbers: the share of clean players flagged at 30 games, and its worst loss, over EXP-0001's five flaw types, in recall at 2 at 80 games, paired against the champion. The frontier of those points is the experiment's value (`math.md`, Results 5 and 9).
- **What this does not decide.** A lab profile has five live keys, not seventeen. A family rule here is a per-key threshold near its level over 17 on about two keys (`math.md`, Result 2): it pays the 17-key divisor with no relief from testing many keys. So nothing here says how Holm or BH would behave in production. "Out of reach" means out of reach in this lab. It says nothing about family rules on real profiles, which need a 17-key generator (section 9, Next). The lab's share is a lower bound on a production clean player's, rule by rule (Result 10).
- If the result is any one of the four outcomes below (`decide` gives exactly one), we act as follows.
  - **"ship"** (pro forma; predicted below 0.01): the one candidate, BH at 0.3, meets D3, shown at one-sided 0.025, and no flaw type's recall is shown to fall by 0.10. It ships only as section 9 says, as a major version with the language fixes there and its own pull request. Even then, the lab result says nothing of production's family behaviour (above).
  - **"reachable, not by a candidate"**: some grid rule has a point clean share of at most 0.05 and a worst point loss under 0.10, over all five types. Nothing ships. A follow-up registers that rule on new seeds, as a confirmatory test.
  - **"out of reach but for W5"**: no rule reaches 0.05 within the margin over all five types, but one does over the four without W5. W5 alone flips the verdict. Nothing ships. The owner gets one question: accept W5's measured loss at that rule (reported with its interval), keep D3 unmet in the lab, or wait for a per-key level by key, which lets W5 keep the champion's test while the others tighten. That last is a spec stage the seam does not have yet; it is filed as a Next issue.
  - **"out of reach"**: not even without W5. We stop moving flagging thresholds, and D3's lab target goes back to the owner with the measured frontier, its least share within the margin and its least loss at 0.05, each with its interval.
  - In every outcome, a frontier flagged **too close to call** (`math.md`, Result 9) is worded "on the point estimates, too close to call at <rules>". Those rules are the ones the owner or the follow-up confirms on new seeds.
- Predicted outcome (`math.md`, Result 8, from `power.json`).
  - The planning model reproduces EXP-0040's measured champion: 0.1334 against 0.1339 in all, a ratio of 1.0038. Each of W1, W9b, W5 and W4.missed is within 0.0025.
  - `per_key` at 0.92 is the rule that decides. Its planning share is 0.0498, just under 0.05. There W5 loses 0.1568 of its recall at 2, and W1 and W9b lose 0.0737 and 0.0773.
  - The candidate, BH at 0.3, flags 0.0229 of clean players. It loses 0.2754 on W5 and about 0.15 on W1 and W9b, so it fails the guard.
  - Simulated through `decide` at the registered sizes, the outcomes are "out of reach but for W5" 0.585, "out of reach" 0.415, and "ship" and "reachable, not by a candidate" 0. The split between the two turns on whether `per_key-0.92`'s measured share falls at or under 0.05, which is within one standard error of it. The frontier is therefore likely to be flagged too close to call.
  - Our stated probabilities: "out of reach but for W5" about 0.55, "out of reach" about 0.4, "reachable, not by a candidate" about 0.05, and "ship" below 0.01. The 0.05 is our allowance for model error. It is not simulated.
  - So the likelier outcome is that W5 alone keeps D3 out of reach in the lab. That sharpens the follow-up: either a W5-specific change, a per-key level by key that leaves W5 at the champion's test, or W5's own evidence, or the 17-key generator that can judge family rules as they would run in production (section 9, Next).
- Why run it when the model predicts it.
  - The decision goes to the owner, and it should rest on the product's frontier, not a transcription. The lab forbids deciding on a re-implementation, and EXP-0040's planning model was off by a quarter in one calibration.
  - The model puts the outcome on a knife edge between "out of reach" and "but for W5", and only the product's measured frontier can say which side. The owner's question differs between the two.
  - The race costs two rank calls a player, and it is the first run of `--pipeline` end to end with no edited data, as ADR 0120 asks.
- Expected cost: no engine, no database, no AI tokens.
  - 32,256 profile calls: 12,288 clean players at 30 and 60 games, and 7,680 flawed players at 80.
  - 364,032 rank calls: seventeen rules a player, and two more at 60 games.
  - EXP-0040 spent 953.5 seconds of one core on 64,512 profile and 64,512 rank calls. At most that cost per call, this run is under 100 minutes of one core, and about an hour is expected.
  - A feasibility run on scratch seeds measures it before the freeze (section 6). Its kill rule is set now: a peak above 1 GB, or more than two hours of one core, cuts the grid before the freeze. Holm and BH at 0.05 and 0.1 go first.
  - About two days of maintainer time.
- If it goes live (decided with the decision, ADR 0121 G16), it runs at `rerun: release`. The frontier moves only when an estimate or the flagging seam changes, and EXP-0013 guards the champion's 30-game share on every pull request.
- Value score: impact 3 × uncertainty 1 ÷ cost 1 = 3
  - Impact 3: D3 is a release KPI no lever has met, and the outcome either names a threshold that meets it in the lab or sends its target back to the owner with the price.
  - Uncertainty 1: no threshold is expected to meet D3 over all five types. Which "out of reach" outcome, and so which question goes to the owner, is close to even; the run settles it on the product.
  - Cost 1: about a CPU-hour.
- Cheaper alternative? None that decides.
  - The planning model is a re-implementation, which the lab forbids deciding on.
  - EXP-0040's records hold the champion's flags only.
  - A tournament (ADR 0120, section 2) is not built yet, and its sealed holdout serves promotion, which nothing here does.
- Kill rule. The experiment is closed unrun, with the reason in `summary.md` and `lab/findings.md`, if any of these happens:
  - ADR 0119 drops or changes D3, or EXP-0013 changes how D3 is measured.
  - The flagging seam (#237) does not merge, or it changes what the rules read.
  - EXP-0010 (#105) or EXP-0026 (#127) registers a ranking quantity that replaces the confidence.
  - An estimate of a generator key changes in the champion.
  - `power.json` contradicts the registered design. That is, the clean or guard size it chooses is larger than the registered one, or its simulated outcome puts "out of reach" (the two outcomes together) below 0.5 or "ship" above 0.05. Then the design is revised and reviewed before any freeze, or closed.
- Compute budget: 32,256 `profile_calls` and 364,032 `rank_calls`; cap 150%

## 1. Question

In the lab where D3 is measured, a clean player is told about a weakness at their first report about one time in seven (EXP-0040). Each key is flagged on its own one-sided test at about one in ten. Can any threshold on that test bring D3 to one time in twenty without hiding too many real weaknesses? And how much detection does reaching it cost?

A chess example: a club player who hangs pieces exactly as often as their peers, and blunders on the clock exactly as often. At 30 games each of their two counts has about a one-in-sixteen chance of looking bad enough to rank. A stricter test cuts those chances. It also asks more of a player who really does convert badly in winning positions: such a player has about 32 chances in 80 games, too few to clear a strict test.

This is a question about the lab's D3. Whether a rule that accounts for all seventeen keys at once beats per-key tests on a real profile is a different experiment, on a 17-key generator.

## 2. Hypotheses

- H0 (the bound): in the lab, no rule of the grid flags at most 0.05 of clean players at 30 games while losing less than 0.10 of every flaw type's recall at 2 at 80 games.
- H1: in the lab, some rule does.
- For the candidate, H0c: its 30-game clean share is above 0.05, or some type's recall at 2 falls by 0.10 or more. H1c: neither.

Rival explanations of each outcome, and what separates them:

- **W5 alone sets the bound.** The frontier without W5 is computed beside the registered one, and it decides between the two "out of reach" outcomes.
- **The family counts dead keys.** The family rules overshoot in the lab (Result 2). The `per_key` arm has no divisor and is the bound's backbone (Result 1).
- **The surrogate is not a p-value** (A6(d)). The rules are compared on measured shares, not on their nominal levels.
- **Competing flags.** The paired tables are reported per type, and so are the flags alone (the key anywhere in the list).
- **Lab path against production.** EXP-0013's bounds hold, and Result 10 adds that the lab's share is a lower bound.
- **Sampling noise.** The intervals and the close-call flag (Result 9).

## 3. Algorithm versions compared

| Role | Spec | What differs |
|---|---|---|
| Champion | `algorithm/pipelines/champion.json`: `per_key` at 0.8, floor 0.02 | – |
| Candidate (pro forma) | `algorithm/pipelines/exp41-bh.json`: `bh` at 0.3, floor 0.02 | the flag only |
| Frontier only | `per_key` at 0.85, 0.9, 0.92, 0.94, 0.95, 0.96, 0.98, 0.99; `holm` at 0.05, 0.1, 0.2, 0.3; `bh` at 0.05, 0.1, 0.2 | the flag only, built in `analysis.py` from `champion.json` |

The run uses one build of algo-8.0.1 or later, with the flagging seam, and byte-identical profiles and rankings. `results.json` records the build's id and each spec's own id (`algo::with_spec`), and the run stops if any of them changes. The image is built from the run's commit.

Every player's facts go to `cli lab profile` once, under the champion: the spec's prior and excess are the same under every rule. Then `cli lab rank` runs once a rule, with the rule's spec in the request's `pipeline`, and `rank` re-flags the estimates under that rule with `flag_family`. No input is edited and no rule is re-implemented in Python. `analysis.specs` stops the run if `champion.json`'s flag is not `per_key-0.8`, if the candidate file does not carry `bh-0.3`, or if any spec differs from the champion in anything but its name and flag.

**Why one candidate, BH, at 0.3.** There is one candidate because, in the lab, Holm and BH are both per-key thresholds near $\lambda/17$ (Result 2), so a race of two would test the same thing twice at a Bonferroni cost.

- BH rather than Holm: at the same level BH flags a superset of Holm's selection (Result 3). Recall at 2 is not monotone, so that guarantees no smaller loss.
- 0.3: it is the largest family level that guarantees the 0.7 focus gate (Result 4), and the planning model puts every family rule far below D3.
- It is predicted to fail (below 0.01). It stays because it costs two rank calls a player, and it runs the spec seam end to end with a non-champion flag.

Before a ship merges, the product pull request's cli runs this `analysis.py` on the registered seeds with the candidate as its champion. Its flags and top twos must equal this run's candidate arm, or the ship is void.

## 4. Primary metric and ground truth

- Primary metric (exactly one): a rule's share of the 12,288 clean players with any ranked key at 30 games, with its two-sided 95% Clopper–Pearson interval.
  - For the candidate, it decides through the interval's upper end, one-sided 0.025: at most 0.05, that is at most 566 of 12,288 (`math.md`, Result 6).
  - Over the grid, it is the frontier's horizontal axis, read as a point estimate with its interval.
- Guarded KPI (non-inferiority, ADR 0104): recall at 2 at 80 games for each of EXP-0001's five flaw types, 1,536 players each, paired player by player against the champion.
  - For the candidate, each type's two-sided 95% Newcombe lower end must lie above −0.10. The level is 0.95 rather than the house's 0.90 because Newcombe is approximate: at 0.95 its pass rate at the margin is 0.022 to 0.030 (Result 6b, `power.json`), within 0.05.
  - Over the grid, the worst type's point loss is the frontier's vertical axis, with its interval.
- Ground truth:
  - A clean player has every key at the peers' rate (EXP-0002 at $\rho = 1$), so any ranked key is false.
  - A flawed player has one key at the rate whose true excess is 0.06 points a game in every band (Result 7), and every other key at the peers' rate. A hit is that key first or second.
- Secondary metrics, confirmatory (reported whatever they show, deciding nothing):
  - each rule's clean share with per-key counts;
  - the paired clean table of each rule against the champion;
  - the 60-game clean shares of the champion and the candidate;
  - the frontier's $x^\dagger$ and $y^\dagger$ with their intervals, with and without W5;
  - the pooled recall and the mean loss over types.
- Secondary metrics, exploratory (uncorrected): each rule's per-type flag share; the Pareto set; each type's recall by rule.
- Changed from the issue:
  - The guard reads every flaw type, not a pooled recall, so W5's loss cannot hide behind four types that lose little. Its effect is pre-registered as its own outcome.
  - The bound is computed in the registered run. Its maths and its use are fixed here, and its planning values are in Result 8.
  - The question is scoped to D3 in the lab (section 0).

## 5. The minimum effect that matters

- D3: 0.05 at 30 games (ADR 0119), as EXP-0013 measures it.
- Guard flaw: a true excess of 0.06 points a game, the size EXP-0039 and EXP-0040 used. It is the B2 cost of the suite's two smallest flaws (EXP-0038 `math.md`, Result 5). All five of EXP-0001's flaw types are drawn at that excess.
- Guard margin: 0.10 in recall at 2 for every type, the margin of EXP-0001, EXP-0038, EXP-0039 and EXP-0040. The trade it prices: cutting the clean share from 0.134 to 0.05 means about one clean player in twelve fewer is told of a weakness they do not have. Against that, at most one flawed player in ten, of any type, would no longer hear of their flaw in their first two.

## 6. Power analysis

- Method.
  - The clean arm exactly, from the binomial law.
  - The guard by simulating `analysis.guard_holds` on paired multinomial tables.
  - The predicted outcome by simulating `analysis.decide` on the whole grid from the planning model's shares and tables (`power.py`, output `power.json`).
  - The model is checked against a per-player transcription of `priority.rs` by `math_check.py`. No algorithm is called. The seeds are under `power/` in the namespace `EXP-0041/scratch`.
- The clean arm's size: 2,048 a cell, 12,288 players. It is the smallest of 512 to 4,096 a cell, in steps of 512, at which both of these hold:
  - a rule whose true share is 0.04 meets the primary with probability at least 0.90, at that size and every larger one;
  - a share of 0.05 has a standard error of at most 0.002, which is the frontier's precision at D3.

  At 2,048 the critical count is 566. The primary holds with probability 0.9996 at a true share of 0.04 and 0.7236 at 0.045, and its error at 0.05 is 0.0227. At the candidate's planning share, 0.0229, it holds with probability 1. At 1,536 a cell the standard error would be 0.00227.
- The guard's size: 256 a type and cell, 1,536 a type, 7,680 players. It is the smallest of 64, 128, 192, 256, 384 and 512 at which both of these hold:
  - the guard passes with probability at least 0.90 when every type loses 0.05 at once from the model's champion recall;
  - a loss of 0.15 has a standard error of at most 0.01.

  Its power is 0.9985 at 128, so the frontier's precision sets the size. With one type at a loss of exactly 0.10, the guard passes 0.022 to 0.030 of the time (W5 highest). `math_check` R6's own simulation agrees (at most 0.0295).
- The predicted outcome: section 0, from Result 8.
- **Source.** Every figure in this section and in section 0 is from `power.json`, except where it names the critic or `math_check`. The coordinator ran `power.py` before the freeze, in the lab image with a raised memory cap, and it completed (the fifth disclosure below).

Disclosure: what the author ran or read before this registration.

1. EXP-0040's, EXP-0039's, EXP-0013's and EXP-0001's committed records. They show only the champion's flags. No share under any other flagging rule was in them.
2. A planning sketch in Node, now retired, outside the repository, with its own seeded generator and no algorithm call. It ported `power.py`'s model of the five keys' estimates, `select_by_rank`, and the rule's arithmetic, and it ran four times:
   - first on a coarser grid, with fewer players;
   - then on the registered grid, at `power.py`'s model sizes;
   - then the sizes and the predicted outcome;
   - then the primary's arithmetic again, after the re-scope to one candidate (one-sided 0.025).

   None of its figures remain in this registration or in `math.md`. After the first run showed every family rule overshooting D3 by far, the grid was made dense around `per_key` at 0.92, and the family levels and the candidates were moved to 0.05 to 0.3. That choice was made on the model, not on the cli's output.
3. `math_check.py` and its mutants, in the lab image under a memory cap, before and after the critic's review. R8 re-runs a small Python model and prints model figures only. It prints nothing of the run.
4. A fresh critic's review of the first version of this registration. It accepted the design with changes. The changes made for it are in this file's second version and will be listed in `review.md`, part one:
   - the re-scope to D3 in the lab;
   - one candidate;
   - the W5 outcome;
   - the frontier's intervals and the close-call wording;
   - the corrected Result 10;
   - the kill rule on `power.json`;
   - the critic's pass rates at the margin.
5. `power.py`, run once by the coordinator before the freeze (lab image, a raised memory cap, completed), on the namespace `EXP-0041/scratch` only. Its `power.json` confirmed both sizes (2,048 and 256 a cell) and the error figures. It contradicted the draft's predicted outcome: the Node port had put "out of reach" far higher, and `power.json` gives "out of reach but for W5" 0.585 and "out of reach" 0.415. That revises the prediction, but it stays clear of the kill rule's `power.json` thresholds: the sizes held, the two "out of reach" outcomes together are 1.0, against the rule's 0.5, and "ship" is 0, against its 0.05. So the prediction and its reasons were rewritten, and the experiment goes on. No constant of `analysis.py` changed.
6. `analysis.py` has not run, not even a smoke run. It runs on the scratch namespace before the freeze. No seed name in the registered namespace `EXP-0041` has been drawn by anything.

## 7. Design

- Unit of analysis: the player.
  - The rules are paired within a player, since they rank the same profile, and are never pooled as independent.
  - A player's 30- and 60-game builds are nested and never pooled.
- The clean arm: EXP-0013's design, through its frozen `analysis.py` (`load_generator`, `cells`, `clopper_pearson`, `contract_key`). That is EXP-0002's generator at $\rho = 1$, bands B1, B2 and B3, dispersion none or a design effect of 1.5 for W1 and W9b, and two games a day. There are 2,048 players a cell, 12,288 in all, built at 30 games under every rule, and at 60 under the champion and the candidate.
- The guard arm: the same six cells for each of the five flaw types (W1, W9b, W4.missed, W7.traps, W5), with 256 players a type and cell, 7,680 in all. They are drawn with EXP-0002's `chances` and `events`: the flawed key at `flaw_theta`, every other key at the peers' rate, 80 games, built at 80.
- Pairing and blocking: every rule sees the same profiles, and the cells and types are equal strata.
- Seeds:
  - The registered namespace is `EXP-0041`. Nothing draws in it before the freeze.
  - The clean arm draws through EXP-0002's `simulate_cell` from `players/B1/1.0/none`, `players/B1/1.0/de1.5`, `players/B2/1.0/none`, `players/B2/1.0/de1.5`, `players/B3/1.0/none` and `players/B3/1.0/de1.5`.
  - The guard draws from `guard/<type>/<band>/<dispersion>`, thirty names (`analysis.seed_names`).
  - A feasibility run (`--scratch`) draws the same names in `EXP-0041/scratch`.
  - `power.py` draws only `power/model/clean/<band>/<dispersion>`, `power/model/guard/<type>/<band>/<dispersion>` and `power/simulation`, and `math_check.py` draws only `math_check/<check>`, both in `EXP-0041/scratch`.
  - There is no other randomness.
- Development and confirmatory data: the grid and the candidate were set on the planning model alone (the second disclosure). The registered run is the first that ranks a player under any rule but the champion's.
- Held fixed: the estimates (the champion's prior, dispersion, effective counts and excess), every key's benchmark and minimum evidence, the 0.02 floor, `MIN_GAMES`, the generator, the schedule and the build's clock. Only the flag changes.
- Data: no file but code and two specs. `inputs.sha256` lists `../EXP-0013/analysis.py`, `../EXP-0002/analysis.py`, `champion.json` and `exp41-bh.json`. No real player's games are used.
- Leakage controls: not a predictive question.
- Reuse: EXP-0013's runner pieces and interval, EXP-0002's generator, and EXP-0039's guard size, margin and paired test. No draws are reused.

## 8. Analysis plan

- Model or test: none fitted.
  - For each rule: the count of clean players with any ranked key at 30 games, and the five paired tables at 80 games against the champion.
  - For the candidate: the primary's Clopper–Pearson upper end, and each type's Newcombe interval.
  - For the grid: the frontier of `math.md`, section 3, over all five types and over the four without W5.
- Effect size.
  - For the candidate: the clean share with its 95% Clopper–Pearson interval, which decides, and its Wilson interval, which is reported; and per type, the paired difference in recall at 2 with its 95% Newcombe interval, which decides.
  - For each grid rule: the point clean share and worst loss, with their 95% intervals; and $x^\dagger$ and $y^\dagger$ with their rules' intervals.
- Multiple comparisons.
  - One candidate. Its primary and its five guard tests form an intersection–union test (Berger 1982), so it ships while failing a standard with probability at most about 0.030 (Result 6c).
  - The fifteen frontier-only rules ship nothing.
  - The frontier's verdicts are point classifications that hand a question to the owner or to a follow-up, never a change. Their precision and the close-call flag are in Result 9.
- Diagnostics: the run stops if an `algorithm_id` changes between calls, if the champion's rank id is not the build's, if a response is out of order, or if a spec fails `analysis.specs`. It aborts at the budget's cap.
- Exclusions and missing data: none. Every player is in every denominator.

## 9. Decision rule

The rule is `decide` in `analysis.py`.

- **Ship** (pro forma): the candidate's 95% Clopper–Pearson upper end of its 30-game clean share is at most 0.05, and every flaw type's 95% Newcombe lower end of the paired difference in recall at 2 at 80 games is above −0.10.
- **Reachable, not by a candidate**: the candidate does not ship, and some grid rule has a point clean share of at most 0.05 and a worst point loss under 0.10 over all five types. Nothing ships. One follow-up registers that rule, or the close rules if the call is close, on new seeds. It cites this experiment's `math.md` result that shows it can be powered.
- **Out of reach but for W5**: no rule reaches over five types, but one reaches over the four without W5. Nothing ships. The owner gets W5's measured loss at that rule, with its interval. The choices are to accept it, to keep D3 unmet in the lab, or to wait for per-key levels by key, the Next issue below.
- **Out of reach**: not even without W5. Nothing ships, and we stop moving flagging thresholds. D3's lab target goes to the owner with the frontier: each rule's point and intervals, $x^\dagger$ and $y^\dagger$ with their intervals, and the same without W5.
- **Too close to call** (a wording rule, computed by `frontier`): the decision states its outcome "on the point estimates, too close to call at <rules>" in two cases:
  - the outcome is "not in reach", and some rule's intervals reach D3 within the margin;
  - the outcome is "in reach", and every reaching rule's intervals reach past it (Result 9).

  The outcome itself does not change.

A ship is always in reach, and the four outcomes partition the sample space (Result 5). Ties are settled now:

- the primary holds when its upper end equals 0.05;
- the guard holds only when a lower end is strictly above −0.10;
- the frontier counts a share of exactly 0.05 as reaching D3, and a loss of exactly 0.10 as not within the margin.

Errors (Result 6). A candidate whose true clean share is at least 0.05 passes the primary with probability at most 0.025; at exactly 0.05, at 566 of 12,288, it passes 0.0227 of the time. A candidate with some type losing at least 0.10 passes the guard with probability about 0.022 to 0.030.

The trade-offs this rule accepts, recorded now:

- **Real weaknesses are found later.** Any threshold that reaches D3 hides some real flaws. The guard tolerates up to one flawed player in ten of each type at 80 games.
- **The worst type decides, and W5 is the first to go.** It has its own outcome, so the owner sees exactly what W5 costs.
- **This is the lab's D3.** "Out of reach" here says nothing about family rules in production. A production clean player's share is at least the lab's under every rule (Result 10), so a lab "reachable" is a necessary condition for production, not a sufficient one.
- All of EXP-0013's lab-path bounds carry over.

**What a family-rule champion must fix when it ships.** A ship (pro forma) makes `bh` the champion's flag, which changes what "credible" means (ADR 0120, Consequences). Its shipping pull request must fix these, and this registration counts them as part of the ship:

- **The focus gate.** `FOCUS_MIN_CONFIDENCE` = 0.7 in `backend/crates/ai/src/validator/focus.rs`. Today a ranked weakness passes it because `per_key` at 0.8 implies a confidence above 0.9 (A6(a)). Under BH at 0.3 a credible estimate has confidence of at least 0.7, exactly the gate (Result 4). The gate still holds, at its edge, but A6(a)'s "above 0.9" and the README's "always past the 0.7 gate" become false. They must be restated as "at least $1 - q$", with a test that every ranked weakness passes the gate under the shipped level.
- **The "80% range lies above" wording.** It appears in `apps/web/src/server/why/index.ts` (the sentence "Ranked only when its 80% range lies wholly above the comparison and it costs at least … points a game…") and in `README.md`: the ranking floor bullet, "What the floor guarantees" and the "When Rematch stays quiet" table. Under a family rule the 80% range is no longer the test, and at 0.3 a flagged key's range need not lie above at all. All of these must say what the rule is: a weakness is ranked when the evidence across all the weakness types together says it is real, at the stated level. The web copy is audited, as ADR 0120 asks.
- **Other text.** `algorithm/MATH.md` A6's first list and Result A6(b, c), and any coach or report text that cites the 80% range as the reason for a ranking. The shipping pull request searches for both.

Next, filed with the decision whatever it is:

- **A 17-key generator for family-wise flagging (an experiment).** Every rankable key gets a series at its peers' rate, so a clean player meets seventeen live tests, as in production. It is the only design in which Holm or BH can be judged as family rules. Nothing in this experiment can be.
- **Per-key levels by key (a spec stage),** if the outcome is "out of reach but for W5".

### Stopping rules

- Early stopping: none. One run is about a CPU-hour (section 0).
- Futility: none, for the same reason.
- Budget: the run aborts at the cap of section 0. An aborted run is a failed result, reported as one.

## 10. Analysis code

- Entry point: `lab/experiments/EXP-0041/analysis.py` (`python analysis.py --out DIR` writes `DIR/results.json`, with the `algorithm_id` it ran on and each spec's id, and `DIR/figures/frontier.png`)
- Analysis code sha256: `e73785e02915d46a498bbd2e1effb54e63c6ac8707a6d867147365a095be039e`

## 11. Deviations

None.

- 2026-12-06, a later correction, not a deviation: the frozen sections say a production profile has seventeen live keys. On the default peer benchmark (ADR 0080) production can rank seven: W1, W4.missed, W4.allowed, W7.traps, W9a and W9b against peer rows (`is_peer_comparable` in `profile/src/peer_benchmark.rs`), and W5 against its model baseline. W6 and W7.prep are mirrors with no peer row (ADR 0081), and the other eight need enrichment that opponent sides never get. All seventeen can be live only on the opt-in lichess-bands benchmark. The source is the work on the lab's generator for every key production can rank, on `feat/lab-17-key-generator`, checked against `is_peer_comparable`. The registered rule, the run and its outcome are unchanged; `decision.md` and `math.md` state the corrected scope.
