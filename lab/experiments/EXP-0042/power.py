"""EXP-0042's power analysis (preregistration.md, section 6): the section 9 rule, `decide` in
analysis.py, on simulated counts. No algorithm is called.

1. The clean model (math.md, (M2)): W4.missed and W9b drawn as T2's dev reference measures them
   on real Lichess games (a game has a chance with probability f, then 1 + Poisson(lambda - 1)
   chances), at the band median, two games a day, through a transcription of the champion's
   estimate (`priority.rs`: recency weights, effective counts, dispersion, the prior capped at two
   games, the 80% interval, the excess and the floor) with and without the minimum evidence. The
   share of clean players the challenger newly flags on either key bounds the D3 increase
   (math.md, Result 4). It is computed at 30 games (the guard) and 60 (secondary), at the median
   and, as a sensitivity, at the pooled rate.
2. The guard's size, exact (binomial): the smallest clean arm a cell on the list at which the
   guard holds with probability at least 0.90 when the true increase is half the margin. Its
   error at the margin is at most 0.025 by the interval's construction (Result 5).
3. The frontier: the clean rise at each minimum evidence of `analysis.GRID` (math.md, Result 4).
4. The primary's power: each key's paired hit table drawn from the diagnosis's shares
   (`dev/diagnosis.json`, `hit_by_min_evidence`), at the expected number of fresh units, with an
   allowance of 0.01 for units the challenger loses; and at a gain of 0.15.
5. The predicted outcome: `decide` over the whole grid on simulated tables and clean counts, at
   the model and with the model's clean shares halved.

Randomness only from `seed("EXP-0042/scratch", "power/...")`.

    python power.py > power.json
"""

from __future__ import annotations

import importlib.util
import json
import math
from pathlib import Path

import numpy as np
from scipy import stats

from rematch_lab.experiments import seed

HERE = Path(__file__).resolve().parent
_spec = importlib.util.spec_from_file_location("exp0042_analysis", HERE / "analysis.py")
assert _spec is not None and _spec.loader is not None
analysis = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(analysis)

NS = analysis.SCRATCH_NS

# ---- the model (math.md, (M2)); constants from the product's sources ---------------------------
HALF_LIFE = 60.0  # weights.rs
SPACING_DAYS = 0.5  # two games a day (EXP-0002's schedule)
AFTER_LAST = 1.0 / 24.0  # the build's clock: an hour after the last game
MAX_DISPERSION = 10.0  # variant.rs
SHAPE_FLOOR = 1e-3  # posterior.rs
PRIOR_GAMES = 2.0  # the champion's cap
FLOOR = 0.02  # RANK_MIN_EXCESS_PER_GAME
TAIL = 0.1  # the 80% interval's lower tail
N0 = {"W4.missed": 40.0, "W9b": 40.0}  # constants.rs
MIN_EVIDENCE = {"W4.missed": 40.0, "W9b": 40.0}  # constants.rs
DESIGN_EFFECT = 1.5  # EXP-0002's "de1.5" cell

#: T2's dev reference (`data/t2-ns2/dev/2026-02-2026-03/27b5dbe56ca7a4f3/reference.json`, sha256
#: 90348765a18ee4115dff585587d3ed09c7002d2045d55bbf11a36fc9ea7225f5, PR #243): per band, the
#: share of games with a chance (nGames / games), the mean chances of such a game (oppsPerGame),
#: the median, the pooled rate and the EPL per event.
REFERENCE_SHA256 = "90348765a18ee4115dff585587d3ed09c7002d2045d55bbf11a36fc9ea7225f5"
ROWS = {
    "W4.missed": {
        "B1": (10919 / 36175, 3.232713618463229, 0.11386378452457105, 0.12298147203807581, 0.20322668208235026),
        "B2": (8788 / 37085, 2.776172052799272, 0.09069111151549471, 0.10230766077796451, 0.2057910710417626),
        "B3": (7169 / 38359, 2.5928302413167805, 0.07604978084975081, 0.08801377232623198, 0.18887956600279748),
    },
    "W9b": {
        "B1": (757 / 36175, 4.463672391017173, 0.14033709338281974, 0.1488606096478248, 0.35316174399865224),
        "B2": (1277 / 37085, 6.012529365700861, 0.11509845193578097, 0.12021359729096119, 0.3381664472173263),
        "B3": (2180 / 38359, 7.270642201834862, 0.09672359880084123, 0.10113564668769716, 0.32434344713702573),
    },
}
MODEL_PLAYERS = 20_000  # a cell, for the clean model
SIZES = (256, 512, 768, 1024, 1536, 2048, 3072, 4096)
DESIGN_INCREASE = analysis.GUARD_MARGIN / 2
TARGET_POWER = 0.90
# The fresh units (section 7): the pool of 6,780 less P1's 2,000, times each key's eligible share
# in P1's draws (dev/diagnosis.json `eligible_of_drawn`).
POOL, P1_UNITS = 6780, 2000
ALLOWANCE_LOST = 0.01
SIM = 5_000
PRIMARY_SIM = 2_000


