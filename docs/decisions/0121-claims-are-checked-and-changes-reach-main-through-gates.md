# 0121. Claims are checked and changes reach main through gates

Date: 2026-11-28. Status: accepted (lane `gates`, branch `feat/gates`, the owner-approved plan "gates so today's failures can't happen again", gates G1 to G7). Builds on ADRs 0095, 0105, 0108 and 0118. ADR 0120 is reserved for the architecture tournament.

## Context

On 2026-11-28 an independent recheck of the lab's records found about twenty wrong, overstated or mis-attributed statements that I had written and merged without a check. The maths behind them had been proved and checked (ADR 0118), but nothing checked the sentences about the maths. Three examples: `lab/findings.md` says "EXP-0033 is filed", and no EXP-0033 exists in `lab/experiments` or `.github/settings/roadmap-issues.json`; the same row says a false alarm "blocks a pull request", and `bench` was not a required check; and "about half" was written for 0.59.

The gating map of the same day showed the cause was structural, not one bad afternoon. It counted 71 of 73 commits since the ruleset was created reaching main by the admin bypass, so no required check was ever enforced. `lab.yml`, `sensitive-paths` and `pr-title` ran only on pull requests, so a direct push skipped them. `bench` had never run. Nothing checked that a gate ran, or how often it fails a good change: at its installed baseline, the smoke suite's coverage rule has a false-alarm rate of 0.40 and 0.70 on two test mixes under the dependence model its tolerance was registered with, against the intended 0.20, and its true rate is not pinned down (EXP-0001 `math.md`, Finding 2).

The owner asked for gates so this cannot happen again, kept GitHub's hosted runners, and kept his admin bypass with a post-merge audit, on the standing rule that I never use it.

## Decision

1. **G1, the claims gate** (`scripts/claims/check.mjs`, job `claims` in `.github/workflows/claims.yml`, on every pull request and push to main, no path filter). It covers:
   - `lab/findings.md`;
   - `lab/experiments/*/{summary,plain,decision}.md` and section 11 of each `preregistration.md`;
   - `lab/pending/*.md`, `docs/progress.md` and `algorithm/CHANGELOG.md`;
   - the README between the how-it-works markers;
   - the built landing page and scorecard (`--site site/dist`, a step of the `site` job, sidecars in `site/claims/`).

   Each covered file has a sidecar, `<file>.claims.json`, with the schema `claims-v1`. It is a list of `{quote, value, source, rounding, note?}`, and the source is one of:
   - `json:<path>#<pointer>`;
   - `expr:` arithmetic over `{json:...}` references (parsed, never evaluated as code);
   - `math_check:EXP-NNNN:<check>`, a PASS line in a committed `math_check.out`;
   - `literal:<n>`, only with a `note` naming its evidence as `file:line`, which must show that number. Literals are counted in the summary.

   The gate fails when:
   - a quote is not in the file;
   - a value does not match its source within the rounding (a tolerance, `Ndp`, `Nsf` or `exact`);
   - a value is not a number in its quote;
   - a quote's sentence is about another experiment than its source reads;
   - a number in the covered prose sits in no claimed quote.

   Dates, version ids, EXP, ADR and issue ids, sha prefixes, paths, section numbers, list markers, front matter, code blocks and URLs are not claims.

   Process claims are checked too:
   - "EXP-NNNN … filed" needs a folder or a roadmap entry;
   - "required check" and "blocks a merge" must name a check, and match the ruleset;
   - `#N` must exist, in one GraphQL query per run (`CLAIMS_ONLINE=1` in CI).

   `--prereg EXP-NNNN` checks sections 0 to 10 of a pre-registration against `preregistration.md.freeze.claims.json`, with no baseline, for the freeze step (G10 wires it into `experiments.py check`).

   Rollout: `scripts/claims/claims-baseline.json` lists the files not yet backfilled. Their problems are warnings, and every other covered file fails. A new record therefore needs its sidecar from its first commit, and the backfill removes files from the baseline one record PR at a time.
