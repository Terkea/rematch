# Tournaments

A tournament runs many pipeline specs against the champion on the same seeds and says which ones are worth a proper experiment (ADR 0120, section 2). It screens. It never decides what ships: a candidate that comes through still needs a pre-registered experiment and the arena (ADRs 0106, 0109).

The harness is `rematch_lab/tournament.py`; its statistics (Holm, Benjamini-Hochberg, the paired bootstrap, the Pareto front) are in `rematch_lab/stats.py`.

## A tournament's folder

`TRN-NNNN/` holds:

- `plan.json`: the champion's spec and each candidate's (paths from the repository root, usually `algorithm/pipelines/`), the KPIs with their senses (`min` or `max`), the primary KPI, the dev namespace and the sealed one (`sealed:TRN-NNNN`), `alpha` and the `correction` (`holm` or `bh`), the `budget` in CPU-hours, the measured `cost` of one analysis and of one spec, `max_mem_mb`, the bootstrap's resamples and `max_candidates`. Candidates taken out go in `dropped`.
- `analysis.py`: the benchmark. It defines `analyse`, `profile`, `rank` and `score`, and hands them to `tournament.evaluate_main`. `score` returns one value per unit (a player, say) for each KPI, so every spec is compared with the champion unit by unit.
- `results-dev.json` and `results-sealed.json`, which only the harness writes.

`lab/tests/fixtures/TRN-TEST/` is a toy with three specs on the lab's profile fixture.

## Running one

```sh
python -m rematch_lab.tournament TRN-0001 --dry-run              # m, the freeze, the cost
python -m rematch_lab.tournament TRN-0001                        # the dev run
python -m rematch_lab.tournament TRN-0001 --promote holm-0.1     # open the sealed set
```

Run it in the lab image, one run at a time, with the container capped at the plan's `max_mem_mb` (`docker run --memory=2g ...`). The harness refuses to run in a container with no cap or a larger one.

1. **Write the plan and the benchmark, then freeze them.** Commit `plan.json`, `analysis.py` and the spec files, and tag that commit `trn-nnnn-freeze`. Nothing runs until the tag is on a commit with no results, and nothing runs once the plan, the benchmark or a spec file differs from the tag. A changed plan is a new tournament.
2. **The cost comes first.** The plan is costed from its measured `cost`: one `analyse_cpu_hours` for each analysis not already cached, plus one `spec_cpu_hours` for each spec. It's refused before anything runs when that goes past `budget.cpu_hours`.
3. **The dev run** runs the champion and every candidate on the dev namespace, each spec in its own process, so its peak memory is measured. `results-dev.json` has each spec's KPI means, each candidate against the champion on the primary (the effect, a paired bootstrap p-value, and the verdict after the correction), the Pareto front across every KPI, and `screened_in`: the candidates that are clearly better on the primary after the correction.

## What counts towards the correction

m is every candidate name that was ever in any committed version of `plan.json`, plus the working copy and its `dropped` list. Taking a weak candidate out doesn't make the others' test easier. The correction runs over all m candidates, with the untested ones counted as p = 1. A plan whose m goes past `max_candidates` is refused.

## The sealed set

The sealed namespace `sealed:TRN-NNNN` is for seeds that no candidate saw while it was being chosen.

- Only `--promote` opens it, after a dev run of the same plan. A run on that namespace without a logged opening is refused.
- Each opening is added to `lab/tournaments/sealed-log.json` before anything runs: the tournament, the opening's number, the candidate and the sha256 of its spec, the champion's spec, the plan and the date. An opening counts whatever happens to its run.
- A tournament can be opened twice at most, and the third opening is refused. Each opening is tested at alpha / 2.
- The log is only ever added to. Don't edit or remove an entry.

## The cache

A spec runs in three stages. Each stage's output is cached under `TRN-NNNN/.cache/` (git-ignored), keyed by what that stage reads:

| Stage | Reads of the spec | Also keyed by |
|---|---|---|
| `analyse` | `facts`, `detectors` | the namespace, `analysis.py`, `inputs.sha256`, the cli's algorithm id |
| `profile` | `prior` | the analysis's key |
| `rank` | the whole spec | the profile's key |

Specs that keep the same engine facts share one analysis, so a tournament of profile or ranking variants costs one analysis and then seconds per spec. Dev and sealed runs never share a stage, because the namespace is in every key.

## What it doesn't do

- It doesn't write to `lab/leaderboard.json`. A leaderboard record can name a pipeline spec (`spec_id`, `name@` and the first 12 hex characters of the spec file's sha256) when an experiment records one. The arena's own records carry none.
- It doesn't choose what ships, and it has no stopping rule. A candidate in `screened_in` that also holds up on the sealed set is a hypothesis for the next experiment's pre-registration.
