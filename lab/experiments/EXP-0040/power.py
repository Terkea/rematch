"""EXP-0040's power analysis (preregistration.md, section 6): the section 9 rule, `decide` in
analysis.py, on simulated counts. No algorithm is called.

1. A model of W5's estimate on the lab path (math.md, (M1) and Result 3), written from
   `priority.rs` and `posterior.rs`: EXP-0002's W5 draws (one chance a game with probability 0.4,
   events binomial at the true rate), the recency weights of two games a day, the champion's
   effective counts and dispersion, the Beta posterior under today's flat prior or the candidate's
   {baseline rate, min(30, 2 n / games)}, its 80% interval, the excess and the floor, and the
   minimum evidence. A W5 estimate "flags" when it is credible and claimable. It gives, for clean
   players and for the guard's flawed players, each arm's flag share and the paired table
   (reference against candidate), and the same for the levers the diagnosis set aside. It is a
   planning model: the run measures what it predicts.
2. The clean arm's size, exact. The candidate's W5 count of N clean players is binomial (the
   players are independent and W5's estimate reads only W5's series), so the rule's primary
   criterion holds with probability B(x*; N, p), x* the largest count whose 95% Clopper-Pearson
   upper end is at most 0.02. The size is the smallest number a cell, in steps of 256, at which
   that probability is at least 0.90 at the planning share (the model's candidate share times the
   ratio of EXP-0039's measured W5 share to the model's), for that size and every larger one on
   the list.
3. The guard's size, simulated. The paired table at 80 games is multinomial. `decide` is called
   with a clean count that the criterion holds, so it reads the guard, and "ship" is a pass. The
   size is the smallest number a cell on the list at which (i) the guard passes with probability
   at least 0.90 at the model's paired table with its loss 0.005 larger (the model's loss is a
   lower bound on the top-two loss), and (ii) a pure loss of exactly the margin passes
   at most 0.10 of the time at every reference recall simulated.
4. The predicted outcome: `decide` on simulated counts and tables at the registered sizes, at the
   model's shares and at the calibrated ones.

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
_spec = importlib.util.spec_from_file_location("exp0040_analysis", HERE / "analysis.py")
assert _spec is not None and _spec.loader is not None
analysis = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(analysis)

EXP = "EXP-0040"
CELLS = 6
N_CLEAN = analysis.CLEAN_PER_CELL * CELLS
M_GUARD = analysis.GUARD_PER_CELL * CELLS

# ---- the model of W5's estimate (math.md, (M1)) ------------------------------------------------
P_CHANCE = 0.4  # EXP-0002: W5's chance a game
MEDIAN = 0.15  # EXP-0002: W5's evaluation baseline, its median and pooled rate
EPL = 1.0  # EXP-0002: the baseline row's epl_per_event
HALF_LIFE = 60.0  # days (`weights.rs`)
SPACING_DAYS = 0.5  # EXP-0002's two games a day
AFTER_LAST = 1.0 / 24.0  # the build's clock: an hour after the last game
FLOOR = 0.02  # RANK_MIN_EXCESS_PER_GAME
MIN_EVIDENCE = 15.0  # min_evidence(W5)
TAIL = 0.10  # the 80% interval's lower quantile
MAX_DISPERSION = 10.0
SHAPE_FLOOR = 1e-3  # posterior.rs: a shape of exactly 0
FLAT = (0.5, 2.0)  # today's W5 prior (mu, strength)
N0_W5 = 30.0
PRIOR_GAMES = 2.0
MODEL_PLAYERS = 200_000
BATCH = 25_000

# ---- the planning inputs -----------------------------------------------------------------------
# EXP-0039's W5 count at 30 games on 1,536 clean players, and EXP-0038's on 774 (results.json,
# per_floor[0].clean_by_key). The planning share uses EXP-0039's, the larger: the conservative one.
EXP39_W5 = (52, 1536)
EXP38_W5 = (16, 774)
SIZE_POWER = 0.90  # at the planning share, itself one sample's calibration (section 6)
CLEAN_SIZES = list(range(256, 3072 + 1, 256))  # clean players a cell
GUARD_SIZES = [128, 256, 384, 512, 640, 768, 896, 1024, 1280, 1536]  # guard players a cell
GUARD_POWER = 0.90  # the guard decides the outcome (the pre-freeze review)
# The guard is sized at a loss this much above the model's flag loss, which is a lower bound on
# the top-two loss (math.md, Result 3): halfway to the "loss + 0.01" of the predicted outcome.
SIZING_EXTRA = 0.005
MARGIN_PASS = 0.10
RECALLS = [0.6, 0.7, 0.8, 0.9]
SIMS = 4_000


def ages(g: int) -> np.ndarray:
    return (g - 1 - np.arange(g)) * SPACING_DAYS + AFTER_LAST


def w5_flags(
    c: np.ndarray,
    e: np.ndarray,
    prior: str,
    floor: float = FLOOR,
    min_evidence: float = MIN_EVIDENCE,
) -> dict[str, np.ndarray]:
    """W5's estimate for each row of (players, games) chances `c` and events `e`, under `prior`:
    "flat" (today), "candidate" (the champion's rule at the baseline), "jeffreys" (Beta(1/2, 1/2))
    or "baseline30" (the baseline at n0 = 30, uncapped). Returns the flag and its parts."""
    g = c.shape[1]
    w = 0.5 ** (ages(g) / HALF_LIFE)
    kw, nw, s2 = (w * e).sum(1), (w * c).sum(1), (w * w * c).sum(1)
    safe = np.where(nw > 0, nw, 1.0)
    rate = np.where(nw > 0, kw / safe, 0.0)
    neff = np.where(s2 > 0, nw * nw / np.where(s2 > 0, s2, 1.0), nw)
    var = rate * (1 - rate)
    games = (c > 0).sum(1)
    with np.errstate(divide="ignore", invalid="ignore"):
        chi = np.where(c > 0, (e - c * rate[:, None]) ** 2 / (c * var[:, None]), 0.0).sum(1)
        phi = chi / (games - 1)
    phi = np.where((games >= 2) & (var > 0) & np.isfinite(phi), np.clip(phi, 1, MAX_DISPERSION), 1)
    n = np.where(nw > 0, neff / phi, nw)
    k = rate * n
    if prior == "flat":
        mu, s = FLAT
    elif prior == "jeffreys":
        mu, s = 0.5, 1.0
    elif prior == "baseline30":
        mu, s = MEDIAN, N0_W5
    elif prior == "candidate":
        mu, s = MEDIAN, np.minimum(N0_W5, PRIOR_GAMES * n / g)
    else:
        raise ValueError(prior)
    a, b = s * mu + k, s * (1 - mu) + n - k
    a, b = np.where(a > 0, a, SHAPE_FLOOR), np.where(b > 0, b, SHAPE_FLOOR)
    mean = a / (a + b)
    low = np.minimum(stats.beta.ppf(TAIL, a, b), mean)
    nraw, kraw = c.sum(1), e.sum(1)
    excess = np.maximum(0.0, mean - MEDIAN) * nraw / g * EPL
    above = low > MEDIAN
    evidence = nraw >= min_evidence
    flag = above & (excess >= floor) & evidence & (kraw > 0)
    return {"flag": flag, "above": above, "evidence": evidence, "excess": excess}


def draw(rng: np.random.Generator, players: int, games: int, theta: float) -> tuple:
    c = (rng.random((players, games)) < P_CHANCE).astype(float)
    e = rng.binomial(c.astype(np.int64), theta).astype(float)
    return c, e


def r4(x: float) -> float:
    return round(float(x), 4)


def table_probs(ref: np.ndarray, cand: np.ndarray) -> list[float]:
    """(p11, p10, p01, p00), the first share the candidate's, as in analysis.paired."""
    return [
        r4(np.mean(cand & ref)),
        r4(np.mean(cand & ~ref)),
        r4(np.mean(ref & ~cand)),
        r4(np.mean(~cand & ~ref)),
    ]


def model(rng: np.random.Generator) -> dict:
    """Section 1: the model's shares and tables, clean at 30 and 60 games, the guard at 30 and 80."""
    theta = analysis.GUARD_EXCESS / (P_CHANCE * EPL) + MEDIAN
    levers = {
        "flat": {},
        "candidate": {"prior": "candidate"},
        "jeffreys": {"prior": "jeffreys"},
        "baseline30": {"prior": "baseline30"},
        "floor 0.06": {"floor": 0.06},
        "floor 0.07": {"floor": 0.07},
        "evidence 20": {"min_evidence": 20.0},
    }
    out: dict = {"theta_guard": r4(theta), "players": MODEL_PLAYERS}
    for arm, rate, checkpoints in (("clean", MEDIAN, (30, 60, 80)), ("guard", theta, (30, 60, 80))):
        acc: dict = {g: {name: [] for name in levers} for g in checkpoints}
        parts: dict = {g: {"evidence": [], "above_flat": [], "excess_min": []} for g in checkpoints}
        for _ in range(MODEL_PLAYERS // BATCH):
            c, e = draw(rng, BATCH, max(checkpoints), rate)
            for g in checkpoints:
                cc, ee = c[:, :g], e[:, :g]
                for name, kw in levers.items():
                    acc[g][name].append(w5_flags(cc, ee, kw.get("prior", "flat"), **{
                        k: v for k, v in kw.items() if k != "prior"
                    })["flag"])
                base = w5_flags(cc, ee, "flat", floor=0.0)
                parts[g]["evidence"].append(base["evidence"])
                parts[g]["above_flat"].append(base["above"] & base["evidence"])
                parts[g]["excess_min"].append(
                    float(base["excess"][base["flag"]].min()) if base["flag"].any() else 1.0
                )
        res: dict = {}
        for g in checkpoints:
            flags = {name: np.concatenate(v) for name, v in acc[g].items()}
            ev = np.concatenate(parts[g]["evidence"])
            res[str(g)] = {
                "share": {name: r4(f.mean()) for name, f in flags.items()},
                "table": table_probs(flags["flat"], flags["candidate"]),
                "evidence": r4(ev.mean()),
                "above_given_evidence": r4(np.concatenate(parts[g]["above_flat"]).mean() / ev.mean()),
                "min_excess_flagged": r4(min(parts[g]["excess_min"])),
            }
        out[arm] = res
    return out


def hold_cut(n: int) -> int:
    """x*: the largest count whose 95% Clopper-Pearson upper end is at most the bar."""
    xs = np.arange(int(3 * analysis.BAR * n) + 1)
    return int(xs[stats.binom.cdf(xs, n, analysis.BAR) <= (1 - analysis.LEVEL) / 2].max())


def clean_size(p_plan: float) -> dict:
    """Section 2."""
    power = {m: float(stats.binom.cdf(hold_cut(6 * m), 6 * m, p_plan)) for m in CLEAN_SIZES}
    chosen = next(
        m for m in CLEAN_SIZES if all(power[x] >= SIZE_POWER for x in CLEAN_SIZES if x >= m)
    )
    n = 6 * chosen
    cut = hold_cut(n)
    return {
        "planning_share": r4(p_plan),
        "power_by_size": {str(m): r4(v) for m, v in power.items()},
        "chosen_per_cell": chosen,
        "players": n,
        "cut": cut,
        "power_at": {
            str(p): r4(stats.binom.cdf(cut, n, p))
            for p in (0.008, 0.010, 0.012, 0.014, 0.016, 0.018, 0.020)
        },
    }


def guard_pass(rng: np.random.Generator, m: int, probs: list[float]) -> float:
    """The share of SIMS paired tables of m players from `probs` that `decide` ships."""
    p = np.asarray(probs, dtype=float)
    p = p / p.sum()
    tables = rng.multinomial(m, p, SIMS)
    return float(
        np.mean([analysis.decide(0, N_CLEAN, tuple(int(x) for x in t))["decision"] == "ship"
                 for t in tables])
    )


def pure_loss(p0: float, loss: float) -> list[float]:
    """A table with recall p0 at the reference and a share `loss` found there only."""
    return [p0 - loss, 0.0, loss, 1.0 - p0]


def shifted(table: list[float], extra: float) -> list[float]:
    """The model's table with `extra` more players found at the reference only: a larger loss.
    The model counts a flag, not a top two, so its loss is a lower bound (math.md, Result 3)."""
    return [table[0] - extra, table[1], table[2] + extra, table[3]]


def guard_size(rng: np.random.Generator, table80: list[float]) -> dict:
    """Section 3."""
    rows = {}
    for m in GUARD_SIZES:
        n = 6 * m
        rows[m] = {
            "model": guard_pass(rng, n, table80),
            "sizing": guard_pass(rng, n, shifted(table80, SIZING_EXTRA)),
            "plus_0.01": guard_pass(rng, n, shifted(table80, 0.01)),
            "margin": {str(p0): guard_pass(rng, n, pure_loss(p0, analysis.MARGIN)) for p0 in RECALLS},
        }
    chosen = next(
        m
        for m in GUARD_SIZES
        if rows[m]["sizing"] >= GUARD_POWER and max(rows[m]["margin"].values()) <= MARGIN_PASS
    )
    return {
        "by_size": {
            str(m): {
                "model": r4(v["model"]),
                "sizing": r4(v["sizing"]),
                "plus_0.01": r4(v["plus_0.01"]),
                "margin": {k: r4(x) for k, x in v["margin"].items()},
            }
            for m, v in rows.items()
        },
        "chosen_per_cell": chosen,
        "players": 6 * chosen,
    }


def predicted(rng: np.random.Generator, shares: dict[str, float], table80: list[float]) -> dict:
    """Section 4: `decide` on SIMS draws of the candidate's clean count and the guard's table."""
    p = np.asarray(table80, dtype=float)
    p = p / p.sum()
    loss = p[2] - p[1]
    worse = shifted(list(p), 0.01)  # the guard's loss 0.01 larger than modelled
    out = {}
    for label, share in shares.items():
        for tlabel, probs in (("model", list(p)), ("loss+0.01", worse)):
            xs = rng.binomial(N_CLEAN, share, SIMS)
            tables = rng.multinomial(M_GUARD, np.asarray(probs) / np.sum(probs), SIMS)
            got = [
                analysis.decide(int(x), N_CLEAN, tuple(int(v) for v in t))["decision"]
                for x, t in zip(xs, tables, strict=True)
            ]
            out[f"{label}, guard {tlabel}"] = {
                d: r4(np.mean([g == d for g in got]))
                for d in ("ship", "the prior costs detection", "not enough")
            }
    out["guard_loss_model"] = r4(loss)
    return out


def main() -> None:
    m = model(np.random.default_rng(seed(EXP, "power/model")))
    today = m["clean"]["30"]["share"]["flat"]
    cand = m["clean"]["30"]["share"]["candidate"]
    ratio = EXP39_W5[0] / EXP39_W5[1] / today
    plan = cand * ratio
    rng = np.random.default_rng(seed(EXP, "power/simulation"))
    table80 = m["guard"]["80"]["table"]
    out = {
        "model": m,
        "calibration": {
            "exp38_ratio": r4(EXP38_W5[0] / EXP38_W5[1] / today),
            "pooled_ratio": r4((EXP39_W5[0] + EXP38_W5[0]) / (EXP39_W5[1] + EXP38_W5[1]) / today),
            "exp39_z": r4(
                (EXP39_W5[0] - EXP39_W5[1] * today) / math.sqrt(EXP39_W5[1] * today * (1 - today))
            ),
            "exp39_w5_share": r4(EXP39_W5[0] / EXP39_W5[1]),
            "model_today": today,
            "ratio": r4(ratio),
            "model_candidate": cand,
            "planning_candidate": r4(plan),
        },
        "clean_size": clean_size(plan),
        "guard_size": guard_size(rng, table80),
        "registered": {"clean_players": N_CLEAN, "guard_players": M_GUARD},
        "predicted": predicted(rng, {"model": cand, "calibrated": plan}, table80),
    }
    print(json.dumps(out, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
