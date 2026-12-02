# EXP-0013: the maths

EXP-0013 counts clean players shown a weakness and reads the count through one exact interval. This file states the model of the count, the interval and the rule, and proves the rule's error at the target and its power at the minimum effect: exactly when every cell flags at one rate, and as bounds when the six cells flag at different rates. It also shows which keys can pass their minimum evidence at each checkpoint, which the rivals of the pre-registration rest on. `math_check.py` checks each result symbolically, on dense grids, against a seeded simulation and against `power.json`; none of its checks prints a share of flagged players. Sections 5 and 6 are due with the decision.

## 1. Notation

| Symbol | Meaning | Unit | Source |
|---|---|---|---|
| $C = 6$, $m = 129$ | cells (3 bands, 2 dispersions), and players a cell | cells, players | `analysis.py` `cells`, `PLAYERS_PER_CELL` |
| $N = Cm = 774$ | clean players | players | – |
| $g \in \{30, 60, 120\}$ | the checkpoint: a player's first $g$ games | games | `CHECKPOINTS` |
| $F_{i,g}$ | 1 when player $i$'s ranked list at $g$ games is not empty, else 0 | – | `run_players`, `flagged` |
| $X_g = \sum_i F_{i,g}$ | the count of flagged players at $g$ | players | `summarise` |
| $\hat p_g = X_g / N$ | the share flagged | share | `share` |
| $p_i = P(F_{i,30} = 1)$, $p_c$ | player $i$'s chance of a flag at 30 games, and its cell's | probability | – |
| $\bar p = \frac1N \sum_i p_i = \frac1C \sum_c p_c$ | the estimand: the mean chance over the equal cells | probability | – |
| $t = 0.05$ | the target, ADR 0119's D3 | share | `TARGET` |
| $\alpha = 0.05$, $\alpha' = 0.025$ | one minus the level of the decision interval, and of each secondary's | – | `LEVEL`, `SECONDARY_LEVEL` |
| $B(x; n, p)$ | the binomial distribution function $P(\operatorname{Bin}(n, p) \le x)$ | probability | `scipy.stats.binom` |
| $I_p(a, b)$ | the regularised incomplete beta function | – | `scipy.stats.beta.cdf` |
| $L(x)$, $U(x)$ | the Clopper-Pearson bounds at count $x$ | share | `clopper_pearson` |
| $c^\*$, $r^\*$ | the largest count the rule holds at, and the smallest it raises at | players | `power.json` `registered` |
| $\delta = 0.025$ | the minimum effect | share | pre-registration, section 5 |

The population is the clean players of EXP-0002's generator at $\rho = 1$ (pre-registration, section 7). The randomness is over the seeded draws of their games.

## 2. Model

**(M1) Players are independent.** Each player's games are drawn from their cell's seeded stream, one player after another, and the flag is a deterministic function of the player's own draws: the production profile and ranking of their series, with exact peer rows that do not depend on any other player. So within a cell the $F_{i,g}$ are independent and identically distributed, and across cells independent:

```math
F_{i,30} \sim \operatorname{Bernoulli}(p_{c(i)}) \text{ independently}, \qquad
X_{30} = \sum_{i=1}^{N} F_{i,30}.
```

$X_{30}$ is binomial when the $p_c$ are equal, and a Poisson-binomial sum otherwise.

**(M2) The checkpoints are nested.** $F_{i,30}$, $F_{i,60}$ and $F_{i,120}$ come from the first 30, 60 and 120 of one player's games, so they are dependent and are never pooled. Nothing below assumes anything about that dependence.

**(M3) The minimum evidence.** An estimate can rank only when its raw chances in the window reach `min_evidence(key)` (`backend/crates/profile-core/src/constants.rs`): 1,000 for W1, 40 for W4.missed, W7.traps and W9b, 15 for W5. The generator gives W1 Poisson(53) chances a game; W4.missed Poisson(1); W7.traps exactly one; W9b, with probability $\tfrac13$, Poisson(31.8), else none; W5 one with probability 0.4. Every game of 120 is inside the 183-day window, so a player's chances at $g$ games are the sum of their first $g$ games'.

## 3. Estimators

