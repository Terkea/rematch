# EXP-0034: the maths

EXP-0034 has no sampling error. Under the registered churn model, the null law of each of the bench's three underived comparisons is a finite convolution, and `analysis.py` computes it exactly in rational arithmetic. This file states the rules as the bench crate runs them, the model, and the exact law. It shows that the worst split of the baseline's states over the flaws bounds the false-alarm rate under that model, whatever the real split is. `math_check.py` checks each result symbolically, exhaustively on the lattice in IEEE doubles, against a seeded simulation, and against the Rust source. None of its checks prints a false-alarm rate. Sections 5 and 6 are due with the decision.

## 1. Notation

| Symbol | Meaning | Unit | Source |
|---|---|---|---|
| $f = 5$, $q = 3$ | flaws in the smoke suite, and players a flaw | flaws, players | `analysis.py` `FLAWS`, `PER_FLAW`; `bench::suite` |
| $p = fq = 15$ | flawed players; the suite adds one clean control | players | `FLAWED` |
| $\pi \in \{\text{plan}, \text{prec}, \text{agree}\}$ | the part: `plan_hit_rate`, `top1_precision`, `top2_agreement` | – | `PARTS` |
| $S_\pi$ | the part's states, the best first: plan $\{\text{hit}, \text{miss}\}$; prec $\{A, B, C\}$ (the flaw ranked first, another weakness first, nothing ranked); agree $\{1, \tfrac12, \tfrac13\}$ (the Jaccard overlap of the top 2) | – | `PARTS[...]["states"]` |
| $N_\pi$ | the part's units of state: $p$ for plan and prec, $p + 1$ for agree (the clean control is one) | players | `blocks` |
| $\mathbf n^0$ | the baseline's count of each state: plan $(9, 6)$, prec $(9, 5, 1)$, agree $(14, 1, 1)$ | players | `PARTS[...]["counts"]`; derived from `bench/baseline.json` by `math_check.py` `R0` |
| $\mathbf x$ | the state counts after the change | players | `law` |
| $v_\pi(\mathbf x)$ | the metric: $x_\text{hit}/p$; $x_A/(x_A + x_B)$, undefined when both are 0; $(x_1 + \tfrac12 x_{1/2} + \tfrac13 x_{1/3})/(p + 1)$ | share | `metric` |
| $v^0_\pi = v_\pi(\mathbf n^0)$ | the baseline's metric | share | `baseline` |
| $D = v^0_\pi - v_\pi(\mathbf x)$ | the fall | share | – |
| $\mathcal T_\pi$ | the positive falls the metric can make from $v^0_\pi$, over every $\mathbf x$, increasing: $t_1 < t_2 < \dots$ | share | `thresholds` |
| $\tau(t_j)$ | the tolerance for threshold $t_j$: $\operatorname{round}((t_{j-1} + t_j)/2, 3)$, $t_0 = 0$ | share | `tolerance_at` |
| $\tau^\text{inst}_\pi$, $t^\text{inst}_\pi$ | the installed tolerance (0.2, 0.2, 0.25) and the smallest fall it fails | share | `installed_threshold` |
| $b$ | churn: the chance a unit in the best state leaves it | probability | `CHURN` |
| $\varphi_s = n^0_s / N_\pi$ | the baseline's share of state $s$ | share | `fresh` in `over_splits` |
| $\rho = b/(1 - \varphi_1)$ | the chance a unit is redrawn | probability | `redraw` |
| $u \in \{\text{player}, \text{flaw}\}$ | the unit that is redrawn | – | `MODELS` |
| $\mathbf c_j$ | unit $j$'s composition, its count of players in each state | players | `splits` |
| $\mathcal H_{\pi,u}$ | every split of $\mathbf n^0$ over the units of model $u$, one per class | – | `splits` |
| $T_t$ | the event that the rule fails the run at threshold $t$: $D \ge t$ | – | `trip_rates` |
| $W^u_t$, $B^u_t$ | the largest and smallest $P(T_t)$ over $\mathcal H_{\pi,u}$ | probability | `over_splits` |
| $W_t = \max(W^\text{player}_t, W^\text{flaw}_t)$ | the registered worst rate | probability | `registered_worst` |
| $\alpha = 0.20$ | the registered false-alarm rate | probability | `ALPHA` |
| $t^\*$ | the smallest $t \in \mathcal T_\pi$ with $W_t \le \alpha$, if any | share | `smallest_threshold` |

