# EXP-0041: the maths

Sections 1 to 4 are committed before the freeze (ADR 0118); sections 5 and 6 come with the decision. `math_check.py` checks every result below in the lab image. It calls no algorithm and prints no share or recall of the run.

## 1. Notation

- $\kappa$ ranges over the seventeen rankable keys (`RANKABLE`). On a lab profile only the five generator keys have a series: W1, W4.missed, W7.traps, W9b and W5 (EXP-0002). They are the live keys.
- For a key with an `ok` estimate, the posterior is $\text{Beta}(a, b)$ (A5). Its CDF is $F$, its mean $\hat m = a/(a + b)$, and the benchmark's median is $\nu$. The surrogate is $p = F(\nu) = 1 - \text{confidence}$ (A6). A key that is not `ok` has $p = 1$.
- $m = 17$ is the family size, and $p_{(1)} \le \dots \le p_{(m)}$ are the sorted surrogates, with ties broken by position.
- A rule $\phi$ selects a set $S_\phi$. An estimate is **credible** under $\phi$ when it is `ok`, is in $S_\phi$, and has an excess of at least $f = 0.02$. It is **ranked** when it is credible and claimable: it meets its minimum evidence and has priority $> 0$ (`claimable_weakness`).
- The grid $G$ has seventeen rules: `per_key` at $\ell \in \{0.8, 0.85, 0.9, 0.92, 0.94, 0.95, 0.96, 0.98, 0.99\}$, and `holm` and `bh` at $\alpha, q \in \{0.05, 0.1, 0.2, 0.3\}$. The champion is $\phi^* = $ `per_key-0.8`. The candidates are $C = \{$`holm-0.3`, `bh-0.3`$\}$, and $K = |C| = 2$.
- Clean arm: $N = 12{,}288$ players at 30 games. $X_\phi$ counts the players with any ranked key under $\phi$, and $x_\phi = X_\phi/N$.
- Guard arm: five flaw types $t$, with $M = 1{,}536$ players each at 80 games. A hit is the flawed key in the top two of the ranked list. $T_{\phi,t} = (n_{11}, n_{10}, n_{01}, n_{00})$ is the paired table of $\phi$ against $\phi^*$, with $\phi$'s hit first. The point loss is $y_{\phi,t} = (n_{01} - n_{10})/M$, and $y_\phi = \max_t y_{\phi,t}$.
- $D = 0.05$ (D3), and $\delta = 0.10$ (the margin).

## 2. Model

(M0) The players are EXP-0002's generator at $\rho = 1$ for clean players. A flawed player has one key at $\theta_t$ (Result 7), with every other key at the peers' rate. Players are independent. The rules all read the same estimates: one `cli lab profile` call under the champion's prior and excess, then `cli lab rank` with each rule's spec. So the paired tables are paired by construction.

(M1) The planning model (power.py, `estimate`) transcribes each live key's estimate from `priority.rs` and `posterior.rs`:

- the recency weights of two games a day, with a half-life of 60 days;
- the Kish effective count, divided by the Pearson dispersion clamped to $[1, 10]$;
- the prior $\{\text{pooled}, \min(n_0, 2n/g)\}$;
- the shape floor;
- $p = I_\nu(a, b)$, the excess $\max(0, \hat m - \nu)\cdot(\text{chances}/g)\cdot \text{epl}$, the minimum evidence, and the priority $\text{excess}\cdot\text{trainability}\cdot(1 - p)$.

It then applies each rule as `flag_family` does. It is a planning model: the run measures what it predicts.

## 3. Estimators

- $x_\phi$, with its two-sided Clopper–Pearson interval. For the primary the level is $1 - 0.05/K = 0.975$, so the upper end is one-sided at $0.0125$. Elsewhere the level is 0.95.
- $d_{\phi,t} = -y_{\phi,t}$, with its two-sided Newcombe (method 10) interval at $1 - 0.10/K = 0.95$. The lower end is one-sided at $0.025$.
- The frontier $\mathcal F = \{(x_\phi, y_\phi) : \phi \in G\}$ has:
  - the Pareto set, the rules not dominated in both coordinates;
  - $x^\dagger = \min\{x_\phi : y_\phi < \delta\}$, the least clean share within the margin;
  - $y^\dagger = \min\{y_\phi : x_\phi \le D\}$, the least worst loss at D3;
  - `in_reach` $= \exists \phi \in G: x_\phi \le D \wedge y_\phi < \delta$.

  All four are point estimates.

