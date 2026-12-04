# EXP-0040: the maths

EXP-0040 compares two estimates of W5 (failing to convert a winning position) on the same synthetic players: today's, under a flat prior, and a candidate that gives W5 the prior rule every other key has, centred on W5's evaluation baseline. This file says why W5 flags clean players, and why the prior is the lever where the floor and the minimum evidence are not (Result 1). It proves that the lab's two-row emulation gives the product's candidate estimate and ranking exactly, with no boundary (Result 2), and gives the planning model's figures (Result 3). It then covers the primary criterion's error, size and power (Result 4), the guard's flaw, its reach, its 30-game bound and its size (Result 5), the whole rule's error and the budget (Result 6), and the predicted outcome (Result 7). `math_check.py` checks each result: in exact arithmetic, against the lines of the product the proofs read, on a model of W5's estimate that it checks against a per-player transcription of `priority.rs`, and against `power.json`. None of its checks calls the algorithm or prints a share or a recall of the run. Sections 5 and 6 come with the decision.

## 1. Notation

| Symbol | Meaning | Unit | Source |
|---|---|---|---|
| $g$ | games in the window at a build: 30 or 60 (clean), 30 or 80 (guard) | games | `CLEAN_GAMES`, `GUARD_GAMES` |
| $c_t, e_t$ | W5's chances and events in game $t$; $c_t \sim \mathrm{Bernoulli}(0.4)$, $e_t \sim \mathrm{Bin}(c_t, \theta)$ | – | EXP-0002 `KEYS["W5"]`, `chances`, `events` |
| $\theta$ | the true W5 rate: $0.15$ for a clean player, $\theta_g = 0.30$ for the guard's | share | EXP-0002 `true_rate`; `guard_theta` |
| $m = 0.15$ | W5's evaluation baseline: the row's median and pooled rate, the same in every band | share | EXP-0002 `stat("W5", 0.15, peer=False)`; `model_baseline` with $e = 1$ |
| $\epsilon = 1$ | the row's points lost a failure (`epl_per_event`) | points | EXP-0002 `stat` |
| $N_r = \sum_t c_t$, $K_r = \sum_t e_t$ | the raw chances and events | – | `n_unweighted`, `k_unweighted` |
| $(k, n)$ | the counted data: recency-weighted, at the effective sample size, divided by the dispersion | – | `data_counts` |
| $s$ | the candidate's prior strength, $\min(30, 2 n / g)$ | chances | `prior_strength`, `n0(W5)`, `PriorRule::CHAMPION` |
| $\mathrm{Beta}(\alpha, \beta)$, $\bar\theta$, $\ell$ | W5's posterior, its mean and its 10% quantile (the 80% interval's lower end, widened to the mean) | – | `posterior` |
| $E = \max(0, \bar\theta - m)\, (N_r / g)\, \epsilon$ | the excess | points a game | `estimate_with_prior` |
| $F = 0.02$ | the ranking floor | points a game | `RANK_MIN_EXCESS_PER_GAME` |
| $V = 15$ | W5's minimum evidence | chances | `min_evidence(W5)` |
| $R$, $C$ | the reference arm (today) and the candidate arm | – | `ARMS` |
| $N = 12{,}288$ | clean players: 6 cells of 2,048 | players | `CLEAN_PER_CELL` |
| $X$ | clean players whose ranked list holds W5 at 30 games in arm $C$ | players | `summarise` |
| $p$ | the true share behind $X$ | share | – |
| $b = 0.02$, $\alpha = 0.05$ | the bar for W5's share, and one minus the interval's two-sided level | – | `BAR`, `LEVEL` |
| $x^\*$ | the largest $x$ with $B(x; N, b) \le \alpha / 2$ | players | Result 4 |
| $M = 3{,}840$ | W5-flawed guard players: 6 cells of 640 | players | `GUARD_PER_CELL` |
| $(n_{11}, n_{10}, n_{01}, n_{00})$ | the guard's paired table at 80 games: W5 in the top two in $C$ and $R$, in $C$ only, in $R$ only, in neither | players | `paired` |
| $\Delta$ | the true difference in recall at 2, $C$ minus $R$, at 80 games | share | – |
| $\delta = 0.10$, $1 - \beta = 0.90$ | the guard's margin and its interval's two-sided level | – | `MARGIN`, `GUARD_LEVEL` |

