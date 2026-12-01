# EXP-0034: review

## Part one: the pre-registration, before the run

A fresh critic (an agent with no part in the design) read `preregistration.md`, `analysis.py`, `math.md`, `math_check.py`, `math_check.out` and its mutants as committed in `31a3a30a` and `ac4d1c6c`. It also read step 3 of `lab/experiments/README.md`, `docs/experiments/TEMPLATE.md`, the gate as CI runs it (`backend/crates/bench/src/results.rs`: `score`, `named_regressions`, `GATED`), `bench/baseline.json`, `docs/ci/gates.json`, ADR 0121 (G6), `scripts/ci/gate-liveness.mjs`, `.github/workflows/bench.yml` and `lab.yml`, `lab/rematch_lab/arena.py`, and EXP-0033's registration and review on `origin/exp/0033-coverage-tolerance`. This was on 2026-12-01, before any run of `analysis.py` was committed.

What it checked and found right:

- **The rules against the code, not the prose.** `named_regressions` fails a part when `is < was - tol - 1e-9`, which is (M1). In `score`:
  - `plan_hit_rate` is a share over the flawed cases of `plan_hit == Some(true)`, a two-state count over 15;
  - `top1_precision` is `right_top1 / with_top1`: flawed players with `target_rank == Some(1)` over every case whose `top(3)` is non-empty, `None` when that is 0, and then not compared. That is the three states A, B, C, with the clean control in C at the baseline (`clean_top1_false_alarms` 0, so $14 = 9 + 5$ flawed players rank something). It is a ratio of counts of a categorical per-player state, not a rank-based statistic: a player's rank of the target enters only as "first or not". So a redraw over three categories fits it.
  - `top2_agreement` is the mean of per-player `jaccard(top(2), perturbed.top(2))`. Its per-player support is $\{0, \tfrac13, \tfrac12, 1\}$ (sets of size at most 2, and `jaccard` of two empty sets is 1).

  The baseline's states are the only ones that fit the literals: 0.6 = 9/15, 0.642857… = 9/14, and 0.927083… = 89/96 = (14 + ½ + ⅓)/16. So each part's null law is the law of the statistic CI computes, under the model.
- **The proofs.** Results 1 to 8, line by line.
  - Result 1's gap bound ($1/210$ for prec, against a rounding error of at most $0.0005$) holds, and `math_check.py` reports a smallest gap of $0.0048$.
  - Result 3's second-moment difference, $h^2 + (S-h)^2 - (S-2h)^2 = 2h(S-h)$, is right.
  - Result 7 is right for all three parts: $9 - x \ge 4$; $9/14 - 0.2 = 31/70$, with $3/7$ the largest precision of at most 15 players below it; numerator $\le 64$ of 96, attained by $(8, 0, 8)$.
- **An independent re-derivation**, written without `analysis.py`: its own enumeration of splits, its own unit laws, an exact `Fraction` convolution. It finds the same split counts (plan 1 + 6, prec 1 + 11, agree 1 + 4, total 67 = the budget) and the numbers in the table below.
- **`math_check.py`** in the lab image (`rematch-lab:main`): all 16 checks PASS, and its output is byte-identical to the committed `math_check.out`. The simulation's largest gap is 3.34 SE against a bound of 4.5, over many cells. **Mutants** (`python -m rematch_lab.mutants experiments/EXP-0034`): 6 mutants, 0 problems.
- **Section 10's hash** matches `analysis.py` (`cd287888…84a05`), unchanged between the two commits.
- **The disclosure, against the commits.** No `results.json` or `figures/` is in either commit or in any history of `lab/experiments/EXP-0034` (`git log --all`). `math_check.out` prints no rate: its only numbers are split counts, the budget, the smallest gap and the simulation's SE. The freeze claims sidecar quotes no rate (its only percentage is the registered 20%). Neither commit message gives a number. That the scratch runs printed only exit code, budget and keys cannot be checked from git, but nothing committed contradicts it.

### What the computation gives (the critic's, at churn 0.10)

The critic computed the answer, as EXP-0033's critic did, so that the choices below can be judged against it. These numbers are the critic's, not `results.json`'s. Rates are the registered worst: the larger of the player and flaw units, at the worst split.

