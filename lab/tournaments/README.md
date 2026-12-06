# Tournaments

A tournament runs many pipeline specs against the champion on the same seeds and says which ones are worth a proper experiment (ADR 0120, section 2). It screens. It never decides what ships: a candidate that comes through still needs a pre-registered experiment and the arena (ADRs 0106, 0109).

The harness is `rematch_lab/tournament.py`; its statistics (Holm, Benjamini-Hochberg, the paired bootstrap, the Pareto front) are in `rematch_lab/stats.py`.

## A tournament's folder

`TRN-NNNN/` holds:

- `plan.json`: the champion's spec and each candidate's (paths from the repository root, usually `algorithm/pipelines/`), the KPIs with their senses (`min` or `max`), the primary KPI, the dev namespace and the sealed one (`sealed:TRN-NNNN`), `alpha` and the `correction` (`holm` or `bh`), the `budget` in CPU-hours, the measured `cost` of one analysis and of one spec, `max_mem_mb`, the bootstrap's resamples, `max_candidates`, and `inputs`: every data file the benchmark reads, from the repository root. Candidates taken out go in `dropped`.
- `analysis.py`: the benchmark. It defines `analyse`, `profile`, `rank` and `score`, and hands them to `tournament.evaluate_main`. `score` returns one value per unit (a player, say) for each KPI, so every spec is compared with the champion unit by unit.
- `results-dev.json` and `results-sealed.json`, which only the harness writes.

**KPIs the harness computes.** A plan may name a KPI from `tournament.KPI_HOOKS` and leave it out of `score`; the harness then computes it from the analysis and the ranking, on the score's units, and refuses it with a sense other than its own. Today: `ns2` and `ns2_coverage` (sense `max`), T2's NS-2 on real Lichess games, whose analysis returns `ns2-facts-v1` (`lab/benchmarks/ns2/DESIGN.md`, `rematch_lab/ns2.py`).

`lab/tests/fixtures/TRN-TEST/` is a toy with three specs on the lab's profile fixture.

## Running one

```sh
python -m rematch_lab.tournament TRN-0001 --dry-run              # m, the freeze, the cost
python -m rematch_lab.tournament TRN-0001                        # the dev run
python -m rematch_lab.tournament TRN-0001 --promote holm-0.1     # open the sealed set
```

Run it in the lab image, one run at a time, with the container capped at the plan's `max_mem_mb` (`docker run --memory=2g ...`). The harness refuses to run in a container with no cap or a larger one.

