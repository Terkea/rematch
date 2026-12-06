# 0124. The lab reads points lost per key, and builds the band reference from its own sides

Date: 2026-12-06. Status: accepted (lane `t2`, branch `feat/t2-ns2`). Builds on ADRs 0106, 0114, 0119 and 0120.

## Context

T2 (`lab/benchmarks/ns2/DESIGN.md`, PR5 of the proving ground, ADR 0120) scores a spec's focus by where the next 40 games' points go. It needs two things the lab bridge did not give:

1. **Each key's points lost per game.** `cli lab observe` (`backend/crates/bench/src/observe.rs`, EXP-0009) returned each key's events and opportunities only. The points lost are already computed: `observe_game` gives every binomial key its `epl`, with each move's ΔW going to the first key of `EPL_PRECEDENCE` (W4.missed, W4.allowed, W2, W1, W3, W8, W7, W10) that claims it.
2. **The band reference before the split.** The peer-frequency comparator is the key a player's band loses most points to, from a reference built before T. Rebuilding production's aggregation in Python would be a second implementation, which ADR 0106 rules out.

`backend/crates/bench/src` is EXP-0001's `SOURCE_PATHS`, so any change there must be reviewed for EXP-0001 before a champion/challenger run accepts it (`lab/source-reviews.json`). EXP-0009 has no `SOURCE_PATHS`, but it is the experiment that reads `cli lab observe`, so its reads are checked here too.

## Decision

1. **`KeyCount` gains `epl`**, set from `GameObservation.binomial[k].epl`, production's attribution unchanged. It is serialised last, so every field before it keeps its bytes. `KeyCount` refuses unknown fields, since it is now also an input.
2. **`cli lab reference`** (`backend/crates/bench/src/reference.rs`, registered in `backend/crates/bench/src/lib.rs`) takes observed sides (player pseudonym, band, time class, colour, both ratings, the key counts) and calls `profile::reference_aggregate::aggregate_band_reference_report`, the function the reference build runs. Each side becomes a `ReferenceSide` whose metrics hold only its weakness counts. Only the weakness rows come back, per band, time class and side, with the number of sides the cell pooled, so the caller can turn a row into points lost per game of the cell. Bad input (an unknown or non-binomial key, more events than opportunities, a negative `epl`) is refused, never counted.
3. **Schema `lab-v1`, additively.** `KeyCount.epl` is required in responses; `ReferenceRequest`, `ReferenceGameSide`, `ReferenceCell` and `ReferenceResponse` are new. The pydantic models mirror them.

Neither change touches a digested crate: `bench` and `cli` are outside the manifest's `source_digest` (facts: analysis, chess-core, engine, enrich; profile: profile-core, profile; recommendation: coaching-input and the listed files). The algorithm id does not move.

## What EXP-0001 and EXP-0009 read, before and after

- **EXP-0009** reads each observed side's accuracy, moves, judgement counts and each key's events and opportunities. `lab/fixtures/golden/observe-response.json` was written by the cli before `epl` existed (commit `059b14d9`). The test `the_fields_exp_0009_reads_are_the_golden_file_byte_for_byte` (`backend/crates/cli/tests/lab_observe.rs`) removes each `"epl"` line from today's response and compares it with that file byte for byte. It passes, so no number EXP-0009 reads changed.
- **EXP-0001** runs the bench harness (`cli bench`), which calls neither `cli lab observe` nor `cli lab reference`. `observe.rs` adds a field to a lab-only response; `reference.rs` is a new module the harness never calls; `lib.rs` only registers it.

## Options considered

1. **Sum `epl` in Python from the events** (rejected). The events carry no ΔW, and the attribution needs every detector's claims on the same moves.
2. **Return `epl` in a separate map** (rejected). Two maps keyed alike invite a join error; a field on the key's own count cannot be misjoined.
3. **Rebuild the reference in Python** (rejected): a copy of production's aggregation, which ADR 0106 forbids.
4. **Take per-player totals instead of per-game sides** (rejected). Production pools per game (`Weighting::Games`): the games count, the opportunities per game and the rating-gap slope are per game.