The population is the synthetic players of EXP-0002's generator (pre-registration, section 7). The randomness is over the seeded draws of their games.

## 2. Model

**(M1) W5's estimate** (`backend/crates/profile-core/src/stats/priority.rs`, `estimate_with_prior`, and `posterior.rs`). From $(k, n)$ and a prior $(\mu, s_0)$, the posterior is $\alpha = s_0 \mu + k$, $\beta = s_0 (1 - \mu) + n - k$ (a shape of exactly 0 becomes $10^{-3}$). Today W5 is estimated by `estimate_weakness_against_model`, which passes $(\mu, s_0) = (0.5, 2)$, the flat $\mathrm{Beta}(1, 1)$. A key with a benchmark row is estimated by `estimate_weakness`, which passes no override, so its prior is the row's pooled rate with strength `prior_strength`: under the champion's rule (EXP-0006, ADR 0110), $\min(n_0[\text{key}], 2 n / g)$. W5 is credible when the reason is ok (at least 30 games, a benchmark, at least one event), $\ell > m$ and $E \ge F$. It is claimable, and so in the ranked list, when it is credible and $N_r \ge V$ (`claimable_weakness`: `min_evidence_met`, a positive priority, a median and a percentile).

**(M2) The ranking** (`bench::lab::rank_player`), as EXP-0039's (M2). The rankable estimates are sorted by priority, then by key. Each claimable one is kept, until 24 are kept, a cut that never binds with five keys. A clean player is flagged on W5 when W5 is in the list; a guard player is found when W5 is first or second.

**(M3) Independence.** Players are drawn one after another from seeded streams. Each player's estimates are functions of their own draws and of constant rows. The clean arm's six streams and the guard's six have different names. The two arms of one player are functions of the same draws, so they are paired.

**(M4) The guard's table** is multinomial with probabilities $(\pi_{11}, \pi_{10}, \pi_{01}, \pi_{00})$ and $\Delta = \pi_{10} - \pi_{01}$.

## 3. Estimators

The primary: $\hat p = X / N$ with its 95% Clopper-Pearson interval, EXP-0013's (`EXP13.clopper_pearson`), whose upper end is $U(x) = I^{-1}_{1-\alpha/2}(x + 1, N - x)$. The criterion holds when $U(X) \le b$, that is $X \le x^\*$ (Result 4).

The guard: Newcombe's (1998) method 10 for the paired difference, at level $1 - \beta$ (`rematch_lab.stats.newcombe_paired`), as written out in EXP-0039's `math.md`, section 3. The guard holds when its lower end $L > -\delta$.

The rule (`decide`): $U(X) > b$ gives "not enough", and the guard is not read. Otherwise "ship" if $L > -\delta$, and "the prior costs detection" if not.

Reported: each arm's W5 share at 30 and 60 games, and the paired W5 table on the clean players; each arm's share with any ranked key (D3); the share flagged by a key other than W5; each key's count; the guard's 30-game table, its per-band recall, and whether each test is informative.

## 4. Derivations and proofs

**Result 1 (why W5 flags clean players).** At 30 games, a clean player is flagged on W5 exactly when three things hold: the evidence gate, the interval, and the floor. Only the first two bind.

(a) *The evidence gate.* W5 is claimable only with $N_r \ge 15$, and $N_r \sim \mathrm{Bin}(g, 0.4)$. So $P(N_r \ge 15) = 0.1754$ at 30 games and 0.9950 at 60. At 30 games, about five clean players in six cannot be flagged on W5 at all, whatever their events.

