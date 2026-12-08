"""EXP-0041's power analysis (preregistration.md, section 6): the section 9 rule, `decide` in
analysis.py, on simulated counts. No algorithm is called.

1. A planning model of the five generator keys' estimates on the lab path (math.md, (M1)),
   written from `priority.rs` and `posterior.rs` as EXP-0040's W5 model was, for every key: the
   recency weights of two games a day, the effective counts, the dispersion, the champion's prior
   {pooled rate, min(n0, 2 n / games)}, the confidence and its surrogate p = 1 - confidence, the
   intervals at each per_key level, the excess and the floor, the minimum evidence, the priority,
   and the family of seventeen (twelve keys with no series have p = 1). Every rule of the grid is
   applied to the same modelled players: the clean share at 30 games and each flaw type's paired
   table at 80 games against the champion. The draws are EXP-0002's `chances` and `events`.
2. The calibration: the model's champion share against EXP-0040's measured 1,645 of 12,288.
3. The clean arm's size, exact (binomial): the smallest on the list at which a rule whose true
   share is 0.04 meets the primary with probability at least 0.90, and a share of 0.05 has a
   standard error of at most 0.002 (the frontier's precision at D3).
4. The guard's size, simulated on paired multinomial tables: the smallest on the list at which the
   guard passes with probability at least 0.90 with every flaw type at a pure loss of 0.05 from
   the model's champion recall, and a loss of 0.15 has a standard error of at most 0.01 (the
   frontier's precision where the model puts the loss at D3); and the error at a loss of exactly
   the margin.
5. The predicted outcome: `decide` on the whole grid, simulated from the model's shares and
   tables, at the calibrated shares and at the model's own.

Randomness only from `seed("EXP-0041/scratch", "power/...")`: nothing here draws in the registered
namespace.

    python power.py > power.json
"""

from __future__ import annotations

import importlib.util
import json
import math
from pathlib import Path

import numpy as np
from scipy import special, stats

from rematch_lab.experiments import seed

HERE = Path(__file__).resolve().parent
_spec = importlib.util.spec_from_file_location("exp0041_analysis", HERE / "analysis.py")
assert _spec is not None and _spec.loader is not None
analysis = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(analysis)

NS = analysis.SCRATCH_NS
CELLS = 6
N_CLEAN = analysis.CLEAN_PER_CELL * CELLS
M_TYPE = analysis.GUARD_PER_CELL * CELLS

# ---- the model (math.md, (M1)); constants from the product's sources ---------------------------
HALF_LIFE = 60.0  # weights.rs
SPACING_DAYS = 0.5  # EXP-0002's two games a day
AFTER_LAST = 1.0 / 24.0  # the build's clock: an hour after the last game
MAX_DISPERSION = 10.0  # variant.rs
SHAPE_FLOOR = 1e-3  # posterior.rs
PRIOR_GAMES = 2.0  # the champion's cap (variant.rs)
FAMILY = 17  # RANKABLE
N0 = {"W1": 300.0, "W4.missed": 40.0, "W7.traps": 40.0, "W9b": 40.0, "W5": 30.0}
MIN_EVIDENCE = {"W1": 1000.0, "W4.missed": 40.0, "W7.traps": 40.0, "W9b": 40.0, "W5": 15.0}
TRAIN = {  # constants.rs, bands B1, B2, B3
    "W1": (1.0, 0.9, 0.8),
    "W4.missed": (0.9, 0.7, 0.5),
    "W7.traps": (0.7, 0.5, 0.3),
    "W9b": (0.8, 0.9, 0.9),
    "W5": (0.8, 0.9, 0.9),
}
MODEL_CLEAN = 20_000  # modelled clean players a cell
MODEL_GUARD = 2_000  # modelled flawed players a type and cell

# ---- the planning inputs -----------------------------------------------------------------------
EXP40_ANY = (1645, 12288)  # EXP-0040 results.json: clean["30"].any.candidate, today's champion
EXP40_BY_KEY = {"W1": 779, "W4.missed": 47, "W5": 154, "W7.traps": 0, "W9b": 750}
SIZE_POWER = 0.90
SIZE_SHARE = 0.04  # a rule this far under D3 should meet the primary
SHARE_SE = 0.002  # the frontier's precision at a share of 0.05
CLEAN_SIZES = list(range(512, 4096 + 1, 512))
GUARD_SIZES = [64, 128, 192, 256, 384, 512]
LOSS_AT = 0.15  # the model's worst loss near a clean share of 0.05 (math.md, Result 8)
LOSS_SE = 0.01  # the frontier's precision there
GUARD_POWER = 0.90
SIZING_LOSS = 0.05  # half the margin, on every type at once
SIMS = 2_000


