# EXP-0033: the maths

EXP-0033 has no sampling error. The null law of the CI coverage rule, under the model EXP-0001 registered for its tolerance, is a finite convolution, and `analysis.py` computes it exactly in rational arithmetic. So this file carries the experiment: it states the rule as the bench crate runs it, the model, the exact law, and why the worst split of the baseline's covered intervals bounds the false-alarm rate whatever the real split is. `math_check.py` checks each result symbolically, exhaustively on the lattice, and against a seeded simulation, and holds the rule's statement to the Rust source. Sections 5 and 6 are due with the decision.

## 1. Notation

| Symbol | Meaning | Unit | Source |
|---|---|---|---|
| $p = 15$ | flawed players in the smoke suite | players | `analysis.py` `PLAYERS`; `bench::suite` (three a flaw) |
| $r = 4$ | target intervals a player, one at each checkpoint (30, 45, 60, 80 games) | intervals | `CHECKPOINTS` |
| $n = pr = 60$ | target intervals in the suite | intervals | `N`; `bench/baseline.json` `metrics.coverage_samples` |
| $m = 0.8n = 48$ | the CI rule's target 0.8, in intervals | intervals | `CENTRE` |
| $i_0$ | covered intervals in the baseline (48 at coverage 0.8) | intervals | `BASELINE_HITS`; `bench/baseline.json` `metrics.coverage` |
| $c_0 = i_0/n$ | the baseline's coverage | share | – |
| $h_j$ | covered intervals of player $j$ in the baseline, $0 \le h_j \le r$, $\sum_j h_j = i_0$ | intervals | not stored; enumerated |
| $\mathbf h = (h_1, \dots, h_p)$ | a split of the baseline's covered intervals over the players | – | `mixes` |
| $\mathcal H(i_0)$ | every split with $\sum_j h_j = i_0$, as non-increasing tuples | – | `mixes` |
| $X_j$ | player $j$'s covered intervals after the change | intervals | `player_law` |
| $I = \sum_j X_j$ | the suite's covered intervals after the change ($c' = I/n$) | intervals | `law` |
| $b$ | churn: the chance a covered interval (or a player's covered set) is lost | probability | `CHURN` = 1/10 |
| $\ell$, $g$ | the loss and gain rates of the change | probability | `rates` |
| $\Delta$ | the true change in expected coverage; 0 under the null | share | `CHANGES` |
| $k$ | the rule's slack in intervals; tolerance $\tau_k = \operatorname{round}((k + \tfrac12)/n, 3)$ | intervals, share | `tolerance` |
| $T_k$ | the event that the CI rule fails the run at $\tau_k$ | – | `trips` |
| $\alpha = 0.20$ | the registered false-alarm rate | probability | `ALPHA` |
| $k^\*$ | the smallest $k$ with $\max_{\mathbf h} P(T_k) \le \alpha$ | intervals | `decide` |

The population is the smoke suite as CI runs it: fixed seeds, a deterministic pipeline, so two runs of one build give the same $I$. The randomness below is over algorithm changes, not over runs.

## 2. Model

**(M1) The rule.** `bench::results::regressions` (`backend/crates/bench/src/results.rs`) fails the coverage metric when

```math
\left|\tfrac{I}{n} - 0.8\right| > \left|\tfrac{i_0}{n} - 0.8\right| + \tau + 10^{-9},
```

with both coverages computed as a count over $n$ in IEEE double precision.

**(M2) The null: churn with no change in expected coverage** (EXP-0001's (M5), the model its section 8 calibrated the tolerance under). A change to the estimates is applied to the baseline's intervals, independently over players. *Player flips* (registered): player $j$ loses all $h_j$ covered intervals with probability $\ell$ and, independently, gains all $r - h_j$ missed ones with probability $g$. *Interval flips* (reported): each covered interval is lost with probability $\ell$ and each missed one gained with probability $g$, all independently. The rates are

```math
\Delta \ge 0:\ \ \ell = b,\ \ g = \frac{\Delta + b c_0}{1 - c_0}; \qquad
\Delta < 0:\ \ g = \frac{b c_0}{1 - c_0},\ \ \ell = b + \frac{|\Delta|}{c_0},
```

defined when $0 < c_0 < 1$ and both lie in $[0, 1]$. The null is $\Delta = 0$, $b = 0.10$.

**(M3) The split is unknown.** `bench/baseline.json` stores $i_0$ and $n$, not $\mathbf h$. Any $\mathbf h \in \mathcal H(i_0)$ is possible.

## 3. Estimators

Nothing is estimated: every quantity is computed exactly.

- **(E1) The law of a player** (`player_law`). Player flips: $X_j = h_j$ w.p. $(1-\ell)(1-g)$, $0$ w.p. $\ell(1-g)$, $r$ w.p. $(1-\ell)g$, $r - h_j$ w.p. $\ell g$ (outcomes that coincide add). Interval flips: $X_j \sim \operatorname{Bin}(h_j, 1-\ell) + \operatorname{Bin}(r - h_j, g)$, independent parts.
- **(E2) The law of the suite** (`law`): the convolution of the $p$ players' laws, in `fractions.Fraction`.
- **(E3) The trip rate** (`trip_rates`): $P(T_k \mid \mathbf h) = \sum_{x} P(I = x)\,\mathbf 1\{|x - m| - |i_0 - m| \ge k + 1\}$, for $k = 0, \dots, n$.
- **(E4) Over splits** (`over_mixes`): $W_k = \max_{\mathbf h \in \mathcal H(i_0)} P(T_k \mid \mathbf h)$ and $B_k = \min_{\mathbf h} P(T_k \mid \mathbf h)$.
- **(E5) The decision** (`decide`): $k^\* = \min\{k : W_k \le \alpha\}$, the tolerance $\tau_{k^\*}$ and its false-alarm rate $W_{k^\*}$.
- **(E6) Detection** (`run`, `detection`): $B_k$ and $W_k$ of (E4) at $\Delta \ne 0$, which bound the chance of failing a run whose expected coverage moved by $\Delta$.

## 4. Derivations and proofs

**Result 1 (the rule on the lattice).** For $n = 60$, integers $0 \le I, i_0 \le n$ and $0 \le k < n$, the floating-point rule (M1) at $\tau_k$ fails the run exactly when $|I - m| - |i_0 - m| \ge k + 1$.

*Proof.* Write $D = |I - m| - |i_0 - m|$, an integer, so the exact left side minus the first term on the right is $D/n$. Rounding to three decimals moves $(k + \tfrac12)/n$ by $e$ with $|e| \le 0.0005$, so $n\tau_k = k + \tfrac12 + ne$ with $|ne| \le 0.03$. The rule in exact arithmetic is $D > k + \tfrac12 + ne + n \cdot 10^{-9}$, whose right side lies in $[k + 0.47, k + 0.53]$, strictly between $k$ and $k + 1$; for an integer $D$ that is $D \ge k + 1$. Floating point adds an error of a few units in the last place to each term, below $10^{-15}$, against a margin of at least $0.47/n > 0.007$ on either side, so it cannot change the comparison. $\blacksquare$ Checked by `math_check.py` `R1`, exhaustively over every $(I, i_0, k)$ in IEEE doubles, the way the Rust computes them.

**Result 2 (the null keeps the expected coverage; a change moves it by $\Delta$).** Under (M2), in either flip model and for every split, $E[I] = i_0 + n\Delta$.

*Proof.* In both models each covered interval stays covered with probability $1 - \ell$ and each missed one becomes covered with probability $g$; the models differ only in the dependence. By linearity, $E[I] = i_0(1 - \ell) + (n - i_0)g$, whatever $\mathbf h$. For $\Delta \ge 0$: $(n - i_0)g = n(1 - c_0)(\Delta + bc_0)/(1 - c_0) = n\Delta + b i_0$, so $E[I] = i_0 - bi_0 + n\Delta + bi_0$. For $\Delta < 0$: $(n - i_0)g = bi_0$ and $i_0\ell = bi_0 + n|\Delta|$, so $E[I] = i_0 - n|\Delta| = i_0 + n\Delta$. $\blacksquare$ Checked by `R2` (sympy, both branches) and by simulation.

**Result 3 (the exact law).** Under (M2) the probability generating function of $I$ is

```math
G_I(t) = \prod_{j=1}^{p} G_j(t), \qquad
G_j^{\text{player}}(t) = \big((1-\ell)t^{h_j} + \ell\big)\big((1-g) + g\,t^{r - h_j}\big), \qquad
G_j^{\text{interval}}(t) = \big(\ell + (1-\ell)t\big)^{h_j}\big((1-g) + g\,t\big)^{r - h_j},
```

so (E2) is the law of $I$ and (E3) is $P(T_k \mid \mathbf h)$ exactly.

*Proof.* Under player flips $X_j = h_j L_j + (r - h_j) A_j$ with $L_j \sim \operatorname{Bernoulli}(1 - \ell)$ (kept) and $A_j \sim \operatorname{Bernoulli}(g)$ (gained) independent, so $G_j(t) = E[t^{h_j L_j}]E[t^{(r-h_j)A_j}]$, the product shown; expanding it gives the four-point law of (E1). Under interval flips $X_j$ is a sum of $r$ independent Bernoulli variables, $h_j$ with mean $1 - \ell$ and $r - h_j$ with mean $g$, whose generating functions multiply. The players are independent (M2), so $G_I$ is the product over $j$, and the coefficient of $t^x$ is $P(I = x)$, which is the convolution (E2). (E3) sums those coefficients over the set Result 1 shows to be $T_k$. Every rate is rational ($b = 1/10$, $c_0 = 4/5$, $g = 2/5$ under the null), so the sums are exact in `Fraction`. $\blacksquare$ Checked by `R3`: the convolution against the sympy expansion of $G_I$, and against a seeded simulation of (M2).

**Result 4 (interval flips do not depend on the split).** Under interval flips $I \sim \operatorname{Bin}(i_0, 1 - \ell) + \operatorname{Bin}(n - i_0, g)$, independent, for every $\mathbf h \in \mathcal H(i_0)$.

*Proof.* By Result 3, $G_I(t) = (\ell + (1-\ell)t)^{\sum_j h_j}((1-g) + gt)^{\sum_j (r - h_j)} = (\ell + (1-\ell)t)^{i_0}((1-g) + gt)^{n - i_0}$, the product of the two binomial generating functions. $\blacksquare$ So EXP-0001's interval-flip rate of 0.19 holds for every split, while its player-flip rates (0.40 and 0.70) depend on the split. Checked by `R4` (symbolic, and the convolution equal across every split).

**Result 5 (why the split matters under player flips).** Under player flips,

```math
\operatorname{Var}[I \mid \mathbf h] = \ell(1-\ell)\sum_j h_j^2 + g(1-g)\sum_j (r - h_j)^2,
```

while under interval flips $\operatorname{Var}[I] = i_0\ell(1-\ell) + (n - i_0)g(1-g)$. For a fixed $i_0$, both sums of squares are largest when the covered intervals are packed into as few players as possible.

*Proof.* $X_j = h_jL_j + (r - h_j)A_j$ with $L_j$, $A_j$ independent Bernoulli variables, so $\operatorname{Var}X_j = h_j^2\ell(1-\ell) + (r-h_j)^2 g(1-g)$, and the players are independent. Under interval flips the $r$ terms of a player are independent Bernoulli variables, whose variances add to $h_j\ell(1-\ell) + (r - h_j)g(1-g)$, linear in $h_j$. For the last claim: $\sum_j h_j^2$ with $\sum_j h_j = i_0$ and $0 \le h_j \le r$ is a convex function maximised at a vertex of the box, where every $h_j$ is $0$ or $r$ but at most one; the same holds for $\sum_j(r - h_j)^2$, since $r - h_j$ ranges over the same box with a fixed sum. $\blacksquare$ Checked by `R5` (symbolic, and over every split at $i_0 = 48$). The spread, not the mean, decides the trip rate, which is why the registered rule is calibrated at the worst split, not at an average one.

**Result 6 (the enumeration is complete).** `mixes` returns every element of $\mathcal H(i_0)$ once: their number is the coefficient of $q^{i_0}$ in the Gaussian binomial coefficient $\binom{p + r}{r}_q$.

*Proof.* A non-increasing tuple of $p$ integers in $[0, r]$ is a partition whose Young diagram fits in a $p \times r$ box, and the generating function of such partitions by their size is $\binom{p + r}{r}_q$ (Andrews, *The Theory of Partitions*, Theorem 3.1). `mixes` builds exactly the non-increasing tuples (each entry at most the previous one and at most $r$) whose sum is $i_0$, pruning only branches that cannot reach $i_0$. $\blacksquare$ Checked by `R6` for every $i_0$ from 0 to 60.

**Result 7 (the worst split bounds the gate, and $k^\*$ exists).** $P(T_k \mid \mathbf h)$ is non-increasing in $k$ for every $\mathbf h$, so $W_k$ is non-increasing, $W_n = 0$, and $k^\*$ exists. For the installed baseline, whatever its unknown split, the rule at $\tau_{k^\*}$ fails a null run with probability at most $W_{k^\*} \le \alpha$; so does the rule at any $k \ge k^\*$.

*Proof.* By Result 1, $T_{k+1} = \{D \ge k + 2\} \subseteq \{D \ge k + 1\} = T_k$, so each probability is non-increasing, and the maximum of non-increasing functions is non-increasing. $D \le |I - m| \le m = 48 < n + 1$, so $T_n$ is empty and $W_n = 0 \le \alpha$. The real split is some $\mathbf h \in \mathcal H(i_0)$ (M3), complete by Result 6, so its rate is at most the maximum. $\blacksquare$ Checked by `R7`.

**Result 8 (the absolute band is the rule at $k = 9$).** At $i_0 = 48$, $n = 60$, the scorecard's band $0.65 \le c' \le 0.95$ (`THRESHOLDS`, inclusive) holds exactly when $39 \le I \le 57$, that is when $|I - 48| \le 9$: the rule (M1) passes at $\tau_9$ on exactly the same runs. So a $k^\* \ge 9$ means the paired comparison at the registered rate is no tighter than the band.

*Proof.* $0.65 \cdot 60 = 39$ and $0.95 \cdot 60 = 57$, and $57 - 48 = 48 - 39 = 9$. In floating point, $I/60$ is the correctly rounded quotient, so $39/60$ and $57/60$ are the same doubles as the literals 0.65 and 0.95, and the inclusive comparison keeps both ends. Result 1 at $i_0 = 48$ gives the rule's pass set $|I - 48| \le 9$. $\blacksquare$ Checked by `R8`, exhaustively in IEEE doubles.

**Result 9 (the decision has no error but the model's).** $k^\*$, $\tau_{k^\*}$ and $W_{k^\*}$ are deterministic functions of $(p, r, i_0, b, \alpha)$; the decision rule of section 9 of the pre-registration has no Monte Carlo or sampling error, and no power to compute. What can be wrong is (M2) and its $b$, which section 6 of this file will take with the decision.

*Proof.* (E1) to (E5) are finite sums of products of rationals, computed in exact arithmetic, and the maximum and minimum are over a finite set (Result 6). $\blacksquare$ Checked by `R9`: two runs of the rule's functions give identical fractions, and they equal `math_check.py`'s own implementation, written from this section and not imported.

## 5. Numbers

Due with the decision.

## 6. Assumptions that can fail

Due with the decision.