2. **G2, the recheck stamp.** A branch that changes a covered file commits `recheck/<branch, / as ->.json`. Only the checker writes it (`--recheck <base> --write-stamp`), and only when every claim passes. It holds every new or edited claim, and the sha256 of the covered text of each changed file that has no sidecar yet, under one hash. CI recomputes it on the pull request, so a claim edited after the recheck, or a stamp written by hand, fails. The fresh agent that rechecks the records runs it. I never write the stamp for my own records.
3. **G3, nothing reaches main past the checks.**
   - In `.github/settings/rulesets/main.json`, the admin bypass changes from `always` to `pull_request`, so a push to main is refused for everyone. An admin can still merge a pull request past a red check.
   - `merge-audit` in `ci.yml` (pushes to main only, so not required) fails when a commit of the push is not the merge of a pull request whose head passed every required check, which makes main red and opens the main-red issue (G5).
   - The one exemption is Release Please's own PR. It is opened with `GITHUB_TOKEN`, which starts no workflow, so no check can ever report on it.
4. **G4, gate liveness** (`scripts/ci/gate-liveness.mjs`, job `gate-liveness` in `ci.yml`, required).
   - Each required check is the check name of exactly one job. That is why sweep-weekly's `rust` job is now named `sweep-rust`.
   - That job's workflow triggers on every pull request: no `paths`, `paths-ignore` or `branches-ignore`, and `types`, if listed, include opened, synchronize and reopened.
   - No workflow runs only on pull requests unless all its checks are required.
   - `bench`, `lab` and `lean` now trigger on every pull request and push to main. Their first step, `scripts/ci/paths-changed.mjs`, skips every later step when none of their paths changed, so they always report and can be required. On a push, `lab` runs the experiments check and no arena.
   - Weekly (`gate-liveness.yml`, `--online`): the head commit of every pull request merged in the last 7 days passed every required check, and `bench.yml`, `lab.yml` and `lean.yml` each had a successful scheduled run in the last 8 days. A workflow that has never had a scheduled run only warns.
5. **G5, main red is noticed.** `main-red.yml` (`workflow_run` on main for CI, Claims, Lab, Benchmark, Lean, Gate liveness, Settings drift and, since ADR 0119 Amendment 2, Release; scheduled runs included) opens or updates the issue labelled `main-red` on a failure, and closes it when the latest main run of each is green. While it is open, `gate-liveness` fails every pull request that is not labelled `fix-main`.
   - It is the only workflow with `workflow_run`, and `scripts/github/test-settings.mjs` holds it to that: main only, no pull_request runs, the default branch's code, and `issues: write` as its only write.
   - Every other workflow this ADR adds or changes is read-only.
6. **G6, every required check states its error rate.** `docs/ci/gates.json` (`gates-v1`) marks each required check, or each of its parts, as one of:
   - `exact`, a deterministic pass/fail;
   - `proven`, with the `math.md` result that proves its false-alarm rate;
   - `waived`, until an experiment decides (and optionally a date).

   A missing entry, an `unproven` part, a missing proof or an expired waiver fails `gate-liveness`. A waiver expires by itself once its experiment has a `decision.md`. Today:
   - `bench`'s recall at 2 is proven by EXP-0001 `math.md` Result 12;
   - its coverage is waived until EXP-0033 decides;
   - `top1_precision`, `plan_hit_rate` and `top2_agreement`, which `bench/baseline.json` itself calls "not derived", and the arena's verdicts in `lab`, are waived until EXP-0034 decides;
     - 2026-12-01: EXP-0034 decided ship for the three bench parts, which are now `proven` (see "Three bench parts are proven" below). The arena is no longer listed as waived: it is `blocking` until EXP-0037 measures it (see "An unproven gate may block" below);
   - everything else is exact.
7. **G7, no re-run until green.** `docs/ci/flaky.json` (`flaky-v1`) lists each known flaky test with its job, the issue tracking its fix and an expiry. Every required job but `pr-title` and `sensitive-paths` starts with the re-run guard (`scripts/ci/flaky.mjs --rerun-guard`). A second attempt fails unless the pull request has the label `flake-rerun` and a body line `flake-rerun: <id>` naming a quarantined test of that job. A re-run of a push or a schedule always fails: push a fix instead. `pr-title` reads only the event, and `sensitive-paths`' designed re-run is a new `labeled` run.
8. **How changes reach main.** I push a branch, open a pull request and enable auto-merge (squash). It merges when every required check is green. No direct pushes, no `--admin`. One record PR at a time.

Each gate has a fixture that must fail (`node scripts/claims/test-check.mjs`, `node scripts/ci/test-ci.mjs`), and both run in CI.