def r4(x: float) -> float:
    return round(float(x), 4)


def ages(g: int) -> np.ndarray:
    return (g - 1 - np.arange(g)) * SPACING_DAYS + AFTER_LAST


def estimate(gen, c: np.ndarray, e: np.ndarray, key: str, band: str) -> dict[str, np.ndarray]:
    """One key's estimate for each row of (players, games) chances `c` and events `e`."""
    row = analysis.benchmark(gen, key, band)
    median, pooled, epl = row.median, row.pooled_rate, row.epl_per_event
    g = c.shape[1]
    w = 0.5 ** (ages(g) / HALF_LIFE)
    kw, nw, s2 = (w * e).sum(1), (w * c).sum(1), (w * w * c).sum(1)
    rate = np.where(nw > 0, kw / np.where(nw > 0, nw, 1.0), 0.0).clip(0, 1)
    neff = np.where(s2 > 0, nw * nw / np.where(s2 > 0, s2, 1.0), nw)
    var = rate * (1 - rate)
    games = (c > 0).sum(1)
    with np.errstate(divide="ignore", invalid="ignore"):
        chi = np.where(c > 0, (e - c * rate[:, None]) ** 2 / (c * var[:, None]), 0.0).sum(1)
        phi = chi / (games - 1)
    phi = np.where((games >= 2) & (var > 0) & np.isfinite(phi), np.clip(phi, 1, MAX_DISPERSION), 1)
    n = np.where(nw > 0, neff / phi, nw)
    k = rate * n
    s = np.minimum(N0[key], PRIOR_GAMES * n / g)
    a, b = s * pooled + k, s * (1 - pooled) + n - k
    a, b = np.where(a > 0, a, SHAPE_FLOOR), np.where(b > 0, b, SHAPE_FLOOR)
    mean = a / (a + b)
    kraw, nraw = e.sum(1), c.sum(1)
    ok = kraw > 0
    p = np.where(ok, special.betainc(a, b, median), 1.0)  # F(median) = 1 - confidence
    excess = np.maximum(0.0, mean - median) * nraw / g * epl
    tr = TRAIN[key][list(gen.BANDS).index(band)]
    return {
        "a": a, "b": b, "mean": mean, "median": np.full_like(mean, median), "p": p, "ok": ok,
        "excess": excess, "evidence": nraw >= MIN_EVIDENCE[key],
        "priority": excess * tr * (1 - p),
    }


def stack(ests: list[dict[str, np.ndarray]], field: str) -> np.ndarray:
    return np.stack([x[field] for x in ests], axis=1)


def select(ests: list[dict[str, np.ndarray]], flag: dict) -> np.ndarray:
    """(players, keys): the rule's selection, before the floor (`flag_family`)."""
    if flag["rule"] == "per_key":
        lo = []
        for x in ests:
            q = special.betaincinv(x["a"], x["b"], (1 - flag["level"]) / 2)
            lo.append(np.minimum(q, x["mean"]) > x["median"])
        return np.stack(lo, axis=1)
    p = stack(ests, "p")
    players, live = p.shape
    fam = np.concatenate([p, np.ones((players, FAMILY - live))], axis=1)
    order = np.argsort(fam, axis=1, kind="stable")
    ps = np.take_along_axis(fam, order, axis=1)
    rank = np.arange(1, FAMILY + 1)
    if flag["rule"] == "holm":
        ok = ps <= flag["alpha"] / (FAMILY - rank + 1)
        keep = np.where(ok.all(1), FAMILY, np.argmin(ok, axis=1))
    else:
        ok = ps <= rank * flag["q"] / FAMILY
        keep = np.where(ok.any(1), FAMILY - np.argmax(ok[:, ::-1], axis=1), 0)
    sel_sorted = rank[None, :] <= keep[:, None]
    sel = np.zeros_like(sel_sorted)
    np.put_along_axis(sel, order, sel_sorted, axis=1)
    return sel[:, :live]


def claimed(ests: list[dict[str, np.ndarray]], flag: dict) -> np.ndarray:
    """(players, keys): ranked (credible and claimable)."""
    sel = select(ests, flag)
    return (sel & stack(ests, "ok") & (stack(ests, "excess") >= flag["min_excess"])
            & stack(ests, "evidence") & (stack(ests, "priority") > 0))