| Part | $t^\text{inst}$ | Worst rate at $t^\text{inst}$ | $t^\*$ | Worst rate at the lattice step below $t^\*$ | $\tau(t^\*)$, against the installed | Outcome |
|---|---|---|---|---|---|---|
| `plan_hit_rate` | 4/15 | 0.044 | 4/15 | 0.203 | 0.233 (0.2), the same pass set | ship |
| `top1_precision` | 3/14 | 0.166 | 1/7 | 0.231 | 0.126 (0.2) | ship |
| `top2_agreement` | 25/96 | 0.006 | 1/16 | 0.315 | 0.057 (0.25) | ship |

At every threshold the flaw unit gives the worst rate. The union bound over the three parts is 0.216 at the installed tolerances and 0.436 at $\tau(t^\*)$.

### The registered choices, and whether each was free

| Choice | Fixed before this branch? | Would a defensible alternative change the outcome? |
|---|---|---|
| The rate 0.20 | Yes: EXP-0001 section 8, EXP-0033 | **Prec, yes.** At $\alpha = 0.10$ or $0.05$, prec drops ($t^\* = 19/84 > 18/84$). Plan and agree still ship. |
| Churn 0.10 | Yes: EXP-0001 `PRIMARY_CHURN`, never measured | **Prec, yes.** At 0.20, prec drops ($t^\* = 19/84$, installed rate 0.223) and agree has no null. At 0.05 all three ship. |
| The worse of player and flaw units | Yes: EXP-0033's second review accepted it on `E1`'s evidence | The flaw unit is binding everywhere. A between-flaw dependence (the one change on record moved 3 flaws of 5) is in neither unit, and it would push prec, 0.166 against 0.20, over the line. |
| The worst split | Inherited from EXP-0033 | It is conservative in the right direction for a false-alarm bound. At the best split, prec's installed rate is 0.044. |
| Ship iff $t^\* \le t^\text{inst}$ | See concern 1 | Since $W_t$ is non-increasing (Result 6), this is exactly "the installed tolerance's worst rate is at most 0.20". It is not tunable. |
| Ship installs $\tau(t^\*)$ | A free choice, made blind | Ship against drop does not change. **The installed tolerance does** (concern 2). |

So the outcome of each part was fixed by commitments made before the author could see it. Plan is on the edge from below: the step under $4/15$ trips 0.203. Prec is the only part whose outcome moves with a defensible input. Agree ships under every input computed.

### Concerns, and what is required

1. **The ship condition is fixed, and the registration should say why in those terms.** Section 9 justifies the line as "the fall each gate is there to catch". But nobody derived the installed tolerances, so that justification is weak. The real reason is stronger. Because $W_t$ is non-increasing, $t^\* \le t^\text{inst}$ holds exactly when $W_{t^\text{inst}} \le \alpha$, so ship means "the gate CI runs today holds the registered rate". No number in the rule is free. *Required:* section 9 states this equivalence and cites Result 6. "The fall the gate was installed to catch" can stay as a gloss.

2. **Ship tightens two gates to the edge of the rate, and that doubles the bench's false-alarm bound.** The value case and section 9 read as if ship only proves a gate. Under the registered model, ship writes $\tau(t^\*)$:
   - prec moves from 0.2 to 0.126;
   - agree moves from 0.25 to 0.057, a gate that today almost never fires and would then fire on up to about one null change in five;
   - plan's 0.2 becomes 0.233, a numerically looser figure with the same pass set at this baseline but a different one after a re-baseline. That contradicts `decide`'s docstring ("no looser than the installed one").

   The union bound for these three parts goes from 0.216 to 0.436, before `recall_at_2` (0.116) is added. Another defensible rule keeps the installed tolerance when its rate holds, marks it `proven`, and does not tighten. It ships and drops the same parts and installs different tolerances. The registered choice follows EXP-0001's and EXP-0033's practice of installing the calibrated tolerance, so it is not post hoc, and it should not be changed now that the answer is known. *Required:*
   - section 0's "If ship" and section 9 say that ship can tighten a tolerance, up to the registered rate for that part, and that the bench's union bound can about double;
   - section 9's trade-offs name the alternative, prove-and-keep, and why it was not registered;
   - for plan, the docstring and section 9 say what is written when $t^\* = t^\text{inst}$. Writing $\tau(t^\*)$ is consistent with the rule, and so is keeping 0.2, but the registration must say which before the run. If keeping 0.2 is chosen, it goes into `decide` and section 10's hash is recomputed.

   If the owner wants the looser gates, they go in their own ADR, as section 9 already says for dropped parts.

