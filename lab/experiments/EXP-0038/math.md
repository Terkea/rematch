# EXP-0038: the maths

EXP-0038 reads one clean count at each of 17 ranking floors and, at the smallest floor that meets D3, ten paired detection tables. This file proves that the lab varies the floor exactly as the product would, by scaling the benchmark rows' points lost an event (Result 1); that a clean player's flag can only switch off as the floor rises (Result 2), which is what lets the rule read 17 floors with no correction (Result 3); what the clean arm can find (Result 4); which of the guard's flaws a floor on the grid can hide (Result 5); that testing the guard once, at a floor the clean players chose, keeps its error (Result 6); the guard's size and power, by simulation, and why EXP-0001's 6 players a type cannot hold it (Result 7); and the whole rule's error and the budget (Result 8). `math_check.py` checks each result symbolically, in IEEE doubles, against seeded simulations and against `power.json`; none of its checks calls the algorithm or prints a share or a recall of the run. Sections 5 and 6 are due with the decision.

## 1. Notation

| Symbol | Meaning | Unit | Source |
|---|---|---|---|
| $G = \{f_0 < f_1 < \dots < f_{16}\}$ | the grid, $f_j = 0.02 + 0.005 j$ | points a game | `analysis.py` `GRID` |
| $F$ | the cli's own floor, `RANK_MIN_EXCESS_PER_GAME`; $F = f_0 = 0.02$ | points a game | the manifest, `recommendation.rank_min_excess_per_game` |
| $c_f = F / f$ | the scale applied to every benchmark row's points lost an event at floor $f$ | – | `build`, `at_floor` |
| $\mu$, $[\ell, h]$ | an estimate's posterior mean and 80% interval | rate | `WeaknessEstimate.posterior` |
| $m$ | the benchmark row's median | rate | `band_median` |
| $q$ | the estimate's raw chances a game, `n_unweighted / games_in_window` | chances a game | `estimate_with_prior` |
| $e$ | the benchmark row's points lost an event, `epl_per_event` | points | the facts' `reference` and `model_reference` |
| $E(e) = \max(0, \mu - m)\, q\, e$ | the excess | points a game | `estimate_with_prior` |
| $\kappa$, $\tau$, $\varphi$ | the confidence, the trainability, the fatigue (0 here) | – | `estimate_with_prior` |
| $N = 774$ | clean players: 6 cells of 129 | players | `CLEAN_PER_CELL` |
| $F_i(f)$, $X(f) = \sum_i F_i(f)$ | clean player $i$ flagged at floor $f$ at 30 games, and the count | –, players | `summarise` |
| $p(f) = \frac1N \sum_i P(F_i(f) = 1)$ | the true clean share at floor $f$ | share | – |
| $t = 0.05$, $\alpha = 0.05$ | D3's target, and one minus the clean interval's level | – | EXP-0013 `TARGET`, `LEVEL` |
| $U(x)$ | the 95% Clopper-Pearson upper end at count $x$ of $N$ | share | EXP-0013 `clopper_pearson` |
| $c^\* = 26$ | the largest count EXP-0013's rule holds at, $N = 774$ | players | EXP-0013 `math.md`, Result 2 |
| $f_c$ | the candidate: $\min\{f \in G : U(X(f)) \le t\}$, if any | points a game | `decide` |
| $k$, $g$ | a flaw type (the flawed key) and a checkpoint, $g \in \{30, 80\}$ | – | `SUITE_RATE`, `GUARD_GAMES` |
| $M = 120$ | flawed players a type: 6 cells of 20 | players | `GUARD_PER_CELL` |
| $H_{i}(f)$ | 1 when flawed player $i$'s flawed key is first or second at floor $f$ | – | `summarise` |
| $(n_{11}, n_{10}, n_{01}, n_{00})$ | a type's paired table at checkpoint $g$: found at $f$ and at $F$, at $f$ only, at $F$ only, at neither | players | `paired` |
| $\Delta_{k,g}(f)$ | the true difference in recall at 2, floor $f$ minus $F$ | share | – |
| $\delta = 0.10$, $1 - \beta = 0.90$ | the guard's margin, and the two-sided level of its interval | –, – | `MARGIN`, `GUARD_LEVEL` |