(b) *The floor does not bind.* On the raw counts, with the flat prior, the smallest excess of any $(K_r, N_r)$ with $N_r \ge 15$ whose $\ell$ exceeds $m$ is $46/675 = 0.0681$, at $K_r = 4$, $N_r = 16$. Any W5 estimate that passes the interval at 30 games already costs more than 0.068 a game. So any W5 floor up to 0.068 leaves the 30-game flags as they are, and a floor that moves them lies above the guard's protected 0.06 flaw. On the model (Result 3), with the product's weights and dispersion, the smallest excess of a flagged clean estimate is 0.0689. A floor of 0.06 leaves the 30-game share at 0.0256, and one of 0.07 at 0.0249. At 80 games, a floor of 0.06 cuts the guard flaw's flag share from 0.8163 to 0.5457. This is why EXP-0038's global floor moved W5's clean count only from 16 to 6 across its grid.

(c) *The interval is too easy to pass.* Given the gate, the flag is the event $\ell > m$. Under the flat prior the posterior mean is $(k + 1)/(n + 2)$, which exceeds the counted rate by $(n - 2k)/(n(n + 2))$: a pseudo-event at 1/2, about three times the baseline, with 15 to 30 chances. On the model, the interval clears the baseline for 0.1469 of clean players who pass the gate at 30 games, and 0.1286 at 60. A calibrated test at the 80% interval's lower end would clear the true rate 0.10 of the time; Jeffreys' prior, close to calibrated, clears it 0.0978 of the time at 60 games. So at 30 games W5's clean share is about $0.1744 \times 0.1469 = 0.0256$ on the model. At 60 games the gate is open, and the share is the interval's 0.128. That is why W5's false flags grow with the games: EXP-0039's 52 of 1,536 at 30 games became 222 at 60.

*Proof.* (a) is the binomial law of $N_r$. (b) $\ell$ and $\bar\theta$ increase in $K_r$ at fixed $N_r$, so for each $N_r$ the smallest qualifying $K_r$ gives the smallest excess; the minimum over $N_r \in [15, 30]$ is an exact enumeration, and $(5/18 - 3/20) \times 16/30 = 46/675$. (c) The identity is algebra. The model's figures are a simulation (Result 3). $\blacksquare$ Checked by `math_check.py` `R1`: the binomial, the enumeration in exact rationals, the identity in sympy, the model's figures from `power.json`, and the model against a per-player transcription of `priority.rs`, `data_counts`, `dispersion`, `prior_strength` and `posterior` on 5,400 estimates at rates 0.15, 0.30 and 0.45.

*The lever.* (a) and (c) set the 30-game share. The floor is no lever: it cannot move the share without hiding the protected flaw. A larger minimum evidence is (a) alone. At 20 chances, the model's 30-game share falls to 0.0004 but its 60-game share stays at 0.1134: it moves the false flags from the first report to the second, which is the report D3 does not measure, and it fixes nothing. (c) is the cause, and the candidate removes it: W5 gets the prior every key with a benchmark row has, the champion's $\{m, \min(30, 2n/g)\}$, centred on the baseline instead of on 1/2. This is ADR 0101's own comparison, the evaluation's prediction, used as the prior centre that the flat prior replaced with 1/2. The two other priors are worse choices. Jeffreys' $\mathrm{Beta}(1/2, 1/2)$ leaves the model's 30-game share at 0.0148, and calibrated as in Result 3, 0.0196, at the bar, where it cannot be shown below it. The baseline at a full $n_0 = 30$ chances, uncapped, outweighs a 30-game player's own W5 data about 2.5 to 1, and on the model it costs the guard flaw 0.23 of its 80-game flags.

**Result 2 (the emulation is exact).** Let the product candidate be today's build with one change: `estimate_weakness_against_model` (and its `_with` form) passes no prior override, so it calls `estimate_with_prior(i, None, rule)`, and still marks the estimate `model_baseline`. Let the lab candidate be today's `cli lab profile` on facts that also hold W5's evaluation-baseline row in `reference` (`candidate`). Then, for every player and checkpoint:

- every estimate of the lab candidate is the product candidate's, bit for bit, except W5's `model_baseline` (false against true);
- every estimate of a key other than W5 is the reference arm's;
- `cli lab rank` gives the same ranked list for the lab candidate as for the product candidate, with no boundary case.

