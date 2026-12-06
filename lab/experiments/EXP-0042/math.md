# EXP-0042: the maths

EXP-0042 was decided without a run (`decision.md`). This file proves the four results its
diagnosis rests on, and section 5 lists the numbers it quotes. `math_check.py` checks them; it is
standard library only, so the identities are checked on dense numeric grids, not with sympy.

## 1. Notation

| Symbol | Meaning | Unit | Source |
|---|---|---|---|
| $G$ | the player's analysed games in the window | games | `priority.rs` `games_in_window` |
| $n_u$ | the key's chances in the window, unweighted | chances | `priority.rs` `n_unweighted` |
| $c$ | chances a game, $n_u / G$ | chances a game | `priority.rs` `per_game` |
| $f$, $\lambda$ | a band's share of games with a chance, and the mean chances of such a game | – | T2's `reference.json`: `nGames / games`, `oppsPerGame` |
| $m$ | the band's median rate of the key | – | `reference.json` `median` |
| $e$ | the band's points lost an event | points | `reference.json` `eplPerEvent` |
| $\theta$, $\hat\theta$ | the true rate and the posterior mean | – | `posterior.rs` |
| $F$ | the ranking floor, 0.02 | points a game | `RANK_MIN_EXCESS_PER_GAME` |
| $M$ | the minimum evidence, 40 for W4.missed and W9b | chances | `constants.rs` `min_evidence` |
| $n$, $k$ | the effective chances and events after weighting and dispersion | – | `priority.rs` `data_counts` |
| $n_0'$ | the prior's strength, $\min(n_0, 2n/G)$ | chances | `priority.rs` `prior_strength` |

## 2. Model

The champion ranks a key only when four things hold: the reason is `Ok` (at least 30 games and an
event), $n_u \ge M$ (`claimable_weakness`), the 80% interval's lower end lies above $m$, and the
excess is at least $F$:

```math
\mathrm{excess} = \max(0, \hat\theta - m)\, c\, e .
```

Its posterior is $\mathrm{Beta}(n_0' \mu + k,\ n_0'(1 - \mu) + n - k)$ with $\mu$ the band's pooled
rate. A band's chances a game are $f \lambda$. The interval and the floor are held fixed in every
comparison; only $M$ moves.

## 3. Estimators

- The diagnosis (`dev/diagnosis.py`): each of P1's planted units through a transcription of the
  four conditions above and of `ns2.focus_key`. Each share is a count over the planted units of
  one key. It decides nothing.
- The planning frontier (`power.py`, `frontier`): the share of modelled clean players flagged
  on W4.missed or W9b at a minimum evidence $M'$ and not at $M$ (Result 4), at 30 games.

## 4. Derivations and proofs

**Result 1 (the floor's reach).** The excess is at most $(1 - m)\, c\, e$, and it reaches $F$
exactly at the rate $\theta^* = m + F / (c\, e)$.

*Proof.* $\hat\theta \le 1$, so $\max(0, \hat\theta - m) \le 1 - m$, and $c, e \ge 0$. At
$\hat\theta = \theta^*$ the excess is $(F / (c\, e))\, c\, e = F$, and it rises with
$\hat\theta$. $\blacksquare$ Checked by `math_check.py` `Result 1` (grid) and `N2`, `N3`.

**Result 2 (the gate in games).** A player with $c$ chances a game meets $M$ after
$\lceil M / c \rceil$ games; at $G$ games, exactly when $c \ge M / G$.

*Proof.* $n_u = c\, G \ge M \iff G \ge M / c$; the least integer is the ceiling. $\blacksquare$
Checked by `Result 2` (grid) and `N4`.

**Result 3 (the prior's weight).** The prior moves the posterior mean by a weight of at most
$2 / (G + 2)$, whatever the key.

*Proof.* $\hat\theta = (n_0' \mu + k) / (n_0' + n) = r + w (\mu - r)$ with $r = k / n$ and
$w = n_0' / (n_0' + n)$. $w$ rises with $n_0'$, and $n_0' \le 2n / G$, so
$w \le (2n/G) / (2n/G + n) = 2 / (G + 2)$. $\blacksquare$ Checked by `Result 3` (grid) and `N5`.

**Result 4 (a lower gate only adds flags).** With the interval and the floor fixed, the keys
flagged at a minimum evidence $M' \le M$ contain those flagged at $M$. So the clean players
flagged at $M'$ and not at $M$ are exactly the rise in D3, and they are nested in $M'$.

*Proof.* The gate is the only condition that reads $M$, and $n_u \ge M$ implies $n_u \ge M'$.
A player shown a weakness at $M$ is shown one at $M'$. The share of players shown one at $M'$ is
therefore the share at $M$ plus the share newly flagged. $\blacksquare$ Checked by `Result 4`
(simulation).

## 5. Numbers

| Quoted as | Formula | Key | Value |
|---|---|---|---|
| W4.missed 0.6579 chances a game in B2; W9b 0.0934 in B1, 0.2070 in B2 | $f \lambda$ | `math_check` `N1` | 0.6579, 0.0934, 0.2070 |
| W9b's excess at a rate of 1: 0.0620 (B2), 0.0284 (B1) | Result 1 | `N2` | 0.0620, 0.0284 |
| the least rate that clears the floor: W9b 0.4008, W4.missed 0.2384 (B2) | Result 1 | `N3` | 0.4008, 0.2384 |
| games to 40 chances in B2: 61 (W4.missed), 194 (W9b); 1.3333 a game at 30 games | Result 2 | `N4` | 61, 194, 1.3333 |
| the prior's weight at 30 games, 0.0625 | Result 3 | `N5` | 0.0625 |
| the replica reproduces #243 (P1 0.749065) | – | `dev/diagnosis.json` `reproduces_published` | true |
| the clean rise at no gate, 0.0574 | Result 4 | `power.json` `frontier_30` | 0.0574 |

## 6. Assumptions that can fail

- **The transcription.** The diagnosis is a Python copy of the champion, not the product. It
  reproduces #243's six per-key counts and shares exactly, which tests the champion arm only.
- **The timeline's state.** The challenger's focus shares assume a newly ranked planted key has a
  focus state. The timeline gates states on the same $M$ (`series.rs`), so this holds only if a
  spec field moves both gates.
- **The clean model.** The frontier's clean players are modelled from T2's band rows (a game has
  a chance with probability $f$, then $1 + \mathrm{Poisson}(\lambda - 1)$ chances), at the band's
  median, with no other key. Result 4 makes it an upper bound on the D3 rise, but the chance
  structure is not observed. No run checks it, since none was made.
- **The band rows** are one month of Lichess rapid games below 2000 (#243's dev split), not
  chess.com peers.
