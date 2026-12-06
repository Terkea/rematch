# T2: NS-2 on real Lichess games, a standing benchmark

Status: design and scaffold (PR5 of the proving ground, ADR 0120, "Order of work" item 4). Nothing here has run on real data. The first run needs the owner's approval (section 6).

T2 is rung 2 of ADR 0120's ladder. It can claim that **the focus predicts where the next 40 games' points go, on real games split by time**. It can't claim any effect of coaching: nobody in it was coached. NS-2 is ADR 0119's offline proxy for the North Star, which ADR 0120 section 4 moves to improvement speed. T2 ranks candidate specs before any user sees them.

The scorer is `lab/rematch_lab/ns2.py` and its tests are `lab/tests/test_ns2.py`. The tournament hook is `KPI_HOOKS` in `lab/rematch_lab/tournament.py`.

## 1. The operational definition

**The unit.** One player at one split time T. T is 00:00 UTC on the first day of the *post month*. The *pre month* is the calendar month before it.

**The focus.** The focus comes from the games before T only:

1. The player's analysed rapid games of the pre month go through the production observer (`observe_game`) into `PlayerFacts` series.
2. Those series go through `cli lab profile` and `cli lab rank` with the spec under test.
3. The focus is the spec's first focus, `focuses[0]`.

The 183-day window and the recency weights apply as in production, but only the pre month's games exist in the facts.

- `focuses` carries only the weakness id (`W4`, not `W4.missed`; `bench/src/lab.rs`, `select_focuses_of`). So `ns2.focus_key` reads the variant from the first ranked weakness that `select_focuses` would take: confidence at least 0.7, state emerging, active, improving or relapsed, and not W12. It refuses the unit if that weakness's id isn't `focuses[0]`.
- `general` (no focus) scores 0. A spec can't raise NS-2 by abstaining. `ns2_coverage`, the share of units with a focus, is reported next to NS-2, so the tournament's Pareto front shows the trade-off against D3 (false weaknesses on clean players).

**Points lost per key in the next 40 games.** The next 40 games are the player's first 40 analysed rapid games starting at or after T, in the post month.

- For each key k: `post.epl[k]` is the sum over those games of `GameObservation.binomial[k].epl`. These are the production detectors with the production attribution: `EPL_PRECEDENCE` (W4.missed, W4.allowed, W2, W1, W3, W8, W7, W10) gives each move's ΔW to the first key that claims it. Keys outside that list keep their own events' ΔW (W9a, W9b, W9c, W11) or their game-level cost (W5, W6).
- Keys are **compared, never summed**. EPL outside the precedence list overlaps the precedence keys' EPL (ADR-R2-4 section 8). So NS-2 asks only for an order of per-key totals. A share of total points lost isn't defined.
- A *source* is a key with `post.epl[k] > 0`.

**The score of a unit.** NS-2 for a unit is the focus's credit in the top two sources (`ns2.top_credit`):

