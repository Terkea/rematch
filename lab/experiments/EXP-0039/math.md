# EXP-0039: the maths

EXP-0039 reads one clean count at each of 17 floors for W1 and W9b, with every other key at the cli's own floor, and, at the smallest floor that meets D3, four paired detection tables. This file proves that scaling W1's and W9b's rows credits each key as a per-key floor would (Result 1); that ranking a profile composed from the scaled and the reference builds is the product's ranking at the per-key floor, except for an estimate whose excess lies within $10^{-9}$ of the floor, which the run counts, while scaling alone is not (Result 2); that a clean player's flag can only switch off as the floor rises, and a flawed player's hit on any other key can only switch on (Result 3); that the flags of the other keys do not move at all, which puts a floor under the clean share that no W1 and W9b floor can cross (Result 4, the D3 ceiling); that the rule reads 17 floors with no correction, and what the clean arm's size buys (Result 5); that the guard's flaws lie inside the grid, so the guard can fail (Result 6); that testing the guard once, at a floor the clean players chose, keeps its error, and why only W1's and W9b's flaws are tested (Result 7); the guard's size and power, by simulation (Result 8); and the whole rule's error and the budget (Result 9). `math_check.py` checks each result symbolically, in IEEE doubles, on a model of the product's estimate and ranking, against seeded simulations and against `power.json`; none of its checks calls the algorithm or prints a share or a recall of the run. Sections 5 and 6 give the run's numbers, what a W5 experiment needs (Result 11), and the assumptions that can fail.

## 1. Notation

| Symbol | Meaning | Unit | Source |
|---|---|---|---|
| $K = \{\text{W1}, \text{W9b}\}$ | the keys whose floor moves | – | `analysis.py` `FLOORED` |
| $G = \{f_0 < f_1 < \dots < f_{16}\}$ | the grid, $f_j = 0.02 + 0.005 j$ | points a game | `GRID` |
| $F$ | the cli's own floor, `RANK_MIN_EXCESS_PER_GAME`; $F = f_0 = 0.02$ | points a game | the manifest, `recommendation.rank_min_excess_per_game` |
| $c_f = F / f$ | the scale applied to W1's and W9b's rows' points lost an event at floor $f$ | – | `build`, `at_floor` |
| $\mu$, $[\ell, h]$, $m$, $q$, $e$ | an estimate's posterior mean and 80% interval, the row's median, the raw chances a game, the row's points lost an event | – | EXP-0038 `math.md`, section 1 |
| $E(e) = \max(0, \mu - m)\, q\, e$ | the excess | points a game | `estimate_with_prior` |
| $\kappa$, $\tau$, $\varphi$ | the confidence, the trainability, the fatigue (0 here) | – | `estimate_with_prior` |
| $\phi_k(f)$ | the floor of key $k$: $f$ for $k \in K$, $F$ otherwise | points a game | – |
| $P_f$ | the product's profile at the per-key floor $f$: every estimate built with the floor $\phi_k(f)$ | – | – |
| $S_f$, $R = S_F$ | the cli's profile of facts whose W1 and W9b rows carry $c_f e$; the reference build | – | `build` |
| $C_f$ | the composed profile: $R$'s estimates, except a $K$ estimate that $S_f$ does not credit, which is $S_f$'s | – | `compose` |
| $N = 1{,}536$ | clean players: 6 cells of 256 | players | `CLEAN_PER_CELL` |
| $F_i(f)$, $X(f)$ | clean player $i$ flagged at floor $f$ at 30 games, and the count | –, players | `summarise` |
| $O_i$, $X_O$ | clean player $i$ has a ranked key outside $K$ (at any floor, Result 4), and the count | –, players | `unmoved` |
| $p(f)$, $p_O$ | the true clean share at $f$, and the true share with a ranked key outside $K$ | share | – |
| $t = 0.05$, $\alpha = 0.05$ | D3's target, and one minus the clean interval's level | – | EXP-0013 `TARGET`, `LEVEL` |
| $c^\* = 60$ | the largest count EXP-0013's rule holds at, $N = 1{,}536$ | players | Result 5 |
| $f_c$ | the candidate: $\min\{f \in G : X(f) \le c^\*\}$, if any | points a game | `decide` |
| $E_g = 0.06$ | the guard flaw's true excess, in every band | points a game | `GUARD_EXCESS` |
| $M = 180$ | flawed players a type: 6 cells of 30 | players | `GUARD_PER_CELL` |
| $H_i(f)$ | 1 when flawed player $i$'s flawed key is first or second at floor $f$ | – | `summarise` |
| $(n_{11}, n_{10}, n_{01}, n_{00})$ | a type's paired table: found at $f$ and at $F$, at $f$ only, at $F$ only, at neither | players | `paired` |
| $\Delta_{k,g}(f)$ | the true difference in recall at 2, floor $f$ minus $F$, type $k$, checkpoint $g \in \{30, 80\}$ | share | – |
| $\delta = 0.10$, $1 - \beta = 0.90$ | the guard's margin, and the two-sided level of its interval | – | `MARGIN`, `GUARD_LEVEL` |

