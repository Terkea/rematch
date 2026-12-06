# EXP-0041: clean players get seventeen chances to be flagged

- Status: pre-registered
- Issue: #236
- Author: the maintainer, with Claude (lane `exp/0041-family-flags`)
- Kind: comparison. A bound (a frontier over seventeen flagging rules) and a race (two family-wise rules against the champion), on one build, through `cli lab rank` with the spec in the request's `pipeline` (ADR 0120, #237). No input is edited.
- Follows: none. EXP-0040's decision names the D3 question as open (`lab/experiments/EXP-0040/decision.md`, "D3 is still not met"), and ADR 0120's order of work names this experiment third. It is not a "need more data" follow-up.
- Registered: the first commit that adds this file (`git log --diff-filter=A -- preregistration.md`).

## 0. Value case

- Decision it informs: is D3 reachable by any flagging rule at a detection cost the guard accepts? D3 asks that a clean player be shown a weakness at 30 games at most 0.05 of the time (ADR 0119). If it is reachable, which rule gets there?
  - Today each of the 17 rankable keys is flagged on its own. The test is the 80% interval clearing the median plus the 0.02 floor (`per_key`, ADR 0101), so a clean player meets seventeen tests.
  - On the current champion (rank-v2) 1,645 of EXP-0040's 12,288 clean players, 0.134, were flagged at 30 games. Keys other than W5 flagged 0.123.
  - EXP-0038 and EXP-0039 moved the floor and EXP-0040 moved W5's prior. None of them changed how many tests a player meets.
  - Algo-8.0.1's flagging seam makes the rule a stage of the spec. It can be `per_key` at any level, Holm at a family-wise level, or Benjamini–Hochberg (BH) at a false discovery rate. The family rules read the p-value surrogate `1 - confidence` over all seventeen keys (`algorithm/MATH.md`, A6(d, e)).
- **The bound comes first.** The registered run ranks the same clean and flawed players under seventeen rules: `per_key` at nine levels, and Holm and BH at four each (section 3). Each rule gives two numbers:
  - the share of clean players it flags at 30 games;
  - its worst loss, over EXP-0001's five flaw types, in recall at 2 at 80 games, paired against the champion.

  The frontier of those points answers the issue's question directly: the least worst loss at which 0.05 is reached, and the least clean share within the margin (`math.md`, Results 5 and 9).
- If the result is any one of the three outcomes below (`decide` gives exactly one), we act as follows.
  - **"ship"**: a candidate, Holm or BH at 0.3, meets D3 (shown, with Bonferroni over the two) and no flaw type's recall is shown to fall by 0.10. It ships as a major algorithm version, through its own pull request. That pull request carries the changes of section 9's "What a family-rule champion must fix", the CHANGELOG entry and an ADR amending ADR 0101. Before it merges, its cli must reproduce this run's candidate flags on the registered seeds.
  - **"reachable, not by a candidate"**: no candidate ships, but a grid rule reaches a clean share of at most 0.05 with a worst loss under 0.10 (point estimates). Nothing ships. A follow-up registers that rule, on new seeds, as a confirmatory test.
  - **"out of reach"**: no rule of the grid reaches 0.05 within the margin. Nothing ships, and we stop moving thresholds. D3's target goes back to the owner with the measured frontier. The owner then chooses among keeping 0.05 and accepting the frontier's least loss at 0.05, relaxing 0.05 to the frontier's least share within the margin, and narrowing the guard (for example, without W5, the frontier reported beside it). A change of detection or of ranking quantity (EXP-0010, #105) can also move the frontier itself.