The population is the smoke suite as CI runs it: fixed seeds and a deterministic pipeline, so two runs of one build give the same metrics. The randomness below is over algorithm changes, not over runs.

## 2. Model

**(M1) The rule.** `bench::results::named_regressions` (`backend/crates/bench/src/results.rs`, `fell`) fails a part when

```math
v_\pi(\mathbf x) < v^0_\pi - \tau - 10^{-9},
```

in IEEE doubles, with $v^0_\pi$ the literal in `bench/baseline.json` and $v_\pi(\mathbf x)$ computed by `score`: a count over a count for plan and prec, a mean of per-player Jaccard overlaps for agree. When the new precision is undefined (no player has a ranked weakness) the part is not compared. The model holds the number of players fixed: plan always has $p$, agree $p + 1$ (a change that drops some players' perturbed runs changes agree's denominator and is not modelled).

**(M2) The redraw.** Each unit is redrawn independently with probability $\rho$. A redrawn unit's players all take one common state $s$, drawn with probability $\varphi_s$; a unit that is not redrawn keeps its composition. Two units are registered:
- the *player* (each player is a unit of one): every player is redrawn on its own;
- the *flaw* (5 units of $q$ players, and for agree the clean control as a unit of one): a flaw's players share one detector, one prior and one target key, so a change can move them together.

The clean control is held in state $C$ for prec: a change that gives it a ranked weakness fails the exact `clean_false_alarms` part whatever precision does. For agree it is a unit of its own in both models. The null is $b = 0.10$; the redraw rate is $\rho = b/(1 - \varphi_1)$, defined when $\rho \le 1$.

**(M3) The split is unknown.** `bench/baseline.json` stores the metrics, not each player's state. Which flaws hold which states is not stored, so any $\mathbf c \in \mathcal H_{\pi,u}$ is possible.

## 3. Estimators

Nothing is estimated: every quantity is computed exactly.

- **(E1) The law of a unit** (`unit_law`): $\mathbf c_j$ with probability $1 - \rho$ (plus the term below when it coincides), and $|\mathbf c_j|\,\mathbf e_s$ with probability $\rho\varphi_s$ for each state $s$.
- **(E2) The law of the suite** (`law`): the convolution of the units' laws, in `fractions.Fraction`.
- **(E3) The thresholds** (`thresholds`): $\mathcal T_\pi = \{v^0_\pi - v_\pi(\mathbf x) > 0\}$ over every count vector $\mathbf x$ with $|\mathbf x| = N_\pi$.
- **(E4) The trip rate** (`trip_rates`): $P(T_t \mid \mathbf c) = \sum_{\mathbf x} P(\mathbf x)\,\mathbf 1\{v_\pi(\mathbf x) \text{ defined},\ v^0_\pi - v_\pi(\mathbf x) \ge t\}$ for each $t \in \mathcal T_\pi$.
- **(E5) Over splits and models** (`over_splits`, `registered_worst`): $W^u_t = \max_{\mathbf c} P(T_t \mid \mathbf c)$, $B^u_t = \min_{\mathbf c} P(T_t \mid \mathbf c)$, $W_t = \max_u W^u_t$.
- **(E6) The decision** (`decide`): $t^\* = \min\{t \in \mathcal T_\pi : W_t \le \alpha\}$ if the set is non-empty; ship when $t^\*$ exists and $t^\* \le t^\text{inst}_\pi$, which by Result 6 is $W_{t^\text{inst}_\pi} \le \alpha$, else drop. A ship writes $\tau(t^\*)$.
- **(E7) The overlap-0 variant** (exploratory; `PARTS["top2_agreement_zero"]`): agree with a fourth state, overlap 0, absent at the baseline; the fresh state distribution $\varphi' = (\tfrac{103}{112}, \tfrac{1}{112}, \tfrac{1}{112}, \tfrac{1}{16})$ in place of the baseline's shares, at the registered $\rho = 4/5$; then (E1) to (E5), and $t^\*$ as in (E6), deciding nothing.