def chances(rng: np.random.Generator, f: float, lam: float, shape: tuple[int, int]) -> np.ndarray:
    has = rng.random(shape) < f
    return np.where(has, 1 + rng.poisson(lam - 1.0, shape), 0)


def events(rng: np.random.Generator, c: np.ndarray, theta: float, lam: float, disp: str) -> np.ndarray:
    """Binomial(c, theta), or beta-binomial with intra-game correlation rho set so the design
    effect at lam chances is DESIGN_EFFECT: 1 + (lam - 1) rho = 1.5."""
    if disp == "none":
        return rng.binomial(c, theta)
    rho = (DESIGN_EFFECT - 1) / (lam - 1)
    kappa = 1 / rho - 1
    p = rng.beta(theta * kappa, (1 - theta) * kappa, c.shape)
    return rng.binomial(c, p)


def flags(e: np.ndarray, c: np.ndarray, row: tuple, key: str, m: float = 0.0
          ) -> tuple[np.ndarray, np.ndarray]:
    """The champion's flag on one key, and the flag with minimum evidence `m` (the challenger's
    is 0), player by player (math.md, (M1))."""
    _, _, med, pooled, epl = row
    players, games = c.shape
    age = (games - 1 - np.arange(games)) * SPACING_DAYS + AFTER_LAST
    w = 0.5 ** (age / HALF_LIFE)
    k = (e * w).sum(1)
    n = (c * w).sum(1)
    n_u = c.sum(1).astype(float)
    k_u = e.sum(1)
    s2 = (c * w * w).sum(1)
    with np.errstate(divide="ignore", invalid="ignore"):
        rate = np.clip(np.where(n > 0, k / n, 0.0), 0, 1)
        n_eff = np.where(s2 > 0, n * n / s2, 0.0)
        var = rate * (1 - rate)
        g = (c > 0).sum(1)
        chi = np.where(c > 0, (e - c * rate[:, None]) ** 2 / (c * var[:, None]), 0.0).sum(1)
        phi = np.where((g >= 2) & (var > 0), chi / np.maximum(g - 1, 1), 1.0)
    phi = np.clip(np.nan_to_num(phi, nan=1.0), 1.0, MAX_DISPERSION)
    n_d = np.where(n > 0, n_eff / phi, 0.0)
    k_d = rate * n_d
    n0 = np.minimum(N0[key], PRIOR_GAMES * n_d / games)
    a = np.maximum(n0 * pooled + k_d, SHAPE_FLOOR)
    b = np.maximum(n0 * (1 - pooled) + n_d - k_d, SHAPE_FLOOR)
    mean = a / (a + b)
    low = np.minimum(stats.beta.ppf(TAIL, a, b), mean)
    excess = np.maximum(0, mean - med) * (n_u / games) * epl
    flagged = (k_u > 0) & (low > med) & (excess >= FLOOR)
    return flagged & (n_u >= MIN_EVIDENCE[key]), flagged & (n_u >= m)


def clean_model(games: int, at: str) -> dict:
    """The share the challenger newly flags on either key, by cell and in all (equal cells)."""
    out = {}
    for band in analysis.BANDS:
        for disp in analysis.DISPERSIONS:
            rng = np.random.default_rng(seed(NS, f"power/clean/{band}/{disp}/{games}/{at}"))
            new_any = np.zeros(MODEL_PLAYERS, dtype=bool)
            cell = {}
            for key, rows in ROWS.items():
                row = rows[band]
                f, lam, med, pooled, _ = row
                theta = med if at == "median" else pooled
                c = chances(rng, f, lam, (MODEL_PLAYERS, games))
                e = events(rng, c, theta, lam, disp)
                champ, chall = flags(e, c, row, key)
                new = chall & ~champ
                new_any |= new
                cell[key] = {"champion": float(champ.mean()), "challenger": float(chall.mean()),
                             "new": float(new.mean()), "lost": float((champ & ~chall).mean())}
            cell["new_any"] = float(new_any.mean())
            out[f"{band}/{disp}"] = cell
    out["new_any"] = float(np.mean([v["new_any"] for v in out.values()]))
    return out


def frontier(games: int) -> dict:
    """The share of clean players newly flagged on either key at each minimum evidence of the
    grid (math.md, Result 4: an upper bound on the D3 increase)."""
    out = {}
    for m in analysis.GRID:
        cells = []
        for band in analysis.BANDS:
            for disp in analysis.DISPERSIONS:
                rng = np.random.default_rng(seed(NS, f"power/frontier/{band}/{disp}/{games}"))
                new_any = np.zeros(MODEL_PLAYERS, dtype=bool)
                for key, rows in ROWS.items():
                    row = rows[band]
                    c = chances(rng, row[0], row[1], (MODEL_PLAYERS, games))
                    e = events(rng, c, row[2], row[1], disp)
                    champ, chall = flags(e, c, row, key, m)
                    new_any |= chall & ~champ
                cells.append(float(new_any.mean()))
        out[str(m)] = float(np.mean(cells))
    return out


