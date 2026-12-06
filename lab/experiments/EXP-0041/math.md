# EXP-0041: the maths

Sections 1 to 4 are committed before the freeze (ADR 0118); sections 5 and 6 come with the decision. `math_check.py` checks every result below in the lab image. It calls no algorithm and prints no share or recall of the run.

## 1. Notation

- $\kappa$ ranges over the seventeen rankable keys (`RANKABLE`). On a lab profile only the five generator keys have a series: W1, W4.missed, W7.traps, W9b and W5 (EXP-0002). They are the live keys.
- For a key with an `ok` estimate the posterior is $\text{Beta}(a, b)$ (A5). Its CDF is $F$, its mean $\hat m = a/(a+b)$, and the benchmark's median is $\nu$. The surrogate is $p = F(\nu) = 1 - \text{confidence}$ (A6). A key that is not `ok` has $p = 1$.
- $m = 17$ is the family size, and $p_{(1)} \le \dots \le p_{(m)}$ are the sorted surrogates, with ties broken by position.
- A rule $\phi$ selects a set $S_\phi$.
  - An estimate is **credible** under $\phi$ when it is `ok`, is in $S_\phi$, and has an excess of at least $f = 0.02$.
  - It is **ranked** when it is credible and claimable: it meets its minimum evidence and has priority $> 0$ (`claimable_weakness`).
- The grid $G$ holds seventeen rules:
  - `per_key` at $\ell \in \{0.8, 0.85, 0.9, 0.92, 0.94, 0.95, 0.96, 0.98, 0.99\}$;
  - `holm` and `bh` at $\alpha, q \in \{0.05, 0.1, 0.2, 0.3\}$.

  The champion is $\phi^* = $ `per_key-0.8`. The race has one candidate, $c = $ `bh-0.3`, so $K = 1$.
- The clean arm has $N = 12{,}288$ players at 30 games. $X_\phi$ counts the players with any ranked key under $\phi$, and $x_\phi = X_\phi/N$.
- The guard arm has five flaw types $t$, each with $M = 1{,}536$ players at 80 games. A hit is the flawed key in the top two.
  - $T_{\phi,t} = (n_{11}, n_{10}, n_{01}, n_{00})$ is the paired table of $\phi$ against $\phi^*$, with $\phi$'s hit first.
  - The point loss is $y_{\phi,t} = (n_{01} - n_{10})/M$.
  - The worst loss over a set of types $\tau$ is $y^\tau_\phi = \max_{t\in\tau} y_{\phi,t}$. Here $\tau$ is all five types, or $\tau_{-5}$, the four types without W5.
- $D = 0.05$ (D3), and $\delta = 0.10$ (the margin).

## 2. Model

(M0) Clean players come from EXP-0002's generator at $\rho = 1$. A flawed player has one key at $\theta_t$ (Result 7), and every other key at the peers' rate. Players are independent.

Every rule reads the same estimates: one `cli lab profile` under the champion's prior and excess, then `cli lab rank` with each rule's spec. So the tables are paired by construction.

(M1) The planning model (`power.py`, `estimate`) transcribes each live key's estimate from `priority.rs` and `posterior.rs`:

- the recency weights of two games a day, with a half-life of 60 days;
- the Kish effective count, divided by the Pearson dispersion clamped to $[1, 10]$;
- the prior $\{\text{pooled}, \min(n_0, 2n/g)\}$ and the shape floor;
- $p = I_\nu(a,b)$;
- the excess $\max(0, \hat m - \nu)\cdot(\text{chances}/g)\cdot\text{epl}$;
- the minimum evidence;
- the priority $\text{excess}\cdot\text{trainability}\cdot(1-p)$.

It then applies each rule as `flag_family` does. It is a planning model: the run measures what it predicts.

## 3. Estimators