*Proof.* `profile_player` passes the facts' `reference` and `model_reference` to `compute_estimates`. There, a key with a row in `reference` takes it (`peer`), `modelled` is `None`, and `estimate_weakness(&input)` is called, that is `estimate_with_prior(i, None, current())`. In the lab candidate, W5's `input.reference` is the row the generator writes, and `model_reference` still holds the same row. In the product candidate, W5 has no peer row, `modelled` is that row, and the changed `estimate_weakness_against_model` calls `estimate_with_prior(i, None, current())` on the same `input`. The same function on the same arguments gives the same estimate, and the `model_baseline: true` override touches nothing else. With no override, the prior is `(pooled, prior_strength(...))` from that row, $\{m, \min(30, 2n/g)\}$ under the champion. Every other key reads only its own series and its own row (`peer` for its own `MetricId`), and those are unchanged, so its estimate is the reference arm's. Finally, the ranking reads an estimate only through `rank_weaknesses` (priority and key), `claimable_weakness` (reason, evidence, events, priority, median, percentile) and `ranked_weakness` (its contract numbers), and none of these reads `model_baseline`. So the two lists are equal. Nothing is scaled, so unlike EXP-0039's Result 2 there is no floating-point boundary. $\blacksquare$ Checked by `math_check.py` `R0` (the lines of `priority.rs`, `posterior.rs`, `constants.rs`, `variant.rs`, `estimates.rs`, `lab.rs` and `mapping.rs` the proof reads, and that the four ranking functions never name `model_baseline`), and `R2`: `candidate` adds only W5's own row, and `analysis.Identity` accepts a candidate posterior at $\{0.15, \min(30, 2n/g)\}$ but rejects the flat prior, an uncapped $n_0$ and a candidate still marked `model_baseline`. `analysis.py` checks it on every player of the run (`Identity`): other keys identical, W5's data, benchmark, evidence and reason identical, the marks as stated, and both posteriors' shapes against their priors to a relative $10^{-12}$. It stops on any violation.

What the lab does not cover: a product branch also changes what reads W5's estimate outside `cli lab profile` and `cli lab rank` (the stored row, the timeline, the coaching input's strengths, which skip `model_baseline` estimates). A shipped change keeps the mark, so that reading does not change. The product branch's own cli must reproduce this run's flags and top twos on the registered seeds (pre-registration, section 3).

**Result 3 (the planning model).** `power.py` simulates (M1) for 200,000 players at each rate (seed `power/model`): EXP-0002's W5 draws, the spread schedule's weights, the champion's effective counts and dispersion, each prior, the interval, the floor and the gate. Its flag shares:

| Arm and games | today (flat) | candidate | Jeffreys | $n_0 = 30$ uncapped | floor 0.06 | evidence 20 |
|---|---|---|---|---|---|---|
| clean, 30 | 0.0256 | 0.0121 | 0.0148 | 0.0021 | 0.0256 | 0.0004 |
| clean, 60 | 0.1279 | 0.0712 | 0.0978 | 0.0212 | 0.0454 | 0.1134 |
| guard, 30 | 0.1169 | 0.0913 | 0.0972 | 0.0430 | 0.1169 | 0.0021 |
| guard, 80 | 0.8163 | 0.7354 | 0.7795 | 0.5827 | 0.5457 | 0.8152 |

The candidate never flags a player that today's rule does not, at either rate or checkpoint (the paired tables' $\pi_{10}$ is 0 to four places). The guard's modelled loss at 80 games is 0.0810, and it is a lower bound on the loss the run measures. The model counts a flag, not a top two. The candidate lowers W5's posterior, and so its priority, for every player whose counted W5 rate is below about 0.73 (where $(k + 0.15 s)/(n + s) < (k + 1)/(n + 2)$), which is every guard player in practice. So W5 can only fall in a list whose other keys are unchanged (Result 2): a player who loses the flag loses the top two, and a player who keeps it can still drop to third. The top-two loss is therefore expected to be at least 0.081.