- Let v2 be the second-largest source value.
- A key above v2 scores 1.
- The keys equal to v2 share the slots left: each scores (2 − #above) / #equal. That's the expected score under a uniform tie-break, and the credits always sum to min(2, #sources).
- A key that isn't a source scores 0.
- With one source, that key scores 1.

Tests: `test_ties_share_the_slots_left` (0.5 each for a tie at second, 2/3 each for three tied first) and `test_fewer_sources_than_slots`.

**NS-2** is the mean of the unit scores over the qualifying players. It's mostly a share; ties give the fractional values. A tournament compares specs unit by unit with the harness's paired bootstrap.

**Who qualifies.** The rules depend only on the data, never on a spec, so every spec is scored on the same units:

- Lichess standard rated rapid games that pass the band reference's filter (`reference_filter`: real clock, both ratings, `[%clk]`, no BOT, not abandoned) and carry Lichess's `[%eval]` (ADR 0114's `games.jsonl`).
- At least 30 observed games in the pre month: `priority::MIN_GAMES`. With fewer, nothing can rank, and the unit would only measure abstention.
- At least 40 observed games in the post month. The first 40 count.
- Rated below 2000 at the end of the pre month, in bands B0 to B3 (EXP-0009 and EXP-0029).
- Points lost above 0 on some key of the key set in the next 40 games. Otherwise there's no source to predict.
- One unit per player. A game between two units counts in both, as in EXP-0029, which states the shared rows.
- A game the observer fails on is dropped. A player who drops below 30 or 40 observed games is out.

**Ties in a ranker.** A baseline that ties keys (two equal band costs, say) scores the mean credit over its tied keys (`ns2.credit_of`). The spec's focus never ties: the rank order is deterministic.

**The chance baseline.** A focus drawn uniformly from the K eligible keys scores (1/K) Σ_k credit_k = min(2, #sources) / K for each unit (`ns2.chance`). That's 2/8 = 0.25 on the 8 eval-only keys (section 2), or 2/17 ≈ 0.118 on all 17, whenever at least two keys are sources.

**The comparators** (ADR 0119 compares against the peer frequency):

- *Peer frequency*: the key the player's band loses most points to per game, from the reference built before T (`ns2.peer_values`). This is the target: ADR 0119's NS-2 is met when the paired interval of champion minus peer frequency clears 0.
- *Own past*: the key the player lost most points to in the pre month (`ns2.own_past_values`). It's EXP-0004's confirmatory secondary: the shrinkage and the peer comparison earn their place only by beating the player's own raw losses.
- *Uniform chance*: the floor.
- *Ceiling*: the post window's own top key from games 1 to 20, scored on games 21 to 40. It's a diagnostic of how predictable 40 games are at all, never a target.

## 2. Data and cost

### Two ways to measure

| | Eval-only (stage 1, proposed) | Full 17 keys at 1M nodes (stage 2, not proposed) |
|---|---|---|
| Evaluations | Lichess's own `[%eval]` | Stockfish at 1M nodes plus the enrichment probes |
| Keys | W4.missed, W4.allowed, W5, W6, W7.traps, W7.prep, W9a, W9b (`EVAL_ONLY_KEYS`) | All 17 |
| Engine CPU | None | 39.1 CPU-s a game for the engine stage alone (EXP-0008); the enrichment is not costed |
| 3,300 players × ≥70 games | Observer only: about 0.2M games × 3.7 ms ≈ 0.25 CPU-h | ≥231,000 games × 39.1 s ≈ **2,500 CPU-h** or more, about 13 days on 8 cores |

How well Lichess's evaluations agree with ours (EXP-0008, 160 rapid games):

- Lichess's move labels differ from our 300k-node labels on 9.9% of moves [9.1, 10.8].
- They differ from the 30M-node reference on 12.3% [7.4, 18.0]. That's about as often as 300k nodes does, 12.3%, and more than 1M nodes does, 9.8% [5.7, 14.6]. So `[%eval]` is roughly 300k-node quality.
- Whether a player's *top weaknesses* move between 300k and 1M nodes is unmeasured (EXP-0027).
- The focus and the outcome both read the same evaluations, so an evaluation error that doesn't depend on the player can't favour one spec over another. It can blur both.

What eval-only costs in validity, stated plainly:

1. **The focus is restricted to 8 keys.** The production focus may be W1 (hanging pieces) or a tactic, which T2 stage 1 can't see. NS-2 here is "NS-2 over the eval-only keys". It ranks specs that change the prior, flagging or excess rules on those keys. It doesn't validate the 17-key focus.
2. **The attribution is exact for some keys and an upper bound for others.** W4.missed and W4.allowed come first in `EPL_PRECEDENCE`, so their EPL is the same as the full pipeline's. W5, W6, W9a and W9b sit outside the precedence list and are unchanged. W7.traps and W7.prep are *upper bounds*: moves W1, W2, W3 or W8 would claim first are given to W7 here.
3. **The sample is games someone asked Lichess to analyse.** These may lean towards losses (EXP-0009). The lean applies to both windows and to every spec alike.

Stage 2 (full keys) is a separate owner decision. Its smallest useful form is a calibration study: about 200 players × 70 games at 1M nodes, 14,000 games × 39.1 s ≈ 152 CPU-h plus the enrichment. It measures how often the 8-key focus equals the 17-key focus, and NS-2 on 17 keys to about ±0.07 at 95%.

### The data T2 would use

Already on disk, streamed and verified under ADR 0114 with EXP-0009's salt (`data/`, git-ignored; checksums in EXP-0009's and EXP-0029's `inputs.sha256`):

| Split | Pre month → post month | Files | Players (hash fraction of `sha256(salt ‖ lower(name))`) |
|---|---|---|---|
| Dev | 2026-02 → 2026-03 | `exp29-cohort/2026-0{2,3}/games.jsonl`, 9.2 and 9.5 GB, streamed at rate 0.9 | [0.3, 0.9) |
| Sealed, shard S1 | 2026-08 → 2026-09 | `exp09-cohort/2026-0{8,9}/games.jsonl`, 10.4 and 9.7 GB, streamed at rate 1 | [0, 0.3) ∪ [0.9, 1) |

- The sealed players **cannot** be in any dev file: the dev months were streamed at rate 0.9, so no player at [0.9, 1) was written, and [0, 0.3) is excluded from dev by rule.
- The sealed months come five months after the dev months.
- [0, 0.3) was EXP-0009's confirmatory slice and [0.9, 1) its pilot. That work measured rate changes against rating, never a focus or NS-2, and chose no T2 candidate. So these players haven't been seen for this question.

**Size.** The power calculation is in section 3.

- Dev: 2,000 players, drawn from the dev pool by the tournament's namespace (`ns2.select`).
- Sealed: 1,300 players per shard.

How many players qualify (30 analysed in one month and 40 in the next) hasn't been counted, because counting reads the cohort. EXP-0029 had 41,177 players with 30 analysed games over *three* months in a 0.6-wide hash range. A single month is stricter, but the need is 2,000 from a 0.6 range and 1,300 from a 0.4 range.

**The first approved step is the count.** It reads `players.jsonl` only: the per-month analysed counts, about 0.3 GB a month, minutes of one CPU. If the sealed pool is short, the pre window widens to two months in *both* splits. The dev pair becomes (2026-01, 2026-02) → 2026-03. The sealed pair needs 2026-07's games: that's one more stream, 2026-07 with `--games`, about 30 GB and 1 CPU-h. The rule is registered here, before any count.

**Cost of stage 1:**

- Per split, one pass over two month files: about 20 GB. EXP-0009's 20 GB took 1.5 CPU-h, most of it parsing in one Python thread.
- The observer runs on the selected players' games plus a reference sample: about 0.5M games × 3.7 ms (EXP-0029: 3.45 CPU-h for 3.37M games) ≈ 0.5 CPU-h.
- So **≤ 2 CPU-h a split, ≤ 4 CPU-h for dev and the first sealed shard**, done once and cached (section 6).
- After that, a spec costs only `cli lab profile` and `cli lab rank` on 2,000 players: seconds.
- No engine time and no AI tokens.
- Memory: the builder must stream `games.jsonl` line by line and keep only the selected players' per-game key rows, a few MB. It runs under `--memory=2g`. EXP-0029's builder peaked at 5.9 GB holding whole games, and that design is not reused.

**The band reference.** It's built from the **pre month only**, from players in the split's pool who weren't selected as units, through the same eval-only observer. A fixed hash sample keeps about 2,000 players a band. Nothing after T reaches it.

## 3. Power

The unit is a player, and a unit's NS-2 is nearly binary. The half-width of a 95% interval is 1.96·√(p(1−p)/n). For a paired difference d = a − b, with discordance π (the share of players where the two specs score differently), the variance is π − d².

| What | Level | p or π | n for ±0.03 |
|---|---|---|---|
| NS-2 alone | 95% | p = 0.5 (worst) | 1,068 |
| NS-2 alone | 95% | p = 0.25 (chance) | 801 |
| NS-2 alone | 80% (ADR 0119's level) | p = 0.5 | 457 |
| Champion − peer frequency | 95% | π = 0.2 / 0.3 / 0.4 | 854 / 1,281 / 1,708 |
| Champion − peer frequency | 80% | π = 0.3 | 548 |

**Proposed: 1,300 sealed players.** At that n:

- NS-2's 95% half-width is at most 0.0272, and its 80% half-width at most 0.0178.
- The paired difference's 95% half-width is at most 0.0298 up to π = 0.3.

ADR 0119's "about 400 players" was for the 80% interval of the difference at small π; 1,300 is the cost of ±0.03 at 95%.

**Screening on dev** (the harness: two-sided, Holm over m candidates, power 0.8, a true difference δ). The number of players needed is n = (z₁₋α/2m + z₀.₈)²(π − δ²)/δ²:

| m | δ = 0.05, π = 0.1 | δ = 0.05, π = 0.2 | δ = 0.05, π = 0.3 | δ = 0.03, π = 0.1 |
|---|---|---|---|---|
| 1 | 307 | 621 | 935 | 865 |
| 4 | 435 | 881 | 1,327 | 1,228 |
| 10 | 520 | 1,052 | 1,585 | 1,466 |

- Specs that change the prior or the flagging rule move the focus of a minority of players, so π is small, about 0.1 to 0.2.
- **Dev at 2,000 players** screens up to 10 candidates at δ = 0.05 with π up to 0.2, and at δ = 0.03 with π = 0.1.
- The NS-2 half-width on dev is 0.022 at 95%.

## 4. Time split and sealing

- **Dev:** the earlier months (2026-02 → 2026-03) and the players at [0.3, 0.9). Each tournament draws its 2,000 from that pool with its own dev namespace: the ones with the smallest `sha256(namespace, pseudonym)` (`ns2.select`). The pool is development data and can be reused.
- **Sealed:** the later months (2026-08 → 2026-09) and different players ([0, 0.3) ∪ [0.9, 1)).
  - The pool is cut into **shards** of 1,300 by `sha256("T2/shard", pseudonym)`. The first shard is S1.
  - A tournament's `sealed:TRN-NNNN` binds the next unused shard when it first opens. The shard is recorded in that opening's `sealed-log.json` entry and is **retired** after the tournament: no later tournament reads it.
  - When the shards run out, T2 streams the next month pair (2026-10 → 2026-11 and on, about 2 CPU-h and 60 GB of download a pair) for new shards. That's what keeps it a *standing* benchmark: the sealed set renews instead of wearing out.
- **No leakage through time.** `ns2.check_facts` refuses facts if:
  - any pre game isn't strictly before T,
  - any post game is before T,
  - the post window isn't exactly 40 games,
  - the profile's `now` is after T, or
  - the profile facts belong to another player.

  The profile stage receives `ns2.profile_players(facts)`, which is each unit's `pre.player` and nothing from after T. The band reference reads the pre month only.
- **No leakage through caching** (section 6):
  - The analysed tables are a pure function of the games, the observer build and the window boundaries, and the cache key holds all three.
  - Dev and sealed tables never share a key. The namespace is in every harness key, and the pools are disjoint files and players anyway.
  - Sealed tables are built only inside the token-guarded `--promote` run that opens their shard. They're cached under that tournament's `.cache/` and never in the shared dev cache.
  - A spec's profile and rank never feed another spec's: each is keyed by the whole spec.

## 5. Validity checks: the controls that must pass

EXP-0009 and EXP-0029 failed their positive controls because the control rested on an *assumed* causal link: better accuracy → later rating gain, with an assumed size, read through a rating that carried luck. T2's controls rest on properties of the measurement itself, and they gate everything. On the dev split, before any spec is compared, `ns2.controls(facts, namespace)` must pass both:

- **P1, planted signal.**
  - `ns2.plant` gives each unit a key, chosen by hash, whose points lost before and after T sit above every other key.
  - The own-past ranker must then score at least 0.95: the pipeline must join each player's past to their own future, on the right keys.
  - The tournament's analysis also runs **the champion** through the real `cli lab profile` and `cli lab rank` on planted pre-month series: the planted key's events raised to three times the band's 75th percentile. It too must score at least 0.95.
  - A miss means a fault in the windows, the join, the key mapping or the variant read. The unit test `test_a_planted_signal_scores_one_for_every_unit` holds the scorer's half.
- **P2, real signal.**
  - On the real facts, the own-past ranker must beat itself with the pasts shuffled within each band (`ns2.shuffle`, a deterministic derangement). The paired 95% interval must lie wholly above 0.
  - Players' levels of a key persist from month to month. EXP-0009 measured level reliabilities of 0.36 to 0.79 for most keys, so a working pipeline on real data must show this. A failure means the data or the join is broken, not that the focus is poor.
- **Reported, not gating:**
  - Champion minus uniform chance.
  - Champion minus peer frequency: ADR 0119's target.
  - Champion minus own past.
  - The ceiling.
  - The champion's focus shuffled within the band, a negative control that should fall to about the peer frequency.

If the champion fails to beat chance, that is T2's headline result, not a reason to stop. A candidate that beats such a champion is exactly what a tournament looks for.

If P1 or P2 fails, the tournament's NS-2 is void and no candidate is screened on it.

## 6. The interface

A tournament asks for NS-2 by naming it in `plan.json`: `{"name": "ns2", "sense": "max"}`, and optionally `{"name": "ns2_coverage", "sense": "max"}`.

- `tournament.KPI_HOOKS` maps each name to its sense and to `ns2.kpi` or `ns2.coverage_kpi`.
- `plan_problems` refuses a hooked KPI with the wrong sense (`hook_problems`).
- `evaluate_main` computes every hooked KPI the plan names and the benchmark's `score` leaves out. It uses the score's units, in their order (`hooked_kpis`), and refuses a plan KPI with no values.

The tournament's `analysis.py` provides the stages:

- `analyse(ctx)` returns `ns2-facts-v1`: `{schema, keys, t, units: [{id, pre: {games, last_played_at, epl, player: PlayerFacts}, post: {games: 40, first_played_at, epl}}]}`. It reads the shared table cache for the dev pool, or builds the sealed shard's tables inside its opening, and selects the namespace's units with `ns2.select`.
- `profile(ctx, facts)` calls `cli lab profile` on `ns2.profile_players(facts)`.
- `rank` calls `cli lab rank`, as in TRN-TEST.
- `score` returns the units and any KPIs of its own. The harness adds `ns2`.

**What gets cached, once.**

- **The shared table cache.** The per-game, per-key rows of the dev pool (pseudonym, start time, game id, and per key the events, opportunities and `epl`) and the pre-month band reference, under `REMATCH_DATA_DIR/t2-ns2/<split>/<pre>-<post>/`. They're keyed by:
  - the source `games.jsonl` checksums (ADR 0114),
  - the cli's algorithm id (the observer's facts), and
  - the observer's schema version and the window rule.

  Their sha256 go into the tournament's `inputs.sha256`, so they're frozen with the plan.
- **The harness cache** (`TRN-NNNN/.cache/`). The `analyse` stage's output, keyed by namespace, is shared by every spec of that tournament. Profiles and ranks are per spec.

### Before the first real run

The first real run needs these, in order. Items 1 to 3 are done; the first run's records are in `runs/dev-2026-02-2026-03/`.

1. **Rust (ADR 0124), done:**
   - `cli lab observe` returns each key's `epl` (`KeyCount.epl`, production's attribution). `bench/src` is EXP-0001's `SOURCE_PATHS` and EXP-0009 reads `observe`, so `source-reviews.json` reviews the change for both: with the `epl` lines removed, the response is the pre-change golden file byte for byte.
   - `cli lab reference`: `aggregate_band_reference_report` over supplied per-game sides (pseudonym, band, time class, colour, ratings, key counts), so the pre-month reference isn't re-implemented in Python. Each cell also returns the sides it pooled: a row's points lost per game of the cell is `pooled_rate × opps_per_game × epl_per_event × n_games / games`.
2. **The table builder, done:** `lab/rematch_lab/ns2_tables.py`, tests in `lab/tests/test_ns2_tables.py` (a tiny cohort through the real cli). It streams `games.jsonl` under 2 GB and writes the tables under `REMATCH_DATA_DIR/t2-ns2/`. Its rules are in its docstring. Two choices this design left open:
   - **The states.** `cli lab rank` reads each key's state from the facts' `outcomes`, and a key without one is `not_an_issue`, which no focus takes. The build stores the timeline's states (`evaluate_all`), so the builder runs `cli lab timeline` on each unit's pre-month series and stores its states as `outcomes`. Without them every focus would be `general`.
   - **The reference sample** is drawn from players of the split's range who aren't in the pool at all, so no namespace's units feed their own band's reference.
   - `benchmarks/ns2/measure.py` runs a step under `run_measured` and records its wall time, peak memory and CPU time.
3. **The owner's approval of the first run** (given 2026-12-06). The records are in `runs/dev-2026-02-2026-03/`: `count`, `build`, `controls-1-stale-states`, `controls-2` and `controls-3-plantable`. The first run stopped at P1. The champion's half fails, so nothing was compared.
   - `controls-1-stale-states` (0.381): the planting kept the real series' states, a fault in the control. `plant_series` now reruns the timeline on the planted series.
   - `controls-2` (**0.687**, the first P1 result on a working control): the planted key was drawn from all 8 eval-only keys.
   - **The correction, made after that result and before any comparison.** P1 planted flaws in keys the champion can never rank on production's default benchmark. W6 and W7.prep are mirrors with no peer row (ADR 0081). So the champion's planting is restricted to `ns2_tables.PLANTABLE`: the eval-only keys of `is_peer_comparable` (ADR 0080) plus the key with an evaluation baseline, W5 (ADR 0101). A test reads both rules from the Rust sources. The 0.95 bar, the planting strength (three times the band's p75) and P2 are unchanged.
   - `controls-3-plantable` (**0.749**, n 1,871; 129 units had no chance at their key): the champion still fails.
   - **Finding.** On real Lichess histories, with a flaw planted at three times the band's 75th percentile across a whole month, the champion misses it in these keys (detection rate, n):
     - W9b: 0.274 (195)
     - W4.missed: 0.473 (313)
     - W5: 0.734 (364)
     - W7.traps: 0.802 (334)

     W4.allowed (329) and W9a (336) score 1.0. The own-past ranker scores 1.0 and P2 passes (+0.212 [0.187, 0.237]), so the join and the windows hold. The misses are the champion's. Per the ruling, no NS-2 comparison was made. The finding goes to the owner.
   - Process notes: the builder's tests were written after its code, not first. Four EXP-0029 tests fail in the full lab suite under the 2 GB cap and pass in CI on main; they were left alone.
   - Data: the dev and sealed month files already on disk; no download unless the count says the pool is short.
   - Compute: the count (minutes), then ≤ 4 CPU-h for the dev and S1 tables, one container at a time, `--memory=2g`.
   - Then the controls P1 and P2 on dev. Only if they pass, the champion's NS-2 against chance and the peer frequency on dev.
   - The sealed shard is opened only by a tournament's `--promote`.
4. A pre-registration if T2's first result is to be published as a finding (EXP-0004, #94). The tournament only screens.
