# 0125. Enrich the opponent's moves, so W2, W3, W8 and W10 can be compared and ranked

Date: 2026-12-06. Status: proposed. The owner chose the direction on 2026-12-06 (ADR 0101's option 3) and answered the cost and scope questions the same day (sections 4 and 7); nothing ships until the gates in section 3 pass, and each key is admitted on its own result. Builds on ADRs 0080, 0081 and 0101, ADR-R2-14 (enrichment), 0113 (1 million nodes), 0119 (D3 and D7) and 0120 (the spec and `measured.json`).

## Context

A chess.com player is compared with the opponent sides of their own games (ADR 0080). That side has the cached main evals and nothing else, so `is_peer_comparable` (`backend/crates/profile/src/peer_benchmark.rs`) admits only the weakness keys an unenriched side measures exactly: W1 (its refutation line is the cached main PV, ADR 0101), W4.missed, W4.allowed, W7.traps, W9a and W9b. W5 is compared with what the evaluation predicts (ADR 0101, decision 2). Every other rankable key has no benchmark row, so `estimate_weakness` returns `NoBenchmark` and the priority is 0 (`backend/crates/profile-core/src/stats/priority.rs`). W2 (missed threats), W3.shallow and W3.deep (missed tactics), W8.basics and W8.advanced (endgames) and W10 (quiet drift) are measured for the player and shown, but they can never be the top weakness or the weekly focus. For most club players these are the keys that matter.

What each key needs from enrichment, and what the opponent side lacks today (`opponent_raw` sets every field but the refutation line to empty):

| Key | Needs | Engine work on the opponent's moves |
|---|---|---|
| W2 | The threat probe (`threat_existed`, `threat_addressed`) on every eligible, undecided move | One 50,000-node probe per such move |
| W3.shallow, W3.deep | The best line of every eligible move (`best_pv = evals[i].pv`, already in the cached main evals) and `in_top2` from MultiPV | MultiPV 3 at 300,000 nodes on the critical plies |
| W10 | The same best lines, and `is_critical` (the MultiPV gap) to tell a quiet move from a critical one | The same MultiPV probes |
| W8.basics, W8.advanced | The tablebase before and after the move | None: a local Syzygy probe |

Three facts constrain the plan.

- **The probes are unmeasured.** `algorithm/measured.json` lists `facts.enrichment.multipv` (3), `multipv_nodes` (300,000), `threat_nodes` (50,000) and `max_critical_plies` (30) as `unmeasured`. EXP-0008 measured the main search only. Under ADR 0120 an unmeasured value cannot change until it is measured, and these four would now decide the peer rates as well as the player's.
- **W3 and W10 drop whole games.** With any eligible own move lacking its best line, W3, W10 and `motif.missed:*` are left out for the game (the header of `backend/crates/profile-core/src/weakness/detectors.rs`). The opponent side must follow the same rule, so a partly enriched opponent side gives no W3 or W10 chances, never a low rate.
- **A NoBenchmark row is stored as `not_an_issue`.** `build_profile.rs` writes each estimate's state from the timeline's outcome, and a key with no reference has no outcome, so it falls back to `WeaknessState::NotAnIssue`. The web shows "Not compared", but `weakness_estimates.state` says the key was judged and found fine. When a key becomes comparable, its first build would read that stored state as a real one: a `weakness.changed` event from `not_an_issue`, and a history that claims a verdict nobody made.

## Decision

### 1. What is enriched on the opponent's side

1. **The same selection, with its own cap.** The opponent's critical plies are chosen by `select_critical_plies` (`backend/crates/enrich/src/critical.rs`) with the same rule (ΔW ≥ 5, or the reply to a swing of ΔW ≥ 10) and their own cap of `MAX_CRITICAL_PLIES` (30), called with the opponent's colour only. The player's call stays `colors: &[player]` with its own 30. One shared cap of 30 over both colours, as `reference_jobs.rs` uses for the Lichess band reference, was rejected: the opponent's swings would push some of the player's plies out of the cap, and the player's own W3 and W10 numbers would move for a change that was meant to touch only the benchmark.
2. **Only the stages the four keys read.** The opponent pass runs the MultiPV stage (300,000 nodes, MultiPV 3, on the critical plies, and on `fen_after` where the cached reply PV is empty) and the threat stage (50,000 nodes on the null-move position of every eligible, undecided opponent move, skipped in check), under the same protocols (`sf19-n300k-mpv3-v1`, `sf19-n50k-null-v1`) and into the same FEN-keyed caches (`position_multipv`, `position_threats`). It sends nothing to Maia (W11 is out of scope, section 7) and does not probe the tablebase, which build-profile reads itself.
3. **Where it runs.** In the analyse-game hook, `ProfileHook::prepare` (`backend/crates/profile/src/hook_impl.rs`), in this order:
   1. the main evals (unchanged; the analyse job, `analysis/src/jobs/analyse.rs`);
   2. `enrich_game` for the player's colour (unchanged);
   3. the opponent pass (new, behind the flag in section 3), writing only the caches;
   4. `compute_game_features` for the player and the persist transaction (unchanged).

   The player's pass comes first, so nothing about the player's rows depends on the opponent pass. An engine error or a cancellation in the opponent pass fails the hook as any engine error does today; the game is retried, and the probes already cached are reused.
4. **Where it is read.** `refresh_opponent_metrics` in build-profile (`peer_benchmark.rs`) already rebuilds the opponent side from the PGN and the cached main evals with `NoEngine`. `opponent_raw` gains the MultiPV and threat lines from the caches and the tablebase values from the local tables, again with no engine. A position whose probe is not cached is unknown for the opponent, by the honesty rules of ADR-R2-4: never a non-event, and for W3 and W10 the whole game is left out of the opponent's chances. The `opponent_game_metrics` version moves, so every cached row is recomputed at the next build, as ADR 0101 did for the refutation lines.
5. **No change to the player's side.** `move_features`, `game_metrics` and the series rows of the player are byte-identical with the flag on. The replay goldens hold that until section 3's step 4.

### 2. The `not_an_issue` bug is fixed first, separately

Before the flag can be turned on, a NoBenchmark estimate is stored with no state (or a distinct "not compared" state, whichever the fix's own review picks), never as `not_an_issue`, and a key becoming comparable starts its history fresh instead of transitioning from a verdict that was never made. That fix is its own pull request with its own test, and it applies to every NoBenchmark row today, whatever happens to this ADR.

### 3. The order of gates

1. **EXP-0043 measures the probes first**, against a deep reference, as EXP-0008 measured the main search: on EXP-0008's Lichess games, how often the 50,000-node threat probe misses or invents a threat, how often the 300,000-node MultiPV's top-two set and gap disagree with a 30-million-node reference, whether 3 lines are enough for `in_top2`, and how many decisive moves the cap of 30 misses. Its rule fills each entry in `algorithm/measured.json` (`measured_by`), or names a new value. A new value is a new protocol id, which re-enriches every game and moves the player's own W2, W3 and W10 as well; that change goes through its own major version first, before anything here.
2. **Implementation behind flags, default off.** The worker's opponent pass is switched by an environment flag (off by default, so no deployment pays for it unasked). Which keys the peer benchmark admits becomes a stage of the `PipelineSpec` (ADR 0120), so `cli lab … --pipeline spec.json` can admit any subset without a rebuild and the champion spec admits none of the new keys. `is_peer_comparable` reads the spec, and `PEER_COMPARABLE_KEYS` in `apps/web/src/server/profile/benchmark-text.ts` follows the served rows instead of a hand-kept copy.
3. **A pre-registered admission experiment, one key at a time.** For each of W2, W3.shallow, W3.deep, W8.basics, W8.advanced and W10 it registers, before any result:
   - **Calibration of the peer row:** on the Lichess cohort, where both sides of every game are ours to analyse (ADR 0114), a row pooled from a player's faced opponents is checked against the band reference built from the same band's own sides (ADR 0124), and the row's bootstrap range must cover that rate at its nominal rate within a registered margin.
   - **No mirror:** the opponent's rate in games against the player must not be a function of the player's own rows, by the test ADR 0081 used for W5 and W6 (game by game, exact identities). The pairs to check are named in section 6.
   - **D3 within its guard:** false weaknesses on clean players (ADR 0119) under the flagging rule then in force, with the key admitted, must stay within the registered margin of the champion's. More rankable keys means more chances of a false flag, so this is the gate most likely to stop a key; it is also EXP-0041's question.
   - **Detection:** the planted flaw of that key (T1) must be ranked at least as often as without the key's row.

   Only the keys that pass are admitted. A key that fails stays "Not compared", with the reason recorded in the experiment.
4. **A major algorithm version** admits the passing keys in the champion spec: the manifest rewritten (`cli algo manifest --write`), `algo::VERSION` bumped by the major policy in `algorithm/CHANGELOG.md`, the replay goldens regenerated (`REPLAY_UPDATE=1`), and the release arena (ADR 0109) run against the previous champion before release.

### 4. Cost

- **Engine time per game.** The main search costs 39.1 CPU-seconds a game at 1 million nodes on EXP-0008's sample of 62.5 positions a game (`docs/benchmark.md`, ADR 0113). The player's enrichment is roughly 7.5–12% of that, about 2.9–4.7 CPU-seconds; that figure is worked out from the old 25–40% at 300,000 nodes, not re-measured (`README.md`, "How it works"). The opponent pass does the same work on the other colour, so the estimate is another 2.9–4.7 CPU-seconds a game, about 42–44 in all for the main search plus the opponent pass and 45–48.5 with the player's enrichment too. It is an estimate; the enrich-game `job_metrics` row already records `multipv_ms`, `threat_ms` and the engine calls per stage, and the flagged implementation reports the opponent pass in the same row under its own names, so the real figure is read off the first runs before the flag is on anywhere.
- **D7 counts all engine time per game, and its target stays 40 CPU-seconds** (the owner, 2026-12-06). Today D7 is defined as the main search only: ADR 0119 (decision 1, D7) names "engine CPU-seconds per game", and the evaluation spec (`docs/superpowers/specs/2026-11-24-factual-deterministic-evaluation-design.md`, the metrics table) computes it as `sum(engine_cpu_ms) / 1000` over `analyse-game` jobs, where `engine_cpu_ms` is the main evaluation stage alone (`backend/crates/analysis/src/evaluate.rs`). From now on it includes the player's enrichment and the opponent pass. On the estimate above, the total is about 45–48.5 CPU-seconds a game, **over the target**, and the main search alone (39.1) already leaves almost nothing for enrichment. That is accepted knowingly: it makes engine time a measured lever, so a cheaper main search or cheaper probes (EXP-0028's hybrid, EXP-0043's results) now count towards a KPI instead of being invisible. A follow-up amends ADR 0119 and the spec's definition, and makes the enrich-game stages' engine time part of the figure `cli kpi` reports.
- **Re-enriching stored games: the 183-day window only, at low priority** (the owner, 2026-12-06). Only games inside the profile window (183 days, ADR 0081) are backfilled, since older opponent sides are never pooled; older games are never re-enriched for this. They are requeued at tier 2, the lowest priority (`requeue_unenriched`, `profile/src/requeue.rs`), with their main evals and the player's probes taken from the cache, so only the opponent pass costs engine time. For a 300-game account that is about 15–24 CPU-minutes, by the per-game estimate above: about 4–6 minutes on 4 engines. Until a game is backfilled its opponent side gives no chances to the new keys, and the band's counts say how many games were used.
- **The queue.** Backfill jobs never compete with new games or previews (tier 2 sorts last). `cli queue-lag` costs a backlog by the mean `engine_cpu_ms` of the last 24 hours, or 39,000 ms a game; a backfill job costs about a tenth of that, so the backlog estimate overstates it. The backfill marks its jobs so the estimate can count them at the enrichment cost.
- **Storage.** About as many `position_multipv` rows again (at most 30 a game) and one `position_threats` row per eligible opponent move, keyed by FEN, so shared positions are stored once. `move_features` is unchanged (the opponent's features are not persisted per move), and `opponent_game_metrics` rows grow by the new keys' counts.

### 5. The product

- **"Not compared" rows become ranked**, key by key as they are admitted. W2, W3, W8 and W10 can become the top weakness and the weekly focus; every rankable key already has its own drill (`every_rankable_key_has_a_drill`).
- **The words change.** `NOT_COMPARED_EXCLUDED_TEXT` in `packages/ui/src/profile/text.ts` ("this can't be measured fairly from your opponents' moves in games against you") applies to fewer keys and must stop implying that every enrichment key is excluded. The `not_compared_yet` entry in `apps/web/src/server/profile/glossary.ts` and the coach's glossary (`backend/crates/ai/prompts/core/glossary.v3.md`, to a new version, with the old one kept for stored hashes) change with it. `BENCHMARK_BIAS_TEXT` stays, and matters more here (section 6).
- **The coach.** The CoachingInput carries the new rows as it carries W1's; no prompt rule changes beyond the glossary.

### 6. Risks

- **Who creates the chances.** ADR 0080's band is the player's latest pre-game rating ± 150, from opponents measured only in games against the player. For the keys compared today the chances come mostly from the mover's own play; for these keys they come from the other side. The opponent's W3 chances are largely the player's own blunders (a hung piece is a shallow tactic for the opponent), and the opponent's W2 chances are the player's threats. So the peer rate is "how players at your level answer the positions you give them", not their rate in their own games. The calibration gate (section 3) is what checks it, and `BENCHMARK_BIAS_TEXT` is the sentence that says it.
- **Near-mirrors.** The opponent's W3 events on the player's blunders are the player's blunders going unpunished. That is not an identity like W5 and W6 (ADR 0081), but it couples the opponent's W3 with the player's W1 and with `missed_punish_rate`. The mirror test checks opponent W3 against player W1, opponent W2 against the player's threats made, and opponent W8 against the player's W8 in the same endgames (a tablebase drop by one side is often a gain for the other).
- **Points lost move between keys.** A move's cost goes to the first key of `EPL_PRECEDENCE` (W4 > W2 > W1 > W3 > W8 > W7 > W10). Today the opponent side has no W2, so its W1 and W7.traps rows keep points that the player's own rows give to W2. Turning the pass on moves them, and changes the excess of rows that are already compared, before any new key is admitted. This makes the two sides alike, but it is a change to ranked keys and goes through the same experiment.
- **Time controls.** The opponent's moves are pooled by the game's time class, as the player's are. Within a game the two clocks diverge, and an opponent in time trouble against this player is measured in time trouble. A game whose clocks start unequal (a custom or odds challenge) would compare unlike conditions; the implementation checks the PGN's starting clocks and leaves such games out of both pools, and the experiment reports how many there were.
- **Thin keys.** W8 needs tablebase endgames, and W3.deep is rare. With ADR 0081's minimum of chances, many accounts will keep those rows low-sample and uncompared, admitted or not.
- **The selection bias of ADR-R2-14** (a critical position played well without a swing before it is never probed) applies to both sides alike, which is why the same rule and cap are used.

### 7. Out of scope

- **The Lichess band path** (`BENCHMARK_SOURCE=lichess-bands`, ADR 0080 decision 8). Its reference enriches both colours under one shared cap, and nothing here changes it.
- **W11, for now** (the owner, 2026-12-06). Comparing it would mean sending the opponent's moves to Maia, and Maia is optional and off by default (ADR-R2-13), so most deployments could never serve the row. It is revisited if Maia becomes the default.
- W9c, the motif rows and the other base metrics ADR 0080 leaves out.
- Fetching the opponents' other games (ADR 0080, decision 9).

## Options considered

1. **Fetch the opponents' other chess.com games** (ADR 0080, decision 9). Rejected for now: rate-limited API calls and a whole game's analysis for each, where the games already stored have half the work done.
2. **A model baseline, as W5 has.** Rejected: nothing predicts a missed-threat or quiet-drift rate from the evaluation alone.
3. **One shared cap of 30 for both colours.** Rejected (section 1): it changes the player's own critical plies.
4. **Enrich only the opponent's decisive moves.** Rejected: W2's and W10's chances are the moves that were not decisive, so probing only the errors selects on the outcome, the bias ADR-R2-4 forbids.
5. **Admit the four keys together.** Rejected: one failing key would hold back the others, and the D3 guard cannot say which key caused a rise.

## Consequences

- If keys pass, chess.com players get a ranked answer for the weaknesses most of them have, compared with the people they actually play.
- Every analysed game costs more engine time (about 2.9–4.7 CPU-seconds, an estimate until measured), and stored games in the window are re-enriched once at the lowest priority.
- Already compared rows (W1, W7.traps) change on the opponent side when the pass is turned on, through the attribution of points lost.
- Changing a probe after this costs twice: it moves the player's rates and the peer rates together.
- D7, counted in full, reads about 45–48.5 CPU-seconds a game by estimate, over its 40-second target, until engine time is cut.