## Consequences

- **The ruleset is applied** with `scripts/github/apply-settings.sh`, which also creates the three new labels, and "Allow auto-merge" is on (applied 2026-11-29; `.github/settings/repo.json` records it, so the drift check stays quiet).
- **Release Please PRs are not covered.** No check reports on them, so after the ruleset change they merge only through the admin bypass. The merge audit exempts exactly that bot and branch. Running Release Please with an app token would give its PRs checks; that is the owner's call.
- **The weekly online liveness check can fail at first.** Pull requests merged before the new required checks existed did not run them, and the scheduled bench, lab and lean runs only warn until their first run. It did, on 2026-11-30: #85, #141 and #142 had merged before the ruleset gained `lab`, `bench`, `lean`, `claims` and `gate-liveness`, so main was red and every pull request blocked. Each check's `docs/ci/gates.json` entry now carries `required_since` (here 2026-11-29T00:52:44Z, the ruleset's commit in #140), and the online check holds only pull requests merged after it.
- **A quarantined test gets no automatic retry yet.** G7 stops re-runs; the per-test retry (a Playwright tag, a nextest override) is not built, and CI's Rust gate is `cargo test`, not nextest.
- **Every covered file starts in the claims baseline.** The gate bites on new files and on backfilled ones, and only warns on the rest until the coordinator's backfill.
- **The lab's own checks are later lanes:** G8 to G11 (mutants, simulation equivalence, the freeze-time claims run, feasibility). G8 to G11 are below.

## G8, a maths check must be able to fail (2026-11-29, lane `mutants`)

The maths rule (ADR 0118) needs every `math_check.py` to exit 0, and nothing showed that one could exit 1. A check that is always true, or that recomputes a number with the same mistake as the text, would pass for ever. So each check is now mutation-tested: I break a formula on purpose and the checks that back it must go red.