The population is the synthetic players of EXP-0002's generator: clean at $\rho = 1$, and flawed on W1 or on W9b (pre-registration, section 7). The randomness is over the seeded draws of their games.

## 2. Model

**(M1) The excess, the credit and the priority** (`backend/crates/profile-core/src/stats/priority.rs`, `estimate_with_prior`), as EXP-0038's (M1): $\mu$, $[\ell, h]$, $m$, $q$, $\kappa$, the reason and the minimum evidence do not depend on $e$, and $e$ is read once, in the excess. An estimate of key $k$ under a floor $\phi$:

```math
\operatorname{cred}_\phi(e) = [\text{reason} = \text{ok}] \wedge [\ell > m] \wedge [E(e) \ge \phi], \qquad
\pi_\phi(e) = \operatorname{cred}_\phi(e)\, E(e)\, \tau\, \kappa\, (1 - \varphi) .
```

A product per-key floor is this with $\phi = \phi_k(f)$ for each key, and nothing else changed: the only use of the floor is the comparison, so a per-key floor changes which estimates are credited and nothing else. $P_f$ is that profile.

**(M2) The ranking** (`bench::lab::rank_player`, `rank_weaknesses`, `claimable_weakness`, `ranked_weakness`). The rankable estimates are sorted by $\pi$, descending, then by key. Each in turn is kept when it is claimable (reason ok, minimum evidence met, at least one event, $\pi > 0$ and finite, a median and a percentile) and its contract numbers are finite, until `LIMITS.weaknesses` = 24 are kept. An estimate that is not kept is skipped and not counted. With at most 17 estimates a player, the cut never binds. A clean player is flagged when the list is not empty; a flawed player is found when the flawed key is among the first two.

**(M3) Independence.** Within an arm, players are drawn one after another from seeded streams, and each one's flags or hits are functions of their own draws and of constant peer rows (EXP-0013, (M1)). The clean arm's six streams and the guard's six have different names, so the two arms are independent. The 17 floors of one player are functions of the same draws, so they are dependent, and Results 3 and 4 say how.

**(M4) The guard's tables.** For a type $k \in K$ and checkpoint $g$, the $M$ players are independent, so the paired table is multinomial with probabilities $(\pi_{11}, \pi_{10}, \pi_{01}, \pi_{00})$ and $\Delta_{k,g}(f) = \pi_{10} - \pi_{01}$, written in `power.py` as recall $p_0 = \pi_{11} + \pi_{01}$ at the reference, a loss $\pi_{01}$ and a gain $\pi_{10}$.

## 3. Estimators

The clean share at floor $f$, $\hat p(f) = X(f)/N$, and its 95% Clopper-Pearson interval, EXP-0013's (`EXP13.clopper_pearson`): $U(x) = I^{-1}_{1-\alpha/2}(x + 1, N - x)$. EXP-0013's rule holds at $x$ exactly when $U(x) \le t$, that is $x \le c^\*$, where $c^\*$ is the largest $x$ with $B(x; N, t) \le \alpha/2$ (EXP-0013 `math.md`, Result 2).