def in_top2(ests: list[dict[str, np.ndarray]], cl: np.ndarray, j: int, keys: list[str]) -> np.ndarray:
    """Whether key j is ranked first or second: priority descending, then key string."""
    pr = stack(ests, "priority")
    ahead = np.zeros(cl.shape[0], dtype=int)
    for i, k in enumerate(keys):
        if i == j:
            continue
        before = (pr[:, i] > pr[:, j]) | ((pr[:, i] == pr[:, j]) & (k < keys[j]))
        ahead += cl[:, i] & before
    return cl[:, j] & (ahead < 2)


def draw(gen, rng, players: int, games: int, band: str, disp: str, flaw: str | None) -> dict:
    out = {}
    for key, k in gen.KEYS.items():
        theta = (analysis.flaw_theta(gen, key, band) if key == flaw
                 else gen.true_rate(key, band, analysis.RHO))
        c = gen.chances(rng, k["chances"], players * games).reshape(players, games)
        e = gen.events(rng, c.ravel(), theta, k["per_game"], disp).reshape(c.shape)
        out[key] = (c.astype(float), e.astype(float))
    return out


def model(gen) -> dict:
    keys = list(gen.KEYS)
    rules = [analysis.label(f) for f in analysis.GRID]
    clean_any = {r: 0 for r in rules}
    champ_by_key = dict.fromkeys(keys, 0)
    tables = {r: {t: np.zeros(4) for t in analysis.GUARD_TYPES} for r in rules}
    n_clean = 0
    for band, disp in analysis.EXP13.cells(gen):
        rng = np.random.default_rng(seed(NS, f"power/model/clean/{band}/{disp}"))
        d = draw(gen, rng, MODEL_CLEAN, analysis.PRIMARY_GAMES, band, disp, None)
        ests = [estimate(gen, *d[k], k, band) for k in keys]
        n_clean += MODEL_CLEAN
        for f in analysis.GRID:
            cl = claimed(ests, f)
            clean_any[analysis.label(f)] += int(cl.any(1).sum())
            if analysis.label(f) == analysis.CHAMPION:
                for i, k in enumerate(keys):
                    champ_by_key[k] += int(cl[:, i].sum())
        for t in analysis.GUARD_TYPES:
            rng = np.random.default_rng(seed(NS, f"power/model/guard/{t}/{band}/{disp}"))
            d = draw(gen, rng, MODEL_GUARD, analysis.GUARD_GAMES, band, disp, t)
            ests = [estimate(gen, *d[k], k, band) for k in keys]
            j = keys.index(t)
            hit = {analysis.label(f): in_top2(ests, claimed(ests, f), j, keys)
                   for f in analysis.GRID}
            ref = hit[analysis.CHAMPION]
            for r in rules:
                tables[r][t] += np.array(analysis.paired(list(ref), list(hit[r])))
    return {
        "clean_share": {r: clean_any[r] / n_clean for r in rules},
        "champion_by_key": {k: champ_by_key[k] / n_clean for k in keys},
        "tables": {r: {t: list(v / v.sum()) for t, v in tt.items()} for r, tt in tables.items()},
    }


def critical(n: int) -> int:
    """The largest clean count whose primary criterion holds (analysis.primary_holds)."""
    lo, hi = 0, n
    while lo < hi:
        mid = (lo + hi + 1) // 2
        if analysis.primary_holds(mid, n)[0]:
            lo = mid
        else:
            hi = mid - 1
    return lo if analysis.primary_holds(lo, n)[0] else -1


def clean_size(p_plan: float) -> dict:
    power, at_plan, se, crit = {}, {}, {}, {}
    for per_cell in CLEAN_SIZES:
        n = per_cell * CELLS
        crit[per_cell] = critical(n)
        power[per_cell] = float(stats.binom.cdf(crit[per_cell], n, SIZE_SHARE))
        at_plan[per_cell] = float(stats.binom.cdf(crit[per_cell], n, p_plan))
        se[per_cell] = math.sqrt(0.05 * 0.95 / n)
    ok = [s for s in CLEAN_SIZES
          if all(power[t] >= SIZE_POWER for t in CLEAN_SIZES if t >= s) and se[s] <= SHARE_SE]
    return {"power_at_0.04": {str(s): r4(v) for s, v in power.items()},
            "power_at_planning_share": {str(s): r4(v) for s, v in at_plan.items()},
            "critical": {str(s): v for s, v in crit.items()},
            "se_at_0.05": {str(s): r4(v) for s, v in se.items()},
            "chosen": ok[0] if ok else None}