- **Predicted outcome** (`math.md`, Result 8; a planning model, provisional until `power.py` runs, section 6).
  - The model reproduces EXP-0040's measured champion closely: 0.1338 against 0.1339 in all, and W1, W9b, W5 and W4.missed each within 0.002.
  - On it, every family rule the focus gate allows lands far below D3 (Holm and BH at 0.3: 0.021 to 0.023) at a large cost. W5 loses 0.27 to 0.28 of its recall at 2 and W1 and W9b about 0.15, so both candidates fail the guard.
  - `per_key` reaches 0.050 at level 0.92, where W5 loses 0.153 and W1 and W9b 0.075. So "out of reach" has probability about 1.0 on the model, and "ship" about 0.
  - W5 is the binding type, with about 32 chances in 80 games. If the model overstates W5's loss by 40%, "out of reach" falls to 0.62 and "reachable" rises to 0.38. With the clean shares also 20% lower, "reachable" is 0.94.
  - Our stated prediction: "out of reach" about 0.9, "reachable, not by a candidate" about 0.1, "ship" below 0.01. The 0.1 is our allowance for model error of the size the sensitivity shows, not a computed figure.
- **Why run it when the model predicts it.** The decision goes to the owner, and it should rest on the product's frontier, not on a transcription. The lab forbids deciding on a re-implementation (`lab/experiments/README.md`), and EXP-0040's planning model was off by a quarter in one calibration. The run also measures the frontier without W5, which the model puts on the edge (0.050 against 0.075). It is the first experiment run through `--pipeline` with no edited data, which ADR 0120 names as the seam's proof. And it is cheap.
- Expected cost: no engine, no database, no AI tokens. That is 32,256 profile calls (12,288 clean players at 30 and 60 games, and 7,680 flawed players at 80) and 376,320 rank calls (seventeen rules a player, and three more at 60 games).
  - EXP-0040 spent 953.5 seconds of one core on 64,512 profile and 64,512 rank calls. At most that rate per call, this run is under 100 minutes of one core; about an hour is expected.
  - A feasibility run on scratch seeds measures it before the freeze (section 6). Kill rule for that run, set now: a peak above 1 GB or more than two hours of one core cuts the grid before the freeze. Holm and BH at 0.05 and 0.1 go first, since Result 3 puts them strictly inside the 0.2 rules.
  - About two days of maintainer time.
- If it goes live (decided with the decision, ADR 0121 G16), it runs at `rerun: release`. The frontier moves only when an estimate or the flagging seam changes, and EXP-0013 guards the champion's 30-game share on every pull request.
- Value score: impact 3 × uncertainty 1 ÷ cost 1 = 3.
  - Impact 3: D3 is a release KPI that no lever has met, and the outcome either changes what "credible" means for every player or sends D3's target back to the owner.
  - Uncertainty 1: the model predicts the outcome with little doubt. The run is the product's measurement of it.
  - Cost 1: about a CPU-hour.
- Cheaper alternative? None that decides.
  - The planning model decides nothing on its own (above).
  - EXP-0040's records hold only the champion's flags, not the confidences a family rule reads.
  - A tournament (ADR 0120, section 2) is not built yet, and its promotion needs a sealed holdout this question does not need: no rule of the frontier ships from it.