The share $\hat p_g = X_g / N$ (`analysis.py` `share`). The Clopper-Pearson bounds at level $1 - \alpha$ (`clopper_pearson`), with $L(0) = 0$ and $U(N) = 1$:

```math
L(x) = I^{-1}_{\alpha/2}(x, N - x + 1), \qquad
U(x) = I^{-1}_{1 - \alpha/2}(x + 1, N - x),
```

where $I^{-1}_q(a, b)$ is the $q$ quantile of $\operatorname{Beta}(a, b)$. The rule (`decide`) on the 30-game count:

```math
\text{raise if } L(X_{30}) > t, \qquad \text{hold if } U(X_{30}) \le t, \qquad \text{need more data otherwise.}
```

The secondaries at 60 and 120 games use the same bounds at level $1 - \alpha'$. The Wilson interval is reported beside each (`rematch_lab.stats.wilson`) and decides nothing.

## 4. Derivations and proofs

**Result 1 (the share).** $E[\hat p_{30}] = \bar p$ and $\operatorname{Var}[\hat p_{30}] = \frac{1}{N^2}\sum_i p_i(1 - p_i) \le \bar p (1 - \bar p)/N$, with equality exactly when every $p_i$ is $\bar p$.

*Proof.* Linearity gives the mean. By (M1) the variances add: $\operatorname{Var}[X_{30}] = \sum_i p_i (1 - p_i)$. Then

```math
N \bar p (1 - \bar p) - \sum_i p_i (1 - p_i) = \sum_i p_i^2 - N \bar p^2 = \sum_i (p_i - \bar p)^2 \ge 0 ,
```

which is zero exactly when every $p_i = \bar p$. $\blacksquare$ Checked by `math_check.py` `R1`.

**Result 2 (the rule as two binomial tests).** (a) $U(x) \le t$ if and only if $B(x; N, t) \le \alpha/2$, and $L(x) > t$ if and only if $1 - B(x - 1; N, t) < \alpha/2$. (b) So the rule holds exactly at the counts $x \le c^\*$ and raises exactly at $x \ge r^\*$, where

```math
c^* = \max\{x : B(x; N, t) \le \alpha/2\}, \qquad r^* = \min\{x : 1 - B(x - 1; N, t) < \alpha/2\},
```

and $c^\* < r^\*$, so no count is both.

*Proof.* (a) The binomial and beta distributions are tied by $B(x; N, p) = 1 - I_p(x + 1, N - x)$ for $0 \le x < N$ (integrate the beta density by parts $N - x$ times; a standard identity, Johnson, Kemp and Kotz 2005, 3.8). As a function of $p$, $I_p(x + 1, N - x)$ is a distribution function, strictly increasing on $(0, 1)$, so $B(x; N, p)$ is strictly decreasing in $p$, and $U(x)$ is the unique $p$ with $B(x; N, p) = \alpha/2$. Since $B(x; N, \cdot)$ decreases, $U(x) \le t$ if and only if $B(x; N, t) \le B(x; N, U(x)) = \alpha/2$. For $x = N$, $U(N) = 1 > t$ and $B(N; N, t) = 1 > \alpha/2$, so the equivalence holds there too. Likewise $P_p(X \ge x) = I_p(x, N - x + 1)$ for $x \ge 1$ is strictly increasing in $p$, and $L(x)$ is the $p$ at which it equals $\alpha/2$; so $L(x) > t$ if and only if $P_t(X \ge x) < \alpha/2$. For $x = 0$, $L(0) = 0 \le t$ and $P_t(X \ge 0) = 1$, which agree.

(b) $B(x; N, t)$ increases with $x$, so the counts with $B(x; N, t) \le \alpha/2$ are $0, \dots, c^\*$; $P_t(X \ge x)$ decreases with $x$, so the counts with $P_t(X \ge x) < \alpha/2$ are $r^\*, \dots, N$. If $x \le c^\*$, then $P_t(X \ge x) = 1 - B(x - 1; N, t) \ge 1 - B(x; N, t) \ge 1 - \alpha/2 > \alpha/2$, so $x < r^\*$. $\blacksquare$ Checked by `math_check.py` `R2`, which also finds $c^\* = 26$ and $r^\* = 52$ at $N = 774$ and holds `analysis.py`'s `decide` to them at every count.