- $x_\phi$, with its two-sided Clopper–Pearson interval. For the primary the level is $0.95$, so the upper end is one-sided at $0.025$ ($K = 1$). The frontier uses the same level.
- $d_{\phi,t} = -y_{\phi,t}$, with its two-sided Newcombe (method 10) interval at $0.95$. The guard reads the lower end, one-sided at $0.025$. The frontier reads the loss interval $[-d^{\text{hi}}, -d^{\text{lo}}]$.
- The worst-loss interval of a rule over $\tau$ runs from $\max_t$ of the types' lower ends to $\max_t$ of their upper ends.
- The frontier $\mathcal F^\tau = \{(x_\phi, y^\tau_\phi) : \phi \in G\}$ reports:
  - its Pareto set;
  - $x^\dagger = \min\{x_\phi : y^\tau_\phi < \delta\}$, with the interval of the rule that attains it;
  - $y^\dagger = \min\{y^\tau_\phi : x_\phi \le D\}$, with its rule's worst-loss interval;
  - `reaching` $= \{\phi : x_\phi \le D,\ y^\tau_\phi < \delta\}$, and `in_reach` when `reaching` is not empty;
  - `too_close_to_call` (Result 9).

## 4. Derivations and proofs

**Result 1 (per_key is a threshold on the same surrogate).** For a continuous Beta posterior and $\ell \in (0,1)$, `per_key` at $\ell$ selects $\kappa$ iff $\hat m > \nu$ and $p < (1-\ell)/2$.

*Proof.* `lower_bound` is $L_\ell = \min(q_{(1-\ell)/2}, \hat m)$, so $L_\ell > \nu$ iff $\hat m > \nu$ and $q_{(1-\ell)/2} > \nu$. $F$ is continuous and strictly increasing on $(0,1)$, so $q_u > \nu$ iff $F(\nu) < u$. $\blacksquare$

So the grid's `per_key` rules are per-key tests at one-sided $0.1$, $0.075$, $0.05$, $0.04$, $0.03$, $0.025$, $0.02$, $0.01$ and $0.005$.