3. **Prec's ship rests on the model at its edge.** The installed rate is 0.166 against 0.20. Prec drops at churn 0.20, at $\alpha \le 0.10$, and, by the arithmetic, under a modest between-flaw dependence. *Required:* section 9's trade-offs say that prec's outcome is the one sensitive to the unmeasured churn and to dependence between flaws. The churn 0.05 and 0.20 secondaries already report the first.

4. **Agree's support leaves out 0, and that bias runs the wrong way.** The redraw draws only the baseline's overlaps $\{1, \tfrac12, \tfrac13\}$. A change that empties a player's top two, or makes its two sets disjoint, gives overlap 0, which the model cannot produce. So the rate is understated, and agree's shipped tolerance (0.057 at the critic's count) sits right at the rate's edge. At $\rho = 0.8$ the model also says that the baseline's two imperfect players revert to 1 with probability 0.7 under a null change. That is what keeps the expected counts, but it is a strong claim about a stability metric. *Required:* one exploratory secondary, deciding nothing. In it, the redraw's state distribution gives overlap 0 a share, for example $1/16$ taken from state 1 with the mean restored by $\rho$, or the nearest construction that keeps $E[\mathbf x]$. Its $t^\*$ is reported. If it changes `analysis.py`, section 10's hash and the budget are recomputed in the same commit.

5. **The arena's follow-up number.** "Registered with the next free number" collides. `lab/experiments` stops at EXP-0034, but EXP-0035 is reserved in ADR 0119 (NS-2's run) and on the site (`site/scripts/kpi-charts.mjs`, NS-2), and EXP-0036 is reserved on the site ("Transfer"). No branch on `origin` names EXP-0037 or above. *Required:* name **EXP-0037** in section 0 and add it to `.github/settings/roadmap-issues.json`. `gate-liveness` accepts any `EXP-NNNN` and checks only that `lab/experiments/<until>/decision.md` is absent, so an unfiled number would pass silently. The move of the arena's `until` from EXP-0034 to EXP-0037 is a `docs/ci/gates.json` change and a coordinator's commit. It must land before EXP-0034's `decision.md`, or `gate-liveness` reports "the arena's waiver expired". It also needs a line in ADR 0121, whose G6 "Today" list says the arena is waived until EXP-0034.