def guard_pass(rng, m: int, probs: dict[str, list[float]]) -> float:
    passes = 0
    for _ in range(SIMS):
        tabs = {t: tuple(int(x) for x in rng.multinomial(m, probs[t])) for t in probs}
        passes += analysis.guard_holds(tabs)[0]
    return passes / SIMS


def pure_loss(recall: float, loss: float) -> list[float]:
    return [recall - loss, 0.0, loss, 1 - recall]


def guard_size(rng, champ_recall: dict[str, float]) -> dict:
    types = analysis.GUARD_TYPES
    power = {}
    for per_cell in GUARD_SIZES:
        probs = {t: pure_loss(champ_recall[t], SIZING_LOSS) for t in types}
        power[per_cell] = guard_pass(rng, per_cell * CELLS, probs)
    ok = [s for s in GUARD_SIZES
          if all(power[t] >= GUARD_POWER for t in GUARD_SIZES if t >= s)
          and math.sqrt(LOSS_AT / (s * CELLS)) <= LOSS_SE]
    chosen = ok[0] if ok else None
    m = (chosen or GUARD_SIZES[-1]) * CELLS
    # The error: one type at a loss of exactly the margin, the others at none.
    err = {}
    for t in types:
        probs = {u: pure_loss(champ_recall[u], analysis.MARGIN if u == t else 0.0) for u in types}
        err[t] = r4(guard_pass(rng, m, probs))
    return {"power": {str(s): r4(v) for s, v in power.items()}, "chosen": chosen,
            "pass_at_margin": err}


def predicted(rng, shares: dict[str, float], tables: dict) -> dict:
    out: dict[str, int] = {}
    ships: dict[str, int] = {}
    for _ in range(SIMS):
        grid = {
            r: {
                "clean": [int(rng.binomial(N_CLEAN, min(shares[r], 1.0))), N_CLEAN],
                "guard": {t: tuple(int(x) for x in rng.multinomial(M_TYPE, tables[r][t]))
                          for t in analysis.GUARD_TYPES},
            }
            for r in shares
        }
        d = analysis.decide(grid)
        out[d["decision"]] = out.get(d["decision"], 0) + 1
        if d["ship"]:
            ships[d["ship"]] = ships.get(d["ship"], 0) + 1
    return {"decision": {k: r4(v / SIMS) for k, v in sorted(out.items())},
            "ship": {k: r4(v / SIMS) for k, v in sorted(ships.items())}}


def main() -> None:
    gen = analysis.load_generator(NS)
    mod = model(gen)
    champ = mod["clean_share"][analysis.CHAMPION]
    measured = EXP40_ANY[0] / EXP40_ANY[1]
    ratio = measured / champ
    calib = max(1.0, ratio)
    planning = {r: v * calib for r, v in mod["clean_share"].items()}
    p_plan = max(planning[c] for c in analysis.CANDIDATES)
    champ_recall = {t: v[0] + v[2] for t, v in mod["tables"][analysis.CHAMPION].items()}
    rng = np.random.default_rng(seed(NS, "power/simulation"))
    out = {
        "model": {
            "clean_share": {r: r4(v) for r, v in mod["clean_share"].items()},
            "champion_by_key": {k: r4(v) for k, v in mod["champion_by_key"].items()},
            "champion_recall": {t: r4(v) for t, v in champ_recall.items()},
            "loss": {r: {t: r4(v[2] - v[1]) for t, v in tt.items()}
                     for r, tt in mod["tables"].items()},
            "tables": {r: {t: [r4(x) for x in v] for t, v in tt.items()}
                       for r, tt in mod["tables"].items()},
        },
        "calibration": {
            "measured": EXP40_ANY,
            "measured_share": r4(measured),
            "measured_by_key": {k: r4(v / EXP40_ANY[1]) for k, v in EXP40_BY_KEY.items()},
            "ratio": r4(ratio),
            "applied": r4(calib),
        },
        "planning_share": {r: r4(v) for r, v in planning.items()},
        "clean_size": {"at": r4(p_plan), **clean_size(p_plan)},
        "guard_size": guard_size(rng, champ_recall),
        "registered": {"clean_per_cell": analysis.CLEAN_PER_CELL,
                       "guard_per_cell": analysis.GUARD_PER_CELL},
        "predicted": {
            "calibrated": predicted(rng, planning, mod["tables"]),
            "model": predicted(rng, mod["clean_share"], mod["tables"]),
        },
    }
    print(json.dumps(out, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