- **Kill rule.** The experiment is closed unrun, with the reason in `summary.md` and `lab/findings.md`, if any of these happens before the run:
  - ADR 0119 drops or changes D3;
  - the flagging seam (#237) does not merge, or changes what `holm` or `bh` read;
  - EXP-0010 (#105) or EXP-0026 (#127) registers a ranking quantity that replaces the confidence the rules read;
  - an estimate of a generator key changes in the champion.
- Compute budget: 32,256 `profile_calls` and 376,320 `rank_calls`; cap 150%.

## 1. Question

A player with nothing wrong is told about a weakness at their first report about one time in seven (EXP-0040). Each of the seventeen weakness keys gets its own test at roughly a one-in-ten level, so a clean player has seventeen chances to be flagged. Can any rule that turns the estimates into flags bring that to one time in twenty, D3, without hiding too many real weaknesses? Does a rule that accounts for all the keys at once beat setting each key's level alone?

A chess example: a club player who hangs pieces exactly as often as their peers, and blunders on the clock exactly as often too. At 30 games their two estimates have about a one-in-sixteen chance each of looking worse than their peers by enough to rank. The family rules ask more of the first flag the more keys there are. That cuts those chances, but it also asks more of the player who really does hang a piece in every few games.

## 2. Hypotheses

- H0 (the bound): no rule of the grid flags at most 0.05 of clean players at 30 games while losing less than 0.10 of every flaw type's recall at 2 at 80 games.
- H1: some rule does.
- For each candidate, H0c: its 30-game clean share is above 0.05, or some flaw type's recall at 2 falls by 0.10 or more. H1c: neither.

Rival explanations of each outcome, and what separates them:

- **W5 alone sets the bound.** W5 has about 32 chances in 80 games, so any stricter rule hides its 0.06 flaw first. The frontier without W5 is reported beside the registered one, and the per-type losses.
- **The family counts dead keys.** On a lab profile only five keys have a series and twelve have `p = 1` (`math.md`, Result 2). Holm's first step tests against `alpha / 17` while about two keys can fire at 30 games. So the family rules overshoot D3 in the lab, and would overshoot less in production, where more keys are live (Result 10). The frontier's `per_key` arm has no such waste and is the bound's backbone (Result 1).
- **The surrogate is not a p-value.** Under the capped prior it can be anti-conservative or conservative (A6(d)). The rules are compared on measured shares, not on their nominal levels.
- **Competing flags.** A clean flag on another key that outranks the flawed one lowers recall at 2. The paired tables and the flags alone (the key anywhere in the list) are reported per type.
- Lab path against production: EXP-0013's bounds hold (section 9).
- Sampling noise: the intervals of section 8.

## 3. Algorithm versions compared

| Role | Spec | What differs |
|---|---|---|
| Champion | `algorithm/pipelines/champion.json`: `per_key` at 0.8, floor 0.02 | – |
| Candidate | `algorithm/pipelines/exp41-holm.json`: `holm` at 0.3, floor 0.02 | the flag only |
| Candidate | `algorithm/pipelines/exp41-bh.json`: `bh` at 0.3, floor 0.02 | the flag only |
| Frontier only | `per_key` at 0.85, 0.9, 0.92, 0.94, 0.95, 0.96, 0.98, 0.99; `holm` and `bh` at 0.05, 0.1, 0.2 | the flag only, built in `analysis.py` from `champion.json` |

**The build.** The run uses one build of algo-8.0.1 or later, with the flagging seam and byte-identical profiles and rankings. `results.json` records the build's id and each spec's own id (`algo::with_spec`), and the run stops if any of them changes. The image is built from the run's commit.

**How each rule runs.** Every player's facts go to `cli lab profile` once, under the champion (the spec's prior and excess are the same under every rule). The profiles then go to `cli lab rank` once per rule, with the rule's spec in the request's `pipeline`. `rank` re-flags the estimates with `flag_family` under that spec's rule. No input is edited and no rule is re-implemented in Python.

**The checks.** `analysis.specs` stops the run in three cases:

- `champion.json`'s flag is not the grid's `per_key-0.8`;
- a candidate file does not carry its grid member;
- any spec differs from the champion in anything but its name and flag.

**Why 0.3.** On the planning model every family rule at 0.3 or below flags far fewer clean players than D3 needs. The candidates are set at the least strict level the focus gate allows: `math.md`, Result 4 proves 0.3 is the largest family level that guarantees confidence at least 0.7 on a production profile. Holm and BH at 0.3 differ only for a player with two or more small surrogates (Result 3). On EXP-0001's one-flaw players they will be close, and the race is near a single test. That is recorded, not avoided: the issue asks for both.

**Before a ship merges**, its product pull request's cli runs this `analysis.py`'s champion and candidate on the registered seeds with the candidate as its champion. Its flags and top twos must equal this run's candidate arm, or the ship is void.

## 4. Primary metric and ground truth

- **Primary metric (exactly one):** a rule's share of the 12,288 clean players with any ranked key at 30 games, with its two-sided Clopper–Pearson interval.
  - For a candidate it decides through its 97.5% upper end, which is one-sided 0.0125 after Bonferroni over two. The criterion is at most 0.05, that is at most 560 of 12,288 (`math.md`, Result 6).
  - Over the grid it is the frontier's horizontal axis, read as a point estimate.
- **Guarded KPI** (non-inferiority, ADR 0104): recall at 2 at 80 games of each of EXP-0001's five flaw types, 1,536 players each, paired player by player against the champion.
  - For a candidate, each type's 95% Newcombe lower end (one-sided 0.025 after Bonferroni) must lie above −0.10.
  - Over the grid, the worst type's point loss is the frontier's vertical axis.
- **Ground truth.**
  - A clean player has every key at the peers' rate (EXP-0002 at $\rho = 1$), so any ranked key is false.
  - A flawed player has one key at the rate whose true excess is 0.06 points a game in every band (`math.md`, Result 7), and every other key at the peers' rate. A hit is that key first or second.
- **Secondary, confirmatory** (reported whatever they show, deciding nothing):
  - each rule's clean share with its 95% interval and per-key counts;
  - the paired clean table of each rule against the champion;
  - the champion's and the candidates' 60-game clean shares;
  - the frontier read over the four types other than W5;
  - the pooled recall and the mean loss over types.
- **Secondary, exploratory** (uncorrected): each rule's per-type flag share (the key anywhere in the list); the Pareto set; each type's recall by rule.
- **Changed from the issue:**
  - The guard reads every flaw type, not a pooled recall, because a pooled recall would let W5's loss hide behind four types that lose little.
  - The bound is computed in the registered run, not before it. Its maths and decision use are fixed here, and its planning values are in `math.md`, Result 8.

## 5. The minimum effect that matters

- **D3:** 0.05 at 30 games (ADR 0119), as EXP-0013 measures it.
- **Guard flaw:** a true excess of 0.06 points a game, EXP-0039's and EXP-0040's size. It is the B2 cost of the suite's two smallest flaws (EXP-0038 `math.md`, Result 5). All five of EXP-0001's flaw types are drawn at that excess.
- **Guard margin:** 0.10 in recall at 2 for every type, the margin of EXP-0001, EXP-0038, EXP-0039 and EXP-0040. The trade it prices: cutting the clean share from 0.134 to 0.05 tells about one clean player in twelve less often of a weakness they do not have. The margin lets at most one flawed player in ten of any type no longer hear of their flaw in their first two. A tighter margin would make the bound unreachable by construction. A looser one would accept a loss the house has never accepted.

## 6. Power analysis

- **Method.**
  - The clean arm exactly, from the binomial law.
  - The guard by simulating `analysis.guard_holds` on paired multinomial tables.
  - The predicted outcome by simulating `analysis.decide` on the whole grid from the planning model's shares and tables (`power.py`, output `power.json`).
  - The model is checked against a per-player transcription of `priority.rs` by `math_check.py`. No algorithm is called. Seeds: `power/model/...` and `power/simulation`, in the namespace `EXP-0041/scratch`.
- **The clean arm's size**: 2,048 a cell, 12,288 players. It is the smallest of 512 to 4,096 a cell, in steps of 512, at which both of these hold:
  - a rule whose true share is 0.04 meets the primary with probability at least 0.90, at that size and every larger one;
  - a share of 0.05 has a standard error of at most 0.002, the frontier's precision at D3.

  At 2,048 the critical count is 560. The primary holds with probability 0.9991 at 0.04 and 0.6308 at 0.045, and the error at 0.05 is 0.0120. At 1,536 a cell the standard error is 0.00227. The candidates' planning shares, 0.021 to 0.023, meet it with probability 1.0.
- **The guard's size**: 256 a type and cell, 1,536 a type, 7,680 players. It is the smallest of 64, 128, 192, 256, 384 and 512 at which both of these hold:
  - the guard passes with probability at least 0.90 when every type loses 0.05 at once from the model's champion recall;
  - a loss of 0.15 has a standard error of at most 0.01.

  The power is 0.9985 at 128 and 1.0 at 256, so the frontier's precision sets the size. With one type at a loss of exactly 0.10, the guard passes 0.021 to 0.034 of the time (W5 highest) against the nominal 0.025.
- **The predicted outcome:** section 0, from `math.md`, Result 8.
- **Provisional.** The figures above come from a Node port of `power.py`'s model and rule, run outside the repository with its own random numbers (disclosure 2). On 2026-12-06 this machine's memory was taken by other runs, and the lab container was allowed only `math_check.py`. `power.py` itself has not run. It runs before the freeze, and its `power.json` replaces these figures. A size changes only if `power.json` fails a criterion above at the registered one, and then the change is listed in `review.md` before the freeze.

Disclosure: what the author ran or read before this registration.

1. Read EXP-0040's, EXP-0039's, EXP-0013's and EXP-0001's committed records: EXP-0040's champion counts at 30 and 60 games and its W5 guard recalls; EXP-0001's flaw types; and EXP-0013's design. They show only the champion's flags. No share under any other flagging rule was in them.
2. A planning sketch in Node, outside the repository (the session's scratch directory), with its own seeded generator and no algorithm call. It was a port of `power.py`'s model of the five generator keys' estimates and of `select_by_rank`, and of the rule's arithmetic. It ran three times:
   - first on a 15-rule grid (`per_key` at 0.8 to 0.99, and Holm and BH at 0.01 to 0.2) with 2,000 clean players and 300 flawed players a type and cell;
   - then on the registered 17-rule grid with 20,000 and 2,000;
   - then the sizes and the predicted outcome from that output.

   The first run showed that every family rule overshot D3 far. After it the grid was made dense around `per_key` 0.92 and the family levels were moved up to 0.05 to 0.3. The candidates were moved from 0.05 to 0.3, the gate's limit (Result 4). That is a choice of the candidates from the model, disclosed here. No rule was chosen from the cli's output.
3. `math_check.py` once, and its six mutants once (`python -m rematch_lab.mutants experiments/EXP-0041`: 6 mutants, no problems), in the lab image with a 1 GB memory cap. Its R8 checks re-ran a small Python model of the champion's calibration and of W5's loss at three rules, and printed those model figures (W5 losses 0.168, 0.292 and 0.282 at `per_key-0.92`, `holm-0.3` and `bh-0.3`). It prints no figure of the run.
4. `analysis.py` has not run, not even a smoke run. It is run on the scratch namespace before the freeze, as EXP-0040's was (section 7). No seed name in the registered namespace `EXP-0041` has been drawn by anything.

## 7. Design

- **Unit of analysis:** the player. The rules are paired within a player, since they rank the same profile, and never pooled as independent. A clean player's 30- and 60-game builds are nested and never pooled.
- **The clean arm:** EXP-0013's design through its frozen `analysis.py` (`load_generator`, `cells`, `clopper_pearson`, `contract_key`): EXP-0002's generator at $\rho = 1$, bands B1, B2 and B3, dispersion none or a design effect of 1.5 for W1 and W9b, and two games a day. It has 2,048 players a cell, 12,288 in all, built at 30 games (every rule) and 60 (the champion and the candidates).
- **The guard arm:** the same six cells for each of the five flaw types (W1, W9b, W4.missed, W7.traps, W5), 256 players a type and cell, 7,680 in all. They are drawn with EXP-0002's own `chances` and `events`, the flawed key at `flaw_theta` and every other key at the peers' rate, for 80 games, and built at 80.
- **Pairing and blocking:** every rule sees the same profiles. The cells are equal strata, and so are the types.
- **Seeds:**
  - The registered namespace is `EXP-0041`. Nothing draws in it before the freeze.
  - The clean arm draws through EXP-0002's `simulate_cell` from `players/B1/1.0/none`, `players/B1/1.0/de1.5`, `players/B2/1.0/none`, `players/B2/1.0/de1.5`, `players/B3/1.0/none` and `players/B3/1.0/de1.5`.
  - The guard draws from `guard/<type>/<band>/<dispersion>`, for the five types, three bands and two dispersions: thirty names, listed by `analysis.seed_names`.
  - A feasibility run (`--scratch`) draws the same names in `EXP-0041/scratch`.
  - `power.py` draws only `power/model/clean/<band>/<dispersion>`, `power/model/guard/<type>/<band>/<dispersion>` and `power/simulation`. `math_check.py` draws only `math_check/<check>`. Both draw in `EXP-0041/scratch`, share no name with the arms and call no algorithm. There is no other randomness.
- **Development and confirmatory data:** the grid and the candidates were set on the planning model alone (section 6, disclosure 2). The registered run is the first that ranks a player under any rule other than the champion's.
- **Held fixed:** the estimates (the champion's prior, dispersion, effective counts and excess), every key's benchmark and minimum evidence, the floor of 0.02, `MIN_GAMES`, the generator, the schedule and the build's clock. Only the flag changes.
- **Data:** no file but code and the three specs. `inputs.sha256` lists `../EXP-0013/analysis.py`, `../EXP-0002/analysis.py`, `champion.json`, `exp41-holm.json` and `exp41-bh.json`. No real player's games.
- **Leakage controls:** not a predictive question.
- **Reuse:** EXP-0013's runner pieces and interval, EXP-0002's generator, and EXP-0039's guard size, margin and paired test. No draws are reused.

## 8. Analysis plan

- **Model or test:** none fitted.
  - For each rule: the count of clean players with any ranked key at 30 games, and the five paired tables at 80 games against the champion.
  - For the candidates: the primary's Clopper–Pearson upper end, and each type's Newcombe interval.
  - For the grid: the frontier of `math.md`, section 3.
- **Effect size.** For a candidate:
  - the clean share with its 97.5% Clopper–Pearson interval, which decides, and its 95% interval and Wilson interval, reported;
  - per type, the paired difference in recall at 2 with its 95% Newcombe interval, which decides.

  For each grid rule: the point clean share and worst loss, with their 95% intervals reported.
- **Multiple comparisons.**
  - Two candidates: Bonferroni on both the primary (one-sided 0.0125 each) and the guard (one-sided 0.025 each). Within a candidate the primary and the five guard tests are an intersection–union test (Berger 1982), so no further correction is needed. The chance of shipping a candidate that fails its standard is at most about 0.034 for each candidate and 0.067 for either, against a nominal 0.05 (`math.md`, Result 6c).
  - The fifteen frontier-only rules ship nothing, so they need no correction.
  - The frontier's verdict is a point classification. It hands a question to the owner or to a follow-up, never a change, and its precision is `math.md`, Result 9.
- **Diagnostics.** The run stops if:
  - an `algorithm_id` changes between calls;
  - the champion's rank id is not the build's;
  - a response is out of order;
  - a spec fails `analysis.specs`.

  It aborts at the budget's cap.
- **Exclusions and missing data:** none. Every player is in every denominator.

## 9. Decision rule

The rule is `decide` in `analysis.py`.

- **Ship:** a candidate has a 97.5% Clopper–Pearson upper end of its 30-game clean share at most 0.05, and, for every flaw type, a 95% Newcombe lower end of its paired difference in recall at 2 at 80 games above −0.10. If both candidates pass, the one with more guard hits ships. Ties go to the smaller clean count, then to Holm. It ships as section 0 says.
- **Reachable, not by a candidate:** no candidate ships, and some rule of the grid has a point clean share at most 0.05 and a worst point loss under 0.10. Nothing ships. The decision names the rule and files one follow-up that registers it on new seeds, citing this experiment's `math.md` result that shows it can be powered.
- **Out of reach:** no candidate ships, and no rule of the grid has both. Nothing ships, and we stop moving flagging thresholds. The decision reports the frontier: each rule's point and intervals, the least share within the margin, the least worst loss at 0.05, and the same read without W5. D3's target goes to the owner with it.

A ship is always in reach (`math.md`, Result 5), so the three outcomes do not overlap. There is no "need more data": each outcome is an action. Ties are settled now:

- the primary holds when its upper end equals 0.05;
- the guard holds only when a lower end is strictly above −0.10;
- the frontier counts a share of exactly 0.05 as reaching D3, and a loss of exactly 0.10 as not within the margin.

**Errors** (`math.md`, Result 6). A candidate whose true clean share is at least 0.05 passes the primary with probability at most 0.0125, and at 0.05 with 0.0120. One with a type losing at least 0.10 passes the guard with probability about 0.021 to 0.034. Either candidate failing its standard ships with probability at most about 0.067.

**The trade-offs this rule accepts, recorded now:**

- **Real weaknesses found later.** Any rule that reaches D3 hides some flaws a player really has. The guard tolerates up to one flawed player in ten of each type, at 80 games, no longer told in their first two.
- **The worst type decides.** W5, with about 32 chances in 80 games, is the first type a stricter rule hides. The registered bound reads the worst type, so W5's thin evidence can by itself put D3 out of reach. The frontier without W5 is reported so the owner can see what D3 costs if W5's loss is accepted.
- **The lab understates production's false flags under every rule.** A lab clean player has five live keys, and about two that can be ranked at 30 games. A production player has up to seventeen. D3 is measured in the lab, as EXP-0013 defines it (`math.md`, Result 10).
- All of EXP-0013's lab-path bounds carry over.

**What a family-rule champion must fix when it ships.** A ship makes `holm` or `bh` the champion's flag, which changes what "credible" means (ADR 0120, Consequences). The shipping pull request must then fix these, and this registration counts them as part of the ship:

- **The focus gate.** The gate is `FOCUS_MIN_CONFIDENCE` = 0.7 in `backend/crates/ai/src/validator/focus.rs`. A ranked weakness passes it today because `per_key` at 0.8 implies a confidence above 0.9 (A6(a)). Under Holm or BH at 0.3 a credible estimate has confidence at least 0.7, exactly the gate (`math.md`, Result 4). So the gate still holds, at its edge, and A6(a)'s "above 0.9" and the README's "always past the 0.7 gate" become false. The pull request must restate A6(a) as "at least $1 - \alpha$" and keep a test that every ranked weakness passes the gate under the shipped level.
- **The "80% range lies above" wording.**
  - `apps/web/src/server/why/index.ts` (line 16): "Ranked only when its 80% range lies wholly above the comparison and it costs at least 0.02 points a game…".
  - `README.md`: the ranking floor (line 339), "What the floor guarantees" (line 341) and the "When Rematch stays quiet" table (line 358).

  Under a family rule the 80% range is no longer the test. A key whose range lies above is not flagged unless its surrogate clears the family's step (Result 1). With the shipped level at 0.3, a flagged key's range need not lie above at all, since $p$ may reach 0.3. All of these must say what the rule is: a weakness is ranked when the evidence across all the weakness types together says it is real, at the stated family level. The web copy is audited, as ADR 0120 asks.
- **Others.** `algorithm/MATH.md`, A6's first list and Result A6(b, c); and any coach or report text that cites the 80% range as the reason for a ranking. The shipping pull request searches for both.

### Stopping rules

- Early stopping: none. One run is about a CPU-hour (section 0).
- Futility: none, for the same reason.
- Budget: the run aborts at the cap of section 0. An aborted run is a failed result, reported as one.

## 10. Analysis code

- Entry point: `lab/experiments/EXP-0041/analysis.py` (`python analysis.py --out DIR` writes `DIR/results.json`, with the `algorithm_id` it ran on and each spec's id, and `DIR/figures/frontier.png`)
- Analysis code sha256: `80fa2974cdcd180c6d666f18e4a0282902dc3c2fcfdcefe34bf8e1c43001f596`

## 11. Deviations

None.