The population is the synthetic players of EXP-0002's generator: clean at $\rho = 1$, and flawed on one key (pre-registration, section 7). The randomness is over the seeded draws of their games.

## 2. Model

**(M1) The excess, the credit and the priority** (`backend/crates/profile-core/src/stats/priority.rs`, `estimate_with_prior`). For an estimate with a usable benchmark row, $\mu$, $[\ell, h]$, $m$, $q$, $\kappa$ and the reason do not depend on $e$: the posterior's prior is the row's pooled rate and the key's strength, the confidence is $P(\theta > m)$ under the posterior, and `benchmark` reads $e$ only to return it for the excess, after checking $0 \le e \le$ `MAX_EPL_PER_EVENT` (1,000). Then

```math
E(e) = \max(0, \mu - m)\, q\, e, \qquad
\operatorname{cred}_F(e) = [\text{reason} = \text{ok}] \wedge [\ell > m] \wedge [E(e) \ge F], \qquad
\pi_F(e) = \operatorname{cred}_F(e)\, E(e)\, \tau\, \kappa\, (1 - \varphi) .
```

**(M2) The ranking** (`bench::lab::rank_player`, `rank_weaknesses`, `claimable_weakness`, `ranked_weakness`). The rankable estimates are sorted by $\pi$, descending, then by key; each in turn is kept when it is claimable (reason ok, minimum evidence met, at least one event, $\pi > 0$ and finite, a median and a percentile) and its contract numbers are finite, until `LIMITS.weaknesses` are kept. A clean player is flagged when the list is not empty; a flawed player is found when the flawed key is among the first two.

**(M3) Independence.** Within an arm, players are drawn one after another from seeded streams, and each one's flags or hits are functions of their own draws and of constant peer rows (EXP-0013, (M1)). The clean arm's six streams and the guard's six have different names, so the two arms are independent. The 17 floors of one player are functions of the same draws, so they are dependent, and Result 2 says how.

**(M4) The guard's tables.** For a type $k$ and checkpoint $g$, the $M$ players are independent, so the paired table is multinomial with probabilities $(\pi_{11}, \pi_{10}, \pi_{01}, \pi_{00})$ and $\Delta_{k,g}(f) = \pi_{10} - \pi_{01}$. `power.py` writes them as recall $p_0 = \pi_{11} + \pi_{01}$ at the reference, a loss $\pi_{01}$ and a gain $\pi_{10}$.

## 3. Estimators

The clean share at floor $f$, $\hat p(f) = X(f)/N$, and its 95% Clopper-Pearson interval, EXP-0013's (`EXP13.clopper_pearson`): $U(x) = I^{-1}_{1-\alpha/2}(x + 1, N - x)$, $U(N) = 1$. EXP-0013's rule holds at $x$ exactly when $U(x) \le t$, that is $x \le c^\*$ (EXP-0013 `math.md`, Result 2).

The guard's interval, Newcombe's (1998) method 10 (`rematch_lab.stats.newcombe_paired`). With $n = n_{11} + n_{10} + n_{01} + n_{00}$, $\hat p_1 = (n_{11} + n_{10})/n$ at the floor, $\hat p_2 = (n_{11} + n_{01})/n$ at the reference, $[l_j, u_j]$ their Wilson intervals at level $1 - \beta$, and

```math
\hat\phi = \frac{n_{11} n_{00} - n_{10} n_{01}}{\sqrt{(n_{11} + n_{10})(n_{01} + n_{00})(n_{11} + n_{01})(n_{10} + n_{00})}} \quad (0 \text{ if the root is } 0),
```

the interval of $d = \hat p_1 - \hat p_2$ is

```math
L = d - \sqrt{(\hat p_1 - l_1)^2 - 2 \hat\phi (\hat p_1 - l_1)(u_2 - \hat p_2) + (u_2 - \hat p_2)^2}, \quad
U = d + \sqrt{(u_1 - \hat p_1)^2 - 2 \hat\phi (u_1 - \hat p_1)(\hat p_2 - l_2) + (\hat p_2 - l_2)^2} .
```