**Result 3 (the error at the target, equal cells).** When every $p_i = p$: if $p \ge t$, the rule holds with probability at most $\alpha/2 = 0.025$; if $p \le t$, it raises with probability below $0.025$. At $N = 774$ and $p = t$ these are $B(26; 774, 0.05) = 0.0178$ and $1 - B(51; 774, 0.05) = 0.0208$.

*Proof.* By Result 2 and $B(c^\*; N, \cdot)$ decreasing, $P_p(\text{hold}) = B(c^\*; N, p) \le B(c^\*; N, t) \le \alpha/2$ for $p \ge t$. And $P_p(X \ge r^\*)$ increases in $p$, so for $p \le t$, $P_p(\text{raise}) \le P_t(X \ge r^\*) < \alpha/2$. $\blacksquare$ Checked by `math_check.py` `R3` on a grid of $p$.

**Result 4 (unequal cells).** Let the $p_i$ differ, with mean $\bar p$. At $N = 774$:

- (a) if $\bar p \ge t$, the rule holds with probability at most $B(c^\*; N, \bar p) \le 0.025$;
- (b) if $\bar p \le t$, it raises with probability at most $1 - B(r^\* - 1; N, \bar p) < 0.025$;
- (c) at $\bar p = t - \delta = 0.025$ it holds with probability at least $B(c^\*; N, 0.025)$, and at $\bar p = t + \delta = 0.075$ it raises with probability at least $1 - B(r^\* - 1; N, 0.075)$.

So cells that flag at different rates can only lower the error and raise the power against the equal-rate case of Result 3.

*Proof.* Hoeffding (1956, Theorem 4): for a sum $S$ of $N$ independent Bernoulli variables with mean chance $\bar p$, and integers $b$, $c$,

```math
P(S \ge b) \ge P(\operatorname{Bin}(N, \bar p) \ge b) \ \text{ if } 0 \le b \le N \bar p - 1, \qquad
P(S \le c) \ge B(c; N, \bar p) \ \text{ if } N \bar p + 1 \le c \le N .
```

Its condition is independence, which (M1) gives. (a) Take $b = c^\* + 1 = 27$. For $\bar p \ge t$, $N\bar p - 1 \ge 774 \times 0.05 - 1 = 37.7 \ge 27$, so $P(\text{hold}) = 1 - P(S \ge 27) \le B(26; N, \bar p) \le 0.025$ by Result 3. (b) Take $c = r^\* - 1 = 51$. For $\bar p \le t$, $N \bar p + 1 \le 39.7 \le 51$, so $P(\text{raise}) = 1 - P(S \le 51) \le 1 - B(51; N, \bar p) < 0.025$. (c) At $\bar p = 0.025$, $N\bar p + 1 = 20.35 \le 26 = c^\*$, so $P(\text{hold}) = P(S \le 26) \ge B(26; N, 0.025)$. At $\bar p = 0.075$, $N \bar p - 1 = 57.05 \ge 52 = r^\*$, so $P(\text{raise}) = P(S \ge 52) \ge P(\operatorname{Bin}(N, 0.075) \ge 52)$. $\blacksquare$ Checked by `math_check.py` `R4`: Hoeffding's two inequalities on exact Poisson-binomial laws of random chances, the four conditions at $N = 774$, and a seeded simulation of six unequal cells.

**Result 5 (the sample size).** At $N = 774$ the rule holds with probability $B(26; 774, 0.025) = 0.9446$ at $\bar p = 0.025$ and raises with probability $1 - B(51; 774, 0.075) = 0.8133$ at $\bar p = 0.075$, both at least the target power 0.80, and by Result 4 at least that with unequal cells. Over the multiples of 6 from 300 to 2,100, the smallest $N$ that reaches 0.80 at both ends is 744, and 774 is the smallest from which every larger $N$ does. For a minimum effect of 0.02 that $N$ is 1,158, and for 0.03 it is 552.

