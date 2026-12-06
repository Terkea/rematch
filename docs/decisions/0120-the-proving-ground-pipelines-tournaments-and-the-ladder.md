# 0120. The proving ground: pipelines, tournaments and the benchmark ladder

Date: 2026-12-06. Status: accepted (the owner approved the design on 2026-12-06). The number was reserved for "the architecture tournament" by ADR 0121. Builds on ADRs 0105 (the manifest), 0106 (the science lab), 0109 (the arena), 0111 (prior-rule variants), 0114 (the Lichess cohort), 0118 (the maths is checked) and 0119 (what success means). Amends ADR 0119's North Star in a later PR, as stated below.

## Context

The owner's goal is the engine that helps people improve the fastest, and the means to benchmark different pipelines and algorithms to find it. Three things stood in the way on 2026-12-06:

- **Only one comparison at a time.** The arena (ADR 0109) compares one champion with one challenger, version after version. The only switch at run time is the prior rule (ADR 0111), and it is global to the process. So EXP-0038, EXP-0039 and EXP-0040 had to emulate their candidates by editing the input data: there was no way to ask the real code for "the champion, but with this one stage different".
- **Nothing measures improvement.** Every KPI in ADR 0119 measures detection, mostly on synthetic players. The North Star ("a correct focus") is unmeasured. The trainer's held-back control compares different motif sets, one player at a time. Two observational Lichess studies (EXP-0009, EXP-0029) failed their positive controls.
- **Unmeasured parameters look the same as measured ones.** The analysis node count was measured (EXP-0008); the enrichment probes that decide W2's and W3's events (MultiPV 3 at 300k nodes, the 50k threat probe, the 30-ply cap) never were. Nothing in the repository said which was which.

## Decision

### 1. A pipeline is a spec, and every stage can vary

A `PipelineSpec` names one choice per stage: the estimation prior, the **flagging rule** (today each of the 17 rankable keys is flagged on its own 80% interval; candidates decide across the keys together), the **ranking excess** (today the band's points lost per event; the candidate "gravity" uses the player's own), the focus selection, the trainer's selection and schedule, the detectors, and last the engine facts. The champion is one spec. Specs are threaded explicitly through the code, replacing the global prior switch; `ALGO_VARIANT` stays as a shim so frozen analyses still run. `cli lab … --pipeline spec.json` runs any spec, and each spec gets its own algorithm id from the manifest with the spec embedded (ADR 0105), with no rebuild.

### 2. Tournaments screen; pre-registered experiments decide

A tournament runs many specs against the champion on shared seeds, controls for running many (Holm, or Benjamini-Hochberg), and shows the Pareto front across detection, false weaknesses on clean players (D3), the offline focus proxy (NS-2) and cost. Its plan is frozen before any result, and every candidate ever listed counts towards the correction. Promotion needs a **sealed holdout**: seeds or players no candidate saw while being chosen, opened only to promote, every opening logged, at most twice per tournament. A tournament only screens. A promoted spec still goes through a pre-registered experiment and the arena before it ships (ADRs 0106, 0109).

### 3. The benchmark ladder

| Tier | What it can claim | What it cannot |
|---|---|---|
| T1, synthetic players with planted flaws | Recovery of planted weaknesses, false weaknesses on clean players | That real players' losses look like the model |
| T2, Lichess predictive validity (NS-2) | The focus predicts where the next 40 games' points go, on real games split by time | Any effect of coaching |
| T3, learner simulation | Which teaching policies are dominated under stated assumptions | Any effect size; it only prunes |
| T4, real users | How fast players actually improve: the new North Star | Anything early: it is underpowered for months |

Candidates whose value depends on real per-event costs, such as gravity, are judged on T2, where the costs are real; on T1 the costs are invented and the result would be built in.

### 4. The North Star becomes improvement speed

The owner chose improvement speed over diagnosis accuracy: how fast the points a player loses to their focused weakness fall (a per-player slope, and the time until the rate drops below the peers, with censoring), on real users. NS-2 ("a correct focus" on Lichess players) stays as the offline proxy that ranks candidates before any user sees them. The amendment to ADR 0119 lands with the model that measures it.

### 5. Within-player, opt-in randomisation

With the owner's approval, Rematch may randomise what a consenting adult gets, within that player: which positions are drilled and which are held back (blocked within each motif, which also fixes today's confounded comparison), which of two equally credible weaknesses becomes the focus, and the review schedule. Every player still gets a sound recommendation. Consent, its text version and its withdrawal are stored; withdrawing stops any further use. Results are pooled across players in a hierarchical model with a pre-registered sequential stopping rule and a hard cap on players. Its own ADR records the consent design before any randomisation ships.

### 6. Every engine parameter is measured, fixed, or visible debt

`algorithm/measured.json` gives every numeric engine and enrichment parameter in the manifest's `facts` (version fields are labels and are left out) its value and exactly one status:

- `measured_by`: a decided experiment that measured this value;
- `fixed_by`: an ADR that fixed it for a reason other than accuracy, such as determinism or a model's range;
- `unmeasured`: open debt, with the reason and what would measure it.

`scripts/algorithm/check.mjs` fails a pull request when a numeric fact has no entry, an entry is stale, a value differs from its entry, an entry has no status or two, a `measured_by` names an experiment that isn't decided, or a `fixed_by` names an ADR that doesn't exist. **An unmeasured value cannot change**: to change it, measure it first. The check prints the debt on every run. On 2026-12-06 the debt is the four enrichment parameters: `max_critical_plies` 30, `multipv` 3, `multipv_nodes` 300,000 and `threat_nodes` 50,000. When the spec is embedded in the manifest, its numeric parameters join the registry under the same rules.

### 7. Where it runs

Heavy runs stay on the owner's PC, one at a time and capped with `--memory`: the owner's choice, after two restarts under memory pressure. Plans are costed from measured run times before they start, and a tournament shares one engine analysis across every spec that keeps the same facts, so profile and ranking variants cost seconds.

### 8. The science skills

The vendored K-Dense skills (ADR 0106, `.claude/skills/science/`) carry over: `experimental-design` and `statistical-power` for tournament and T4 design, `pymc` and `statsmodels` for the pooled models, `scikit-learn` for T2's time-split, leakage-free evaluation, `hypothesis-generation` to propose candidate specs, and `scientific-critical-thinking` with `peer-review` for every critic. Holm, Benjamini-Hochberg, the Pareto front and sequential stopping are written in `lab/rematch_lab/stats.py`, since no skill covers them. `scikit-survival`, Arbor, DataLad and SimPy are vendored only when a tier needs them, after a full read, as ADR 0106 requires.

## Order of work

1. The engine-parameter guard (this ADR's section 6) and the spec refactor with no change in behaviour: the replay goldens stay byte-identical.
2. The flagging seam, with the champion unchanged.
3. EXP-0041 (D3 multiplicity), the first experiment run through `--pipeline`: first a bound on whether D3's 0.05 is reachable at all, then family-wise flagging rules against the champion.
4. The tournament harness, then T2 as a standing benchmark, then TRN-0001 (the ranking excess, gravity included, and a grid of flagging rules).
5. Consent and the schema, the fair holdout, then the North Star amendment and the pooled model.

## Consequences

- A new idea becomes a spec file and a tournament entry, not a data trick, and every spec is reproducible by its id.
- The flagging rule becomes family-wise if EXP-0041 says so, which changes what "credible" means; the coach's wording is audited when that seam lands.
- T4 will not answer anything for months with a handful of players. It is built now so the answer starts accumulating.
- Changing an unmeasured probe now costs an experiment. That is the point: W2 and W3 rest on them.