- **The sidecar.** Next to each `math_check.py` (the ten experiments', `algorithm/math_check.py` and the template's) sits `math_check.mutants.json`, schema `math-mutants-v1`. Each mutant has an `id`, a one-sentence `why`, a `find` that occurs exactly once in the script, its `replace`, and `must_fail`, the checks it must turn red. A check is named by its `PASS  <name>` line (`ok   <name>` in the algorithm's script) in the unmutated output.
- **What a mutant breaks.** A formula or constant that a decision or a quoted number rests on: a quantile taken one-sided, a degree of freedom out by one, a dropped factor, the wrong tail, Holm turned into unadjusted p-values, a flipped sign. Never a check's own tolerance, and never the expected literal of a comparison.
- **The runner** (`lab/rematch_lab/mutants.py`). It writes the mutated script to a git-ignored `.math_check.mutant-*.py` in the same folder, so the script still finds its files, and runs it as the maths rule does, with the same timeout. The file is deleted afterwards, also on a timeout. A mutant is killed when the script exits non-zero and every check it names prints `FAIL`. A crash with no `FAIL` line does not count. A survivor, a `find` that matches 0 or 2+ times, an unknown check name, a mutant that times out, or a sidecar with fewer than three mutants is a `[math]` problem, and `REMATCH_MATH_RULE` decides as before whether it fails or warns. `python -m rematch_lab.mutants <folder>` runs one folder by hand.
- **Where it runs.** `experiments check` runs the mutants after the unmutated script passes. With no ids it also checks `algorithm/math_check.py`, which until now ran nowhere in CI. In `lab.yml`, a pull request or a push passes `--mutants-base`, so only folders with a changed file run their mutants, and all of them run when the runner changes. The Monday run and a manual run take all of them. I scope by the whole folder rather than the four files named in the plan, because a script can read any file next to it.
- **Today.** 78 mutants, 6 to 9 per script, all killed. On the maintainer's machine, with four mutants at a time, the unmutated scripts take 104 s together and their mutants 246 s, so a Monday run adds about four minutes. A pull request that touches one experiment adds that experiment's mutants, 8 to 43 s.
- **What it found.** Three mistakes I wanted to test pass their nearest check, because the effect sits inside the check's simulation tolerance. They are kept out of the sidecars and written down here: dropping the finite-population correction in EXP-0007's `ratio_from_counts` (S Result 4, the band is ±10% and the ratio moves from 0.967 to 0.997); dropping `(1 - 100 / n_conc)` in EXP-0008's S Result 11 (about 1%, under its 5% tolerance); and a one-step lag error in EXP-0030's `diff_var` (the S1 lines, about 3.6% against 4 SE). The last is still caught by S2 Result 11 and by the calibration check. A mistake of that size in those formulas would pass today; tightening those simulations is follow-up work, not part of G8.
- **Fixed (2026-11-30, #164).** The fix was an exact check for each formula, not a tighter simulation. EXP-0007's S Result 2 now checks that the variance estimator is unbiased for Var(X-hat). EXP-0008's S Result 11 checks the variance against the hypergeometric one to 1e-9. EXP-0030's S1 checks (E5) against the quadratic form c' Sigma c to 1e-9. Each mistake above is now a mutant in its sidecar, and each is killed. There are 88 mutants in all.

## G9, the power simulation decides the way the analysis does (2026-11-29, lane `g9`)

Twice an experiment's power simulation decided with its own copy of section 9's rule, and the copy disagreed with the rule the registered run calls. EXP-0019's `_decide_np` is one such copy, and its `simulate` gives a second session where `follow_up` does not (its section 11, 2026-11-28). So the rule is now defined once.

- **The AST rule** (`lab/rematch_lab/gates.py`, run by `experiments check`). The rule is `analysis.py`'s module-level `decide`, else its first `decide_*`, else the first function that holds a "decision" key. In `analysis.py`, `power.py`, `arena.py` and `dev/*.py`, a `[sim]` problem is any other function named `decide`, `decide_*` or `_decide*`, or one that re-implements the rule. The heuristic for that is deliberately plain: take the upper-case constants of `analysis.py` that are compared in the rule, in its callers and in what they reach in `analysis.py`; a function outside that set that compares against two of them or more is a copy. It reads code and runs nothing. It catches a power script that redefines `BOUND` and `HIDE`, and it misses a copy written with literal numbers. I accept that miss for now.
- **The equivalence check**, where a simulation cannot call the rule (a vectorised one, say). The optional contract is `rule_equivalence.py` next to `analysis.py`: `RULE`, `SEEDS` (each must be in backticks in section 6 or 7), `cases(analysis, seed)` yielding the synthetic data and the simulation's own decision on it, and an optional `outcome`. The check imports `analysis.py` in a child process in the experiment folder, calls the rule on every case and fails on any difference. No generic hook was possible: every power script is shaped differently, and most of them are frozen.
- **Where it fits.** EXP-0019 takes the contract: 1,920 sessions drawn from `power/simulation` the way the simulation draws them, at both looks, all with `_decide_np` equal to `decide_tag`. A copy with the floor lowered by 0.02 differs on 117 of them, so the check can fail. EXP-0008's simulation already calls `decide`. The others cannot take it without changing frozen code: EXP-0007 and EXP-0009 decide inline in `cmd_power` in a hashed `analysis.py`, EXP-0006, EXP-0015 and EXP-0030 in a `power.py` written before the run, and EXP-0001, EXP-0002 and EXP-0005 have no named rule to compare with.
- **Today.** Seven functions are flagged: `power.py:main` of EXP-0006, EXP-0015 and EXP-0030, `analysis.py:cmd_power` of EXP-0007 and EXP-0009, and EXP-0019's `_decide_np` and `simulate`. All seven are in `lab/gates-baseline.json` with their reason, and warn. EXP-0019 is not decided, but its `analysis.py` has been frozen since the maths audit, so I did not edit it or sections 0 to 10: section 11 has a note dated 2026-11-29, and its baseline entry points to it. A test holds the baseline to exactly what the rule finds, so a fixed copy has to leave the list.

## G10, no loose numbers at the freeze (2026-11-29, lane `g9`)

G1's `--prereg EXP-NNNN` checks sections 0 to 10 against `preregistration.md.freeze.claims.json`, but nothing called it. Nothing on GitHub stops a freeze tag being pushed without the check. Since Amendment 1 a tag ruleset stops one being moved or deleted once it is pushed.

- **The rule.** For each `exp-nnnn-freeze` tag, `gates.py` writes the tagged commit's pre-registration, its freeze sidecar, the files the sidecar's sources read, and the ruleset, catalogue and workflows to a temporary folder, and runs this checkout's `check.mjs --prereg` on it. A failure is a `[freeze]` problem. What counts is the text at the tag, not a later fix.
- **Where it runs.** In `experiments check` with no ids, and as a step of the `claims` job, which runs on every pull request and push with no path filter. A tag changes no path, so the lab job alone would only see it on the next lab change. `gates.py` imports nothing from the lab package, so the runner's own `python3` runs it with no image.
- **Today.** Both tags fail, because neither commit has a freeze sidecar: `exp-0029-freeze` and `exp-0030-freeze`. Both predate the rule and are in the baseline, so they warn. A new freeze fails.

## G11, no infeasible follow-ups (2026-11-29, lane `g9`)

A decision could name a new experiment that its own maths shows cannot be run or powered. This is the `[math]` rule's family.

- **The rule.** A `## Next` item of `decision.md` that names a new experiment, an EXP-NNNN with no folder in `lab/experiments` or the words "follow-up experiment", cites the parent's feasibility result as `math.md#Result N`, and `math.md` states that result (`**Result N`). Otherwise it is a `[math]` problem, under `REMATCH_MATH_RULE`.
- **Today.** 13 items across EXP-0005, EXP-0006, EXP-0007, EXP-0008, EXP-0009 and EXP-0030 name an experiment with no folder and cite no result. All are in the baseline and warn. EXP-0029 is among them: it is frozen by its tag but has no folder on this branch.

## G16, a live experiment fits the arena's budget (2026-12-01, lane `g16`)

The arena caps the CPU-hours one run may plan (`MAX_CPU_HOURS` in `lab/rematch_lab/arena.py`: 1 per pull request, 4 a week, 8 a release) and refuses a plan past it, but only when it runs. EXP-0029 found by hand that going live would have taken the release arena to 8.47 of 8, which would have stopped every release.

- **The rule** (`arena.budget_problems`, run by `experiments check` with no ids). For each scope it sums `run_cpu_hours` of the decided `live: true` summaries that the scope re-runs (its own and every cheaper scope's). A total over the cap is a `[budget]` problem naming the scope, the total and each experiment's share. The summary that goes live fails, not the next arena run.
- **Today.** The live experiments re-run 0.47 CPU-hours a pull request (EXP-0002 and EXP-0015), the same 0.47 a week (no live experiment is weekly), and 5.02 a release, all inside their budgets. The release scope has 2.98 CPU-hours of room.

## G13 to G15, the metric registry (2026-12-01, lane `g15`)

The metrics a gate, the arena or the scorecard reads were defined in four places (ADR 0119's tree, `algorithm/MATH.md` K1 to K5, `docs/benchmark.md` and the bench's `GATED`), and nothing tied them together. ADR 0119 says the trajectory's false alarm and detection are "always reported" together, but nothing checked it. And a target shown to players had no test of its promise until the focus target broke it (`algorithm/MATH.md`, Findings 2).

- **G15, the registry** (`docs/ci/metrics.json`, schema `metrics-v1`). One entry per metric: its `definition` as `<file>#<text in it>`, its `direction`, its `sources` (`bench:<name>`, `leaderboard:EXP-NNNN:<name>`, a `*` suffix for a family), and optionally a `pair` and a `user_facing_target`. `scripts/ci/metrics.mjs` fails when a name in `GATED` has no `bench:` source, when a definition's text is not in its file, or when a pair does not name its partner back.
- **G13, a pair is reported together.** For a pair with leaderboard sources, an experiment whose specs name one half must name the other, and so must each of its records. Today the pair is D4: EXP-0015 and EXP-0030 report both halves.
- **G14, a target shown to players has a property test.** A `user_facing_target` names a seeded `*.property.test.ts` that must exist. Today that is the focus target (`apps/web/test/focus/target.property.test.ts`, `algo-7.0.0`).
- **Where it runs.** `scripts/ci/test-ci.mjs` runs the checker on fixtures and on the repository, in the `gate-liveness` job.

## G12, the README moves with the algorithm (2026-12-01, lane `g12`)

`scripts/algorithm/check.mjs` held a version bump to its manifest, CHANGELOG and MATH.md, but not to the README's "How it works", which is also the site's page (`site/scripts/sync-content.mjs`). A changed constant could leave the README describing the old rule.

- **The map** (`algorithm/touch-map.json`, schema `touch-map-v1`). Each manifest field (`<layer>.<field>`) names the README sections that describe it, by their heading or `<summary>` text. A `source_digest` maps to nothing, since it moves only with a patch, which changes no output.
- **The rule.** When a pull request changes a mapped field, one of its sections must change too. Otherwise the version's CHANGELOG entry needs a line `- Prose: unchanged, because <reason>`. A manifest field missing from the map fails, and so does a section the README no longer has.
- **Where it runs.** `check.mjs` on every pull request (`ci.yml`), and its tests in `scripts/algorithm/test-check.mjs`.

## G17, an analysis declares its peak memory (2026-12-01, lane `g17`)

EXP-0029's run was killed by the kernel at 11.2 GB on a 16 GB host, and nobody logged the number: it came from Docker's live reading. No run recorded its memory, and CI set no limit, so a runaway analysis could take a hosted runner down instead of failing the job.

- **The measurement.** `experiments.run_measured` runs `analysis.py` as before, and the analysis's own process writes its VmHWM at exit (`lab/sitecustomize.py`, only when `REMATCH_PEAK_FILE` is set). A child's `ru_maxrss` does not work: Linux carries the parent's high-water mark across fork and exec, which made a 64 MB script read as 627 MB in CI. `experiments check` prints it for every rerun.
- **The rule.** A live experiment's `summary.md` declares `run_peak_mem_mb`. A rerun that peaks above 1.1 times the declared figure is a problem. The seven live experiments decided before G17 have no figure; they are under `peak_memory` in `lab/gates-baseline.json` and warn, and a test holds that list to exactly the live experiments without one.
- **The cap.** In `lab.yml`, the experiments check and the arena run with `docker run --memory=12g`, under a hosted runner's 16 GB.

## G18, the lab's tests run in parallel (2026-12-01, lane `g18`)

The lab's pytest took 5 minutes 7 seconds of an 18-minute lab job (run 46334865300). The old plan was a fast/slow split, but that skips the slow tests on every pull request. They run in parallel instead, so no pull request skips one.

- **The change.** `pytest-xdist==3.8.0` (and `execnet==2.1.2`) is in the lab's dev group, inside the lock's `exclude-newer` cut-off and passing `scripts/check-pypi-age.mjs`. `lab/pyproject.toml`'s `addopts` is `-q -n auto`, one worker a CPU, locally and in CI.
- **Measured.** On the maintainer's 24-CPU machine the whole suite took 214 s serially and 102 s with `-n auto`, with the same results. Every test already works in its own `tmp_path` and git repository, so none needed to be grouped.

## G1 on the built pages: generated numbers are checked at their source (2026-12-01, lane `sitegen`)

The site check reads only a page's one `<main>`, so the docs sidebar and the footer are left out, and a page with no `<main>`, or more than one, fails. An element marked `data-claims="generated:<source>"` is dropped with everything inside it: its numbers are rendered from checked data (`lab/leaderboard.json`, `docs/progress.md`, the README) or are counts the generator computes, and the generator's own tests pin the rendering, so a hand-written sidecar there would break on every arena run. Every marker, nested ones too, must be closed and name a file in the repository by a plain path, or the check fails, so a marker can't be a free pass. Hand-written copy is never marked, including the roadmap's milestone and epic text from `.github/settings`, which is not a covered file: its numbers, like every other written number, are claimed in `site/claims/`. A branch that adds or edits a claim in `site/claims/` needs a recheck stamp, as a covered file's claims do.

## What G9 to G11 cost

On the maintainer's machine, G9 and G11 over all ten experiments take 2.7 s in the lab image, 2.3 s of which is EXP-0019's equivalence check. G10 takes about 1 s for the two tags. Next to the maths rule's minutes, that is noise.

## The smoke coverage part leaves `bench` (2026-12-01, EXP-0033)

G6 waived `bench`'s coverage until EXP-0033 decided. It decided drop (`lab/experiments/EXP-0033/decision.md`): under its registered churn model, no tolerance tighter than the scorecard's band [0.65, 0.95] holds a 20% false-alarm rate at the installed baseline (48 of 60). So, in the pull request that records the decision:

- `coverage` leaves `bench::results::GATED` and `named_regressions`, with a test that no move of coverage, nor its loss, is a regression, and `--waive coverage` is now refused as not gated;
- the `coverage` part leaves `bench` in `docs/ci/gates.json`, waiver and all, so `gate-liveness` has no expired waiver to fail on and the old 0.05 rule, whose false-alarm rate at this baseline EXP-0001's maths put at 0.19 to 0.70, never becomes blocking;
- `bench/baseline.json` keeps EXP-0001's 0.05 in `tolerance`, unread, and says so in `tolerance_source`.

Consequence: nothing in CI fails a pull request on smoke coverage. The scorecard reports it and its band, and the band stays report-only. ADR 0119's replacement, coverage gated by EXP-0002 in the arena, is not a gate while the arena's verdicts are waived in `lab`, and no date is set.

## Three bench parts are proven (2026-12-01, EXP-0034)

G6 waived `bench`'s `top1_precision`, `plan_hit_rate` and `top2_agreement` until EXP-0034 decided. It decided ship for all three (`lab/experiments/EXP-0034/decision.md`): under its registered churn model, each installed tolerance already held a 20% false-alarm rate, so the rule installs the smallest tolerance that does. In the pull request that records the decision:

- `bench/baseline.json` holds `top1_precision` 0.126, `plan_hit_rate` 0.233 and `top2_agreement` 0.057, with a test that each fails exactly the falls the decision proved;
- each part is `proven` in `docs/ci/gates.json` with `lab/experiments/EXP-0034/math.md#Result 6` and its rate (0.198, 0.044 and 0.194), and its text says the rate holds under the registered churn model only;
- the arena part of `lab` is no longer listed as waived (below).

Consequence: `bench` fails more neutral pipeline changes than before. The bound on these three parts tripping goes from 0.216 to 0.436, and with `recall_at_2`'s 0.116 the bound on `bench` is above one half. Each such failure costs a re-baseline.

## An unproven gate may block (2026-12-01, the owner's choice)

G6 listed the arena's verdicts in `lab` as waived until EXP-0034, then EXP-0037. A waiver means a gate only warns, as `bench.yml` does with `--waive`. But `lab.yml` never applied the arena's waiver: `rematch_lab.arena` exits 1 on a worse verdict, and the job fails. So the record said "warns" while the gate blocked. The owner chose to keep the arena blocking and to make the record say so, not to loosen the gate.

- G6 gains a fourth kind, `blocking`: an unproven gate the maintainer keeps blocking on purpose. Its entry says why and names, in `measured_by`, the experiment that will measure its false-alarm rate. `gate-liveness` fails a `blocking` entry with no experiment or no reason, and fails it once that experiment has a `decision.md`, so it must then be proven, waived or dropped. While the experiment is open, it warns, so it is not forgotten. `--waived` never lists it.
- The arena part of `lab` is `blocking`, measured by EXP-0037. Nothing in CI changes: a worse verdict fails `lab` as before.
- The rule stands that an `unproven` entry fails. An unproven gate may block only when the maintainer says so, and the record must say that it blocks.

## Amendment 1, freeze tags are create-only (2026-12-06, the owner's approval)

A freeze tag (`exp-nnnn-freeze`, `trn-nnnn-freeze`) says a pre-registration was fixed before any result existed. Until now that rested on trust: the repository had no tag ruleset, so a tag could be force-moved on origin, or deleted and pushed again, after the results were seen, and G10 would then check the new commit as if it were the frozen one. The owner approved closing this on 2026-12-06.

- **The ruleset** (`.github/settings/rulesets/freeze-tags.json`, named `freeze tags`, target `tag`, active). It matches `refs/tags/exp-*-freeze` and `refs/tags/trn-*-freeze` and has two rules, `update` and `deletion`. Creation is not a rule, so pushing a new freeze tag works as before.
- **No bypass.** The main ruleset lets the admin bypass by pull request only. GitHub takes the `pull_request` bypass mode on branch rulesets only, and `always` would let the admin, who pushes every freeze tag, move one, which is the thing to stop. So the list is empty. A tag pushed in error stays, and the fix is a new pre-registration with a new tag. Moving one would mean switching the ruleset off in the repository settings, which GitHub records.
- **Settings as code.** `settings-lib.mjs` loads every `rulesets/*.json` (main first) and validates a tag ruleset strictly: `refs/tags/` patterns only, the tag rules only (`creation`, `update`, `deletion`, `required_signatures`), and no `pull_request` bypass. `apply-settings.sh` creates or updates each ruleset in place by name, and the drift check compares each one. The coordinator applies it after this merges.