6. **The title and the issue still promise the arena.** The heading and the issue line read "…and the arena's verdicts", but the experiment no longer decides them. *Required:* retitle (for example "the false-alarm rate of the three underived bench tolerances", as the first commit's subject already says), and file the issue before the run.

### The arena scope-out

Justified by cost. The arena's gate is a disjunction over live experiments, each with its own rule (EXP-0002's MOVER interval of a Bonferroni worst; EXP-0015's three paired Newcombe intervals and an absolute floor), and none has a closed-form null under churn. A joint simulation needs one model per rule and a critic's read of each. That is a day's work against this experiment's value of 4. Doing it inside EXP-0034 would also mix an exact computation with a simulation's error. The follow-up is honest once concern 5 names its number and the issue is filed.

### The finding about `lab.yml`: confirmed

`lab.yml` does not apply the arena's waiver.
- Its arena step runs `python -m rematch_lab.arena … --write` with no waiver input. Nothing in `lab.yml` calls `gate-liveness.mjs --waived`, and the step has no `continue-on-error`.
- `arena.py` returns 1 when any experiment's verdict is `worse` (line 727). The only escape is `lab/overrides.json`, which needs an ADR for each verdict and is empty today.
- `bench.yml` is the only workflow that reads the live waivers (`--waived bench` into `--waive`).
- `gate-liveness.mjs` checks the registry's form and each waiver's expiry. It never checks that a workflow consumes a live waiver.

So `docs/ci/gates.json` says the arena part is waived, meaning it only warns (the header of `gate-liveness.mjs`, lines 22 to 24), while in fact it blocks a pull request with an unproven false-alarm rate. G6 says a gate in that state cannot be required without a waiver.

What ADR 0121 implies: apply the waiver, don't relabel the part. Relabelling cannot be done honestly. `exact` is false, `proven` has no proof, and `unproven` fails `gate-liveness`. The fix belongs in its own pull request, outside this lane, since it touches a workflow (`sensitive-paths`) and needs the owner's approval:
- `lab.yml` reads `node scripts/ci/gate-liveness.mjs --waived lab`;
- while `arena` is live-waived, a `worse` verdict warns (for example, `arena.py` gains `--waive-verdicts`, or the step maps exit 1, and only exit 1, to a warning), and exits 2 and 3 (refused, problems) still fail;
- `gate-liveness.mjs` gains a structural check that every check with a waived part has a workflow that passes `--waived <check>`, so the mismatch cannot recur.

If the owner wants the arena to keep blocking, as the champion/challenger rule suggests, that is an amendment to ADR 0121's G6, a kind for "blocking and unproven by choice". The current silent mismatch is neither.

### The usual

- **Leakage, pseudoreplication:** none. Nothing is predicted, and the computation is exact.
- **p-hacking room:** none in the run: one exact computation, one quantity a part, no stopping. Concern 2's tolerance choice was free but blind, and it is kept.
- **A rule that cannot fail:** prec can drop under defensible inputs. Agree cannot be made to drop by any input computed here, but that comes from the model's answer, not from the rule's construction.
- **The value case:** honest as to cost and decision, but incomplete as to consequence (concern 2). Uncertainty 2 was right when registered blind. After this review the outcome under the model is known, so what remains uncertain is the model.

### Verdict

**Accept with changes:** concerns 1 to 6, in their own commit before the run, with each edit listed under this part. Concerns 1, 3, 5 and 6 are text. Concern 2 is text, unless the plan case changes `decide`. Concern 4 adds an exploratory secondary. If either touches `analysis.py`, section 10's hash and the budget are recomputed in that commit. No registered constant, primary or ship/drop line changes. Section 6's disclosure adds that this review computed and reported the expected outcome, so later readers know the edits were made with the answer in the record.

### Edits made in answer, before any run

Made in one commit after this review, on the coordinator's instructions.

1. **The ship condition (concern 1).** Section 9 now says ship means the installed tolerance already holds 0.20, and that by Result 6 this is the same as $t^\* \le t^\text{inst}$, so no number in the line is free. "The fall the gate was installed to catch" stays as the second reading. `decide`'s docstring says the same.
2. **What shipping tightens (concern 2).** Section 0's "If ship" and section 9 now say that ship can tighten a tolerance up to the part's rate, quoting this review's figures: `top1_precision` from 0.2 to about 0.126, `top2_agreement` from 0.25 to about 0.057, and the union bound from about 0.216 to about 0.436. Section 9's trade-offs name the prove-and-keep alternative and say why it was not registered. The plan case is settled: when $t^\*$ equals $t^\text{inst}$, `decide` keeps the installed tolerance (the same pass set). That changed `analysis.py`, so section 10's hash is recomputed.
3. **Churn (concern 3).** Section 9's trade-offs say `top1_precision`'s outcome is the one that depends on the unmeasured churn and on dependence between flaws.
4. **Overlap 0 (concern 4).** An exploratory zero-overlap variant of `top2_agreement` (`math.md`, (E7) and Result 9; `math_check.py` `R9`, with a seventh mutant). Its fresh distribution gives overlap 0 a sixteenth, restores the mean, and keeps the registered redraw rate, so a unit at full overlap leaves it with probability about 0.064. It decides nothing. The budget rises from 67 to 72 laws.
5. **The arena's follow-up (concern 5).** Section 0 names EXP-0037 and says the arena waiver's `until` must move from EXP-0034 to EXP-0037, with a line in ADR 0121, before EXP-0034's `decision.md`. The roadmap entry and `docs/ci/gates.json` are the coordinator's.
6. **The title (concern 6).** It now reads "the false-alarm rate of the three underived bench tolerances". On the coordinator's instruction, the issue line is left as it is; the issue text is updated separately.
7. **The disclosure.** Section 6 records that this review computed the outcomes at churn 0.10 after registration, so these edits were made with the answer in the record. After them the author reran `math_check.py` and ran `analysis.py` once into a discarded directory, printing only exit 0 and the 72 laws spent.

### Second round: the answer in `c9e3b115`

The same critic read the commit that answers part one: `preregistration.md`, `analysis.py`, `math.md`, `math_check.py`, `math_check.out`, the mutants and the edits listed above. Section 10's hash, `c3e764f0…6eb8e`, matches `analysis.py`. `math_check.py` was rerun in `rematch-lab:main`, along with the mutants (results at the end of this round).

**This review's own text was not changed.** `git diff 2f81e544 c9e3b115 -- review.md` only adds the author's list of edits after the verdict, under its own heading, in the same form as EXP-0033's review. "Retitled" refers to the pre-registration's heading, not this file's. Nothing needs restoring.

**The plan tie rule: not accepted.** `decide` now keeps the installed 0.2 when $t^\* = t^\text{inst}$ ("an equal threshold keeps 0.2").
- **Nothing registered before part one fixes it.** At `31a3a30a`, section 9 said "The tolerance for $t^\*$ (`math.md`, section 1) goes into `bench/baseline.json`", and (E6) defined that tolerance as $\tau(t^\*)$. For plan that is 0.233. The docstring's "no looser than the installed one" was about the threshold ($t^\* \le t^\text{inst}$), not about the figure written. So the rule that follows mechanically from the registration writes $\tau(t^\*)$.
- **It was chosen with the answer known.** Part one had already computed that only plan's tie occurs and that it writes 0.233. The tie branch has effect only in that case.
- **I would not have required it blind.** Without the outcome I would have accepted $\tau(t^\*)$ in every case. "Reads looser" is cosmetic: the pass set is the same at this baseline, and the registration already says a re-baseline needs its own computation, so the "differs after a re-baseline" argument does not apply. My concern 2 invited the branch by calling both readings acceptable once the answer was in the record. That was my mistake, the same one EXP-0033's critic owned for its tripwire example.

*Required:* `decide` writes $\tau(t^\*)$ whenever it ships, and the tie branch goes. (E6), section 9 and the "If ship" text follow. Section 9's trade-offs may note that plan's written figure, 0.233, reads looser than 0.2 with the same pass set. Section 10's hash is recomputed. Section 6's disclosure records that a tie branch keeping 0.2 was added after part one had computed plan's 0.233, and was removed in round two.

**The other changes.**
- **The ship condition (concern 1): done.** Section 9 and (E6) state $t^\* \le t^\text{inst} \iff W_{t^\text{inst}} \le \alpha$, citing Result 6, and say that no number in the line is free.
- **The tightening statement (concern 2): done**, apart from the tie branch above. Sections 0 and 9 quote 0.126, 0.057, and a union bound of 0.216 to 0.436. They name the prove-and-keep alternative and why it was not registered.
- **The churn dependence (concern 3): done.**
- **The zero-overlap variant (concern 4): done, with one correction.** Result 9 is right: $\tfrac{103}{112} + \tfrac{2}{112} + \tfrac{7}{112} = 1$, and the mean is $623/672 = 89/96$. The seventh mutant (`zero-share-doubled`) mutates `math_check.py`'s own fresh distribution, and R9 compares that with `analysis.py`'s law, so it is a real test. But the variant changes two things at once. It adds overlap 0, and at the registered $\rho = 4/5$ the full overlap is left with probability about 0.064, not the registered 0.10. (Keeping 0.10 would need $\rho > 1$ with this distribution.) So its rate can come out below the registered one, and section 4's "the registered rate understates it by whatever this shows" does not follow. *Required:* section 4 and section 9's trade-offs say the variant also lowers the churn, so it is a check of direction under a different churn, not a measure of the understatement.
- **EXP-0037 (concern 5): done.** Section 0 names it, says why EXP-0035 and EXP-0036 are taken, and says the waiver's `until` and ADR 0121's line move before `decision.md`. The roadmap entry and `gates.json` remain the coordinator's.
- **The title (concern 6): done.** The issue line is left for the coordinator. It must still be filed before the run.
- **The disclosure: done**, apart from the tie-branch episode above. The second scratch run printed only exit 0 and 72 laws. Nothing committed contradicts that.

### Verdict, round two

`math_check.py`: exit 0, with output identical to the committed `math_check.out` (R9 included). Mutants: 7, 0 problems.

**Accept with changes:** remove the plan tie branch, so ship writes $\tau(t^\*)$ as registered, and record the episode in section 6. Correct the zero-overlap variant's wording. File the issue. All of this goes in its own commit before the run, with section 10's hash recomputed.

### Edits made in answer to the second round, before any run

1. The tie branch is removed: `decide` writes $\tau(t^\*)$ whenever it ships, as first registered, and (E6), section 9 and its trade-offs follow (plan's written figure, about 0.233, reads looser than 0.2 with the same pass set). Section 10's hash is recomputed.
2. Section 6 records the episode: the tie branch was added after part one had computed plan's 0.233, and this round rejected it.
3. The zero-overlap variant's wording (section 4, section 9's trade-offs, Result 9) now says it also lowers the churn, to about 0.064, so it checks the direction of the effect, not the size of the understatement.

### Third round: `d6e175b9`

Accepted for freeze: the tie branch is gone and `decide` writes $\tau(t^\*)$ as registered, section 6 records the episode, the zero-overlap wording is corrected, section 10's hash (`33f543c4…de16a2`) matches, and `math_check.py` passes, identical to `math_check.out`, with 7 mutants and 0 problems.

## Part two: the result

The same critic read `results.json` and `figures/` as committed in `2931257d`, against the registration frozen at `exp-0034-freeze` (`478a5a8d`).

What it checked and found right:

- **The frozen code.** Between the tag and the results commit, only `results.json` and `figures/null-trip-rate.png` change. `analysis.py`'s sha256 is still `33f543c4…de16a2`, the hash in section 10.
- **Reproduction.** `python analysis.py --out` in `rematch-lab:main` exits 0, and its `results.json` is byte-identical to the committed one. `math_check.py` still passes. The compute is 72 laws of a 72 budget.
- **An independent recomputation.** Part one's code shares nothing with `analysis.py`. It gives the same $t^\*$ for every part, the same worst rates at $t^\*$ (0.0440, 0.1984, 0.1935) and at the installed tolerances (0.0440, 0.1658, 0.0058), the same tolerances (0.233, 0.126, 0.057) and the same union bounds (0.2155 and 0.4359). The churn sensitivities match too: at 0.20, precision's $t^\*$ is $19/84$, above $t^\text{inst} = 18/84$; at 0.05, all three would ship; agreement has no null at 0.20.
- **The outcomes follow from `decide`.** $t^\* \le t^\text{inst}$ for all three parts ($4/15 = 4/15$, $1/7 < 3/14$, $1/16 < 25/96$), so all three ship and write $\tau(t^\*)$.
- **Deviations.** None. The run is the registered one, nothing was stopped or rerun for a different answer, and `algorithm_id` is recorded only, as section 3 says.

### Overclaiming risks, and what the decision record must say

1. **Shipping is not free.** Two gates tighten sharply: `top1_precision` from 0.2 to 0.126, and `top2_agreement` from 0.25 to 0.057. Today agreement's gate almost never fires on a null change (0.006). It will fire on up to about one in five. The union bound over the three parts goes from 0.216 to 0.436, before `recall_at_2` (0.116) is added. `bench` will therefore fail more neutral pipeline changes than it does today, and each failure costs a re-baseline. *The decision must give these figures* and say that this is the cost of the registered rule (EXP-0001's practice of installing the calibrated tolerance), not a free gain. Prove-and-keep would have shipped the same parts with looser gates.
2. **Precision ships at the line.** Its rate at $t^\*$ is 0.198 against 0.20. Its installed rate is 0.166, and at churn 0.20 it would drop ($t^\*$ would be $19/84$, above $18/84$). *The decision must say* that precision's ship rests on the unmeasured churn of 0.10 and on no dependence between flaws, and that it is the part most likely to fail neutral changes.
3. **Agreement's rate is understated, and the exploratory variant shows by how much in direction.** With overlap 0 allowed, the variant's churn is lower (about 0.064), yet the shipped threshold $1/16$ trips 0.248 of null changes at the worst split under the flaw unit (0.148 under the player unit). That is above 0.20. The variant's own $t^\*$ is $1/8$ (tolerance 0.12). The variant decides nothing, as registered, and the ship stands. *The decision must not quote 0.194 as agreement's false-alarm rate without saying* that a model that admits overlap 0, even at lower churn, puts the shipped gate above the registered rate. It should name widening agreement's model as a follow-up.
4. **`proven` is conditional.** Each rate is proven under the redraw model at churn 0.10, with the player or the flaw as the unit, at the worst split. No experiment has measured the churn. Dependence between flaws, a model between the two units, and (for agreement) overlap 0 are outside it. *The `docs/ci/gates.json` entries and the decision must say this*, as section 9 registered. They must not say "the false-alarm rate is 0.198" without its model.
5. **Plan's figure.** 0.233 reads looser than 0.2 but has the same pass set. Plan's rate (0.044) is unchanged by shipping. *The decision should say so*, so no one reads it as a loosened gate.
6. **What is not measured.** Detection: what each tightened gate catches is unknown (section 4). A re-baseline needs its own computation. The arena's waiver moves to EXP-0037 before `decision.md`, or `gate-liveness` fails.

### Verdict, part two

**The result stands as computed: ship for all three parts**, reproduced byte for byte and recomputed independently, with no deviation. The decision record (`decision.md`, `plain.md`, the findings line and the `gates.json` text) must state points 1 to 6 plainly, in particular the doubled union bound, precision at the line and its churn flip, and agreement's 0.248 under overlap 0.