A test holds when $L > -\delta$ (`guard_holds`).

The rule (`decide`): $f_c = \min\{f \in G : X(f) \le c^\*\}$. No $f_c$: "no floor on the grid". $f_c = F$: "keep". Otherwise the ten tests at $f_c$ (five types, $g = 30, 80$): all hold, "ship"; else "the floor costs detection".

## 4. Derivations and proofs

**Result 1 (the floor identity).** For every $f > 0$, an estimate built from facts whose benchmark rows carry $c_f e$ in place of $e$ has the same posterior, interval, reason, minimum evidence and confidence, the excess $c_f E(e)$, $\operatorname{cred}_F(c_f e) = \operatorname{cred}_f(e)$ and $\pi_F(c_f e) = c_f\, \pi_f(e)$. So, in exact arithmetic, the ranked list (its keys and their order) of a player whose rows are scaled by $c_f$ under the cli's floor $F$ is the list the product would give at floor $f$. In IEEE doubles the two can differ only for an estimate whose excess lies within a few units in the last place of $f$.

*Proof.* By (M1), $\mu$, $[\ell, h]$, $m$, $q$, $\kappa$ and the reason are computed without $e$, and the minimum evidence depends on the raw chances only. On the registered grid $c_f = F/f \in [0.2, 1]$, so $0 \le c_f e \le e \le 1{,}000$ and the row stays usable. Then $E(c_f e) = \max(0, \mu - m)\, q\, c_f e = c_f E(e)$, and since $c_f > 0$,

```math
E(c_f e) \ge F \iff c_f E(e) \ge F \iff E(e) \ge F / c_f = f ,
```

so $\operatorname{cred}_F(c_f e) = \operatorname{cred}_f(e)$; and $\pi_F(c_f e) = \operatorname{cred}_f(e)\, c_f E(e)\, \tau \kappa (1 - \varphi) = c_f\, \pi_f(e)$. In (M2), claimable needs $\pi > 0$, which holds at $c_f e$ exactly when it holds at $f$, and the other conditions do not involve $e$. The contract's excess and priority are $c_f$ times the product's, finite, and clamped to $[0, 100]$ and $[0, 1000]$ only for display; the order is taken before. Multiplying every priority by the same $c_f > 0$ keeps their order and their ties, so the sort, and with it the kept list, is the product's at $f$. The scaling applies to every row, W5's evaluation baseline included, whose median the facts fix independently of $e$ (`model_reference`). In doubles, the excess is computed as a product of three rounded factors either way, so the two excesses differ by a relative error of a few units of $2^{-53}$, and the two comparisons with the floor can disagree only within that distance of $f$. `analysis.py` counts every estimate within $10^{-9}$ of a floor and stops on any other disagreement. $\blacksquare$ Checked by `math_check.py` `R1` (sympy for the scaling and the equivalence; $2 \times 10^5$ random excesses in doubles at every floor; random priority lists, sorted before and after scaling) and `R0` (the lines of `priority.rs` the proof reads).

**Result 2 (a clean flag can only switch off as the floor rises; a hit can rise).** (a) For floors $f < f'$ and every player, if the ranked list is not empty at $f'$, it is not empty at $f$. So $X(f)$ is non-increasing along $G$ for the same players, and so is $p(f)$. (b) A flawed player's hit $H_i(f)$ is not monotone in $f$.