The model is not the run. EXP-0039 measured 52 of 1,536 clean W5 flags at 30 games (0.0339), against the model's 0.0256: a ratio of 1.3224, and $z = 2.05$ against the model. It also measured 222 at 60 games (0.1445) against 0.1279. EXP-0038 measured 16 of 774 (0.0207), a ratio of 0.8075. Pooled, 68 of 2,310 give a ratio of 1.1499. The planning share for the candidate is the model's 0.0121 times the largest ratio, 1.3224, which gives 0.0160. That is conservative for the clean arm: a larger planning share asks for more players, and the pooled ratio would give 0.0139, at which 12,288 players show the bar with probability about 0.999.

*Proof.* Simulation of (M1), whose code `R1` checks against the transcription. $\blacksquare$ Checked by `math_check.py` `R3`: the shares re-simulated from `math_check/simulation` (40,000 players) within four standard errors of `power.json`, the calibration, the guard's loss and the levers' figures.

**Result 4 (the primary criterion: its error, size and power).** (a) At $N = 12{,}288$, $x^\* = 215$, and $B(215; N, 0.02) = 0.0238 \le \alpha / 2$. So if the candidate's true W5 share is 0.02 or more, the rule passes the criterion with probability at most 0.0238. (b) The criterion holds with probability $B(215; N, p)$: 1.0000, 0.9994, 0.9113 and 0.3533 at $p$ = 0.012, 0.014, 0.016 and 0.018. (c) 2,048 a cell is the smallest size, in steps of 256 up to 3,072, at which that probability is at least 0.90 at the planning share 0.0160 for it and every larger size. At EXP-0039's 1,536 players, the same share would be shown with probability 0.1500.