## 4. Derivations and proofs

**Result 1 (per_key is a threshold on the same surrogate).** For a continuous Beta posterior and $\ell \in (0, 1)$, `per_key` at $\ell$ selects $\kappa$ iff $\hat m > \nu$ and $p < (1 - \ell)/2$.

*Proof.* `lower_bound` is $L_\ell = \min(q_{(1-\ell)/2}, \hat m)$, so $L_\ell > \nu$ iff $\hat m > \nu$ and $q_{(1-\ell)/2} > \nu$. $F$ is continuous and strictly increasing on $(0, 1)$, so $q_u > \nu$ iff $F(\nu) < u$. $\blacksquare$

So the grid's `per_key` rules are per-key tests at one-sided $0.1, 0.075, 0.05, 0.04, 0.03, 0.025, 0.02, 0.01, 0.005$. The family rules test the same $p$ against $\alpha/(m - i + 1)$ or $iq/m$.

**Result 2 (the lab's family).** On every lab profile $m = 17$. The twelve keys without a series have $p = 1$ and are never selected by `holm` or `bh` at a level below 1. Under Holm, $S \ne \emptyset$ iff $p_{(1)} \le \alpha/17$, and the live keys meet the thresholds $\alpha/17, \alpha/16, \dots, \alpha/13$. Under BH they meet $kq/17$, $k \le 5$.

*Proof.* `compute_estimates` returns one estimate per binomial key, and `RANKABLE` is exactly the binomial keys (`constants.rs` test). A key with no points has no event, so its reason is not `ok` and its $p = 1$. Since $1 > \alpha \ge \alpha/(m - i + 1)$ and $1 > q \ge kq/m$ for $k \le m$, a $p$ of 1 never passes. So it sorts last and never extends a selection. Holm stops at the first failure, so it selects something iff rank 1 passes. $\blacksquare$

At 30 games only W1 and W9b are usually claimable. W4.missed has 30 expected chances against a minimum of 40, W7.traps exactly 30, and W5 meets its 15 with probability 0.1754. The family still counts 17.

**Result 3 (nesting).** On one profile:

- (a) $S_{\text{holm}(\alpha)} \subseteq S_{\text{bh}(\alpha)}$;
- (b) the selections grow with $\alpha$, with $q$, and as $\ell$ falls.

The ranked sets inherit (a) and (b), so $x_\phi$ is monotone along each, and $x_{\text{holm}(\alpha)} \le x_{\text{bh}(\alpha)}$ player by player. Recall at 2 is not monotone: an extra flag on another key can push the flawed key to third.

*Proof.* (a) For $1 \le i \le m$, $i(m - i + 1) - m = (i - 1)(m - i) \ge 0$, so $\alpha/(m - i + 1) \le i\alpha/m$. If Holm selects $p_{(1)}, \dots, p_{(j)}$, then $p_{(j)} \le j\alpha/m$, so BH's largest passing rank is at least $j$. (b) Every threshold rises with the level, and by Result 1 `per_key`'s threshold $(1 - \ell)/2$ falls in $\ell$. The floor and claimability are the same filter under every rule. $\blacksquare$

**Result 4 (the focus gate).** A credible estimate has confidence at least $1 - \alpha$ under `holm`, at least $1 - q$ under `bh`, and above $(1 + \ell)/2$ under `per_key`. So every rule of $G$ meets the focus gate, `FOCUS_MIN_CONFIDENCE` = 0.7 (`ai/src/validator/focus.rs`). For a family rule, 0.3 is the largest level that guarantees it on a production profile with all seventeen keys live.

*Proof.* Holm: a selected $p_{(i)} \le \alpha/(m - i + 1) \le \alpha$. BH: $p_{(i)} \le p_{(k)} \le kq/m \le q$. `per_key`: Result 1 gives $p < (1 - \ell)/2$. Tightness: the family $p_{(i)} = \alpha/(m - i + 1)$ is selected whole by Holm, and its last member has confidence exactly $1 - \alpha$, which meets $\ge 0.7$ iff $\alpha \le 0.3$. BH's family $p_{(i)} = iq/m$ is the same. $\blacksquare$

The candidates sit at 0.3 because the planning model puts every family rule's clean share far below D3 (Result 8). So the candidate with the least detection loss the gate allows is the one at its limit.

**Result 5 (the frontier decides only when no candidate ships, and a ship implies it is in reach).** If `decide` returns "ship" for $c$, then $c$ is in reach: $x_c \le D$ and $y_c < \delta$.

*Proof.* A Clopper–Pearson upper end is at least $X/N$. A Newcombe lower end is $d - \sqrt{\cdot} \le d = -y_{c,t}$. So if the upper end is at most $D$ and every lower end is above $-\delta$, then $x_c \le D$ and every $y_{c,t} < \delta$. $\blacksquare$

The three outcomes therefore partition the sample space: "ship" (in reach, by a candidate), "reachable, not by a candidate", and "out of reach".

**Result 6 (the errors).**

(a) The primary. For a true share $\pi \ge D$:

```math
P(\text{upper}_{0.975} \le D) = P(X \le x^*) \le P_D(X \le x^*) \le 0.0125 ,
```

where $x^* = \max\{x : P_D(X \le x) \le 0.0125\}$. The Clopper–Pearson upper end is at most $D$ iff $P_D(X \le x) \le 0.0125$, and $P_\pi(X \le x)$ falls in $\pi$. At $N = 12{,}288$, $x^* = 560$ and $P_{0.05}(X \le 560) = 0.0120$.

(b) The guard. Newcombe's interval is approximate. With one type at a pure loss of exactly $\delta$ and the others at none, the simulated pass rate at $M = 1{,}536$ is 0.021 to 0.034 across types, against the nominal 0.025. W5 is highest, at its reference recall of about 0.73. The guard is an intersection over types, so it passes a candidate with some type at a loss of at least $\delta$ no more often than that type's test does (Berger 1982).

(c) Overall. A candidate that fails either standard ships with probability at most $\max(0.0125, 0.034) = 0.034$. Bonferroni over the two candidates gives at most 0.067 for shipping any failing candidate; the nominal figure is 0.05.

(d) The frontier's verdict is a point classification with no error control. It moves no algorithm: both of its outcomes hand a question to a person or a follow-up. Result 9 gives its precision.

**Result 7 (the flaw rates).** The flawed rate whose true excess is $e = 0.06$ points a game is $\theta_t = \nu_t + e/(\bar c_t\,\text{epl}_t)$. The mean chances a game $\bar c$ are 53, 10.6 ($= 31.8/3$), 1, 1 and 0.4; epl is 0.3 for peer rows and 1.0 for W5. So:

| Type | $\theta - \nu$ |
|---|---|
| W1 | $0.06/15.9 = 0.003774$ |
| W9b | $0.06/3.18 = 0.018868$ |
| W4.missed | $0.2$ |
| W7.traps | $0.2$ |
| W5 | $0.15$ |

In B2, $\theta$ is 0.007774, 0.038868, 0.5, 0.3 and 0.3. In B1 and B3 the peers' rate moves by its odds factor and $\theta$ moves with it (`analysis.flaw_theta`).

*Proof.* Solve $(\theta - \nu)\,\bar c\,\text{epl} = e$, with the generator's chance laws for $\bar c$. $\blacksquare$

**Result 8 (the planning model's predictions; provisional).** These figures come from a Node port of (M1) with its own generator draws: 120,000 clean players and 2,000 flawed players a type and cell. That run was scratch, outside the repository. `power.py`, which is the registered computation, has not yet run (preregistration, section 6). They are replaced by `power.json` before the freeze.

- Calibration. The model's champion share is 0.1338, against EXP-0040's measured 1,645 of 12,288 (0.1339). Per key: W1 0.0623 (measured 0.0634), W9b 0.0613 (0.0610), W5 0.0121 (0.0125), W4.missed 0.0037 (0.0038), W7.traps 0 (0).
- Clean shares at 30 games:
  - `per_key` 0.85: 0.099; 0.9: 0.063; 0.92: 0.050; 0.94: 0.037; 0.96: 0.024; 0.99: 0.005.
  - `holm` at 0.05, 0.1, 0.2 and 0.3: 0.003, 0.006, 0.013, 0.021.
  - `bh` at the same levels: 0.003, 0.007, 0.014, 0.023.
- Worst losses at 80 games, all on W5:

  | Rule | Worst loss | W1 | W9b |
  |---|---|---|---|
  | `per_key-0.85` | 0.048 | | |
  | `per_key-0.9` | 0.115 | 0.057 | 0.054 |
  | `per_key-0.92` | 0.153 | 0.075 | 0.075 |
  | `per_key-0.94` | 0.202 | 0.102 | 0.104 |
  | `holm-0.3` | 0.282 | 0.155 | 0.160 |
  | `bh-0.3` | 0.270 | 0.148 | 0.154 |

  The champion's model recalls at 80 games are W1 0.927, W9b 0.922, W4.missed 0.983, W7.traps 0.988 and W5 0.733 (EXP-0040 measured W5 at 0.736).
- So on the model $x^\dagger \approx 0.099$ (`per_key-0.85`) and $y^\dagger \approx 0.15$ (`per_key-0.92`, at 0.0502, just above $D$; `per_key-0.94` gives 0.20). Read over the four types without W5, `per_key-0.92` is on the edge: 0.050 against 0.075.

Why the family rules overshoot (Results 1 and 2): Holm's first step tests $p$ against $\alpha/17$. In the lab about two keys are claimable at 30 games, so $\alpha$ is spread over seventeen tests of which two can fire. The share at `holm-0.3` (first threshold 0.0176) sits between `per_key-0.96` (0.02) and `per_key-0.98` (0.01), and so does its loss.

**Result 9 (the frontier's precision).** At $N = 12{,}288$ a share near 0.05 has a standard error of $\sqrt{0.05 \cdot 0.95/N} = 0.00197$. A rule whose true share is 0.004 or more from $D$ is put on the right side with probability at least $\Phi(2.03) = 0.979$. At $M = 1{,}536$, a loss near 0.15 that is all one-way discordance has a standard error of at most $\sqrt{0.15/M} = 0.0099$ (the variance of $(n_{01} - n_{10})/M$ is at most $(p_{01} + p_{10})/M$). A worst loss 0.02 from $\delta$ is classified rightly with probability at least about $\Phi(2.0) = 0.977$ for that type.

**Result 10 (the lab's family against production's).** Suppose the surrogates were valid and independent. Under the null, a lab clean player is selected by Holm with probability at most $\sum_{\text{live}} P(p \le \alpha/17) \le 5\alpha/17$. In practice it is about $2\alpha/17$, from two claimable keys. A production profile with up to 17 live keys gets up to $\alpha$. The same holds for `per_key`: more live keys, more chances. So the lab's $x_\phi$ is a lower bound on a production clean player's share under every rule. The rules compare on the same footing, but D3's absolute reading is the lab's, as EXP-0013 defines D3.

*Proof.* The union bound, and Result 2. $\blacksquare$

## 5. Numbers

With the decision.

## 6. Assumptions that can fail

With the decision. Named now, so the run is read against them:

- the planning model's W5 loss. If it is 40% too large, "out of reach" falls from about 1.0 to 0.62;
- Newcombe's approximation at a reference recall near 0.73 (Result 6b);
- the surrogate's validity (A6(d));
- the lab's five live keys against production's seventeen (Result 10).