def guard_pass_prob(n: int, q: float) -> float:
    """P(guard holds) when each clean player is newly flagged with probability q, exactly."""
    ks = np.arange(0, n + 1)
    ok = np.array([analysis.guard_holds(int(k), n) for k in ks[: int(n * analysis.GUARD_MARGIN) + 2]])
    kmax = int(np.nonzero(ok)[0].max()) if ok.any() else -1
    return float(stats.binom.cdf(kmax, n, q)) if kmax >= 0 else 0.0


def guard_size() -> dict:
    rows = []
    for m in SIZES:
        n = m * len(analysis.CELLS)
        rows.append({"per_cell": m, "n": n, "power_at_half_margin": guard_pass_prob(n, DESIGN_INCREASE),
                     "error_at_margin": guard_pass_prob(n, analysis.GUARD_MARGIN)})
    chosen = next(r for r in rows if r["power_at_half_margin"] >= TARGET_POWER)
    return {"rows": rows, "size": chosen["per_cell"], "n": chosen["n"]}


def primary_tables(rng: np.random.Generator, n: int, both: float, gain: float, lost: float) -> tuple:
    p = [both, gain, lost, max(0.0, 1 - both - gain - lost)]
    return tuple(int(x) for x in rng.multinomial(n, p))


def main() -> dict:
    diag = json.loads((HERE / "dev" / "diagnosis.json").read_text(encoding="utf-8"))
    fresh = POOL - P1_UNITS
    plan = {}
    for k in analysis.PRIMARY_KEYS:
        d = diag["keys"][k]
        n = d["n"]
        plan[k] = {"n_fresh": int(round(fresh * d["eligible_of_drawn"])),
                   "both": d["paired_hits"]["both"] / n,
                   "gain": d["paired_hits"]["challenger_only"] / n,
                   "champion_hit": d["champion"]["hit"], "challenger_hit": d["challenger"]["hit"]}
    clean30 = clean_model(analysis.GAMES, "median")
    clean60 = clean_model(analysis.SECONDARY_GAMES, "median")
    clean30_pooled = clean_model(analysis.GAMES, "pooled")
    size = guard_size()
    n_clean = analysis.CLEAN_N
    if n_clean != size["n"]:
        raise SystemExit(f"analysis.CLEAN_PER_CELL gives {n_clean} players; power chooses {size['n']}")
    q_plan = clean30["new_any"]

    front = frontier(analysis.GAMES)
    hits = {k: diag["keys"][k]["hit_by_min_evidence"] for k in analysis.PRIMARY_KEYS}
    predicted = {}
    for label, scale in (("model", 1.0), ("half_clean", 0.5)):
        rng = np.random.default_rng(seed(NS, f"power/simulation/{label}"))
        outcomes = {o: 0 for o in analysis.OUTCOMES}
        for _ in range(SIM):
            primary, new = {}, {}
            for m in analysis.GRID:
                primary[m] = {}
                for k, v in plan.items():
                    gain = hits[k][str(m)] - v["champion_hit"]
                    primary[m][k] = primary_tables(rng, v["n_fresh"], v["champion_hit"] - ALLOWANCE_LOST,
                                                   gain + ALLOWANCE_LOST, ALLOWANCE_LOST)
                new[m] = int(rng.binomial(n_clean, min(1.0, scale * front[str(m)])))
            outcomes[analysis.decide(primary, new, n_clean)] += 1
        predicted[label] = {o: c / SIM for o, c in outcomes.items()}
    # The candidate's primary power alone, and at the least gain the design should detect (0.15).
    rng = np.random.default_rng(seed(NS, "power/primary"))
    primary_power, least = {}, {}
    for k, v in plan.items():
        gain = hits[k][str(analysis.CANDIDATE)] - v["champion_hit"]
        primary_power[k] = sum(analysis.primary_holds(primary_tables(
            rng, v["n_fresh"], v["champion_hit"] - ALLOWANCE_LOST, gain + ALLOWANCE_LOST,
            ALLOWANCE_LOST)) for _ in range(PRIMARY_SIM)) / PRIMARY_SIM
        least[k] = sum(analysis.primary_holds(primary_tables(
            rng, v["n_fresh"], v["champion_hit"] - ALLOWANCE_LOST, 0.15 + ALLOWANCE_LOST,
            ALLOWANCE_LOST)) for _ in range(PRIMARY_SIM)) / PRIMARY_SIM
    return {
        "schema": "exp42-power-v1",
        "namespace": NS,
        "reference_sha256": REFERENCE_SHA256,
        "plan": plan,
        "clean_30_median": clean30,
        "clean_60_median": clean60,
        "clean_30_pooled": clean30_pooled,
        "guard": size,
        "frontier_30": front,
        "hit_by_min_evidence": hits,
        "guard_power_at_plan": guard_pass_prob(n_clean, q_plan),
        "primary_power": primary_power,
        "primary_power_at_gain_0_15": least,
        "predicted": predicted,
        "sim": SIM,
    }


if __name__ == "__main__":
    print(json.dumps(main(), indent=1, sort_keys=True))