The unmoved share, $\hat p_O = X_O / N$, with the same interval (reported, deciding nothing).

The guard's interval, Newcombe's (1998) method 10 (`rematch_lab.stats.newcombe_paired`), at level $1 - \beta$. With $n = n_{11} + n_{10} + n_{01} + n_{00}$, $\hat p_1 = (n_{11} + n_{10})/n$ at the floor, $\hat p_2 = (n_{11} + n_{01})/n$ at the reference, $[l_j, u_j]$ their Wilson intervals, and

```math
\hat\phi = \frac{n_{11} n_{00} - n_{10} n_{01}}{\sqrt{(n_{11} + n_{10})(n_{01} + n_{00})(n_{11} + n_{01})(n_{10} + n_{00})}} \quad (0 \text{ if the root is } 0),
```

the interval of $d = \hat p_1 - \hat p_2$ is

```math
L = d - \sqrt{(\hat p_1 - l_1)^2 - 2 \hat\phi (\hat p_1 - l_1)(u_2 - \hat p_2) + (u_2 - \hat p_2)^2}, \quad
U = d + \sqrt{(u_1 - \hat p_1)^2 - 2 \hat\phi (u_1 - \hat p_1)(\hat p_2 - l_2) + (\hat p_2 - l_2)^2} .
```

A test holds when $L > -\delta$ (`guard_holds`).

The rule (`decide`): $f_c = \min\{f \in G : X(f) \le c^\*\}$. No $f_c$: "no floor on the grid". $f_c = F$: "keep". Otherwise the four tests at $f_c$ (W1 and W9b, $g = 30, 80$): all hold, "ship"; else "the floor costs detection".

## 4. Derivations and proofs

**Result 1 (the per-key identity).** For every $f \in G$, the estimates of $S_f$ outside $K$ are those of $R$, and each $K$ estimate of $S_f$ has $R$'s posterior, interval, reason, minimum evidence and confidence, the excess $c_f E(e)$, $\operatorname{cred}_F(c_f e) = \operatorname{cred}_f(e)$ and $\pi_F(c_f e) = c_f\, \pi_f(e)$. In IEEE doubles the credit can differ only for an excess within a few units in the last place of $f$.

*Proof.* An estimate reads only its own key's row (`benchmark(i.reference)`), and `at_floor` changes only W1's and W9b's rows (`floored_metric`), so the other estimates are built from identical inputs and are identical. For a $K$ estimate, EXP-0038's Result 1 applies to that key alone: $0 < c_f \le 1$ keeps the row usable, $E(c_f e) = c_f E(e)$, and $c_f E(e) \ge F \iff E(e) \ge f$. $\blacksquare$ Checked by `math_check.py` `R1` (sympy for the scaling, $2 \times 10^5$ random excesses in doubles at every floor, and the lines of `analysis.py` that scale W1's and W9b's rows only) and `R0` (the lines of `priority.rs` the proof reads). `analysis.py` checks it on every estimate of the run (`Identity`) and stops on any violation away from a floor's own value.