*Proof.* (a) By (M1), $\operatorname{cred}_{f'} \Rightarrow \operatorname{cred}_f$, since the reason and $\ell > m$ do not depend on the floor and $E \ge f' > f$; and where both hold, $\pi_f = \pi_{f'} > 0$. So an estimate claimable at $f'$ is claimable at $f$, its contract numbers are the same, and by (M2) a list with an estimate that passes `ranked_weakness` keeps at least one, since the loop stops only once it has kept `LIMITS.weaknesses` $\ge 1$. Taking expectations, $p(f) \ge p(f')$. (b) An example: a flawed key with excess 0.08 behind two clean keys with excesses 0.03 and 0.03 and higher priorities is third at $f = 0.02$ and first at $f = 0.035$. $\blacksquare$ Checked by `math_check.py` `R2`, on a model of (M1) and (M2) with random estimates, and on that example. `analysis.py` also checks (a) on every clean player of the run.

**Result 3 (the clean criterion needs no correction across the grid).** Whatever the shape of $p$, the chance that the rule names a candidate whose true share is above the target is at most $\alpha/2$:

```math
P\big(f_c \text{ exists and } p(f_c) > t\big) \le \alpha / 2 = 0.025 ,
```

when the cells flag at one rate at each floor, and also when they differ (EXP-0013 `math.md`, Result 4(a)).

*Proof.* By Result 2(a), $p$ is non-increasing, so the floors with $p(f) > t$ are $f_0, \dots, f_a$ for some $a$ (if none, there is nothing to prove). If $f_c$ exists and $p(f_c) > t$, then $f_c \le f_a$, and by Result 2(a) on the same players $X(f_a) \le X(f_c) \le c^\*$: EXP-0013's rule holds at $f_a$. So the event is contained in $\{X(f_a) \le c^\*\}$, and

```math
P(X(f_a) \le c^*) \le B(c^*; N, p(f_a)) \le B(c^*; N, t) = 0.0178 \le \alpha/2 ,
```

by EXP-0013's Result 3 (one rate) or Result 4(a) (cells at different rates, Hoeffding 1956, whose condition $N p - 1 \ge c^\* + 1$ holds for $p \ge t$). The guard plays no part: "ship", "keep" and "the floor costs detection" all name $f_c$. This is the fixed-sequence principle made pathwise: the 17 tests cannot err independently, because one count bounds every lower floor's. $\blacksquare$ Checked by `math_check.py` `R3`: the bound in exact arithmetic, and a seeded simulation of `decide` with flags coupled as Result 2(a) makes them, at a shape that sits just above the target over most of the grid, where the bound is nearly reached; and with uncoupled flags, which break it.

**Result 4 (what the clean arm finds).** For any $f \in G$, $P(f_c \le f) \ge P(X(f) \le c^\*)$, which is $B(c^\*; N, p(f))$ with cells at one rate and at least that when they differ, provided $N p(f) + 1 \le c^\*$, that is $p(f) \le 0.0323$. At $N = 774$: $B(26; 774, p) = 0.9955$, 0.9446, 0.7607, 0.4660, 0.2092, 0.0697 and 0.0178 at $p = 0.02$, 0.025, 0.03, 0.035, 0.04, 0.045 and 0.05.

*Proof.* $f$ held implies $f_c \le f$, since $f_c$ is the smallest held floor. The binomial and Hoeffding bounds are EXP-0013's Results 3 and 4(c), with $c^\* = 26$: Hoeffding's lower-tail inequality $P(S \le c) \ge B(c; N, \bar p)$ needs $N \bar p + 1 \le c$. $\blacksquare$ Checked by `math_check.py` `R4`, against `power.json`.

**Result 5 (which flaws the grid can hide).** With the flawed key at odds $\rho_k$ over its band's peers, $\rho_k = \operatorname{odds}(r_k) / \operatorname{odds}(\mu_{k,B2})$ for the suite's rate $r_k$, the flaw's true excess in band $b$ is

```math
E^\star_{k,b} = (\theta_{k,b} - \mu_{k,b})\, \bar q_k\, e_k , \qquad
\theta_{k,b} = \operatorname{odds}^{-1}\!\big(\rho_k \operatorname{odds}(\mu_{k,b})\big),
```

with $\bar q_k$ the generator's mean chances a game (W1 53, W4.missed 1, W7.traps 1, W9b $31.8/3 = 10.6$, W5 0.4) and $e_k$ the row's points lost an event (0.3, and 1 for W5). Across B1, B2 and B3 it is 0.902, 0.731 and 0.592 for W1; 0.062, 0.060 and 0.057 for W4.missed; 0.068, 0.060 and 0.052 for W7.traps; 0.856, 0.731 and 0.618 for W9b; and 0.140 in every band for W5. Only W4.missed and W7.traps lie inside the grid's range $[0.02, 0.10]$.

*Proof.* The generator draws each chance's event with probability $\theta_{k,b}$ (`true_rate` at $\rho_k$), its rows' median is $\mu_{k,b}$ (`peer_rate`; for W5 the evaluation baseline 0.15 in every band), and its chances a game have mean $\bar q_k$ (EXP-0013 `math.md`, (M3)). The excess of (M1) at $\mu = \theta$, $q = \bar q$ is $E^\star$. The figures are this formula at the generator's constants. $\blacksquare$ Checked by `math_check.py` `R5`, from the imported generator. As games grow, the estimate's excess tends to $E^\star$, so a floor above $E^\star$ hides the flaw for nearly every player and one well below it for nearly none; at 30 and 80 games the estimate's spread blurs that edge, and W5, with 0.4 chances a game, can lose some credit near the grid's top.

**Result 6 (the guard, tested once at a chosen floor).** Let $\mathcal B$ be the event that the rule ships a floor $f$ at which some type and checkpoint has $\Delta_{k,g}(f) \le -\delta$. Then

```math
P(\mathcal B) \le \max_{f \in G} \ \max_{(k, g):\, \Delta_{k,g}(f) \le -\delta} P\big(L_{k,g}(f) > -\delta\big),
```

the largest pass rate of one test at the margin or beyond: no factor for the 17 floors or the ten tests.

*Proof.* $f_c$ is a function of the clean arm alone, which is independent of the guard arm (M3). So

```math
P(\mathcal B) = \sum_{f} P(f_c = f)\, P(\text{all ten tests hold at } f) \, [\exists (k, g): \Delta_{k,g}(f) \le -\delta]
\le \max_f P(\text{all hold at } f)\, [\cdot] ,
```

and all ten holding implies the one with $\Delta_{k,g}(f) \le -\delta$ holds (the intersection-union principle, Berger 1982: a test that passes only when every component passes has the size of its largest component). $\blacksquare$ Checked by `math_check.py` `R6`: the arms' seed names are disjoint; `decide` reads the guard only at the candidate (it runs with tables for that floor alone) and fails when any one test fails, including a lower end exactly at $-\delta$.

**Result 7 (the guard's size and power, and K2's limit).** Newcombe's interval has no exact coverage, so the size is simulated (`power.py`, from `power/guard`). At $M = 120$ and level 0.90, a type whose recall falls by exactly $\delta$ ($\pi_{01} = 0.10$, $\pi_{10} = 0$) passes with probability 0.0875, 0.0737, 0.0772, 0.0625 and 0.0437 at $p_0 = 0.3$, 0.5, 0.7, 0.9 and 0.95; a fall of 0.15 passes 0.0008 and of 0.20 0.0003 at $p_0 = 0.5$. With the two flaws inside the grid's reach churning 0.05 each way and no net loss, the guard passes 0.9267. At level 0.80 the pass rate at the margin is 0.084 to 0.145 at $M = 120$, above 0.10, which is why the level is 0.90. With EXP-0001's 6 players a type, 5 of 6 found at both floors and nothing changed ($n_{11} = 5$, $n_{00} = 1$), the 90% interval is $[-0.2072, 0.2072]$, so the test fails with no change at all: by K2's arithmetic, a guard on 6 players a type cannot pass.

*Proof.* The simulations draw the multinomial tables of (M4) and call `decide` with a clean count that makes the first candidate the chosen one; their Monte Carlo standard errors are at most $\sqrt{0.25/4000} = 0.0079$. The last figure is the formula of section 3 at $(5, 0, 0, 1)$: $d = 0$, $\hat\phi = 1$, and both ends are $\pm\big((\hat p - l) - (u - \hat p)\big)$ with the Wilson ends of $5/6$ at 90%. $\blacksquare$ Checked by `math_check.py` `R7`: an independent implementation of the formula of section 3, compared with `rematch_lab.stats.newcombe_paired` on random tables; the margin's pass rate re-simulated at $M = 120$ from `math_check/simulation`, within 4 standard errors of `power.json` and below 0.10 at every $p_0$; the 6-a-type interval.

**Result 8 (the rule's error, and the budget).** The rule ships a floor that fails D3 or hides at least $\delta$ of some type's recall with probability at most $0.025 + 0.0875 \approx 0.11$. One run makes $774 \times 2 \times 17 = 26{,}316$ clean builds and $600 \times 2 \times 17 = 20{,}400$ guard builds: 46,716 profile calls and 46,716 rank calls.

*Proof.* The union bound over Results 3 and 6, with Result 7's largest simulated size. The counts are players times checkpoints times floors. $\blacksquare$ Checked by `math_check.py` `R8`.

## 5. Numbers

From the registered run (`results.json`, `algo-7.1.0+655b988093e6`, namespace `EXP-0038/registered`), recomputed by `math_check.py` `numbers` (N1 to N8): the Clopper-Pearson ends from the binomial law and the Newcombe ends from the formula of section 3, both written out again in `math_check.py`, from the committed counts and paired tables.

| Quoted as | Formula | Key | Value |
|---|---|---|---|
| the floor costs detection, at 0.075 | section 3, `decide` | `decision`, `floor` | 0.075 is the first floor with $X(f) \le c^\* = 26$ |
| 21 of 774, 0.027 [0.017, 0.041] at 0.075 | section 3 | `per_floor[11].clean.30` | $U(21) = 0.0412 \le t$ |
| 36 of 774 at 0.070, upper end 0.064 | section 3 | `per_floor[10].clean.30` | $36 > c^\*$ |
| 114 of 774, 0.147 [0.123, 0.174] at 0.02 | section 3 | `per_floor[0].clean.30` | EXP-0013 measured 0.155 [0.130, 0.182] |
| W4.missed at 80: 0.950 to 0.142, $-0.808$ [$-0.857$, $-0.737$] | section 3 | `guard_at_floor`, table (17, 0, 97, 6) | fails |
| W7.traps at 80: 0.983 to 0.192, $-0.792$ [$-0.844$, $-0.720$] | section 3 | table (23, 0, 95, 2) | fails |
| W5 at 80: 1.000 to 0.925, $-0.075$ [$-0.125$, $-0.037$] | section 3 | table (111, 0, 9, 0) | fails |
| W4.missed at 30: 0.067 to 0.050, $-0.017$ [$-0.047$, 0.007] | section 3 | table (6, 0, 2, 112) | holds |
| the other six tests: no discordant player, $\pm 0.022$ at most | section 3 | `guard_at_floor` | hold |
| ranked weaknesses at 30 games, 0.02 to 0.075: W1 44 to 7, W9b 56 to 5, W5 16 to 10, W4.missed 4 to 1, W7.traps 0 | exploratory | `per_floor[].clean_by_key` | – |
| W5's 16 unchanged up to 0.070 | exploratory | `per_floor[0..10].clean_by_key.W5` | 16 |
| 60 games: 274 of 774 (0.354) at 0.02, 12 of 774 (0.016) at 0.075 | exploratory | `per_floor[].clean.60` | – |
| macro recall at 80 games: 0.987 at 0.02, 0.652 at 0.075 | exploratory | `per_floor[].guard_macro_80` | – |
| identity: 0 boundary estimates, largest relative error 3.0e-16 | Result 1 | `identity` | – |
| 46,716 profile and rank calls; 378.1 MB; 745.6 seconds | Result 8 | `compute`, `run.out` | – |

**Result 9 (after the run: what a per-key floor for W1 and W9b needs to be run and powered).** A follow-up that raises the floor for W1 and W9b only, keeping 0.02 for the other keys, can be run and powered under three conditions.

- (a) *The flags it cannot move.* At 30 games and today's floor, W5 ranked 16 clean players and W4.missed 4 (`per_floor[0].clean_by_key`), and W5's 16 did not move up to 0.070. A W1 and W9b floor leaves them all, so its 30-game count is at least 16 of 774, 0.021, and those two keys alone can flag up to 20, 0.026. EXP-0013's rule at 774 players holds with probability $B(26; 774, p)$: 0.9931 at $p = 16/774$, 0.9248 at $20/774$ and 0.7607 at 0.03, and below 0.80 once $p > 0.0292$. So at 774 players the follow-up is powered only if its floor leaves W1 and W9b fewer than about 7 of 774 expected flags beyond W5's 16. At a true share of 0.03 the smallest stable size with power 0.80 is 852 players, and at 0.035 it is 1,536. These are this run's realised counts, one sample; the follow-up registers its own power.
- (b) *A guard that can fail.* The suite's W1 and W9b flaws cost 0.59 to 0.90 points a game (Result 5), so no floor below 0.59 can hide them: on those flaws alone a W1 and W9b floor's guard cannot fail. The follow-up's guard needs smaller W1 and W9b flaws whose true excess spans its grid. In band B2, by Result 5's formula, a true excess of 0.03, 0.05 and 0.08 points a game is a W1 rate of 0.00589, 0.00714 and 0.00903 (odds over the peers 1.474, 1.792 and 2.269) and a W9b rate of 0.02943, 0.03572 and 0.04516 (odds 1.486, 1.815 and 2.317).
- (c) *Emulation.* Scaling only W1's and W9b's rows by $c_k = F / f_k$ credits each key exactly as a per-key floor would (Result 1, key by key), so a clean player's flag, which depends only on whether some key is credited, is emulated exactly. The top two are not: the scaled priorities $c_k \pi_k$ can order two keys differently from the product's $\pi_k$ when $c_k$ differs between them. So the guard must run on a product candidate branch, a cli whose `priority.rs` holds the per-key floor, or the follow-up must prove that the order cannot change the top two for its flaws.

*Proof.* (a) A W5 or W4.missed estimate's credit depends on its own excess and the floor for its own key (M1), which the follow-up holds at 0.02; and a player with one credited, claimable key is flagged (Result 2). W5 has one estimate a player, so its 16 ranked estimates are 16 players. The binomial figures and the sizes are Result 4's arithmetic, at $c^\*$ for each $N$ (EXP-0013, Result 2). (b) Result 5's formula solved for $\theta$: $\theta = \mu + E / (\bar q e)$ with $\mu = 0.004$, $\bar q = 53$ for W1 and $\mu = 0.02$, $\bar q = 10.6$ for W9b, $e = 0.3$. (c) The first part is Result 1 for each key; for the second, two credited keys with $\pi_i > \pi_j$ swap under scales with $c_i \pi_i < c_j \pi_j$, which happens whenever $c_i / c_j < \pi_j / \pi_i$. $\blacksquare$ Checked by `math_check.py` `R9`.

## 6. Assumptions that can fail

- **The floor identity (Result 1).** It held on every estimate of the run: no excess fell within $10^{-9}$ of a floor, and the largest relative error of the scaled excess was $3.0 \times 10^{-16}$. The part-two review reproduced `results.json` byte for byte. It is an identity of the lab path's code. A future change that reads `epl_per_event` anywhere but the excess would break it, and the `Identity` check would stop the run.
- **Monotone flags (Result 2) and no correction across the grid (Result 3).** The run checked Result 2(a) on every clean player, and the counts fall along the grid from 114 to 11. Result 3 needs nothing else.
- **Independence of the arms (Result 6).** It holds by construction: disjoint seed names, constant peer rows.
- **Newcombe's interval is approximate (Result 7).** The three failing tests fail by far more than any approximation could move: their upper ends are $-0.737$, $-0.720$ and $-0.037$, all below zero, so the losses are shown, not only not ruled out. For W5 a loss as large as the margin is not shown.
- **The guard's flaws.** Only W4.missed and W7.traps can bind (Result 5), and only at 80 games: at 30 games W7.traps ranked for no one at either floor and W4.missed was in the top two for 8 of 120 at today's floor. The verdict is about the suite's flaw sizes. Smaller real flaws in other keys were not in the guard; a floor of 0.075 hides by design any flaw that costs less.
- **The lab path for production.** EXP-0013's bounds carry over: exact peer rows and five keys push the clean share down against real profiles, and the missing exemplar rule pushes it up. Not measured.
- **The generator.** Its chances a game, peer rates and dispersion are EXP-0002's assumptions, and Result 5's true excesses rest on them.
- **Result 9's planning figures.** W5's 16 and W4.missed's 4 are one sample's counts. A fresh draw will differ, and the follow-up must register its power from its own design, not from these numbers.