**Result 2 (the lab's family).** On every lab profile $m = 17$. The twelve keys without a series have $p = 1$, and `holm` or `bh` at a level below 1 never selects them. Holm selects something iff $p_{(1)} \le \alpha/17$. The live keys meet $\alpha/17, \alpha/16, \dots, \alpha/13$ under Holm, and $kq/17$ with $k \le 5$ under BH.

*Proof.*

- `compute_estimates` returns one estimate per binomial key, and `RANKABLE` is exactly the binomial keys (`constants.rs` test).
- A key with no points has no event, so it is not `ok` and its $p$ is 1.
- $1 > \alpha \ge \alpha/(m-i+1)$ and $1 > q \ge kq/m$, so a $p$ of 1 never passes, sorts last, and never extends a selection.
- Holm stops at its first failure. $\blacksquare$

So in the lab a family rule at level $\lambda$ is a threshold near $\lambda/17$ on about two keys. At 30 games only W1 and W9b are usually claimable: W4.missed has 30 expected chances against a minimum of 40, W7.traps exactly 30, and W5 meets its 15 with probability 0.1754. The rule pays the 17-key divisor with no relief from testing many keys. So the race cannot test family-wise behaviour, and nothing it finds about a family rule carries to production. A 17-key generator is needed for that (preregistration, section 9).

**Result 3 (nesting).** On one profile:

- (a) $S_{\text{holm}(\lambda)} \subseteq S_{\text{bh}(\lambda)}$;
- (b) selections grow with $\alpha$ and with $q$, and as $\ell$ falls.

The ranked sets inherit both, so $x_{\text{holm}(\lambda)} \le x_{\text{bh}(\lambda)}$ player by player. Recall at 2 is not monotone: an extra flag on another key can push the flawed key to third.

*Proof.*

- (a) For $1 \le i \le m$, $i(m-i+1) - m = (i-1)(m-i) \ge 0$, so $\lambda/(m-i+1) \le i\lambda/m$. If Holm selects $p_{(1)}, \dots, p_{(j)}$, then $p_{(j)} \le j\lambda/m$, so BH's largest passing rank is at least $j$.
- (b) Every threshold rises with the level, and by Result 1 `per_key`'s falls in $\ell$.
- The floor and claimability are the same filter under every rule. $\blacksquare$

That is why the candidate is BH rather than Holm: at the same level BH flags a superset of Holm's selection. That bounds its flags, not its detection: recall at 2 is not monotone, so BH need not lose less.

**Result 4 (the focus gate).** A credible estimate has confidence:

- at least $1-\alpha$ under `holm`;
- at least $1-q$ under `bh`;
- above $(1+\ell)/2$ under `per_key`.

So every rule of $G$ meets `FOCUS_MIN_CONFIDENCE` = 0.7 (`ai/src/validator/focus.rs`). For a family rule, 0.3 is the largest level that guarantees it on a profile with all seventeen keys live, which only the opt-in lichess-bands benchmark allows. On the default peer benchmark at most seven keys can be `ok` (Result 10), so a Holm selection has $p \le \alpha/11$ and a BH selection $p \le 7q/17$.

*Proof.*

- Holm: a selected $p_{(i)} \le \alpha/(m-i+1) \le \alpha$.
- BH: $p_{(i)} \le p_{(k)} \le kq/m \le q$.
- `per_key`: Result 1.
- Tightness: Holm selects the whole family $p_{(i)} = \alpha/(m-i+1)$, and its last member has confidence $1-\alpha$. BH does the same for $p_{(i)} = iq/m$. $\blacksquare$

The candidate is set at 0.3 because the planning model puts every family rule far below D3 (Result 8), so the gate's limit is its least costly level. It is pro forma: predicted to fail.

**Result 5 (the outcomes partition, and a ship is in reach).** If `decide` ships $c$, then $c \in$ `reaching` over all five types. The outcomes are:

- "ship";
- "reachable, not by a candidate" ($\mathcal F^{\tau}$ in reach, $c$ not shipped);
- "out of reach but for W5" ($\mathcal F^{\tau}$ not in reach, $\mathcal F^{\tau_{-5}}$ in reach);
- "out of reach" (neither).

They partition the sample space.

*Proof.* A Clopper–Pearson upper end is at least $X/N$. A Newcombe lower end is $d - \sqrt{\cdot} \le d$. So a ship has $x_c \le D$ and $y_{c,t} < \delta$ for every $t$. The rest follows from the order of the tests in `decide`. $\blacksquare$

Also, $\mathcal F^{\tau}$ in reach implies $\mathcal F^{\tau_{-5}}$ in reach, since $y^{\tau_{-5}} \le y^\tau$. So "but for W5" is exactly the case where W5 alone flips the verdict.

**Result 6 (the errors).**

(a) The primary. For a true share $\pi \ge D$,

```math
P(\text{upper}_{0.95} \le D) = P_\pi(X \le x^*) \le P_D(X \le x^*) \le 0.025 ,
```

where $x^* = \max\{x : P_D(X \le x) \le 0.025\}$. That is the Clopper–Pearson duality, and $P_\pi(X \le x)$ falls in $\pi$. At $N = 12{,}288$, $x^* = 566$ and $P_{0.05}(X \le 566) = 0.0227$.

(b) The guard. Newcombe's interval is approximate. With one type at a pure loss of exactly $\delta$ and the others at none, `power.json` puts the pass rate at $M = 1{,}536$ at 0.022 to 0.030 across types, against the nominal 0.025. W5 is highest, at its reference recall of about 0.73. The critic's independent simulation gave 0.018 to 0.031, and `math_check.py`'s gives at most 0.0295. The guard is an intersection over types (Berger 1982), so a candidate with any type at a loss of at least $\delta$ passes no more often than that type's test.

(c) Overall. The candidate ships while failing either standard with probability at most $\max(0.025, 0.030) = 0.030$. There is one candidate, so there is no Bonferroni.

(d) The frontier's verdict is a point classification with no error control. It moves no algorithm. Each of its outcomes hands a question to the owner or to a follow-up, and Result 9 gives its precision and its close-call flag.

**Result 7 (the flaw rates).** The flawed rate whose true excess is $e = 0.06$ points a game is $\theta_t = \nu_t + e/(\bar c_t\,\text{epl}_t)$.

- $\bar c$ is 53 for W1, 10.6 ($= 31.8/3$) for W9b, 1 for W4.missed, 1 for W7.traps and 0.4 for W5.
- epl is 0.3 for peer rows and 1.0 for W5.

So $\theta - \nu$ is 0.003774, 0.018868, 0.2, 0.2 and 0.15. In B2, $\theta$ is 0.007774, 0.038868, 0.5, 0.3 and 0.3. In B1 and B3 the peers' rate moves by its odds factor (`analysis.flaw_theta`).

*Proof.* Solve $(\theta-\nu)\bar c\,\text{epl} = e$. $\blacksquare$

**Result 8 (the planning model's predictions, from `power.json`).**

**Sources.** `power.py`, run by the coordinator before the freeze in the lab image. It used 120,000 clean players at 30 games and 2,000 flawed players a type and cell at 80, all drawn in `EXP-0041/scratch`. `math_check.py`'s R8 re-runs a smaller model with the same code: it gives W5 losses of 0.168, 0.292 and 0.282 at `per_key-0.92`, `holm-0.3` and `bh-0.3`, against `power.json`'s 0.157, 0.287 and 0.275. A Node port used in drafting is retired, and none of its figures remain here.

**Calibration.** The model's champion share is 0.1334, against EXP-0040's measured 1,645 of 12,288 (0.1339): a ratio of 1.0038, which is applied. Per key the model gives W1 0.061 (measured 0.0634), W9b 0.0622 (0.061), W5 0.0123 (0.0125), W4.missed 0.0035 (0.0038) and W7.traps 0 (0).

**Clean shares at 30 games** (the model, before calibration).

| Rule | Level | Share |
|---|---|---|
| `per_key` | 0.85 | 0.0984 |
| `per_key` | 0.9 | 0.0622 |
| `per_key` | 0.92 | 0.0496 |
| `per_key` | 0.94 | 0.0364 |
| `per_key` | 0.96 | 0.0243 |
| `per_key` | 0.99 | 0.0057 |
| `holm` | 0.05 | 0.0034 |
| `holm` | 0.1 | 0.0067 |
| `holm` | 0.2 | 0.0137 |
| `holm` | 0.3 | 0.0212 |
| `bh` | 0.05 | 0.0034 |
| `bh` | 0.1 | 0.0069 |
| `bh` | 0.2 | 0.0143 |
| `bh` | 0.3 | 0.0228 |

**Losses at 80 games.** The worst loss is on W5 at every rule shown.

| Rule | W5 (worst) | W1 | W9b |
|---|---|---|---|
| `per_key-0.85` | 0.0499 | 0.0208 | 0.0187 |
| `per_key-0.9` | 0.1187 | 0.0546 | 0.0556 |
| `per_key-0.92` | 0.1568 | 0.0737 | 0.0773 |
| `per_key-0.94` | 0.2051 | 0.1027 | 0.106 |
| `bh-0.3` | 0.2754 | 0.1529 | 0.1513 |

The champion's model recalls are W1 0.9313, W9b 0.9211, W4.missed 0.9833, W7.traps 0.9858 and W5 0.7313 (EXP-0040 measured W5 at 0.736).

**The model's frontier.**

- Over all five types, $x^\dagger \approx 0.098$ (`per_key-0.85`) and $y^\dagger \approx 0.157$ (`per_key-0.92`).
- `per_key-0.92` is also the rule that decides the outcome. Its planning share is 0.0498, just under $D$. Without W5 its worst loss is 0.0773, within the margin.
- So the model's outcome turns on one number: whether `per_key-0.92`'s share falls at or under 0.05.
- Simulated through `decide` at the registered sizes with the calibrated shares: "out of reach but for W5" 0.585, "out of reach" 0.415, and "ship" and "reachable" 0. At the uncalibrated shares the split is 0.5715 and 0.4285.
- The rule's share sits within one standard error (0.002) of $D$, so the frontier is likely to be flagged too close to call (Result 9).

**Result 9 (the frontier's precision, its intervals and the close call).**

- At $N = 12{,}288$, a share near 0.05 has a standard error of $\sqrt{0.05\cdot0.95/N} = 0.00197$. A rule 0.004 or more from $D$ is put on the right side with probability at least $\Phi(2.03) = 0.979$.
- At $M = 1{,}536$, the loss is all one-way discordance, so its variance is at most $(p_{01}+p_{10})/M$. A loss near 0.15 then has a standard error of at most $\sqrt{0.15/M} = 0.0099$.
- $x^\dagger$ and $y^\dagger$ are reported with their rules' 95% intervals (section 3).
- The wording rule is computed in `frontier`, so it is part of the registered code. The verdict is **too close to call** in two cases:
  - it is "not in reach", and some rule could reach at its interval ends (the share's lower end at most $D$, and the worst loss's lower end under $\delta$);
  - it is "in reach", and every reaching rule could fail at its interval ends (the share's upper end above $D$, or the worst loss's upper end at least $\delta$).
- A close call changes the wording, never the outcome. The decision says "on the point estimates, too close to call at <rules>". The owner, or the follow-up, takes the close rules as the ones to confirm on new seeds. `math_check` R9 checks the flag on four constructed grids: two flagged, two not.

**Result 10 (the lab's share is a lower bound, rule by rule).** `flag_family` takes $m$ to be the number of `RANKABLE` estimates it is given, 17 on every profile, whether or not a key has a benchmark: a key that is not `ok` counts with $p = 1$. Fix $m = 17$ and a rule $\phi$. If every surrogate is lowered or kept ($p'_\kappa \le p_\kappa$ for all $\kappa$), then $S_\phi(p) \subseteq S_\phi(p')$.

Production on the default peer benchmark (ADR 0080) can rank seven keys. Six have peer rows, because `is_peer_comparable` admits W1, W4.missed, W4.allowed, W7.traps, W9a and W9b, and W5 is compared with its model baseline (`model_baseline`, W5 only). The other ten are always `no_benchmark`, so their $p$ is 1 there as in the lab. W6 and W7.prep are mirrors (ADR 0081), and W2, W3.shallow, W3.deep, W8.basics, W8.advanced, W9c, W10 and W11 need enrichment that opponent sides never get. Only the opt-in lichess-bands benchmark can make all seventeen live.

So take a lab profile and give W4.allowed and W9a data, which can only lower their $p$; on lichess-bands, give all twelve. Every flag of the five live keys stays, and new keys may be flagged. Under every rule of $G$, a clean lab player's chance of any flag is therefore at most that of a production player with the same five keys' data: seven live on the default benchmark, seventeen on lichess-bands. D3, as this lab measures it, is a lower bound on the share a production clean player would see.

*Proof.* `per_key` decides each key alone, on its own $p$ (Result 1), so lowering $p$ keeps a selected key selected.

For Holm, let $j$ be the number it selects on $p$ and $u = p_{(j)}$. Let $c = \#\{\kappa : p'_\kappa \le u\} \ge j$, since the $j$ selected keys have $p' \le p \le u$. Then:

- For $r \le j$: $p'_{(r)} \le p_{(r)} \le \alpha/(m-r+1)$, because order statistics are monotone.
- For $j < r \le c$: $p'_{(r)} \le u \le \alpha/(m-j+1) \le \alpha/(m-r+1)$.

So Holm on $p'$ passes every rank up to $c$ and selects at least the $c$ keys with $p' \le u$, among them every key selected on $p$.

BH is the same argument with $kq/m$, which also rises in $k$. $\blacksquare$

The earlier version of this result cited the union bound. That gives an upper bound on the lab's share, not a lower one, so it is replaced. `math_check` R10 checks the containment on 20,000 families under all eight family rules, for arbitrary lowering and for the dead-to-live coupling.

## 5. Numbers

The registered run (`results.json`, algo-8.0.1+f5133b5aceb1) and the planning figures are checked by `math_check.py`'s N checks against `results.json`, `run.out` and `power.json`. N1 re-applies `decide` to the committed tables and recovers the committed outcome and both frontiers exactly.

- **Outcome: "out of reach"** (N1). Over all five types no rule is in reach, and the call is not close. Without W5 no rule is in reach either, but the frontier is too close to call at `per_key-0.92` and `per_key-0.94` (Result 9). The two miss on different axes:
  - `per_key-0.92` misses on the share: 0.0522 [0.0483, 0.0562], whose interval reaches below $D$. Its worst loss without W5 is within the margin: 0.0775, a tie between W1 and W9b (N3).
  - `per_key-0.94` misses on the loss: 0.1042 [0.0893, 0.1200] on W9b, whose interval reaches below $\delta$. Its share is 0.0398 (N2, N3).
- **The frontier over five types** (N2):
  - $x^\dagger$ = 0.1015 [0.0962, 0.1070], at `per_key-0.85`, with a worst loss of 0.0469;
  - $y^\dagger$ = 0.1927 [0.1729, 0.2123], at `per_key-0.94`, with a share of 0.0398 [0.0364, 0.0434];
  - `per_key-0.92` has a share of 0.0522 and a worst loss of 0.1504, on W5.
- **The frontier without W5** (N3): $x^\dagger$ = 0.0522 [0.0483, 0.0562] at `per_key-0.92`, and $y^\dagger$ = 0.1042 [0.0893, 0.1200] at `per_key-0.94`.
- **The candidate, BH at 0.3** (N4). It flags 274 of 12,288 clean players, 0.0223, with an upper end of 0.0251, so the primary holds. The guard fails on three types:

  | Type | Difference | 95% interval |
  |---|---|---|
  | W5 | −0.2734 | [−0.2954, −0.2509] |
  | W1 | −0.1556 | [−0.1743, −0.1377] |
  | W9b | −0.1504 | [−0.1687, −0.1329] |

  In the lab it is a per-key threshold near $0.3/17$ (Result 2), so its primary says nothing about family rules.
- **The champion** (N5): 1,686 of 12,288, 0.1372 [0.1312, 0.1434]. That is not EXP-0040's 1,645, because the draws are new.
- **The prediction** (N6). `power.json` gave "out of reach" 0.415, and the registration stated about 0.4. `per_key-0.92`'s share was planned at 0.0498 and measured at 0.0522. Its W5 loss was planned at 0.1568 and measured at 0.1504.
- **The run** (N7): every budgeted call and none more, 1,302.9 seconds of one core, and a peak of 403.2 MB.

**Result 11 (what a follow-up at this size can show).** A change that leaves the clean arm at 12,288 players can show D3's 0.05 through the same primary:

- with probability 0.9996 if it brings the share to 0.04;
- with probability 0.7236 if it brings the share to 0.045.

Both are read against this run's champion at 0.137 (N8, P5).

*Proof.* Result 6(a)'s critical count of 566 and the binomial law, as in P5. $\blacksquare$

So EXP-0010 (#105) can be powered on this lab at this size, but only if it moves the share by about 0.09 or more. On a lab with every key production can rank live, the critical count changes with the champion's own share there.

## 6. Assumptions that can fail

- **The lab has five live keys.** Production on the default peer benchmark has seven, and all seventeen are live only on lichess-bands (Result 10). `flag_family`'s $m$ is 17 in every case, so a family rule is a threshold near $\lambda/17$ on the keys that can fire (Result 2), and the lab's share is a lower bound on a production player's under every rule (Result 10). So "out of reach" is a statement about the lab's D3. It says nothing measured about Holm or BH on real profiles.
- **Synthetic players.** The generator draws each key's events independently, at exact peer rates and with exact benchmarks (EXP-0013's lab-path bounds). Real players' keys are correlated, and their benchmarks are estimated.
- **The guard reads the worst type.** W5, with about 32 chances in 80 games, is the binding type over five types. Without it, W9b binds at `per_key-0.94`, and W1 and W9b tie at `per_key-0.92`. A guard that pooled the types would read the frontier differently. This one was registered.
- **Newcombe's approximation.** Its pass rate at the margin was 0.022 to 0.030 at these sizes (Result 6b). The outcome does not rest on it: every guard reading here is far from the margin, except the close calls, which are reported as close.
- **The surrogate's validity** (A6(d)) bears only on the family rules, which are dominated or matched by `per_key` on this frontier.
- **The planning model held.** It reproduced the champion within 0.004 and `per_key-0.92`'s share within 0.0024. So its outcome split between the two "out of reach" readings was decided by a share 0.0022 above $D$.
