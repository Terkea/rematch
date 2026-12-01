# The pipeline benchmark

Rematch's pipeline finds three of the five injected flaws and gives the clean control no weakness. Since EXP-0001 (2026-11-23) the smoke suite has three players per flaw: hanging pieces (W1), low-clock blunders (W9b) and thrown-away wins (W5) are ranked first for all nine of their players and their drills fit; missed mates (W4.missed) are measured but ranked for none of three, and early blunders (W7.traps) reach the top 3 for one of three, behind W1. The 80% intervals hold the true rate 80% of the time (48 of 60) under `algo-2.0.0`, up from 65% under 1.1.0 (EXP-0006). These are known gaps, not tuned away:

- resolved: W1 and W5 had no benchmark, so they were never ranked ([#10](https://github.com/Terkea/rematch/issues/10)). W1 is now compared with the opponents' refutation lines from the cached main evals, and W5 with what the evaluation predicts from a winning episode (ADR 0101);
- resolved: ranking had no floor, so the clean control's W9b (11 of 846 against a peer median of 0.008) ranked first ([#12](https://github.com/Terkea/rematch/issues/12)). A weakness now ranks only when its 80% range lies above the benchmark and it costs at least 0.02 points per game;
- the W4.missed peer row is low-sample at 80 games ([#11](https://github.com/Terkea/rematch/issues/11)), so `bench-missmate`'s rank 1 is W1: 0.0043 against its opponents' 0.0018, the bias of comparing with players who only played you;
- `bench-opening`'s injected opening blunders mostly hang a piece. Each move's cost goes once, to the first key in W4 > W2 > W1 > W3 > W8 > W7 > W10, so their cost is W1's and W1 ranks first. W7.traps keeps 1.2 of the 31 events' points lost, and its peer row's EPL per event is 0, so it is not ranked. No issue yet;
- resolved for the prior: coverage was 65% under 1.1.0 because W1's interval was shrunk towards the opponents' rate (0.0008, prior strength 300 chances). Since `algo-2.0.0` the prior is worth at most two of the player's games and the data count at their effective sample size (EXP-0006), and coverage is 80%. W1's detector still reads below the injected rate (0.019 against 0.023 for `bench-hang`), and EXP-0006's #13 cell, with exact counts, is covered 77% at 30 games ([#13](https://github.com/Terkea/rematch/issues/13), EXP-0025).

## The current scorecard

`algo-2.0.0+383bff27f04f`. Stockfish at 12000 nodes per search. Tier 1 (synthetic players). Method: `docs/benchmark.md`.

| Score | Value | Threshold | Result |
|---|---|---|---|
| (a) Flaw in the top 2 (recall) | 60% | at least 80% | fail |
| (a) Flaw ranked first | 60% | – | – |
| (a) Top-1 precision | 64% | – | – |
| (a) Clean controls with a rank-1 weakness | 0 of 1 | at most 0 | pass |
| (b) 80% intervals holding the true rate | 80% (60 intervals) | 65% to 95% | pass |
| (c) Top weakness's drills train the flaw | 60% | – | – |
| (d) Mean games to a top-2 detection | 42 | – | – |
| (e) Same data, same weaknesses | yes | – | – |
| (e) Top-2 overlap without 10% of the games | 93% | – | – |

Thresholds: not all met.

| Player | Flaw (rate) | Target | True rate | Estimate [80%] | Rank | Top 3 | Drills hit | Games to detect | Note |
|---|---|---|---|---|---|---|---|---|---|
| bench-hang | hang (0.05) | W1 | 0.023 | 0.019 [0.015, 0.022] | 1 | W1 | yes | 45 |  |
| bench-hang-2 | hang (0.05) | W1 | 0.021 | 0.020 [0.017, 0.024] | 1 | W1 | yes | 30 |  |
| bench-hang-3 | hang (0.05) | W1 | 0.023 | 0.023 [0.019, 0.027] | 1 | W1 | yes | 30 |  |
| bench-missmate | miss_mate (0.5) | W4.missed | 0.400 | 0.304 [0.155, 0.468] | – | W1 | no | – | not ranked: no peer benchmark for this key |
| bench-missmate-2 | miss_mate (0.5) | W4.missed | 0.450 | 0.545 [0.394, 0.694] | – | none | no | – | not ranked: no peer benchmark for this key |
| bench-missmate-3 | miss_mate (0.5) | W4.missed | 0.500 | 0.581 [0.416, 0.741] | – | W5, W9b | no | – | not ranked: no peer benchmark for this key |
| bench-opening | opening_blunder (0.3) | W7.traps | 0.309 | 0.382 [0.313, 0.452] | – | W1 | no | – | not ranked: not enough evidence yet |
| bench-opening-2 | opening_blunder (0.3) | W7.traps | 0.309 | 0.327 [0.262, 0.395] | 3 | W1, W5, W7.traps | no | 60 | ranked 3 |
| bench-opening-3 | opening_blunder (0.3) | W7.traps | 0.309 | 0.323 [0.257, 0.390] | – | W1 | no | – | not ranked: no peer benchmark for this key |
| bench-lowclock | low_clock_blunder (0.25) | W9b | 0.103 | 0.096 [0.071, 0.123] | 1 | W9b, W1 | yes | 30 |  |
| bench-lowclock-2 | low_clock_blunder (0.25) | W9b | 0.087 | 0.074 [0.052, 0.097] | 1 | W9b, W1, W9a | yes | 45 |  |
| bench-lowclock-3 | low_clock_blunder (0.25) | W9b | 0.111 | 0.101 [0.077, 0.127] | 1 | W9b, W1 | yes | 30 |  |
| bench-noconvert | no_convert (0.5) | W5 | 0.545 | 0.526 [0.389, 0.662] | 1 | W5 | yes | 60 |  |
| bench-noconvert-2 | no_convert (0.5) | W5 | 0.581 | 0.594 [0.468, 0.717] | 1 | W5 | yes | 45 |  |
| bench-noconvert-3 | no_convert (0.5) | W5 | 0.605 | 0.459 [0.339, 0.580] | 1 | W5, W1 | yes | 45 |  |
| bench-clean | clean | – | – | – | – | none | – | – |  |

The run took 8 minutes 50 seconds with 8 engines: 195,945 Stockfish searches, 157,660 requests served from the cache. The first player of each flaw gives the same row as the six-player suite before EXP-0001. `bench/baseline.json` holds these numbers.

## What it measures

The benchmark asks one question of Rematch's analysis: given a player whose weakness we put there ourselves, at a rate we chose, does the pipeline find it, rank it first, size it correctly and point the plan at it? Tier 1 answers it with synthetic players. Tiers 2 to 4 are planned and described at the end. They measure accuracy; the speed and cost of each pipeline stage are measured in the v0.3 evaluation lab ([the evaluation method](evaluation.md)).

Tier 1 lives in `backend/crates/bench` (ADR 0100). It runs the production code, in-process, against a throwaway **Postgres** database:

1. the `analyse-game` handler (`analysis::jobs::analyse`) with the production profile hook (`profile::hook_impl`): **Stockfish** evaluation, the enrichment (best and refutation lines, threats, MultiPV on critical plies), move features, per-game metrics and weakness series;
2. the `build-profile` handler (`profile::build_profile`) with the default peer benchmark (ADR 0080): weakness estimates, posteriors and priorities;
3. the CoachingInput builder (`profile::coaching::build_coaching_input_report`): the ranked weaknesses the coach, the weekly focus and the drills read;
4. the drill catalogue (`ai::output::drills::drills_for`) for the top weakness. The AI-written text is not run and not scored.

## The synthetic players

Every move of every game, on both sides, comes from a **Stockfish 19** search of the position (4 lines, 12,000 nodes, one thread). The clean player picks among those lines with weights `exp(-loss / 2.5)` and never plays a line that loses 8 or more win-percentage points against the best one; a forced mate is always played (`bench::policy`). A clean player therefore makes inaccuracies but no mistakes or blunders (the detectors' decisive threshold is 15 points, `DECISIVE_DW`).

A flawed player is the clean player plus one injector (`bench::flaws`). Each injector names the weakness it targets, counts that weakness's opportunities the way its detector does, and, when its coin comes up, asks the engine for a move that does the damage:

| Flaw | Target | What is injected | Opportunity |
|---|---|---|---|
| `hang` | W1 | at rate p per eligible move after ply 20 on a clock of 60 s or more, a move that costs at least 20 points and whose refutation captures a knight, bishop, rook or queen, not a mate | eligible own move |
| `miss_mate` | W4.missed | at rate p, a move that keeps no forced mate when the best line mates in 1 to 4 | own move with a mate in 1 to 4 |
| `opening_blunder` | W7.traps | in a share p of games, one move costing at least 20 points between plies 7 and 20 | game |
| `low_clock_blunder` | W9b | at rate p per eligible move under 30 s after ply 20, a move costing at least 20 points | eligible own move under 30 s |
| `no_convert` | W5 | in a share p of games that reach a winning episode (3 own moves at 85% or more from ply 21), moves costing at least 20 points until the player is at 50% or less | game with a winning episode |

"Eligible" is the detectors' rule: the mover's win percentage within 40 points of 50.

The games are chess.com rapid games (10 minutes, no increment), in the importer's PGN shape with a `[%clk]` comment after every move. Each side draws a pace for the game, and about a third of the games reach a clock under 30 seconds. A side resigns after two own moves at minus 10 pawns or a mate against it, from ply 30. Each player meets 16 fixed opponents rated 1400 to 1600 (the peer benchmark needs 10 with evidence), and plays two games a day, so 80 games span 40 days.

Each game has its own seed (mulberry32, `profile_core::stats::rng`). The engine sends `ucinewgame` before every node-limited search, so the same seed gives the same game: `tests/pipeline.rs` generates a game twice and compares them.

All engine requests go through one in-memory cache (`bench::memo`). The analysis and the enrichment are served the generator's own searches of the same positions, so the pipeline judges each injected move on the numbers the injector saw, and a smoke run spends its time on one search per position. The searches run at 12,000 nodes, not the production protocol's 300,000 (`engine::ENGINE_NODES`); the stored protocol string is unchanged, which only matters inside the throwaway database.

## The true rate

The scorer needs the rate the pipeline should report for the targeted weakness. The generator keeps four counts per player: opportunities, armed opportunities, attempts (coin came up) and successes (the engine found a move that does it). The injected rate is

`p * (successes / attempts) * (armed / opportunities)`

and the true rate adds the clean control's own rate `b` of the same weakness (search noise between two node-limited searches can make a clean move read as decisive): `1 - (1 - injected) * (1 - b)` (`bench::flaws::Tally::truth`).

## The five scores

1. **Diagnosis (a).** Recall at 2: the share of flawed players whose target is in the CoachingInput's top 2 ranked weaknesses at the last checkpoint. Top-1 precision: of all players with a rank-1 weakness, the share whose rank 1 is their injected flaw (a clean control with a rank-1 weakness counts against it). Clean false alarms: the count of the suite's clean controls with any rank-1 weakness at the last checkpoint (80 games), so the smoke suite's "0 of 1" is `bench-clean` at 80 games. It is not the lab leaderboard's EXP-0001 `clean_false_alarms`, which is a share over EXP-0001's two pilot controls (`exp1-clean-0` and `-1`, other seeds) flagged at any of the checkpoints 30, 45, 60 and 80, with an 80% Wilson interval.
2. **Calibration (b).** The share of the target's 80% intervals (the `weakness_estimates` row, every checkpoint of every flawed player) that hold the true rate. Well calibrated is about 80%; the threshold band is 65% to 95%.
3. **Plan targeting (c).** The share of flawed players whose top-1 weakness's drills (`drills_for`) include a drill for their flaw, for example `mate_patterns` for `miss_mate`. A player with no rank-1 weakness gets no drill and counts as a miss. Not a KPI since ADR 0119: it is at least recall at 1, and equal to it unless another key at rank 1 shares the flaw's drills, so it measures the drill catalogue. The unit test `every_rankable_key_has_a_drill` now holds the catalogue side.
4. **Data efficiency (d).** The first checkpoint (30, 45, 60, 80 games) at which the target is in the top 2. Under 30 games nothing is ranked (`MIN_GAMES`). The scorecard's mean over detected players (`mean_games_to_detection`) is deprecated: it leaves out the players never detected. The Kaplan–Meier median below replaces it, and the old field stays in the JSON for one version.
5. **Stability (e).** Determinism: the CoachingInput built twice from the same rows and clock gives the same weaknesses. Perturbation: each player is rebuilt as a second account with about 10% of its games left out, and the top 2 are compared (mean Jaccard overlap).

## The KPIs (ADR 0119)

Since ADR 0119 the scorecard also carries every Tier 1 KPI as `{value, interval, level, n}` at 80% (`scorecard.kpis` in `bench-results.json`, `bench::kpi`), the shape the arena's leaderboard uses. All of them are synthetic: they describe simulated players, not people. The maths, with proofs and checks, is in [`algorithm/MATH.md`, "KPIs"](../algorithm/MATH.md#kpis).

| Key | KPI | Interval |
|---|---|---|
| `recall_at_2` | pooled recall at 2, as before (EXP-0001 reads it) | Wilson |
| `recall_at_2.<flaw>` | recall at 2 per flaw type | Wilson |
| `flaw_types_detectable` | D1a: types whose Wilson lower end is at least 0.8 (`_point`: by point estimate) | – |
| `recall_at_2_macro` | D1b: the mean of the per-type recalls | stratified bootstrap, 2,000 resamples, seed 119 |
| `km_median_games`, `km_median_games.<flaw>` | D5: Kaplan–Meier median games to a top-2 detection on the checkpoint grid; undetected players are censored at 80 games | Greenwood band, inverted at 0.5 |
| `top2_jaccard` | D6: the top-2 agreement with and without 10% of the games | bootstrap over players |
| `coverage` | (b), as before | bootstrap of players by flaw |
| `clean_false_weakness` | D3: clean controls with a rank-1 weakness | Wilson |
| `plan_hit_rate` | (c), reported, not a KPI | Wilson |
| `deterministic` | (e), level `exact` | – |

The smoke suite on `algo-6.0.0+f40a2b27677a` (2026-11-28, the same players as the scorecard above, all synthetic):

| KPI | Value | 80% interval | n |
|---|---|---|---|
| Recall at 2, pooled | 0.600 | [0.436, 0.744] | 15 |
| Recall at 2, macro | 0.600 | [0.600, 0.600] | 15 |
| Flaw types detectable (D1a), by interval / by point | 0 / 3 of 5 | – | 5 |
| KM median games to detection | 45 | [45, 60] | 15 |
| Top-2 Jaccard | 0.927 | [0.885, 0.969] | 16 |
| Coverage | 0.800 | [0.717, 0.883] | 60 |
| Clean false weakness | 0 of 1 | [0.000, 0.622] | 1 |

Per type, hanging pieces, low-clock blunders and thrown-away wins are 3 of 3 (each [0.646, 1.000]) with medians of 30, 30 and 45 games; missed mates and opening blunders are 0 of 3 ([0.000, 0.354]) and their medians are not reached by 80 games. The macro interval has width 0 because every type is all or nothing, so the bootstrap has nothing to resample (MATH.md K3).

With fewer than 7 players a type, D1a by interval is 0 whatever the engine does (MATH.md K2): only the full suite can show it. `km_curves` holds the Kaplan–Meier curves, pooled and per type.

The smoke suite's thresholds are recall at 2 of at least 0.8, no clean false alarm, and coverage between 0.65 and 0.95 (`bench::results::THRESHOLDS`). They were set before the first run and are not tuned to pass.

## Running it

The benchmark needs `DATABASE_URL` (a database `bench_<uuid>` is created next to it and dropped afterwards) and `STOCKFISH_PATH`. In the Rust dev container both are set:

```sh
COMPOSE_FILE=docker-compose.yml docker compose -p ci-bench run --rm -e LANE=bench rust-dev \
  cargo run --locked -p cli -- bench run --suite smoke --out /work/bench-out
COMPOSE_FILE=docker-compose.yml docker compose -p ci-bench down -v
```

Options: `--suite smoke|full`, `--json` (print `bench-results.json` instead of the scorecard), `--out DIR`, `--baseline FILE` (exit 2 on a regression), `--engines N` (parallel Stockfish processes, default 4), `--nodes N`, `--keep-db`, `--record FILE` (append the run's KPIs as a `run-record-v1` to the `bench-history-v1` JSON at FILE, created when missing; the commit comes from `GITHUB_SHA`, else `git rev-parse HEAD`), `--history DIR --history-kind weekly|release` (also write the record at its `bench-history` path, `DIR/runs/<date>-<suite>-<algorithm_id>-<kind>.json`). The run writes `bench-results.json` (the scorecard, the suite, every player's games summary, tallies, rankings and estimate rows per checkpoint, and each stage's seconds), `bench-scorecard.md` and `run-record.json`: the KPIs with the algorithm id and manifest, the commit and whether the tree was clean, the seeds and input checksums, the machine, the Stockfish banner and binary sha256, the engine count, the stage durations and one row per player, what the KPIs are computed from (ADR 0119 Amendments 1 and 2, schema `bench/run-record.schema.json`).

To compare two runs, metric by metric:

```sh
cli bench compare A B [--json] [--force] [--history-ref REF]
cli bench compare 2026-11-30-full-algo-6.0.0+f40a2b27677a-weekly 2026-12-07-full-algo-7.0.0+0123456789ab-release
```

A and B are each a `run-record.json`, a `bench-results.json` or the id of a record on the `bench-history` branch (`runs/<id>.json`, read with `git show origin/bench-history:runs/<id>.json`; `--history-ref` names another ref). Run `git fetch origin bench-history` first.

It first checks that the two runs are fair to compare. A different suite, seeds, node count or suite checksum means different players, so it refuses (exit 1) unless `--force`, which compares them unpaired and marks them not fair. A different machine, Stockfish build, engine count or input checksum, a changed tree or a missing provenance prints a warning.

Then, for every KPI, it prints A, B, B minus A with an 80% bootstrap interval over the players (stratified by flaw type, paired by player when both runs drew the same suite), and a verdict read from the interval only: "higher", "lower" or "no clear difference". A column says which way is better. One interval is for one metric; reading several at once needs Holm.

It exits 2 when a guarded KPI is clearly worse in B: `recall_at_2`, `plan_hit_rate`, `top2_jaccard`, `clean_false_weakness` or `deterministic`, the KPIs of the metrics the bench gates. Coverage, which the bench reports but does not gate (EXP-0033), is printed with its interval and verdict and never fails the compare. Clearly worse means the whole interval lies on the worse side, or `deterministic` went from yes to no. `--json` prints the same as `bench-compare-v2` (ADR 0119 Amendment 2).

The suites:

- `smoke` (CI): three players per flaw above and one clean control, 80 games each (16 players, 1,280 games), checkpoints at 30, 45, 60 and 80 games, and the perturbation. The first player of each flaw keeps its old name and seed (`bench-hang`, seed 11).
- `full` (weekly): 22 players per flaw at the smoke rates and two clean controls, 80 games each (112 players, 8,960 games), checkpoints at 30, 45, 60 and 80 games. Its checkpoints give the detection curves (games to detection).

The sizes come from EXP-0001 ([the decision](../lab/experiments/EXP-0001/decision.md)): with the player as the unit, detecting a change of 0.1 in recall at 2 80% of the time needs about 40 players a flaw at 80 games under the assumed churn, more than the weekly budget of 9,000 games allows; the full suite detects 0.15 that often, and the smoke suite is a tripwire for large drops. The rate sweep left the full suite so that the recall it scores is the recall that was sized.

`.github/workflows/bench.yml` runs the smoke suite on pull requests that touch `enrich`, `profile`, `profile-core`, `coaching-input` or `bench`, compares it with `bench/baseline.json` and fails on a regression beyond the baseline's tolerance: a fall in recall at 2 of more than 0.1 (two net lost detections of 15), from EXP-0001. Coverage is not compared with the baseline: EXP-0033 found no tolerance tighter than the band [0.65, 0.95] that holds a 20% false-alarm rate under its churn model, so it is reported in the scorecard and nothing in CI fails on it. It runs the full suite every Monday and on demand. Both upload the scorecard and the results as an artifact; the full suite's artifact also holds `bench-history.json`, its run record. The weekly run and every release (`release.yml` calls the workflow with the full suite) also commit the record to the `bench-history` branch as `runs/<date>-<suite>-<algorithm_id>-<kind>.json`, the kind being `weekly` or `release`. A separate `history` job does the push; it is the only job with `contents: write`, runs no repository code and never runs on a pull request. The branch is outside the `main` ruleset (ADR 0119 Amendment 2). The absolute thresholds are reported, not enforced, because the first baseline does not meet them (below).

## What Tier 1 does not show

- The games are not human. The clean policy is an engine with a loss cap, so the profile it gives is not a typical 1500 player's. The clock model is harsh: 18 to 35 of each player's 80 games end on time, and W9a (getting short of time) sits near 70% for everyone, flawed or not.
- Search noise reaches the detectors. Two node-limited searches can disagree, so a capped move sometimes reads as decisive: the clean control has 14 W1 events in 4,274 eligible moves and 11 W9b events in 846. The true rate includes this noise through the clean control's rate (above). The clean control's old false alarm came from it; the ranking floor (ADR 0101) now holds it back.
- Not every weakness is covered. There is no Maia (W11 needs it), no tablebase (W8), no injector for W2, W3, W6, W7.prep, W9a, W9c or W10, and no colour split. Each is a new injector type in `bench::flaws`.
- Few players. The smoke suite has 15 flawed players, so one detection is about 7 points of recall, and it detects only large drops (a fall of 0.2 four times in five, EXP-0001). The full suite's 110 detect a change of 0.15 four times in five, not 0.1.
- 12,000 nodes, not production's 1 million. Weaker searches than production make the lines noisier; the conclusions about ranking and benchmarks do not depend on depth, the exact rates do.

## What production analysis costs

The benchmark's 12,000 nodes are for speed; production searches at 1 million (`engine::ENGINE_NODES`, `sf19-n1m-v1`, since `algo-4.0.0`, ADR 0113). EXP-0008 measured the engine CPU of one thread per game of its 160 Lichess rapid games (62.5 positions a game):

| Nodes a position | CPU-seconds a game | 300 games | On 4 engines | On 8 engines |
|---|---|---|---|---|
| 300,000 (`sf19-n300k-v1`, before `algo-4.0.0`) | 11.8 | 1.0 CPU-hours | about 15 minutes | about 7 minutes |
| 1 million (`sf19-n1m-v1`) | 39.1 | 3.3 CPU-hours | about 49 minutes | about 25 minutes |

That is the main search only. The enrichment's MultiPV probe (300,000 nodes on at most 30 critical plies) and threat probe (50,000 nodes) come on top and are unchanged by the version; they were not re-measured. `cli queue-lag` costs a backlog by the mean `engine_cpu_ms` of the last 24 hours, and falls back to 39,000 ms a game when no game finished (`scheduler::lag::DEFAULT_CPU_MS_PER_GAME`).

## Planned tiers

- Tier 2, predictive validity: anonymised real players from the Lichess database dump (the `lichess-db` pipeline already streams it, ADR-R2-9): build the profile from games before a date T and test whether the top weakness predicts where the points are lost after T, against the base rates.
- Tier 3, plan quality: a rubric for the written plan, scored by an LLM judge and by a blind panel of coaches, against a baseline plan (a generic "do tactics" plan). It needs the AI text, so it stays out of CI.
- Tier 4, real-user efficacy: the trainer's held-out positions (ADR 0090): whether players who drill a weakness miss fewer of its held-out positions than before, with the "Is it working?" rules.