*Proof.* (a) $X$ is binomial: $N$ independent players (M3), each flagged on W5 by a function of their own W5 series alone (Result 2, (M1)), at a common $p$ since the six cells draw W5 alike (EXP-0002's W5 has no band odds and no dispersion). The Clopper-Pearson upper end is increasing in $x$, and $U(x) \le b \iff B(x; N, b) \le \alpha/2$ (EXP-0013 `math.md`, Result 2), so the criterion is $X \le x^\*$, and $P(X \le x^\* \mid p \ge b) \le B(x^\*; N, b)$. (b) and (c) are the binomial law. $\blacksquare$ Checked by `math_check.py` `R4`: $x^\*$ and its error, the rule's criterion at $x^\* - 1$, $x^\*$ and $x^\* + 1$, the power, the size search against `power.json`, and the power at 1,536.

**Result 5 (the guard).** (a) *The flaw.* $\theta_g = m + 0.06 / (0.4 \times \epsilon) = 0.30$ in every band, and its true excess $(\theta_g - m) \times 0.4 \times \epsilon$ is 0.06 in every band. W5's baseline does not depend on the band, so neither does the rate. (b) *Its reach.* On the model, the candidate loses 0.081 of the flaw's 80-game flags and gains none (Result 3), inside the margin and close to it, so the guard can fail. (c) *The 30-game test cannot fail usefully.* At 30 games no W5 flaw of any size is found more often than $P(N_r \ge 15) = 0.1754$, the gate of Result 1(a). A loss beyond the margin would take more than half of the most a 30-game test could ever find. On the model, the reference recall is 0.1169 and the loss 0.0256. So the rule reads 80 games only. The 30-game table is reported, and marked `informative` only when its reference recall is above twice the margin, 0.20, where a test could lose the margin and keep half of what it found. The model's 0.117 is below that, so the mark is expected to be false. (d) *The size.* 640 a cell (3,840 players) is the smallest of 128, 256, 384, 512, 640, 768, 896, 1,024, 1,280 and 1,536 a cell at which two things hold. (i) The guard passes with probability at least 0.90 at the model's table with its loss 0.005 larger, 0.086, since the model's loss is a lower bound (Result 3): here 0.9113. (ii) A pure loss of exactly the margin passes at most 0.10 of the time at reference recalls of 0.6, 0.7, 0.8 and 0.9: here at most 0.0575. At 640 a cell the guard passes 0.995 of the time at the model's loss of 0.081, and 0.6165 at 0.091. Telling a loss of 0.08 from one of 0.10 takes many players. A guard sized only to catch a loss of the margin would fail a candidate inside it most of the time.

*Proof.* (a) EXP-0039's Result 6 solved for $\theta$, with W5's row from `stat("W5", 0.15, peer=False)` in every band. (c) A W5 hit needs W5 claimable, so $N_r \ge 15$. (b) and (d) are simulations (`power.py`, `power/simulation`, 4,000 tables each, standard error at most 0.008). $\blacksquare$ Checked by `math_check.py` `R5`: the rate and excess from the imported generator and `guard_theta`, the line of `simulate_guard` that draws it, the 30-game bound, the size search against `power.json`, and the margin's pass rate re-simulated at 3,840 players.

**Result 6 (the rule's error, and the budget).** The rule ships a candidate whose true W5 share is at least 0.02, or whose 80-game recall loss is at least 0.10, with probability at most $0.0238 + 0.0575 \approx 0.081$. The clean arm is independent of the guard arm (M3), the criterion's error is Result 4(a), and the guard's is the largest simulated pass rate at the margin, Result 5(d). One run makes $12{,}288 \times 2 \times 2 = 49{,}152$ clean builds and $3{,}840 \times 2 \times 2 = 15{,}360$ guard builds: 64,512 profile calls and 64,512 rank calls.

*Proof.* The union bound. The counts are players times checkpoints times arms, each one profile call and one rank call. $\blacksquare$ Checked by `math_check.py` `R6`, with `decide`'s three branches on hand-built counts and tables.

**Result 7 (the predicted outcome).** `decide` on 4,000 simulated runs at the registered sizes (`power.py`, `predicted`):

| Clean share | Guard loss | ship | the prior costs detection | not enough |
|---|---|---|---|---|
| model, 0.0121 | model, 0.081 | 0.9942 | 0.0057 | 0.0 |
| calibrated, 0.0160 | model, 0.081 | 0.902 | 0.0055 | 0.0925 |
| model, 0.0121 | 0.091 | 0.6075 | 0.3925 | 0.0 |
| calibrated, 0.0160 | 0.091 | 0.5507 | 0.3618 | 0.0875 |

So the outcome turns on the guard. The model's loss of 0.081 is a lower bound on the top-two loss (Result 3), so the rows at 0.091 are as likely a guide as those at 0.081. If the run's 80-game loss is the model's, "ship" is about 0.90 to 0.99. If it is 0.01 larger, "the prior costs detection" is about 0.36 to 0.39 and "ship" about 0.55 to 0.61. These are planning figures from a model and one calibration sample.

*Proof.* Simulation of `decide` on binomial counts and multinomial tables. $\blacksquare$ Checked by `math_check.py` `R7`: the simulated "not enough" against the exact binomial, and the range.

## 5. Numbers

From the registered run (`results.json`, namespace `EXP-0040`, run from the freeze tag at `2be95b4b`), recomputed by `math_check.py` `numbers` (N1 to N6): the Clopper-Pearson ends from the beta quantiles and the guard's interval from `newcombe_paired`, both from the committed counts.

| Quoted as | Formula | Key | Value |
|---|---|---|---|
| ship | section 3, `decide` | `decision`, `w5_upper`, `guard_at_80` | $X = 154 \le x^\* = 215$; $L = -0.0924 > -\delta$ |
| 154 of 12,288, 0.0125 [0.0106, 0.0147] | section 3 | `clean.30.w5.candidate` | upper end 0.01466 |
| today 322 of 12,288, 0.0262 [0.023, 0.029] | section 3 | `clean.30.w5.reference` | – |
| 168 W5 flags removed, none added | paired table | `clean.30.w5_paired` | $(154, 0, 168, 11966)$ |
| guard at 80 games: 0.821 to 0.736, $-0.0849$ [$-0.0924$, $-0.0775$] | section 3 | `guard.80` | $(2828, 0, 326, 686)$; inside the margin by 0.008, and the loss is shown |
| flags alone at 80 games: 327 lost, $-0.0852$ [$-0.0926$, $-0.0778$] | exploratory | `guard.80.w5_flagged` | – |
| by band, the loss at 80 games: B1 0.073, B2 0.088, B3 0.094 | exploratory | `guard.80.by_band` | – |
| guard at 30 games: 0.119 to 0.094, uninformative | Result 5(c) | `guard.30` | – |
| any key at 30 games: 0.134 [0.128, 0.140], today 0.146; keys other than W5 0.123 | Result 2 | `clean.30.any`, `other_keys` | D3 is not met |
| at 60 games: W5 0.122 to 0.067; any key 0.337 to 0.297 | exploratory | `clean.60` | – |
| the identity on 32,256 players, largest relative error $4.3 \times 10^{-16}$ | Result 2 | `identity` | – |
| 64,512 profile and rank calls; 427.7 MB; 953.5 seconds | Result 6 | `compute`, `run.out` | – |
| the model against the run: today's share 0.0262 against 0.0256, the candidate's 0.0125 against 0.0121 | Result 3 | `power.json` | ratio 1.02 |

**Result 8 (after the run: what D3 needs next).** With the candidate, keys other than W5 flag 1,509 of 12,288 clean players at 30 games, 0.123: W1 779, W9b 750 and W4.missed 47. D3 is any key at most 0.05. With W5 at 0.0125, the other keys must fall to about 0.037, a cut of about 0.69 of their flags. No W5 change can do that (Result 2). A follow-up that registers a change to the other keys' ranking can be run and powered at this size: at 12,288 players the any-key share is shown at most 0.05 at counts up to 566, with probability 0.9996 when the true share is 0.04 and 0.7236 when it is 0.045. EXP-0039 showed that a floor for W1 and W9b reaches that only by hiding their 0.06 flaws, so the follow-up's lever is not a floor.

*Proof.* The counts are the run's. A W5 change leaves every other key's estimate as it is (Result 2), so the other keys' flags bound the any-key share from below. The cut and power are EXP-0013's criterion at $N = 12{,}288$ and $t = 0.05$, by Result 4's argument. $\blacksquare$ Checked by `math_check.py` `R8`.

## 6. Assumptions that can fail

- **The version.** The run used the image `rematch-lab:cl`, whose cli is `algo-7.1.0+655b988093e6`. That is older than section 3's `algo-7.1.1+1a3f62c8ec48`, and the image was not built from the run's commit. The 7.1.1 change (`8ea805fb`) changes the order in which the coaching readers pick the newest coaching input (`snapshot.rs` in the profile crate, `db_source.rs` in the ai crate, and the web's readers), adds a migration, and changes the version, the algorithm's records and tests. The lab's profile and rank path calls none of it. The part-two review reran the frozen `analysis.py` on 7.1.1, and its `results.json` differed only in `algorithm_id` (`review.md`).
- **The emulation (Result 2).** It held on all 32,256 players: every other key identical, W5's data and reason identical, and both posteriors' shapes within a relative $4.3 \times 10^{-16}$ of their priors. A product branch must still reproduce the candidate's flags and top twos with its own cli before the change ships.
- **The planning model (Result 3).** It predicted today's 30-game W5 share at 0.0256, and the run measured 0.0262. It predicted the candidate's at 0.0121, and the run measured 0.0125. The calibration ratio of 1.32 from EXP-0039's one sample was too high: that sample was high, as its $z = 2.05$ suggested. The guard's modelled flag loss, 0.081, was a lower bound, as Result 3 said: the run's top-two loss is 0.0849 and its flag loss 0.0852. So almost all of the loss is lost flags, not lost places in the top two.
- **The guard.** It held, with its lower end 0.008 inside the margin, and the loss is shown: about one player in twelve with a real 0.06 W5 flaw is no longer told of it at 80 games. Smaller W5 flaws lose more on the model and are not protected (section 9 of the pre-registration).
- **D3.** Not met. The candidate removes about half of W5's clean flags, but keys other than W5 flag 0.123 at 30 games (Result 8).
- **The lab path for production.** EXP-0013's bounds carry over. In production W5's baseline moves with the player's score lost per failure; the lab fixes it at 0.15.
