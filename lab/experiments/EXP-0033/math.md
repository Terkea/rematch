# EXP-0033: the maths

EXP-0033 has no sampling error. The null law of the CI coverage rule is a finite convolution under the churn model EXP-0001 registered for its tolerance, and under the same model with the flaw as the unit that flips. `analysis.py` computes it exactly in rational arithmetic. So this file carries the experiment. It states the rule as the bench crate runs it, the model, and the exact law. It also shows why the worst split of the baseline's covered intervals bounds the false-alarm rate under that model, whatever the real split is. `math_check.py` checks each result symbolically, exhaustively on the lattice, against a seeded simulation, and against the Rust source. Sections 5 and 6 are due with the decision.

## 1. Notation

| Symbol | Meaning | Unit | Source |
|---|---|---|---|
| $p = 15$ | flawed players in the smoke suite | players | `analysis.py` `PLAYERS`; `bench::suite` (three a flaw) |
| $r = 4$ | target intervals a player, one at each checkpoint (30, 45, 60, 80 games) | intervals | `CHECKPOINTS` |
| $f = 5$ | flaws, three players each | flaws | `FLAWS` |
| $n = pr = 60$ | target intervals in the suite | intervals | `N`; `bench/baseline.json` `metrics.coverage_samples` |
| $m = 0.8n = 48$ | the CI rule's target 0.8, in intervals | intervals | `CENTRE` |
| $i_0$ | covered intervals in the baseline (48 at coverage 0.8) | intervals | `BASELINE_HITS`; `bench/baseline.json` `metrics.coverage` |
| $c_0 = i_0/n$ | the baseline's coverage | share | – |
| $u$, $s$ | the model's units and intervals a unit: $(p, r) = (15, 4)$ for player and interval flips, $(f, n/f) = (5, 12)$ for flaw flips | units, intervals | `MODELS` |
| $h_j$ | covered intervals of unit $j$ in the baseline, $0 \le h_j \le s$, $\sum_j h_j = i_0$ | intervals | not stored; enumerated |
| $\mathbf h = (h_1, \dots, h_u)$ | a split of the baseline's covered intervals over the units | – | `mixes` |
| $\mathcal H_{u,s}(i_0)$ | every split with $\sum_j h_j = i_0$, as non-increasing tuples | – | `mixes` |
| $X_j$ | unit $j$'s covered intervals after the change | intervals | `unit_law` |
| $I = \sum_j X_j$ | the suite's covered intervals after the change ($c' = I/n$) | intervals | `law` |
| $b$ | churn: the chance a covered interval (or a unit's covered set) is lost | probability | `CHURN` = 1/10 |
| $\ell$, $g$ | the loss and gain rates of the change | probability | `rates` |
| $\Delta$ | the true change in expected coverage; 0 under the null | share | `CHANGES` |
| $k$ | the rule's slack in intervals; tolerance $\tau_k = \operatorname{round}((k + \tfrac12)/n, 3)$ | intervals, share | `tolerance` |
| $T_k$ | the event that the CI rule fails the run at $\tau_k$ | – | `trips` |
| $W^{\mu}_k$, $B^{\mu}_k$ | the largest and smallest $P(T_k)$ over splits, under model $\mu$ | probability | `over_mixes` |
| $W_k = \max(W^{\text{player}}_k, W^{\text{flaw}}_k)$ | the registered worst rate | probability | `registered_worst` |
| $\alpha = 0.20$ | the registered false-alarm rate | probability | `ALPHA` |
| $k^\*$ | the smallest $k$ with $W_k \le \alpha$ | intervals | `decide` |

The population is the smoke suite as CI runs it: fixed seeds, a deterministic pipeline, so two runs of one build give the same $I$. The randomness below is over algorithm changes, not over runs.

## 2. Model

**(M1) The rule.** `bench::results::regressions` (`backend/crates/bench/src/results.rs`) fails the coverage metric when

```math
\left|\tfrac{I}{n} - 0.8\right| > \left|\tfrac{i_0}{n} - 0.8\right| + \tau + 10^{-9},
```

with both coverages computed as a count over $n$ in IEEE double precision. The model takes $n = 60$ on both sides. In CI that holds only when the change keeps an estimate at every checkpoint: `score` pushes a coverage flag only when a checkpoint has both a truth and an estimate, so a change that drops some estimates gives $I/n'$ with $n' < 60$, off the lattice of Result 1. A change that drops every estimate is caught separately (`coverage is no longer computed`). A partial loss is not modelled here.

**(M2) Churn with a given change in expected coverage.** A change to the estimates is applied to the baseline's intervals, independently over units. *Unit flips* (registered): unit $j$ loses all $h_j$ covered intervals with probability $\ell$ and, independently, gains all $s - h_j$ missed ones with probability $g$. Two units are registered:
- the *player* ($u = 15$, $s = 4$): EXP-0001's (M5), the model its section 8 calibrated the tolerance under;
- the *flaw* ($u = 5$, $s = 12$): a flaw's three players share one detector, one prior and one target key, so a change can move all three together.

*Interval flips* (reported): each covered interval is lost with probability $\ell$ and each missed one gained with probability $g$, all independently. The rates are

```math
\Delta \ge 0:\ \ \ell = b,\ \ g = \frac{\Delta + b c_0}{1 - c_0}; \qquad
\Delta < 0:\ \ g = \frac{b c_0}{1 - c_0},\ \ \ell = b + \frac{|\Delta|}{c_0},
```

defined when $0 < c_0 < 1$ and both lie in $[0, 1]$. The null is $\Delta = 0$, $b = 0.10$. The branch for $\Delta < 0$ is new to EXP-0033: EXP-0001 only calibrated coverage at $\Delta \ge 0$. It keeps the null's gain and raises the loss.

**(M3) The split is unknown.** `bench/baseline.json` stores $i_0$ and $n$, not $\mathbf h$. Any $\mathbf h \in \mathcal H_{u,s}(i_0)$ is possible.

## 3. Estimators

Nothing is estimated: every quantity is computed exactly.

- **(E1) The law of a unit** (`unit_law`). Unit flips: $X_j = h_j$ w.p. $(1-\ell)(1-g)$, $0$ w.p. $\ell(1-g)$, $s$ w.p. $(1-\ell)g$, $s - h_j$ w.p. $\ell g$ (outcomes that coincide add). Interval flips: $X_j \sim \operatorname{Bin}(h_j, 1-\ell) + \operatorname{Bin}(s - h_j, g)$, independent parts.
- **(E2) The law of the suite** (`law`): the convolution of the $u$ units' laws, in `fractions.Fraction`.
- **(E3) The trip rate** (`trip_rates`): $P(T_k \mid \mathbf h) = \sum_{x} P(I = x)\,\mathbf 1\{|x - m| - |i_0 - m| \ge k + 1\}$, for $k = 0, \dots, n$.
- **(E4) Over splits and models** (`over_mixes`, `registered_worst`): $W^\mu_k = \max_{\mathbf h} P(T_k \mid \mathbf h)$ and $B^\mu_k = \min_{\mathbf h} P(T_k \mid \mathbf h)$ for each model $\mu$, and $W_k = \max(W^{\text{player}}_k, W^{\text{flaw}}_k)$.
- **(E5) The decision** (`decide`): $k^\* = \min\{k : W_k \le \alpha\}$, the tolerance $\tau_{k^\*}$ and its false-alarm rate $W_{k^\*}$.
- **(E6) Detection** (`run`, `detection`): $B^\mu_k$ and $W^\mu_k$ of (E4) at $\Delta \ne 0$, for each model, which bound the chance of failing a run whose expected coverage moved by $\Delta$.

## 4. Derivations and proofs

**Result 1 (the rule on the lattice).** For $n = 60$, integers $0 \le I, i_0 \le n$ and $0 \le k < n$, the floating-point rule (M1) at $\tau_k$ fails the run exactly when $|I - m| - |i_0 - m| \ge k + 1$.

*Proof.* Write $D = |I - m| - |i_0 - m|$, an integer, so the exact left side minus the first term on the right is $D/n$. Rounding to three decimals moves $(k + \tfrac12)/n$ by $e$ with $|e| \le 0.0005$, so $n\tau_k = k + \tfrac12 + ne$ with $|ne| \le 0.03$. The rule in exact arithmetic is $D > k + \tfrac12 + ne + n \cdot 10^{-9}$, whose right side lies in $[k + 0.47, k + 0.53]$, strictly between $k$ and $k + 1$; for an integer $D$ that is $D \ge k + 1$. Floating point adds an error of a few units in the last place to each term, below $10^{-15}$, against a margin of at least $0.47/n > 0.007$ on either side, so it cannot change the comparison. $\blacksquare$ Checked by `math_check.py` `R1`, exhaustively over every $(I, i_0, k)$ in IEEE doubles, the way the Rust computes them.

**Result 2 (the null keeps the expected coverage; a change moves it by $\Delta$).** Under (M2), in every flip model and for every split, $E[I] = i_0 + n\Delta$.

*Proof.* In every model each covered interval stays covered with probability $1 - \ell$ and each missed one becomes covered with probability $g$; the models differ only in the dependence. By linearity, $E[I] = i_0(1 - \ell) + (n - i_0)g$, whatever $\mathbf h$. For $\Delta \ge 0$: $(n - i_0)g = n(1 - c_0)(\Delta + bc_0)/(1 - c_0) = n\Delta + b i_0$, so $E[I] = i_0 - bi_0 + n\Delta + bi_0$. For $\Delta < 0$: $(n - i_0)g = bi_0$ and $i_0\ell = bi_0 + n|\Delta|$, so $E[I] = i_0 - n|\Delta| = i_0 + n\Delta$. $\blacksquare$ Checked by `R2` (sympy, both branches) and by simulation.

**Result 3 (the exact law).** Under (M2) the probability generating function of $I$ is

```math
G_I(t) = \prod_{j=1}^{u} G_j(t), \qquad
G_j^{\text{unit}}(t) = \big((1-\ell)t^{h_j} + \ell\big)\big((1-g) + g\,t^{s - h_j}\big), \qquad
G_j^{\text{interval}}(t) = \big(\ell + (1-\ell)t\big)^{h_j}\big((1-g) + g\,t\big)^{s - h_j},
```

with $(u, s) = (15, 4)$ for player flips, $(5, 12)$ for flaw flips and $(15, 4)$ for interval flips. So (E2) is the law of $I$ and (E3) is $P(T_k \mid \mathbf h)$ exactly.

*Proof.* Under unit flips $X_j = h_j L_j + (s - h_j) A_j$ with $L_j \sim \operatorname{Bernoulli}(1 - \ell)$ (kept) and $A_j \sim \operatorname{Bernoulli}(g)$ (gained) independent, so $G_j(t) = E[t^{h_j L_j}]E[t^{(s-h_j)A_j}]$, the product shown; expanding it gives the four-point law of (E1). Under interval flips $X_j$ is a sum of $s$ independent Bernoulli variables, $h_j$ with mean $1 - \ell$ and $s - h_j$ with mean $g$, whose generating functions multiply. The units are independent (M2), so $G_I$ is the product over $j$, and the coefficient of $t^x$ is $P(I = x)$, which is the convolution (E2). (E3) sums those coefficients over the set Result 1 shows to be $T_k$. Every rate is rational ($b = 1/10$, $c_0 = 4/5$, $g = 2/5$ under the null), so the sums are exact in `Fraction`. $\blacksquare$ Checked by `R3`: the convolution against the sympy expansion of $G_I$ for player, flaw and interval units, and against a seeded simulation of all three.

**Result 4 (interval flips do not depend on the split).** Under interval flips $I \sim \operatorname{Bin}(i_0, 1 - \ell) + \operatorname{Bin}(n - i_0, g)$, independent, for every $\mathbf h \in \mathcal H_{15,4}(i_0)$.

*Proof.* By Result 3, $G_I(t) = (\ell + (1-\ell)t)^{\sum_j h_j}((1-g) + gt)^{\sum_j (s - h_j)} = (\ell + (1-\ell)t)^{i_0}((1-g) + gt)^{n - i_0}$, the product of the two binomial generating functions. $\blacksquare$ So EXP-0001's interval-flip rate of 0.19 holds for every split, while its player-flip rates (0.40 and 0.70) depend on the split. Checked by `R4` (symbolic, and the convolution equal across every split).

**Result 5 (why the split matters under unit flips).** Under unit flips,

```math
\operatorname{Var}[I \mid \mathbf h] = \ell(1-\ell)\sum_j h_j^2 + g(1-g)\sum_j (s - h_j)^2,
```

while under interval flips $\operatorname{Var}[I] = i_0\ell(1-\ell) + (n - i_0)g(1-g)$. For a fixed $i_0$, both sums of squares are largest when the covered intervals are packed into as few units as possible.

*Proof.* $X_j = h_jL_j + (s - h_j)A_j$ with $L_j$, $A_j$ independent Bernoulli variables, so $\operatorname{Var}X_j = h_j^2\ell(1-\ell) + (s-h_j)^2 g(1-g)$, and the units are independent. Under interval flips the $s$ terms of a unit are independent Bernoulli variables, whose variances add to $h_j\ell(1-\ell) + (s - h_j)g(1-g)$, linear in $h_j$. For the last claim: $\sum_j h_j^2$ with $\sum_j h_j = i_0$ and $0 \le h_j \le s$ is a convex function maximised at a vertex of the box, where every $h_j$ is $0$ or $s$ but at most one; the same holds for $\sum_j(s - h_j)^2$, since $s - h_j$ ranges over the same box with a fixed sum. $\blacksquare$ Checked by `R5` (symbolic, and over every player split at $i_0 = 48$).

Result 5 is why the registered rule is calibrated at the worst split rather than an average one: under unit flips the spread of $I$, and with it the trip rate, depends on the split. It does not say which split is worst at a given $k$. The trip rate is a tail probability on the lattice, not the variance, and the split that maximises it can differ from the packed split and from one $k$ to the next. The enumeration (E4) finds the worst split; Result 5 does not.

**Result 6 (the enumeration is complete).** `mixes(i_0, u, s)` returns every element of $\mathcal H_{u,s}(i_0)$ once: their number is the coefficient of $q^{i_0}$ in the Gaussian binomial coefficient $\binom{u + s}{s}_q$.

*Proof.* A non-increasing tuple of $u$ integers in $[0, s]$ is a partition whose Young diagram fits in a $u \times s$ box, and the generating function of such partitions by their size is $\binom{u + s}{s}_q$ (Andrews, *The Theory of Partitions*, Theorem 3.1). `mixes` builds exactly the non-increasing tuples (each entry at most the previous one and at most $s$) whose sum is $i_0$, pruning only branches that cannot reach $i_0$. $\blacksquare$ Checked by `R6` for every $i_0$ from 0 to 60, for both unit sizes.

**Result 7 (under (M2), the worst split and model bound the gate, and $k^\*$ exists).** Assume (M2) at $b = 0.10$, with the units flipping as players or as flaws. $P(T_k \mid \mathbf h)$ is non-increasing in $k$ for every model and $\mathbf h$, so $W_k$ is non-increasing, $W_n = 0$, and $k^\*$ exists. For the installed baseline, whatever its unknown split, and whichever of the two registered models holds, the rule at $\tau_{k^\*}$ fails a null run with probability at most $W_{k^\*} \le \alpha$; so does the rule at any $k \ge k^\*$. The bound is conditional on (M2) and its $b$. No experiment has measured the churn of a real version change, and a dependence the two models leave out (between flaws, say) is not covered.

*Proof.* By Result 1, $T_{k+1} = \{D \ge k + 2\} \subseteq \{D \ge k + 1\} = T_k$, so each probability is non-increasing, and a maximum of non-increasing functions is non-increasing. $D \le |I - m| \le m = 48 < n + 1$, so $T_n$ is empty and $W_n = 0 \le \alpha$. Under either registered model the real split is some $\mathbf h \in \mathcal H_{u,s}(i_0)$ (M3), complete by Result 6, so its rate is at most $W^\mu_k \le W_k$. $\blacksquare$ Checked by `R7`.

**Result 8 (the absolute band is the rule at $k = 9$).** At $i_0 = 48$, $n = 60$, the scorecard's band $0.65 \le c' \le 0.95$ (`THRESHOLDS`, inclusive) holds exactly when $39 \le I \le 57$, that is when $|I - 48| \le 9$: the rule (M1) passes at $\tau_9$ on exactly the same runs. The band is reported in the scorecard, not enforced (`bench_cmd.rs` exits on `named_regressions` only), so the equality is of pass sets, not of gates.

*Proof.* $0.65 \cdot 60 = 39$ and $0.95 \cdot 60 = 57$, and $57 - 48 = 48 - 39 = 9$. In floating point, $I/60$ is the correctly rounded quotient, so $39/60$ and $57/60$ are the same doubles as the literals 0.65 and 0.95, and the inclusive comparison keeps both ends. Result 1 at $i_0 = 48$ gives the rule's pass set $|I - 48| \le 9$. $\blacksquare$ Checked by `R8`, exhaustively in IEEE doubles.

**Result 9 (the decision has no error but the model's).** $k^\*$, $\tau_{k^\*}$ and $W_{k^\*}$ are deterministic functions of $(p, r, f, i_0, b, \alpha)$. The decision rule of section 9 of the pre-registration has no Monte Carlo or sampling error, and there is no power to compute. What can be wrong is (M1)'s fixed $n$, (M2) and its $b$, which section 6 of this file will take up with the decision.

*Proof.* (E1) to (E5) are finite sums of products of rationals, computed in exact arithmetic, and the maximum and minimum are over finite sets (Result 6). $\blacksquare$ Checked by `R9`: two runs of the rule's functions give identical fractions, and they equal `math_check.py`'s own implementation, written from this section and not imported.


## 5. Numbers

Every number `decision.md`, `summary.md`, `plain.md` and the findings line quote, recomputed by `math_check.py` `numbers` (rows `N ...`) from this file's own implementation and checked against `results.json` to the six decimals it stores.

| Quoted as | Formula | Key | Value |
|---|---|---|---|
| $k^\* = 12$, tolerance 0.208, false-alarm rate 0.063, drop | (E4), (E5), Result 7 | `decision` | 12, 0.208, 0.062602, `drop` |
| player flips alone: $k^\* = 8$, tolerance 0.142, rate 0.099 | (E4) for one model | `primary.models.player` | 8, 0.142, 0.098797 |
| flaw flips alone: $k^\* = 12$; interval flips: $k^\* = 3$ | (E4) for one model | `primary.models.flaw.k`, `.interval.k` | 12, 3 |
| the flaw model's worst rate stays at 0.49 from $k = 6$ to 11 | (E4) | `primary.models.flaw.rows[6..11].worst` | 0.4897 |
| at churn 0.05 and 0.20 the registered $k^\*$ is 12; player alone 5 and 8, interval 3 and 4 | (E5) at another $b$ | `sensitivity` | as quoted |
| a fall of 0.05 caught 0.002 to 0.148 at $k = 12$, 0.040 to 0.552 at $k = 8$ | (E6), over the three models | `detection` | as quoted |
| a fall of 0.10 caught 0.029 to 0.254 at $k = 12$; of 0.15, 0.163 to 0.369 | (E6) | `detection` | as quoted |
| the rule at $k = 12$ fails a run at coverage 35/60 = 0.583 or below | Result 1: $48 - I \ge 13$ | – | $I \le 35$ |
| other baseline counts from 39 to 54: $k^\*$ from 6 to 11 | (E5) at another $i_0$ | `table` | as quoted |
| 2,782 laws, as budgeted | count | `compute` | 2,782 of 2,782 |

Result 1 gives the failing set at $k = 12$: $|I - 48| \ge 13$. Upwards no run can get there ($I \le 60$), so the rule would fail exactly the runs with $I \le 35$, coverage 0.583 or below.

## 6. Assumptions that can fail

- **The unit of dependence: Results 3, 5 and 7, and the decision.** The decision turns on it, and on nothing else among the registered inputs. Player flips alone give $k^\* = 8$, which would have shipped 0.142. Flaw flips give 12, a drop, at every churn reported. The plateau of the flaw model's worst rate at 0.49 from $k = 6$ to 11 comes from its lattice. The worst split, $(12, 12, 12, 12, 0)$, has one flaw with nothing covered, and that flaw gains all 12 intervals with probability $g = 0.4$. A jump of 12 clears every slack below 12. The evidence (pre-registration, section 7) shows moves clustered by flaw but not whole flaws, from one version pair. So the true unit lies somewhere between the two models, and the worse of the two is not proven to bound a model in between (section 9 of the pre-registration). No registered sensitivity covers a partial within-flaw dependence, and none covers a change that moves every flaw at once, the kind of change `algo-2.0.0` was.
- **The churn $b = 0.10$: Results 2, 3, 7.** It was assumed by EXP-0001, never measured. Reported at 0.05 and 0.20: the registered $k^\*$ is 12 at both, so the decision does not depend on it within that range. The player model's $k^\*$ does move: 5, 8 and 8.
- **The fixed $n = 60$: Result 1 and (M1).** A change that drops some checkpoint estimates compares $I/n'$ with $n' < 60$, off the lattice. After the decision the rule is gone from CI, so this only matters for the computation's meaning, not for any gate.
- **The baseline count $i_0 = 48$.** The table gives $k^\*$ for 39 to 54. It ranges from 6 to 11, so a re-baseline could, under the registered model, have given a ship (any count from 39 to 41, or 52 to 54). The decision is for the installed baseline only.
- **Independence over units (M2).** The units' flips are independent. A shared factor across flaws, such as a prior change applied to every key, would add correlation between units and widen the law. The worse-of-both rule does not bound that either.
- **Exactness.** None. Every number above is a rational computed exactly and rounded only for display (Result 9), and an independent computation by the critic agreed to six decimals (`review.md`, part two).