*Proof.* By Results 2 and 3 each probability is a binomial sum at the $c^\*$ and $r^\*$ of each $N$, computed exactly. $\blacksquare$ Checked by `math_check.py` `R5`, which computes $c^\*$ and $r^\*$ from the binomial law for every $N$ on the grid, independently of `decide`, and compares the figures with `power.json`.

**Result 6 (the secondaries).** With every cell at one rate, at level $1 - \alpha'$ each of the 60- and 120-game intervals wrongly lies wholly above or wholly at or below the target with probability at most $\alpha'/2 = 0.0125$ on each side, and the chance that either does, on a given side, is at most 0.025.

*Proof.* Result 3 with $\alpha'$ in place of $\alpha$, then the union bound over the two checkpoints, which needs no assumption on their dependence (M2). For unequal cells Result 4's argument applies wherever its conditions hold at the secondaries' cut points; `math_check.py` does not check them, and the secondaries decide nothing. $\blacksquare$ Checked by `math_check.py` `R6`.

**Result 7 (who can pass the minimum evidence).** Under (M3): at 30 games W7.traps has 30 chances, below its 40, so it never ranks; W4.missed reaches 40 with probability $P(\operatorname{Poisson}(30) \ge 40) = 0.0463$ and W5 reaches 15 with probability $P(\operatorname{Bin}(30, 0.4) \ge 15) = 0.1754$; W1 falls short of 1,000 and W9b of 40 with probability below $10^{-4}$. At 60 games every key reaches its minimum with probability above 0.99.

*Proof.* W1's chances in $g$ games are $\operatorname{Poisson}(53g)$, and W4.missed's $\operatorname{Poisson}(g)$, sums of independent Poisson counts. W5's are $\operatorname{Bin}(g, 0.4)$. W9b's are $\operatorname{Poisson}(31.8K)$ given $K \sim \operatorname{Bin}(g, \tfrac13)$ games that reach the low clock, so $P(\text{below } 40) = \sum_k P(K = k)\, P(\operatorname{Poisson}(31.8k) < 40)$. Each probability is then a finite sum. $\blacksquare$ Checked by `math_check.py` `R7`. This is why the pre-registration's rivals read the per-key shares: at 30 games only W1 and W9b are past the minimum evidence, and three keys are held back by it.

**Result 8 (the rule with its one follow-up).** Section 9 allows one follow-up of another $N = 774$ players on new seeds, the rule applied to the pooled $2N = 1{,}548$ (it holds at a pooled count of at most 60 and raises from 96), and a second need more data recorded as hold by default. With every cell at one rate $p$, the procedure's outcomes have probabilities

```math
P(\text{hold}) = B(c^*; N, p) + \sum_{x = c^* + 1}^{r^* - 1} b(x; N, p)\, B(c_2 - x; N, p), \qquad
P(\text{raise}) = 1 - B(r^* - 1; N, p) + \sum_{x = c^* + 1}^{r^* - 1} b(x; N, p)\, \big(1 - B(r_2 - x - 1; N, p)\big),
```

where $b$ is the binomial probability, $c_2 = 60$ and $r_2 = 96$, and hold by default takes the rest. At $p = t$ these are 0.033 and 0.034: two looks spend more than one run's 0.025 a side. Hold by default has probability 0.836 at $p = 0.055$, 0.573 at 0.06 and 0.274 at 0.065. So a hold by default is not evidence that D3 is met.

*Proof.* The first run's count decides at $x \le c^\*$ or $x \ge r^\*$ (Result 2). Otherwise the second run's count $y$ is independent of it (new seeds, (M1)), and the pooled rule is Result 2 at $2N$, so it holds when $x + y \le c_2$ and raises when $x + y \ge r_2$. Summing over $x$ gives the formulas. $\blacksquare$ Checked by `math_check.py` `R8`, which computes $c_2$ and $r_2$ and the sums exactly.

## 5. Numbers

From the registered run (`results.json`, `algo-7.0.1+e90f85190426`), recomputed by `math_check.py` `numbers` (N1 to N9).