## 4. Derivations and proofs

**Result 1 (the rule on the lattice).** For each part, each threshold $t_j \in \mathcal T_\pi$ and each count vector $\mathbf x$, the floating-point rule (M1) at $\tau(t_j)$ fails the run exactly when $D \ge t_j$. At the installed $\tau^\text{inst}_\pi$ it fails exactly when $D \ge t^\text{inst}_\pi$.

*Proof.* The falls are differences of elements of a finite set, so between $t_{j-1}$ and $t_j$ no fall lies, and the rule in exact arithmetic, $D > \tau + 10^{-9}$, fails exactly $D \ge t_j$ when $t_{j-1} \le \tau + 10^{-9} < t_j$. The smallest gap between neighbouring thresholds, over the three parts, is at least $1/(14 \cdot 15)$ for prec (two distinct fractions with denominators at most 15 differ by at least the reciprocal of their product), $1/15$ for plan and $1/96$ for agree. Rounding the midpoint to three decimals moves it by at most $0.0005$, under a quarter of the smallest half-gap, so $\tau(t_j)$ stays strictly between $t_{j-1}$ and $t_j$ with a margin far above $10^{-9}$. In doubles, each metric and $v^0_\pi$ carry errors of a few units in the last place, below $10^{-15}$, against that margin, so they cannot change a comparison. The installed case is the same argument at $\tau^\text{inst}_\pi$, whose $t^\text{inst}_\pi$ is defined as the smallest fall it fails. $\blacksquare$ Checked by `math_check.py` `R1`, exhaustively over every part, every $\mathbf x$, every threshold and the installed tolerances, in IEEE doubles the way the Rust computes them (agree's mean summed in two orders).

**Result 2 (the redraw keeps every expected count, and the best state is left at rate $b$).** Under (M2), for every model and split, $E[\mathbf x] = \mathbf n^0$, so $E[x_A]$ and $E[x_A + x_B]$ keep their baseline values; and a unit in the best state leaves it with probability $b$.

*Proof.* Unit $j$'s expected count of state $s$ is $(1 - \rho)c_{js} + \rho|\mathbf c_j|\varphi_s$. Summing over units, $\sum_j c_{js} = n^0_s$ and $\sum_j |\mathbf c_j| = N_\pi$, so $E[x_s] = (1-\rho)n^0_s + \rho N_\pi\varphi_s = n^0_s$. A unit whose players are all in the best state leaves it when it is redrawn to another state, with probability $\rho(1 - \varphi_1) = b$. $\blacksquare$ Checked by `R2` (sympy, and the rate for every part).

The metric itself is kept in expectation for plan and agree, which are linear in $\mathbf x$. Prec is a ratio, so only its numerator's and denominator's expectations are kept; that is the null for a ratio this model registers.

**Result 3 (the redraw extends EXP-0001's and EXP-0033's models).** For a two-state part at the player unit, the redraw is EXP-0001's (M5): a hit is lost with probability $b$ and a miss gained with probability $bc/(1 - c)$, $c = \varphi_1$. At the flaw unit, for a flaw whose players agree it is EXP-0033's flaw flips; for a flaw of $S$ players with $h$ hits, its count's variance exceeds the flaw flips' by $2bg\,h(S - h) \ge 0$, $g = bc/(1-c)$.

*Proof.* A redrawn miss becomes a hit with probability $\rho c = bc/(1-c)$, and a hit becomes a miss with probability $\rho(1-c) = b$. For a flaw of $S$ players and $h$ hits, the redraw gives $S$ with probability $g$, $0$ with probability $b$, else $h$; the flaw flips give $0$ w.p. $b(1-g)$, $S$ w.p. $g(1-b)$, $S - h$ w.p. $bg$, else $h$. Both have mean $h + g(S - h) - bh$. Their second moments about $h$ are $g(S-h)^2 + bh^2$ and $b(1-g)h^2 + g(1-b)(S-h)^2 + bg(S - 2h)^2$, which differ by $bg[h^2 + (S-h)^2 - (S-2h)^2] = 2bg\,h(S-h)$. At $h \in \{0, S\}$ the two laws are equal. $\blacksquare$ Checked by `R3` (sympy).

So for plan, the registered pair of models is EXP-0033's pair with the flaw unit made at least as dispersed. For prec and agree, with three states, the redraw is the same model with one more state.

**Result 4 (the exact law).** Under (M2), the generating function of $\mathbf x$ is

```math
G(\mathbf t) = \prod_{j} \Big((1 - \rho)\,\mathbf t^{\mathbf c_j} + \rho \sum_{s} \varphi_s\, t_s^{|\mathbf c_j|}\Big),
```

so (E2) is the law of $\mathbf x$ and (E4) is $P(T_t \mid \mathbf c)$ exactly.

*Proof.* Each unit's law is (E1), whose generating function is the factor shown; the units are independent (M2), so the generating functions multiply, and the coefficient of $\mathbf t^{\mathbf x}$ is $P(\mathbf x)$, the convolution (E2). (E4) sums those coefficients over the set Result 1 shows to be $T_t$. Every rate is rational ($b = 1/10$; $\rho = 1/4$ for plan and prec and $4/5$ for agree), so the sums are exact in `Fraction`. $\blacksquare$ Checked by `R4`: the convolution against the sympy expansion for a plan flaw split, against a seeded simulation of every part under both units, and (`R8`) against `analysis.py`'s law.

**Result 5 (the enumeration is complete).** `splits` returns every element of $\mathcal H_{\pi,u}$ once, for every part and both units.

*Proof.* A split assigns each unit a composition, a vector of non-negative counts summing to the unit's size, so that the compositions sum to $\mathbf n^0$. Units of the same size have the same law given their composition (E1), so two splits that differ by a permutation of equal-sized units have the same law of $\mathbf x$; `splits` keeps one representative, with the compositions of each run of equal sizes in non-increasing order, and prunes only compositions that exceed what is left. Every assignment of states to players maps to exactly one such representative. $\blacksquare$ Checked by `R5` against a brute force over every assignment of states to players.

**Result 6 (under (M2), the worst split and model bound the gate).** Assume (M2) at $b = 0.10$, with the players or the flaws as the unit. For each part, $P(T_t \mid \mathbf c)$ is non-increasing in $t$, so $W_t$ is. If $t^\*$ exists, then for the installed baseline, whatever its unknown split and whichever registered model holds, the rule at $\tau(t^\*)$ fails a null run with probability at most $W_{t^\*} \le \alpha$; so does the rule at any larger threshold. The bound is conditional on (M2) and its $b$. No experiment has measured the churn of a real version change; a dependence between flaws, and a model between the two registered ones, are not covered.

*Proof.* $T_{t'} \subseteq T_t$ for $t' > t$, so each probability is non-increasing, and a maximum of non-increasing functions is non-increasing. Under either model the real split is some $\mathbf c \in \mathcal H_{\pi,u}$ (M3), all of which are enumerated (Result 5), so its rate is at most $W^u_t \le W_t$. By Result 1 the rule at $\tau(t^\*)$ fails exactly $T_{t^\*}$. $\blacksquare$ Its parts are checked before the run by `R1` and `R5`; with the decision, `numbers` will add `R6`, the monotonicity and the bound on `results.json`'s rows.

$t^\*$ need not exist: if even the largest fall trips more than $\alpha$ of null runs at the worst split, no tolerance holds the rate, and the rule (E6) drops the part.

**Result 7 (what the installed tolerances fail).** At the baseline, $t^\text{inst}_\text{plan} = 4/15$ (the rule fails 5 or fewer hits of 15), $t^\text{inst}_\text{prec} = 3/14$ (precision $3/7$ or lower; no precision of at most 15 players lies strictly between $3/7$ and $9/14 - 0.2$), and $t^\text{inst}_\text{agree} = 25/96$.

*Proof.* Plan: $D = (9 - x)/15 > 0.2 + 10^{-9}$ iff $9 - x \ge 4$. Prec: the largest $R/W$ with $W \le 15$ below $9/14 - 0.2 = 31/70$ is $3/7$: $31/70 - 3/7 = 1/70$, and a fraction $R/W \ne 3/7$ with $W \le 15$ differs from $3/7$ by at least $1/(7W) \ge 1/105$, so one in $(3/7, 31/70)$ would need $1/(7W) < 1/70$, that is $W > 10$; for $W = 11, \dots, 15$ the fractions nearest the interval are $5/11$, $5/12$, $6/13$, $6/14 = 3/7$, $6/15$ and $7/15$, none inside it. So $t^\text{inst}_\text{prec} = 9/14 - 3/7 = 3/14$. Agree: $v = (6x_1 + 3x_{1/2} + 2x_{1/3})/96$ and $v^0 = 89/96$; $D > 24/96$ iff the numerator is at most 64, which $(8, 0, 8)$ attains, so $D \ge 25/96$. $\blacksquare$ Checked by `R7`, by brute force over the lattice.

**Result 8 (the decision has no error but the model's).** $t^\*$, $\tau(t^\*)$, $W_{t^\*}$ and the outcome are deterministic functions of the registered constants. The rule has no Monte Carlo or sampling error, and there is no power to compute.

*Proof.* (E1) to (E6) are finite sums of products of rationals, in exact arithmetic, with maxima and minima over finite sets (Result 5). $\blacksquare$ Checked by `R8`: `analysis.py`'s rates and laws equal `math_check.py`'s own, written from this section and not imported, fraction for fraction.

**Result 9 (the overlap-0 variant keeps the expected mean).** Under (E7), $\varphi'$ is a distribution, its mean overlap is $89/96$, the baseline's, and so $E[v_\text{agree}(\mathbf x)] = v^0_\text{agree}$ for every model and split. A unit at full overlap leaves it with probability $\rho(1 - \varphi'_1) = \tfrac45 \cdot \tfrac{9}{112}$, about $0.064$, not $b$. So the variant lowers the churn as well as adding overlap 0, and it cannot measure how much the registered model understates the rate; it checks the direction only. Expected counts are not kept: state 0 has none at the baseline.

*Proof.* $\tfrac{103}{112} + \tfrac{2}{112} + \tfrac{7}{112} = 1$. Its mean is $\tfrac{103}{112} + \tfrac{1}{2}\cdot\tfrac{1}{112} + \tfrac13\cdot\tfrac{1}{112} = \tfrac{618 + 3 + 2}{672} = \tfrac{623}{672} = \tfrac{89}{96}$. As in Result 2, unit $j$'s expected sum of overlaps is $(1 - \rho)\sum_s c_{js}w_s + \rho|\mathbf c_j|\bar w'$ with $w$ the overlaps and $\bar w' = 89/96$; summing over units gives $(1 - \rho)\,89/6 + \rho\,(p+1)\,89/96 = 89/6$, since $p + 1 = 16$. $\blacksquare$ Checked by `R9` (exact arithmetic, and the law against this file's own).

## 5. Numbers

Every number `decision.md`, `summary.md`, `plain.md` and the findings line quote, recomputed by `math_check.py` `numbers` (rows `N ...`, and `R6`) from this file's own implementation and checked against `results.json` to the six decimals it stores.

| Quoted as | Formula | Key | Value |
|---|---|---|---|
| plan: $t^* = 4/15$, tolerance 0.233, rate 0.044, ship | (E5), (E6), Result 6 | `parts.plan_hit_rate.decision` | 4/15, 0.233, 0.043998, `ship` |
| prec: $t^* = 1/7$, tolerance 0.126, rate 0.198, ship | (E5), (E6) | `parts.top1_precision.decision` | 1/7, 0.126, 0.19835, `ship` |
| agree: $t^* = 1/16$, tolerance 0.057, rate 0.194, ship | (E5), (E6) | `parts.top2_agreement.decision` | 1/16, 0.057, 0.193544, `ship` |
| the installed tolerances' rates 0.044, 0.166 and 0.006 | (E5) at $t^	ext{inst}$ | `parts.*.installed.false_alarm_rate` | 0.043998, 0.165786, 0.005759 |
| the lattice step below $t^*$ trips 0.203, 0.231 and 0.315 | (E5) | `parts.*.models.flaw.rows` | 0.20296, 0.230613, 0.315105 |
| the flaw unit gives the registered worst at $t^*$; the player unit 0.004, 0.078 and 0.121 | (E5) for one unit | `parts.*.models.player.rows` | 0.003509, 0.077994, 0.120649 |
| the union bound over the three parts, 0.216 to 0.436 | the sum of the parts' worst rates | `union_bound` | 0.215543, 0.435892 |
| at churn 0.20 prec's $t^*$ is 19/84, above $t^	ext{inst} = 3/14 = 18/84$: drop; plan and agree unchanged or no null; at 0.05 all three ship | (E5) at another $b$ | `parts.*.sensitivity` | as quoted |
| with overlap 0, $1/16$ trips 0.248 (flaw) and 0.148 (player); the variant's $t^* = 1/8$, tolerance 0.12, rate 0.112; the installed tolerance 0.025 | (E7) | `exploratory.top2_agreement_zero` | 0.247702, 0.147738, 1/8, 0.12, 0.112229, 0.025435 |
| what the written tolerances fail: plan 5 of 15 hits or fewer; prec 1/2 or lower (8/15 passes); agree 83/96 or lower (84/96 passes) | Result 1, in IEEE doubles | – | as quoted |
| 72 laws, as budgeted | count | `compute` | 72 of 72 |

Before the decision, prec failed at $3/7$ or lower and agree at $64/96$ or lower (Result 7). So shipping moves prec's failing line from $3/7$ to $1/2$ and agree's from about 0.667 to about 0.865. Plan's line does not move: 0.233 and 0.2 have the same pass set (Result 1).

## 6. Assumptions that can fail

- **The churn $b = 0.10$: Results 2, 4 and 6, and prec's outcome.** EXP-0001 assumed it; no experiment has measured it. Prec ships at 0.198 against 0.20, and at churn 0.20 its $t^*$ would be $19/84$, above the installed $18/84$, so it would drop. Plan and agree do not change outcome at 0.05 or 0.20 (agree has no null at 0.20). Of the three parts, prec's `proven` entry is the one a measured churn could overturn; #123 is where it would be measured.
- **The unit of dependence: Results 3, 5 and 6.** The flaw unit gives the registered worst rate at every $t^*$; the player unit alone gives rates from 0.004 to 0.121 there. The evidence (pre-registration, section 7) shows moves clustered by flaw but not whole flaws. The worse of the two is not proven to bound a model in between, and a dependence between flaws (the one change on record moved three flaws of five) is in neither. A modest between-flaw dependence would push prec over 0.20.
- **The redraw's support, for agree: Result 9.** The registered redraw draws only the baseline's overlaps, 1, a half and a third. A change that gives a player an overlap of 0 is outside it, so agree's rate is understated. The zero-overlap variant shows the direction: even at its lower churn (about 0.064, Result 9), the shipped threshold $1/16$ trips 0.248 of null changes at the worst split under the flaw unit, above 0.20. Its size under the registered churn is not known, since keeping churn 0.10 with overlap 0 needs a redraw rate above one. So agree's `proven` rate of 0.194 holds under the registered model only, and a model that admits overlap 0 is the follow-up.
- **The clean control held for prec (M2).** A change that flags the clean control fails the exact `clean_false_alarms` part, so holding it changes no outcome of `bench`, but prec's own rate is computed without that state.
- **The fixed number of players (M1).** A change that drops some players' perturbed runs changes agree's denominator, off the lattice of Result 1. Not modelled.
- **The baseline's states.** The decision holds at the installed baseline (9 hits; 9, 5 and 1; 14, one and one). A re-baseline changes the states, and its tolerances need their own computation.
- **Independence across parts.** Each part is held to 0.20 on its own. The union bound, 0.436 for the three, holds for any dependence between them, but it is a bound: plan and prec share the "flaw first" state, so their trips overlap and the true family rate is lower. With `recall_at_2`'s proven 0.116 added, the bound on `bench` failing a null change is above one half.
- **Detection.** Not measured (pre-registration, section 4): what a tightened gate catches is unknown.
- **Exactness.** None. Every number above is a rational computed exactly and rounded only for display (Result 8), and the critic's independent computation agreed (`review.md`, part two).