**Result 2 (the composed profile ranks as the product's per-key floor).** For every $f \in G$ and every player, in exact arithmetic, `rank_player` gives the same ranked list (keys, order and every contract number) for $C_f$ as for $P_f$. In IEEE doubles the two can differ only for a player with a W1 or W9b estimate whose excess lies within a few units in the last place of $f$ (Result 1): the run does not stop on such an estimate but counts it (`identity.boundary_estimates`, within $10^{-9}$ of $f$), and a shipped floor is checked on the product branch's own cli, which has no such boundary (pre-registration, section 3). Ranking $S_f$ instead can give a different top two.

*Proof.* Compare $C_f$ with $P_f$ estimate by estimate. (i) A key outside $K$: $C_f$ holds $R$'s estimate, built at $F = \phi_k(f)$, which is $P_f$'s. (ii) A $K$ estimate that $S_f$ credits: by Result 1 its unscaled excess is at least $f \ge F$, so $R$ credits it too, and $R$'s estimate, with $\pi_F(e) = E(e)\tau\kappa(1-\varphi) = \pi_f(e)$, equals $P_f$'s in every field. These cases use Result 1's credit, exact away from the boundary. (iii) A $K$ estimate that $S_f$ does not credit: $C_f$ holds $S_f$'s, with $\pi = 0$, `credible` false, and $R$'s posterior, interval, reason and evidence (Result 1); $P_f$'s has $\pi = 0$ and `credible` false as well, and differs only in its excess, $E(e)$ against $c_f E(e)$. By (M2) an estimate with $\pi = 0$ is never claimable, is skipped without being counted, and its excess is read only by `ranked_weakness`, which it never reaches; and its place in the sort among the other $\pi = 0$ estimates changes nothing that is kept, since the kept estimates are the claimable ones in their own order and the cut of 24 never binds. So the two lists are equal. For $S_f$ itself, a credited $K$ estimate's priority is $c_f \pi_f$ while the others keep $\pi_F$, so two credited keys $i \in K$, $j \notin K$ with $\pi_i > \pi_j$ swap whenever $c_f \pi_i < \pi_j$ (EXP-0038, Result 9c). $\blacksquare$ Checked by `math_check.py` `R2`: on a model of (M1) and (M2) with random estimates of seven keys, the composed ranking equals a per-key floor written into the model directly, at every floor, for 4,000 players; and the scaled ranking's top two differs for some of them. `R0` checks the lines of `priority.rs`, `mapping.rs`, `lab.rs` and `limits.rs` the proof reads.

**Result 3 (monotone flags and hits).** (a) For floors $f < f'$ and every player, if the ranked list is not empty at $f'$, it is not empty at $f$; so $X(f)$ and $p(f)$ are non-increasing along $G$. (b) For a flawed player whose flawed key is outside $K$, $H_i(f)$ is non-decreasing in $f$. (c) For a flawed player whose flawed key is in $K$, $H_i(f)$ is not monotone.

*Proof.* By Result 2 the list at $f$ is that of $P_f$. Raising $f$ only removes credit from $K$ estimates, since $\operatorname{cred}_{f'} \Rightarrow \operatorname{cred}_f$ and where both hold $\pi$ is the same, and it leaves every other estimate as it is. So the claimable set at $f'$ is a subset of that at $f$, with the same priorities. (a) A non-empty list at $f'$ holds a claimable estimate that is claimable at $f$, and the cut never binds. (b) A key outside $K$ keeps its claimability and priority, and the claimable keys ahead of it at $f'$ are a subset of those ahead of it at $f$, so its rank cannot fall. (c) A W1 flaw loses its own credit once its excess falls below $f$ (a loss), and gains a place when a clean W9b estimate ahead of it loses credit (a gain). $\blacksquare$ Checked by `math_check.py` `R3` on the model of Result 2. `analysis.py` also checks (a) on every clean player of the run.

**Result 4 (the flags no W1 and W9b floor moves, and the D3 ceiling).** (a) For every player, the keys outside $K$ in the ranked list, in their order, are the same at every $f \in G$. So $O_i$ does not depend on $f$, $F_i(f) \ge O_i$, and

```math
X(f) \ge X_O, \qquad p(f) \ge p_O \qquad \text{for every } f \in G .
```

(b) Hence, whatever the floor, the rule holds at some floor with probability at most $P(X_O \le c^\*)$, which is $B(c^\*; N, p_O)$ when the cells flag at one rate, and at most that when they differ and $N p_O - 1 \ge c^\* + 1$. At $N = 1{,}536$: $B(60; 1536, p_O) = 1.0$, 0.999, 0.9813, 0.8261 and 0.4591 at $p_O = 0.021$, 0.026, 0.03, 0.035 and 0.04. (c) No W1 and W9b floor brings the true 30-game share below $p_O$. In EXP-0038, on 774 other players at today's floor, W5 ranked 16 and W4.missed 4 (`lab/experiments/EXP-0038/results.json`, `per_floor[0].clean_by_key`), so $\hat p_O$ was between $16/774 = 0.021$ and $20/774 = 0.026$; that is one sample, and this experiment measures $\hat p_O$ itself (`clean_unmoved`).

*Proof.* (a) By Result 3's argument the claimable estimates outside $K$ and their priorities do not depend on $f$; the list keeps every claimable estimate (the cut never binds) in priority order, so the sublist outside $K$ is fixed. A player with $O_i = 1$ has a non-empty list at every floor. (b) $\{X(f) \le c^\*\} \subseteq \{X_O \le c^\*\}$ for every $f$, so the union over $G$ is inside it too. The binomial and Hoeffding (1956) bounds are EXP-0013's Results 3 and 4(a). (c) is (a) in expectation. $\blacksquare$ Checked by `math_check.py` `R4`: the fixed sublist on the model of Result 2, the binomial figures, and `power.json`. `analysis.py` checks (a) on every clean player of the run (`unmoved`) and stops if it fails.

So a W1 and W9b floor can meet D3 only if $p_O$ is well below 0.05: at $p_O = 0.04$ the rule holds at no floor more than half the time however high the floor goes. At EXP-0038's $\hat p_O$ of 0.021 to 0.026 it can, but the share it leaves is never below $p_O$. At that level the remaining false flags are W5's and W4.missed's, which only a change to those keys can move.

**Result 5 (the clean criterion needs no correction across the grid, and its power).** (a) $c^\* = 60$ at $N = 1{,}536$, with $B(60; 1536, 0.05) = 0.0250 \le \alpha / 2$. Whatever the shape of $p$, $P(f_c \text{ exists and } p(f_c) > t) \le 0.025$. (b) For any $f$, $P(f_c \le f) \ge B(c^\*; N, p(f))$ when $N p(f) + 1 \le c^\*$, that is $p(f) \le 0.0384$: 0.9813 at 0.03 and 0.8261 at 0.035. (c) 256 a cell is the smallest size with $B(c^\*; 6m, 0.035) \ge 0.80$ for every $m$ from it to 400 (`power.json`, `clean_size`).

*Proof.* (a) EXP-0038's Result 3 with its $N$ and $c^\*$: by Result 3(a) the floors with $p(f) > t$ are an initial segment $f_0, \dots, f_a$; if $f_c \le f_a$ then $X(f_a) \le X(f_c) \le c^\*$ on the same players, so the event is inside $\{X(f_a) \le c^\*\}$, whose probability is at most $B(c^\*; N, t)$ (Hoeffding's condition $N t - 1 = 75.8 \ge c^\* + 1$ holds). (b) A held $f$ means $f_c \le f$; Hoeffding's lower tail needs $N \bar p + 1 \le c$. (c) A search of the exact binomial law. $\blacksquare$ Checked by `math_check.py` `R5`: $c^\*$, the bound, the imported rule against $c^\*$ at every count, a seeded simulation of `decide` with coupled flags at a shape just above the target over most of the grid, `power.json`'s selection errors and its size.

**Result 6 (the guard's flaws cost 0.06 in every band, inside the grid).** The guard's flawed rate in band $b$ is $\theta_{k,b} = \mu_{k,b} + E_g / (\bar q_k e_k)$, with $\bar q = 53$ for W1 and $31.8/3 = 10.6$ for W9b, and $e = 0.3$. In B1, B2 and B3 it is 0.008769, 0.007774 and 0.006976 for W1 (peers 0.004995, 0.004 and 0.003203; odds over the peers 1.7622, 1.9508 and 2.1866), and 0.043744, 0.038868 and 0.034932 for W9b (peers 0.024876, 0.02 and 0.016064; odds 1.7932, 1.9815 and 2.217). The flaw's true excess $E^\star_{k,b} = (\theta_{k,b} - \mu_{k,b})\,\bar q_k\, e_k$ is then 0.06 in every band, inside $(0.02, 0.10)$. So a floor on the grid's upper half hides the flaw for most players as the games grow and one near its bottom for few: the guard can fail inside the grid, which EXP-0038's W1 and W9b flaws (0.59 to 0.90) could not (EXP-0038, Result 9b). One odds ratio across the bands, as EXP-0038 kept the suite's, would make the flaw cost 0.048 in B3 and 0.075 in B1, below and above the size section 5 of the pre-registration protects; the rate is solved band by band instead.

*Proof.* EXP-0038's Result 5, $E^\star = (\theta - \mu)\,\bar q\, e$, solved for $\theta$ at $E^\star = E_g$ in each band, with $\mu_{k,b}$ the generator's peer rate (`peer_rate`) and $\bar q_k$ its mean chances a game. $\blacksquare$ Checked by `math_check.py` `R6`, from the imported generator and from the line of `simulate_guard` that draws the flawed key at that rate.

**Result 7 (the guard, tested once at a chosen floor, on W1 and W9b only).** (a) Let $\mathcal B$ be the event that the rule ships a floor $f$ at which some type and checkpoint has $\Delta_{k,g}(f) \le -\delta$. Then $P(\mathcal B) \le \max_f \max_{(k,g): \Delta_{k,g}(f) \le -\delta} P(L_{k,g}(f) > -\delta)$. (b) For a flaw outside $K$, $\Delta_{k,g}(f) \ge 0$ at every $f$, so a guard test on it could never fail and is not run.

*Proof.* (a) EXP-0038's Result 6: $f_c$ is a function of the clean arm alone, independent of the guard arm (M3), and all four tests holding implies the one at or beyond the margin holds (Berger 1982). (b) Result 3(b), in expectation. $\blacksquare$ Checked by `math_check.py` `R7`: the arms' seed names are disjoint; `decide` reads the guard only at the candidate and fails when any one of the four fails; and `R3` for (b).

**Result 8 (the guard's size and power).** Newcombe's interval has no exact coverage, so the size is simulated (`power.py`, from `power/guard`). The registered size is the smallest of 15, 20, 25, 30, 35 and 40 a cell at which (i) the guard passes with probability at least 0.90 when all four tests churn 0.05 each way at recall 0.5, and (ii) a test whose recall falls by exactly $\delta$ passes at most 0.10 of the time at every recall simulated. At 25 a cell (i) holds (0.934) and (ii) does not (0.112 at recall 0.5); at 30 a cell both hold: the churn passes 0.9728, and a fall of $\delta$ passes 0.0838, 0.0805, 0.071, 0.045 and 0.045 at $p_0 = 0.3$, 0.5, 0.7, 0.9 and 0.95. A fall of 0.15 passes 0.0015 and of 0.20 never, at $p_0 = 0.5$.

*Proof.* The simulations draw the multinomial tables of (M4) and call `decide` with a clean count that makes the first candidate the chosen one; their Monte Carlo standard errors are at most $\sqrt{0.25/4000} = 0.0079$. $\blacksquare$ Checked by `math_check.py` `R8`: an independent implementation of the formula of section 3, compared with `rematch_lab.stats.newcombe_paired` on random tables; the margin's pass rate re-simulated at $M = 180$ from `math_check/simulation`, within 4 standard errors of `power.json` and below 0.10 at every $p_0$; the size against `power.json`'s grid.

**Result 9 (the rule's error, and the budget).** The rule ships a floor that fails D3 or hides at least $\delta$ of a W1 or W9b flaw's recall with probability at most $0.025 + 0.0838 \approx 0.11$. One run makes $1536 \times 2 \times 17 = 52{,}224$ clean builds and $360 \times 2 \times 17 = 12{,}240$ guard builds: 64,464 profile calls and 64,464 rank calls.

*Proof.* The union bound over Results 5(a) and 7(a), with Result 8's largest simulated size at the margin. The counts are players times checkpoints times floors; each is one profile call and one rank call of the composed profile. $\blacksquare$ Checked by `math_check.py` `R9`.

**Result 10 (the predicted outcome, from EXP-0038's counts).** Let $w_1(f)$ and $w_{9}(f)$ be EXP-0038's clean counts of W1 and W9b ranked at 30 games at its global floor $f$, of $n_0 = 774$ (`results.json`, `per_floor[].clean_by_key`). A W1 and W9b floor at $f$ leaves a clean count, scaled to $n_0$, approximately between $16 + \max(w_1, w_9)$ and $20 + w_1 + w_9$: 42 to 68 at 0.055, 34 to 56 at 0.06 and 19 to 25 at 0.10. With a Jeffreys posterior $\mathrm{Beta}(x + \tfrac12, n_0 - x + \tfrac12)$ for each bound's share, the hold at $N = 1{,}536$ averaged over it is 0.0 to 0.0522 at 0.055, 0.0004 to 0.2988 at 0.06 and 0.8019 to 0.9702 at 0.10.

*Proof.* A W1 or W9b estimate is ranked exactly when it is claimable (M2), which depends only on its own excess and its key's floor (M1); so its ranked count at a W1 and W9b floor $f$ is its count at EXP-0038's global floor $f$, on players drawn the same way. W5's 16 and W4.missed's 4 at today's floor do not move (Result 4). A union is at least its largest part and at most the sum of its parts; the first figure adds W5's 16 to the larger part as if they were other players, so it is approximate, not a strict lower bound (EXP-0038's 114 flagged players at today's floor carried 120 ranked weaknesses). The probabilities of section 0 that rest on it, and its judgment that a guard against a 0.06 flaw fails at a candidate of 0.06 or more, are planning figures. The hold is $\int B(c^\*; N, p)\, \mathrm{Beta}(p; x + \tfrac12, n_0 - x + \tfrac12)\, dp$. These are one sample's counts, a planning figure for section 0 of the pre-registration and not a result of this experiment. $\blacksquare$ Checked by `math_check.py` `R10`.

## 5. Numbers

From the registered run (`results.json`, `algo-7.1.0+655b988093e6`, namespace `EXP-0039`), recomputed by `math_check.py` `numbers` (N1 to N9): the Clopper-Pearson ends from the binomial law, written out again in `math_check.py`, from the committed counts.

| Quoted as | Formula | Key | Value |
|---|---|---|---|
| no floor on the grid | section 3, `decide` | `decision`, `floor`, `guard_at_floor` | no $f \in G$ has $X(f) \le c^\* = 60$; the guard is not read |
| 231 of 1,536, 0.150 [0.133, 0.169] at 0.02 | section 3 | `per_floor[0].clean.30` | – |
| 64 of 1,536, 0.042 [0.032, 0.053] at 0.10 | section 3 | `per_floor[16].clean.30` | $64 > c^\*$ by 4 |
| 56 of 1,536 unmoved, 0.036 [0.028, 0.047] | section 3, Result 4 | `clean_unmoved.30` | W5 52, W4.missed 4, W7.traps 0 |
| at 0.10, 8 flagged by W1 or W9b alone (W1 7, W9b 1) | Result 4 | `per_floor[16].clean_floored_only`, `clean_by_key` | $X = X_O + 8$ |
| D3's room above the unmoved share, 0.014 | $t - \hat p_O$ | – | – |
| W1 98 and W9b 90 ranked at 0.02; 175 flagged by them alone | exploratory | `per_floor[0]` | – |
| W5's 52 the same at every floor | Result 4 | `per_floor[].clean_by_key.30.W5` | – |
| 60 games: 530 of 1,536 (0.345) at 0.02; unmoved 381 (0.248) | exploratory | `per_floor[0].clean.60`, `clean_unmoved.60` | – |
| guard, exploratory: at 0.03 W9b at 80 games 0.917 to 0.850, lower end $-0.101$ | section 3 | `per_floor[2].guard` | the first floor at which a test would fail |
| guard, exploratory: at 0.10 W1 at 80 games 0.928 to 0.044, W9b 0.917 to 0.061 | section 3 | `per_floor[16].guard` | – |
| Result 10's input against this run: EXP-0038's W5 16 of 774 (0.021) against 52 of 1,536 (0.034) | Result 10 | EXP-0038 `per_floor[0].clean_by_key` | 0.021 to 0.026 lies below 0.028 |
| identity: 0 boundary estimates, largest relative error 3.0e-16 | Result 1 | `identity` | – |
| 64,464 profile and rank calls; 568.1 MB; 882.0 seconds | Result 9 | `compute`, `run.out` | – |

**Result 11 (after the run: what a W5 experiment needs to be run and powered).** (a) With W1 and W9b at today's floor, 175 of 1,536 clean players are flagged by W1 or W9b alone, above $c^\* = 60$: on these players no change to W5 alone can meet D3, since every one of those 175 stays flagged. (b) W5 flagged 52 of 1,536 clean players at 30 games, 0.034 [0.025, 0.044], the same at every W1 and W9b floor. A W5 experiment on this design's 1,536 clean players that must show W5's own clean share at most 0.02, by the one-sided 97.5% exact rule, holds at counts up to 19, with probability 0.8553 when the true share is 0.01 and 0.2333 at 0.015. So it can be run and powered on this generator and size if the change it tests brings W5's share to about 0.01, under a third of today's; a change that only halves it (to 0.017) holds with probability 0.0949 at this size and needs more players, by Result 5's arithmetic.

*Proof.* (a) A player flagged by W1 or W9b alone has a claimable W1 or W9b estimate. By (M1) each estimate reads only its own key's series and row, and by (M2) a claimable estimate is kept whatever the other keys do, since the cut of 24 never binds. A change confined to W5 (its floor, its prior or its baseline) leaves every W1 and W9b estimate as it is, so each of those 175 players keeps a non-empty list, and the count stays at least 175. (b) The count of W5 flags is binomial on independent players (M3) at the true share; the hold cut is the largest $x$ with $B(x; 1536, 0.02) \le 0.025$, and its power is $B(19; 1536, p)$. These are this run's counts, one sample; the follow-up registers its own power. $\blacksquare$ Checked by `math_check.py` `R11`.

## 6. Assumptions that can fail

- **The per-key identity and the composition (Results 1 and 2).** They held on every estimate of the run: no excess fell within $10^{-9}$ of a floor, and the largest relative error of the scaled excess was $3.0 \times 10^{-16}$. So no ranked list rests on the boundary that Result 2 leaves to the product branch.
- **Unmoved flags (Result 4).** The run checked it on every clean player: W5's 52 and W4.missed's 4 were the same at every floor, and each player's keys outside W1 and W9b did not change.
- **Result 10's prediction failed on its input.** It assumed EXP-0038's unmoved share, 16 to 20 of 774 (0.021 to 0.026). Here the unmoved share is 56 of 1,536, 0.036 [0.028, 0.047], almost all W5 (52). EXP-0038's figures lie below this interval. The prediction's structure held, since W1's and W9b's own counts fell to 8 at the grid's top as EXP-0038's counts suggested. What failed was its floor: with 0.036 already taken, the 60 places the rule allows left W1 and W9b only 4, and they kept 8. One sample's planning figure was used as if it were the population's, which Result 10 said it was not.
- **The guard is exploratory here.** The rule named no candidate, so `guard_at_floor` is empty and no guard test decided anything. The per-floor tables say a candidate anywhere on the grid would have failed it: a test's lower end is below $-\delta$ from 0.03 up.
- **Independence of the arms (Result 7).** By construction: disjoint seed names, constant peer rows.
- **The lab path for production.** EXP-0013's bounds carry over: exact peer rows and five keys push the clean share down against real profiles; the missing exemplar rule pushes it up. Not measured.
- **The generator.** Its chances a game, peer rates, W5's evaluation baseline and the dispersion are EXP-0002's assumptions; W5's share of clean flags rests on them, and Result 11's planning figures with it.