| Quoted as | Formula | Key | Value |
|---|---|---|---|
| 120 of 774, 0.155 [0.130, 0.182], raise | section 3, Result 2 | `primary` | $X_{30} = 120 \ge r^\* = 52$, $L = 0.130 > t$ |
| 60 games: 0.350 [0.312, 0.390] | section 3 at $\alpha'$ | `confirmatory[0]` | 271 of 774 |
| 120 games: 0.279 [0.243, 0.317] | section 3 at $\alpha'$ | `confirmatory[1]` | 216 of 774 |
| ever flagged 0.532 | exploratory | `exploratory.ever_flagged` | 412 of 774 |
| 124 ranked weaknesses, W1 43, W9b 49 (together 92) | exploratory | `exploratory.by_key`, `ranked_counts` | – |
| W1 0.056 and W9b 0.063 of clean players alone | exploratory | `exploratory.by_key` | 43 and 49 of 774 |
| at least 0.114 without the held-back keys | Result 9 | – | 88 of 774 |
| 208 credible estimates held back; any credible 0.363 | exploratory | `exploratory.by_key`, `any_credible` | 87 + 66 + 55; 281 of 774 |
| each key alone at 60 games, 0.061 to 0.120 | exploratory | `exploratory.by_key` | 47 to 93 of 774 |
| cells at 30 games, 0.116 to 0.202 | exploratory | `exploratory.by_cell` | – |
| about 3.1 times the target | $\hat p_{30} / t$ | – | 0.155 / 0.05 |

**Result 9 (after the run: the floor, not the minimums, carries the 30-game flags).** At 30 games, removing every flag from the keys the minimum evidence holds back (W5, W4.missed, W7.traps) leaves at least $(X_{30} - 32)/N = 88/774 = 0.114$ of clean players flagged, and W9b alone flags $49/774 = 0.063$. Both exceed $t$. So no change to those keys' minimums can bring the 30-game share to 0.05 or below. The flags that remain come from W1 and W9b, which are past their minimums at 30 games (Result 7), and the only part of the gate that stops them is the ranking floor (ADR 0101). A follow-up that changes the floor can be run and powered with this design unchanged: by Result 5, 774 clean players hold with probability 0.9446 when a candidate's true share is 0.025, and raise with 0.8133 at 0.075, at about a minute of one core a candidate.

*Proof.* The held-back keys rank 27 + 5 + 0 = 32 weaknesses at 30 games, so removing them unflags at most 32 of the 120 flagged players. W9b's 49 flags are 49 distinct players, since a player has one W9b estimate. Results 5 and 7 are proved above, and their figures are the registered design's. $\blacksquare$ Checked by `math_check.py` N4 to N6.

## 6. Assumptions that can fail

- **Independence between players (M1): Results 1 to 6 and 8.** It holds by construction: each player is drawn from a seeded stream, and the peer rows are constants, not the other players. The six cells run from 0.116 to 0.202 at 30 games, and Result 4 shows unequal cells can only help the rule.
- **The lab path for the production gate.** `cli lab rank` applies `claimable_weakness` but not the report builder's rule that drops a weakness with no exemplar to cite. So 0.155 can be above what production would show. By how much is not measured. With the interval's lower end at 0.130, a large filter would be needed to bring production under 0.05.
- **Exact peer rows and five keys.** Real rows are estimates, and a real profile has more keys. Both push real false flags above this figure. Low-sample real rows push them below. None of the three is measured. 0.155 is the lab path's share on five keys with perfect benchmarks, not a rate for real players.
- **The generator.** EXP-0002's chances a game and peer rates are assumptions, not measurements (EXP-0002, section 7). Result 7's minimum-evidence probabilities, and so the split between the floor and the minimums, rest on them.
- **Result 9's bound.** It is a bound from per-key counts, not a measured share with the minimums removed: the run did not store which key flagged each player. "About 0.36 without the minimums" is the share with any credible estimate, 0.363. That counts estimates `claimable_weakness` would pass only if its other conditions hold too, so it is approximate.
- **The secondaries and exploratory figures.** The 60- and 120-game shares decide nothing (Result 6). The rise to 60 games and fall to 120, and the share ever flagged, are exploratory. Reading them as keys clearing their minimums and then the floor binding as intervals narrow is plausible, but it is not tested.
- **Exactness.** Every number above is a count of the registered run, recomputed with its interval. The critic's rerun gave a byte-identical `results.json` (`review.md`, part two).