1. **Write the plan and the benchmark, then freeze them.** Commit `plan.json`, `analysis.py`, the spec files and the inputs, and tag that commit `trn-nnnn-freeze`. Nothing runs, through the harness or by running `analysis.py` by hand, until the tag is on a commit with no results and no commit that added results on any branch comes before it. Nothing runs once the plan, the benchmark, a spec file or an input differs from the tag. Push the tag: origin is the record. A run (and `analysis.py` by hand) is refused unless the tag is on origin at the same commit as here, and refused when origin can't be reached. Every result records the tag's commit (`freeze_commit`), so moving the tag after seeing results is refused, and the `freezes` gate in CI (`gates.py`) checks every tournament with committed results: the recorded commit is the tag's, and no commit that added results comes before the tag. A changed plan is a new tournament.
2. **The cost comes first.** The plan is costed from its measured `cost`: one `analyse_cpu_hours` for each analysis not already cached, plus one `spec_cpu_hours` for each spec. It's refused before anything runs when that goes past `budget.cpu_hours`.
3. **The dev run is logged on origin first.** Its first run under a freeze, a library and a cli build adds an entry to `TRN-NNNN/dev-log.json` (the freeze commit, the library's sha256, the build), commits that file alone and stops: push it and run again. Every entry of the dev log in all history must name the same freeze commit, the tag's now; the harness and the `freezes` gate refuse otherwise, so a tag moved and force-pushed after a dev run contradicts its own pushed record. The build is read from the cli (`cli algo show --json`), never from a flag.
4. **The dev run** runs the champion and every candidate on the dev namespace, each spec in its own process, so its peak memory is measured. `results-dev.json` has each spec's KPI means, each candidate against the champion on the primary (the effect, a paired bootstrap p-value, and the verdict after the correction), the Pareto front across every KPI, and `screened_in`: the candidates that are clearly better on the primary after the correction.

## What counts towards the correction

m is every candidate name that was ever in any committed version of `plan.json`, on any branch and followed through renames of the folder, plus the working copy and its `dropped` list. A dev or sealed namespace that another tournament's plan has used, now or in the history, is refused, so a fresh folder can't restart m on the same seeds. Taking a weak candidate out doesn't make the others' test easier. The correction runs over all m candidates, with the untested ones counted as p = 1. A plan whose m goes past `max_candidates` is refused.

## The sealed set

The sealed namespace `sealed:TRN-NNNN` is for seeds that no candidate saw while it was being chosen.

- Origin is the record of every opening. `--promote` fetches origin, logs the opening in `sealed-log.json` and commits that file alone, then stops: push the commit and run `--promote` again. It runs only once the opening is on origin, and is refused when origin can't be reached. A second worktree or a fresh clone sees every pushed opening. An opening logged but not yet run (no `results-sealed.json` here or in any commit has it) is run, not opened again.
- Only `--promote` opens it, after a dev run of the same plan. Each of its two runs (the champion and the candidate) gets a one-time token bound to the tournament, the opening, the namespace and the spec, and spends it before it runs. A run on that namespace without one is refused.
- One promote at a time: it holds `sealed-log.json.lock`, created exclusively, from counting the openings to writing the results.
- Each opening is added to `lab/tournaments/sealed-log.json` before anything runs: the tournament, the opening's number, the candidate and the sha256 of its spec, the champion's spec, the plan, the freeze commit and the date. An opening counts whatever happens to its run.
- A tournament can be opened twice at most, and the third opening is refused. Openings are counted from the log, every version of it in the git history on any branch, and every `results-sealed.json`, so deleting or reverting the log gives nothing back. Each opening is tested at alpha / 2.
- The log is only ever added to. Don't edit or remove an entry. The `freezes` gate in CI fails when any tournament has more than two openings across every version of the log and every `results-sealed.json`.
- An opening logs the lab library's sha256 and the cli build; its runs are refused with any other.

## What the seal does and doesn't guarantee

The seal binds honest operators. The guards and the CI gates make a breach visible; they don't make it impossible.

- The sealed seeds are deterministic (`seed("sealed:TRN-NNNN", name)`), so anyone who reads the code can draw them, and the sealed analysis is cached on the machine that ran it (`.cache/`).
- Deleting an uncommitted `results-sealed.json` lets a logged opening run again. The rerun is the same opening with the same frozen code, library and build, so it reproduces the same results; it can't open a new one.
- A token is a file in `TRN-NNNN/.openings/`. Someone who writes one by hand for an opening already logged can rerun that opening's spec. The library and build check means the rerun uses the same code and gives the same results, so it can't change what was screened; it can still read the sealed set again before a later decision.
- Code outside the freeze and the library (the cli binary, whose build is read from itself, and the Python packages in the image) is trusted as the lab image pins it.

## The cache

A spec runs in three stages. Each stage's output is cached under `TRN-NNNN/.cache/` (git-ignored), keyed by what that stage reads:

| Stage | Reads of the spec | Also keyed by |
|---|---|---|
| `analyse` | every field but `name`, `prior`, `flag` and `excess` (none today) | the namespace, `analysis.py`, `inputs.sha256`, the plan's `inputs`, the lab's library (`rematch_lab/*.py`), the cli's algorithm id |
| `profile` | adds `prior`, `flag` and `excess` | the analysis's key |
| `rank` | the whole spec | the profile's key |

`PipelineSpec` has only `name`, `prior`, `flag` and `excess` today, and the estimates read all three rules (the flagging rule through `flag_family`). So every spec today shares one analysis and runs its own profile and rank, which cost seconds. A field the spec gains later is keyed at the analysis until the harness lists it as read later, so a new stage is never wrongly shared. The analysis stage only sees that part of the spec (`ctx.spec`), so it runs the champion's analysis and can't depend on the rest. A cached profile keeps the algorithm id of the spec that computed it; the rank stamps each spec's own. Dev and sealed runs never share a stage, because the namespace is in every key.

## What it doesn't do

- It doesn't write to `lab/leaderboard.json`. A leaderboard record can name a pipeline spec (`spec_id`, `name@` and the first 12 hex characters of the spec file's sha256) when an experiment records one. The arena's own records carry none.
- It doesn't choose what ships, and it has no stopping rule. A candidate in `screened_in` that also holds up on the sealed set is a hypothesis for the next experiment's pre-registration.
