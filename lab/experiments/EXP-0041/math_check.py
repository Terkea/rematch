"""EXP-0041's math_check (math.md, ADR 0118): Results 1 to 10, sections 1 to 4.

- The rule arithmetic, in exact or direct form: the per_key threshold (Result 1); the family of
  seventeen, against a line-by-line transcription of `select_by_rank` (Result 2); nesting
  (Result 3); the focus gate and its tightness (Result 4); that a ship is always in reach
  (Result 5, on random grids through `analysis.decide`); the primary's critical count and error,
  in exact binomial arithmetic, and the guard's error at the margin, simulated (Result 6).
- The flaw rates (Result 7).
- The planning model (Result 8): its estimate against a per-player loop written from
  `priority.rs`, and a smaller re-run of its calibration and of the direction of its prediction.
- The precision figures and the close-call flag (Result 9), and the monotonicity behind the lab
  family's lower bound (Result 10).

Nothing here calls the algorithm. Randomness only from `seed("EXP-0041/scratch",
"math_check/...")`: nothing is drawn in the registered namespace.

Each check prints `PASS  <name>` or `FAIL  <name>: <detail>`; the script exits 1 if any fails.
"""

from __future__ import annotations

import json
import math
import re
import sys
from pathlib import Path

import numpy as np
from scipy import special, stats

from rematch_lab.experiments import seed

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import analysis  # noqa: E402
import power  # noqa: E402

NS = "EXP-0041/scratch"
M = 17  # RANKABLE
D3 = 0.05
ONE_SIDED = 0.025  # 0.05 / 2, one candidate (K = 1)
EXCESS = 0.06
GATE = 0.7  # FOCUS_MIN_CONFIDENCE
N = 12_288
MT = 1_536
FAILURES: list[str] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    print(f"{'PASS' if ok else 'FAIL'}  {name}{': ' + detail if detail else ''}")
    if not ok:
        FAILURES.append(name)


def rng(name: str) -> np.random.Generator:
    return np.random.default_rng(seed(NS, f"math_check/{name}"))


def transcribe_select(ps: list[float], rule: str, level: float) -> list[bool]:
    """`flag_family`'s `select_by_rank`, line by line: sort by (p, position); Holm keeps up to
    the first rank that fails `p <= level / (m - rank + 1)`, BH up to the last that passes
    `p <= rank * level / m`."""
    m = len(ps)
    family = sorted((p, i) for i, p in enumerate(ps))
    passes = [
        p <= (level / (m - r + 1) if rule == "holm" else r * level / m)
        for r, (p, _) in enumerate(family, start=1)
    ]
    if rule == "holm":
        keep = next((r for r, ok in enumerate(passes) if not ok), m)
    else:
        keep = m - next((r for r, ok in enumerate(reversed(passes)) if ok), m)
    sel = [False] * m
    for _, i in family[:keep]:
        sel[i] = True
    return sel


def as_ests(p: np.ndarray) -> list[dict[str, np.ndarray]]:
    return [{"p": p[:, j]} for j in range(p.shape[1])]


# ---- R0 the design -----------------------------------------------------------------------------


def r0() -> None:
    labels = [analysis.label(f) for f in analysis.GRID]
    check("R0 the grid: 17 rules, the champion and the one candidate, bh-0.3, on it",
          len(labels) == 17 and len(set(labels)) == 17 and analysis.CHAMPION in labels
          and analysis.CANDIDATES == {"bh-0.3": "exp41-bh.json"}, f"{labels}")
    specs = analysis.specs()
    champ = specs[analysis.CHAMPION]
    same = all({k: v for k, v in s.items() if k not in ("name", "flag")}
               == {k: v for k, v in champ.items() if k not in ("name", "flag")}
               for s in specs.values())
    check("R0 every spec is the champion but for its flag; the candidate file carries bh 0.3",
          same and specs["bh-0.3"]["flag"] == {"rule": "bh", "q": 0.3, "min_excess": 0.02}
          and specs["bh-0.3"]["name"] == "exp41-bh"
          and specs["holm-0.3"]["flag"] == {"rule": "holm", "alpha": 0.3, "min_excess": 0.02})
    check("R0 the arms: 12,288 clean players, 1,536 a flaw type at 80 games",
          analysis.CLEAN_PER_CELL * 6 == N and analysis.GUARD_PER_CELL * 6 == MT
          and analysis.GUARD_GAMES == 80 and analysis.PRIMARY_GAMES == 30)
    check("R0 the budget: 32,256 profile calls and 364,032 rank calls",
          analysis.BUDGET == {"profile_calls": 32_256, "rank_calls": 364_032},
          f"{analysis.BUDGET}")
    check("R0 one candidate: Clopper-Pearson 0.95, Newcombe 0.95, D3 0.05, margin 0.10",
          analysis.K == 1 and math.isclose(analysis.PRIMARY_LEVEL, 1 - 2 * ONE_SIDED)
          and math.isclose(analysis.GUARD_LEVEL, 0.95) and analysis.D3 == D3
          and analysis.MARGIN == 0.10)
    gen = analysis.load_generator(NS)
    names = analysis.seed_names(gen)
    check("R0 seeds: 36 arm names; power.py and math_check.py draw only in EXP-0041/scratch",
          len(names) == 36 and len(set(names)) == 36 and power.NS == analysis.SCRATCH_NS == NS
          and analysis.SEED_NS == "EXP-0041")


# ---- R1 per_key is a threshold on p ------------------------------------------------------------


def r1() -> None:
    g = rng("r1")
    a, b = g.uniform(0.5, 400, 40_000), g.uniform(0.5, 4_000, 40_000)
    nu = g.uniform(0.001, 0.5, 40_000)
    mean, p = a / (a + b), special.betainc(a, b, nu)
    bad = 0
    for level in analysis.LEVELS:
        u = (1 - level) / 2
        clear = np.abs(p - u) > 1e-9
        lhs = np.minimum(special.betaincinv(a, b, u), mean) > nu
        rhs = (mean > nu) & (p < u)
        bad += int(((lhs != rhs) & clear).sum())
    check("R1 per_key at level l selects iff mean > median and p < (1 - l) / 2", bad == 0,
          f"{bad} disagreements of {40_000 * len(analysis.LEVELS)}")


# ---- R2 the family of seventeen ----------------------------------------------------------------


def r2() -> None:
    g = rng("r2")
    p = g.uniform(0, 0.08, (3_000, M)) ** g.uniform(0.5, 2, (3_000, 1))
    p[:, 5:] = np.where(g.random((3_000, M - 5)) < 0.7, 1.0, p[:, 5:])
    p[g.random(p.shape) < 0.02] = 0.01  # ties
    bad = 0
    for rule, levels in (("holm", analysis.ALPHAS), ("bh", analysis.QS)):
        for level in levels:
            flag = {"rule": rule, ("alpha" if rule == "holm" else "q"): level}
            got = power.select(as_ests(p), flag)
            for i in range(p.shape[0]):
                bad += got[i].tolist() != transcribe_select(p[i].tolist(), rule, level)
    check("R2 power.select equals a transcription of select_by_rank on 24,000 families of 17",
          bad == 0, f"{bad} mismatches")
    live = np.array([[0.3 / 17, 0.3 / 16, 0.3 / 15, 0.3 / 14, 0.3 / 13]])
    sel = power.select(as_ests(live), {"rule": "holm", "alpha": 0.3})
    over = power.select(as_ests(live * 1.0001), {"rule": "holm", "alpha": 0.3})
    lone = np.array([[0.3 / 17, 1.0, 1.0, 1.0, 1.0], [0.3 / 17 * 1.0001, 1.0, 1.0, 1.0, 1.0]])
    first = power.select(as_ests(lone), {"rule": "holm", "alpha": 0.3})
    check("R2 with 12 keys at p = 1 Holm's live thresholds are alpha/17 to alpha/13",
          bool(sel.all()) and not bool(over.any()) and bool(first[0, 0])
          and not bool(first[1].any()))


# ---- R3 nesting --------------------------------------------------------------------------------


def r3() -> None:
    ineq = all(i * (m - i + 1) >= m for m in range(1, 60) for i in range(1, m + 1))
    g = rng("r3")
    p = g.uniform(0, 0.06, (5_000, M)) ** g.uniform(0.5, 2, (5_000, 1))
    bad = 0
    prev_h = prev_b = None
    for level in sorted(set(analysis.ALPHAS) | set(analysis.QS)):
        h = power.select(as_ests(p), {"rule": "holm", "alpha": level})
        b = power.select(as_ests(p), {"rule": "bh", "q": level})
        bad += int((h & ~b).sum())
        if prev_h is not None:
            bad += int((prev_h & ~h).sum()) + int((prev_b & ~b).sum())
        prev_h, prev_b = h, b
    check("R3 i (m - i + 1) >= m; Holm within BH at each level; both grow with the level",
          ineq and bad == 0, f"{bad} violations")


# ---- R4 the focus gate -------------------------------------------------------------------------


def r4() -> None:
    g = rng("r4")
    p = g.uniform(0, 0.4, (5_000, M)) ** 2
    worst = 0.0
    ok = True
    for rule, levels in (("holm", analysis.ALPHAS), ("bh", analysis.QS)):
        for level in levels:
            key = "alpha" if rule == "holm" else "q"
            sel = power.select(as_ests(p), {"rule": rule, key: level})
            if sel.any():
                conf = 1 - p[sel]
                ok &= bool((conf >= 1 - level).all())
                worst = max(worst, float(level - p[sel].max()))
    a, b = g.uniform(0.5, 400, 20_000), g.uniform(0.5, 4_000, 20_000)
    nu = g.uniform(0.001, 0.5, 20_000)
    for level in analysis.LEVELS:
        sel = np.minimum(special.betaincinv(a, b, (1 - level) / 2), a / (a + b)) > nu
        ok &= bool((1 - special.betainc(a[sel], b[sel], nu[sel]) > (1 + level) / 2).all())
    tight = np.array([[0.3 / (M - i + 1) for i in range(1, M + 1)]])
    sel_t = power.select(as_ests(tight), {"rule": "holm", "alpha": 0.3})
    bh_t = np.array([[i * 0.3 / M for i in range(1, M + 1)]])
    sel_b = power.select(as_ests(bh_t), {"rule": "bh", "q": 0.3})
    tight_ok = bool(sel_t.all()) and bool(sel_b.all()) and math.isclose(1 - tight.max(), GATE)
    gate = max(analysis.ALPHAS + analysis.QS) <= 1 - GATE and min(analysis.LEVELS) >= 2 * GATE - 1
    check("R4 credible implies confidence >= 1 - alpha, 1 - q, > (1 + l) / 2; 0.3 is tight; the grid meets 0.7",
          ok and tight_ok and gate)


# ---- R5 a ship is in reach ---------------------------------------------------------------------


def random_grid(g: np.random.Generator) -> dict:
    grid = {}
    for f in analysis.GRID:
        r = analysis.label(f)
        share = g.uniform(0.0, 0.12)
        tabs = {}
        for t in analysis.GUARD_TYPES:
            rec = g.uniform(0.6, 0.99)
            d = g.uniform(0, 0.2) if t != "W5" else g.uniform(0, 0.35)
            gain = g.uniform(0, 0.02)
            probs = [rec - d, gain, d, 1 - rec - gain]
            probs = np.clip(probs, 0, None)
            tabs[t] = tuple(int(x) for x in g.multinomial(MT, probs / probs.sum()))
        grid[r] = {"clean": [int(g.binomial(N, share)), N], "guard": tabs}
    return grid


def r5() -> None:
    g = rng("r5")
    seen: dict[str, int] = {}
    bad = 0
    for _ in range(1_500):
        d = analysis.decide(random_grid(g))
        seen[d["decision"]] = seen.get(d["decision"], 0) + 1
        if d["decision"] == "ship":
            c = d["ship"]
            x, y = d["frontier"]["points"][c]
            bad += not (d["frontier"]["in_reach"] and x <= D3 and y < analysis.MARGIN)
        if d["decision"] == "out of reach but for W5":
            bad += d["frontier"]["in_reach"] or not d["frontier_without_w5"]["in_reach"]
        if d["decision"] == "out of reach":
            bad += d["frontier"]["in_reach"] or d["frontier_without_w5"]["in_reach"]
    check("R5 every ship is in reach, 'but for W5' only without W5, and all four outcomes occur",
          bad == 0 and set(seen) == {"ship", "reachable, not by a candidate",
                                     "out of reach but for W5", "out of reach"},
          f"{seen}")


# ---- R6 the errors -----------------------------------------------------------------------------


def r6() -> None:
    x = power.critical(N)
    exact = stats.binom.cdf(x, N, D3) <= ONE_SIDED < stats.binom.cdf(x + 1, N, D3)
    check("R6 the primary: x* = 566 at 12,288, P(X <= 566 | 0.05) = 0.0227 <= 0.025",
          x == 566 and exact and round(float(stats.binom.cdf(566, N, D3)), 4) == 0.0227,
          f"x* {x}, {stats.binom.cdf(x, N, D3):.5f}")
    mono = all(stats.binom.cdf(x, N, pi) <= ONE_SIDED for pi in (0.05, 0.06, 0.08, 0.2))
    check("R6 the primary's error falls in the true share", mono)
    g = rng("r6")
    recalls = {"W1": 0.927, "W9b": 0.922, "W4.missed": 0.983, "W7.traps": 0.988, "W5": 0.733}
    worst = 0.0
    for t in analysis.GUARD_TYPES:
        probs = {u: power.pure_loss(recalls[u], analysis.MARGIN if u == t else 0.0)
                 for u in analysis.GUARD_TYPES}
        worst = max(worst, power.guard_pass(g, MT, probs))
    check("R6 the guard at a loss of exactly the margin passes at most 0.045 of the time",
          worst <= 0.045, f"worst type {worst:.4f}")


# ---- R7 the flaw rates -------------------------------------------------------------------------


def r7() -> None:
    gen = analysis.load_generator(NS)
    b2 = {"W1": 0.007774, "W9b": 0.038868, "W4.missed": 0.5, "W7.traps": 0.3, "W5": 0.3}
    ok = True
    for t in analysis.GUARD_TYPES:
        for band in gen.BANDS:
            row = analysis.benchmark(gen, t, band)
            theta = analysis.flaw_theta(gen, t, band)
            e = (theta - row.median) * analysis.mean_chances(gen, t) * row.epl_per_event
            ok &= math.isclose(e, EXCESS, rel_tol=1e-12)
        ok &= abs(analysis.flaw_theta(gen, t, "B2") - b2[t]) < 5e-7
    check("R7 every flawed rate has a true excess of 0.06; the B2 rates of the table", ok)


# ---- R8 the planning model ---------------------------------------------------------------------


def loop_estimate(c: np.ndarray, e: np.ndarray, key: str, median: float, epl: float) -> tuple:
    """One player's estimate, written from priority.rs (data_counts, dispersion,
    prior_strength) and posterior.rs, a game at a time."""
    g = len(c)
    k = n = s2 = 0.0
    for t in range(g):
        w = 0.5 ** (((g - 1 - t) * 0.5 + 1 / 24) / 60.0)
        k, n, s2 = k + w * e[t], n + w * c[t], s2 + w * w * c[t]
    rate = min(max(k / n, 0.0), 1.0) if n > 0 else 0.0
    if n > 0 and s2 > 0:
        neff = n * n / s2
        var = rate * (1 - rate)
        games = [t for t in range(g) if c[t] > 0]
        phi = 1.0
        if len(games) >= 2 and var > 0:
            chi = sum((e[t] - c[t] * rate) ** 2 / (c[t] * var) for t in games)
            phi = min(max(chi / (len(games) - 1), 1.0), 10.0)
        n = neff / phi
        k = rate * n
    s = min(power.N0[key], 2.0 * n / g)
    a, b = s * median + k, s * (1 - median) + n - k
    a, b = (a if a > 0 else 1e-3), (b if b > 0 else 1e-3)
    mean = a / (a + b)
    p = float(special.betainc(a, b, median)) if e.sum() > 0 else 1.0
    return p, max(0.0, mean - median) * c.sum() / g * epl


def r8() -> None:
    gen = analysis.load_generator(NS)
    g = rng("r8/transcription")
    worst = 0.0
    for key in gen.KEYS:
        for band in gen.BANDS:
            d = power.draw(gen, g, 40, 30, band, "de1.5", None)
            c, e = d[key]
            est = power.estimate(gen, c, e, key, band)
            row = analysis.benchmark(gen, key, band)
            for i in range(c.shape[0]):
                p, ex = loop_estimate(c[i], e[i], key, row.median, row.epl_per_event)
                worst = max(worst, abs(p - est["p"][i]), abs(ex - est["excess"][i]))
    check("R8 the model's estimate equals a per-player transcription of priority.rs", worst < 1e-9,
          f"largest difference {worst:.2e}")
    keys = list(gen.KEYS)
    champ = {"rule": "per_key", "level": 0.8, "min_excess": 0.02}
    g = rng("r8/calibration")
    n, by_key, any_ = 0, np.zeros(len(keys)), 0
    for band, disp in analysis.EXP13.cells(gen):
        d = power.draw(gen, g, 3_000, 30, band, disp, None)
        ests = [power.estimate(gen, *d[k], k, band) for k in keys]
        cl = power.claimed(ests, champ)
        n += cl.shape[0]
        by_key += cl.sum(0)
        any_ += int(cl.any(1).sum())
    measured = {"W1": 779, "W4.missed": 47, "W5": 154, "W7.traps": 0, "W9b": 750}
    ok = True
    for j, k in enumerate(keys):
        pm, pr = by_key[j] / n, measured[k] / N
        se = math.sqrt(pm * (1 - pm) / n + pr * (1 - pr) / N) or 1e-9
        ok &= abs(pm - pr) <= 3 * se + 1e-12
    pr = 1645 / N
    ok &= abs(any_ / n - pr) <= 3 * math.sqrt(pr * (1 - pr) * (1 / n + 1 / N))
    check("R8 the model's champion matches EXP-0040's measured shares by key and in all, within 3 SE",
          ok, f"any {any_ / n:.4f} against {pr:.4f}")
    g = rng("r8/prediction")
    rules = {r: f for f in analysis.GRID if (r := analysis.label(f)) in
             ("per_key-0.8", "per_key-0.92", "holm-0.3", "bh-0.3")}
    hits = {r: [] for r in rules}
    j = keys.index("W5")
    for band, disp in analysis.EXP13.cells(gen):
        d = power.draw(gen, g, 400, 80, band, disp, "W5")
        ests = [power.estimate(gen, *d[k], k, band) for k in keys]
        for r, f in rules.items():
            hits[r].append(power.in_top2(ests, power.claimed(ests, f), j, keys))
    rec = {r: float(np.concatenate(v).mean()) for r, v in hits.items()}
    loss = {r: rec["per_key-0.8"] - v for r, v in rec.items()}
    check("R8 on the model W5's loss exceeds the margin at per_key-0.92, holm-0.3 and bh-0.3",
          all(loss[r] > 0.10 for r in ("per_key-0.92", "holm-0.3", "bh-0.3")),
          ", ".join(f"{r} {v:.3f}" for r, v in loss.items()))


# ---- R9, R10 -----------------------------------------------------------------------------------


def flat_grid(x: int, loss: int) -> dict:
    """Every rule at clean count `x` and every type at `loss` discordant losses of 1,536."""
    tab = (1_300 - loss, 0, loss, 236)
    return {analysis.label(f): {"clean": [x, N], "guard": {t: tab for t in analysis.GUARD_TYPES}}
            for f in analysis.GRID}


def r9() -> None:
    se_x = math.sqrt(0.05 * 0.95 / N)
    se_y = math.sqrt(0.15 / MT)
    check("R9 the frontier's precision: 0.00197 at a share of 0.05, at most 0.0099 at a loss of 0.15",
          round(se_x, 5) == 0.00197 and round(se_y, 4) == 0.0099
          and round(float(stats.norm.cdf(0.004 / se_x)), 3) == 0.979)
    far = analysis.frontier(flat_grid(983, 30))  # 0.080, out by far
    near = flat_grid(983, 30)
    near["per_key-0.92"]["clean"] = [633, N]  # 0.0515: out on the point, in within its interval
    near_f = analysis.frontier(near)
    inside = flat_grid(983, 30)
    inside["per_key-0.92"]["clean"] = [590, N]  # 0.048: in, but its interval reaches above 0.05
    inside_f = analysis.frontier(inside)
    clear = flat_grid(983, 30)
    clear["per_key-0.92"]["clean"] = [480, N]  # 0.039: in, clear of D3
    clear_f = analysis.frontier(clear)
    check("R9 too close to call: flagged at 0.0515 and 0.048, not at 0.080 or 0.039",
          not far["too_close_to_call"] and near_f["too_close_to_call"]
          and near_f["close_rules"] == ["per_key-0.92"] and not near_f["in_reach"]
          and inside_f["in_reach"] and inside_f["too_close_to_call"]
          and clear_f["in_reach"] and not clear_f["too_close_to_call"]
          and clear_f["least_loss_at_d3"]["rule"] == "per_key-0.92")


def r10() -> None:
    g = rng("r10")
    p = g.uniform(0, 0.05, (20_000, M)) ** g.uniform(0.5, 2, (20_000, 1))
    lower = p * g.random(p.shape)  # p' <= p, key by key
    lab = p.copy()
    lab[:, 5:] = 1.0  # five live keys, twelve dead
    bad = 0
    for rule, levels in (("holm", analysis.ALPHAS), ("bh", analysis.QS)):
        for level in levels:
            flag = {"rule": rule, ("alpha" if rule == "holm" else "q"): level}
            base, lowered = power.select(as_ests(p), flag), power.select(as_ests(lower), flag)
            bad += int((base & ~lowered).sum())
            in_lab, in_prod = power.select(as_ests(lab), flag), base
            bad += int((in_lab[:, :5] & ~in_prod[:, :5]).sum())
    check("R10 lowering any surrogate never removes a flag; giving dead keys data never removes one",
          bad == 0, f"{bad} violations")


# ---- P the registration's figures (the freeze claims cite these lines) --------------------------

REPO = HERE.parents[2]


def c(n: float) -> str:
    """An integer with thousands commas, as the registration writes it."""
    return f"{int(n):,}"


def p1() -> None:
    const = (REPO / "backend/crates/profile-core/src/constants.rs").read_text(encoding="utf-8")
    focus = (REPO / "backend/crates/ai/src/validator/focus.rs").read_text(encoding="utf-8")
    prio = (REPO / "backend/crates/profile-core/src/stats/priority.rs").read_text(encoding="utf-8")
    champ = json.loads((analysis.PIPELINES / "champion.json").read_text(encoding="utf-8"))
    rankable = int(re.search(r"RANKABLE: \[WeaknessKey; (\d+)\]", const).group(1))
    gate = float(re.search(r"FOCUS_MIN_CONFIDENCE: f64 = ([0-9.]+)", focus).group(1))
    min_games = int(re.search(r"pub const MIN_GAMES: u32 = (\d+)", prio).group(1))
    level, floor = champ["flag"]["level"], champ["flag"]["min_excess"]
    above = (1 + level) / 2
    ok = (rankable == 17 and gate == GATE and min_games == 30 and champ["flag"]["rule"] == "per_key"
          and math.isclose(above, 0.9))
    check(f"P1 the product's constants: RANKABLE {rankable}; FOCUS_MIN_CONFIDENCE {gate:g}; "
          f"MIN_GAMES {min_games}; the champion per_key at {level:g}, an {level * 100:.0f}% "
          f"interval, floor {floor:g}, so a ranked confidence above {above:g}; a family level q "
          f"gives at least 1 - q", ok)


def p2() -> None:
    gen = analysis.load_generator(NS)
    src = (HERE / "analysis.py").read_text(encoding="utf-8")
    exp40 = (REPO / "lab/experiments/EXP-0040/analysis.py").read_text(encoding="utf-8")
    house = float(re.search(r"GUARD_LEVEL = ([0-9.]+)", exp40).group(1))
    top = int(re.search(r"row\[:(\d)\]", src).group(1))
    w5 = gen.KEYS["W5"]["chances"][1]
    one_sided = (1 - analysis.PRIMARY_LEVEL) / 2
    levels = ", ".join(f"{v:g}" for v in analysis.LEVELS)
    fam = ", ".join(f"{v:g}" for v in analysis.ALPHAS)
    n_clean, n_type = analysis.CLEAN_PER_CELL * 6, analysis.GUARD_PER_CELL * 6
    from rematch_lab.experiments import DEFAULT_CAP
    ok = (analysis.CANDIDATES == {"bh-0.3": "exp41-bh.json"} and top == 2 and house == 0.90
          and analysis.ALPHAS == analysis.QS and len(analysis.GRID) == 17
          and math.isclose(one_sided, ONE_SIDED) and gen.DESIGN_EFFECT == 1.5)
    check(f"P2 the design: per_key at {levels}; holm and bh at {fam}; the candidate bh at 0.3; "
          f"{len(analysis.GRID)} rules a player and {len(analysis.RACE)} more at "
          f"{analysis.SECOND_GAMES} games; {c(analysis.CLEAN_PER_CELL)} a cell in 6 cells, "
          f"{c(n_clean)} clean players at {analysis.PRIMARY_GAMES} and {analysis.SECOND_GAMES} "
          f"games; {analysis.GUARD_PER_CELL} a type and cell, {c(n_type)} a type, "
          f"{c(n_type * len(analysis.GUARD_TYPES))} flawed players at {analysis.GUARD_GAMES} games; "
          f"recall at {top}; a true excess of {analysis.GUARD_EXCESS:g}; rho {analysis.RHO:g}; a "
          f"design effect of {gen.DESIGN_EFFECT:g}; W5 at {w5:g} chances a game, "
          f"{w5 * analysis.GUARD_GAMES:g} in {analysis.GUARD_GAMES} games; D3 {analysis.D3:g}; "
          f"margin {analysis.MARGIN:.2f}; one-sided {one_sided:g}, two-sided "
          f"{analysis.PRIMARY_LEVEL * 100:.0f}% and Newcombe {analysis.GUARD_LEVEL:g}, against the "
          f"house's {house:.2f}; {c(analysis.BUDGET['profile_calls'])} profile and "
          f"{c(analysis.BUDGET['rank_calls'])} rank calls, cap {DEFAULT_CAP * 100:.0f}%; the "
          f"feasibility kill rule a peak above 1 GB", ok)


def p3() -> None:
    r = json.loads((REPO / "lab/experiments/EXP-0040/results.json").read_text(encoding="utf-8"))
    run = (REPO / "lab/experiments/EXP-0040/run.out").read_text(encoding="utf-8")
    wall = float(re.search(r"wall_seconds ([0-9.]+)", run).group(1))
    anyc = r["clean"]["30"]["any"]["candidate"]
    other = r["clean"]["30"]["other_keys"]
    calls = r["compute"]["actual"]
    per_player = wall / calls["profile_calls"]
    ours = sum(analysis.BUDGET.values())
    minutes = per_player * ours / 60
    ok = minutes < 100 and anyc["flagged"] == 1645
    check(f"P3 EXP-0040's records: {c(anyc['flagged'])} of {c(anyc['players'])} clean players at "
          f"30 games, {anyc['share']:.3f}; other keys {other['share']:.3f}; {wall:g} seconds for "
          f"{c(calls['profile_calls'])} profile and {c(calls['rank_calls'])} rank calls; at that "
          f"cost a player this run's calls take {minutes:.1f} minutes, under 100", ok)


def p4() -> None:
    pj = json.loads((HERE / "power.json").read_text(encoding="utf-8"))
    m, cal = pj["model"], pj["calibration"]
    gap = max(abs(m["champion_by_key"][k] - cal["measured_by_key"][k]) for k in cal["measured_by_key"])
    k92, bh = m["loss"]["per_key-0.92"], m["loss"]["bh-0.3"]
    pred = pj["predicted"]["calibrated"]["decision"]
    cs, gs = pj["clean_size"], pj["guard_size"]
    sizes = sorted(int(s) for s in cs["critical"])
    gsizes = sorted(int(s) for s in gs["power"])
    margin = gs["pass_at_margin"]
    ok = (gap <= 0.0025 and cs["chosen"] == analysis.CLEAN_PER_CELL
          and gs["chosen"] == analysis.GUARD_PER_CELL
          and max(margin, key=margin.get) == "W5" and abs(bh["W1"] - 0.15) < 0.005
          and abs(bh["W9b"] - 0.15) < 0.005)
    check(f"P4 power.json: the model's champion {m['clean_share']['per_key-0.8']:.4f} against "
          f"{cal['measured_share']:.4f} measured, ratio {cal['ratio']:.4f}, every key within "
          f"0.0025; per_key-0.92 planning share {pj['planning_share']['per_key-0.92']:.4f}, "
          f"losses W5 {k92['W5']:.4f}, W1 {k92['W1']:.4f}, W9b {k92['W9b']:.4f}; bh-0.3 planning "
          f"share {pj['planning_share']['bh-0.3']:.4f}, losses W5 {bh['W5']:.4f}, W1 and W9b about "
          f"0.15; out of reach but for W5 {pred['out of reach but for W5']:g}, out of reach "
          f"{pred['out of reach']:g}, ship and reachable {pred.get('ship', 0):g}; clean sizes "
          f"{c(sizes[0])} to {c(sizes[-1])} by {sizes[1] - sizes[0]}, chosen {c(cs['chosen'])}, "
          f"power {cs['power_at_0.04'][str(cs['chosen'])]:g} at 0.04 and "
          f"{cs['power_at_planning_share'][str(cs['chosen'])]:g} at the planning share; guard "
          f"sizes {', '.join(str(s) for s in gsizes)}, chosen {gs['chosen']}, power "
          f"{gs['power']['128']:g} at 128 with every type at a loss of 0.05, the criterion 0.90; "
          f"a standard error of 0.01 at a loss of 0.15; at the margin "
          f"{min(margin.values()):.3f} to {max(margin.values()):.3f}", ok)


def p5() -> None:
    n = analysis.CLEAN_PER_CELL * 6
    x = power.critical(n)
    se05 = math.sqrt(0.05 * 0.95 / n)
    se1536 = math.sqrt(0.05 * 0.95 / (1536 * 6))
    ok = se05 <= 0.002 < se1536
    check(f"P5 the primary's arithmetic: one-sided {ONE_SIDED:g}; at most {x} of {c(n)}; error "
          f"{stats.binom.cdf(x, n, D3):.4f} at 0.05; power {stats.binom.cdf(x, n, 0.04):.4f} at "
          f"0.04 and {stats.binom.cdf(x, n, 0.045):.4f} at 0.045; a standard error of "
          f"{se05:.5f} at 0.05, at most 0.002, and {se1536:.5f} at {c(1536)} a cell", ok)


def p6() -> None:
    pj = json.loads((HERE / "power.json").read_text(encoding="utf-8"))
    pred = pj["predicted"]["calibrated"]["decision"]
    stated = {"out of reach but for W5": 0.55, "out of reach": 0.4, "reachable": 0.05, "ship": 0.01}
    out_total = pred.get("out of reach", 0) + pred.get("out of reach but for W5", 0)
    ok = (abs(stated["out of reach but for W5"] - pred["out of reach but for W5"]) <= 0.05
          and abs(stated["out of reach"] - pred["out of reach"]) <= 0.05
          and pred.get("ship", 0) < stated["ship"] and out_total >= 0.5)
    check(f"P6 the stated prediction: out of reach but for W5 about 0.55, out of reach about 0.4, "
          f"reachable about 0.05, ship below 0.01; the simulated out of reach total "
          f"{out_total:.1f}, against the kill rule's 0.5, and ship {pred.get('ship', 0):g}, against "
          f"its 0.05", ok)


def p7() -> None:
    nums = sorted({int(x) for x in re.findall(r"^\*\*Result (\d+)", (HERE / "math.md").read_text(
        encoding="utf-8"), re.MULTILINE)})
    e38 = "**Result 5 (" in (REPO / "lab/experiments/EXP-0038/math.md").read_text(encoding="utf-8")
    check(f"P7 the results math.md proves: {', '.join(map(str, nums))}; EXP-0038's Result 5",
          nums[:10] == list(range(1, 11)) and nums[10:] in ([], [11]) and e38)


def p8() -> None:
    impact, uncertainty, cost = 3, 1, 1
    check(f"P8 the value score: impact {impact}, uncertainty {uncertainty}, cost {cost}, score "
          f"{impact * uncertainty // cost}", impact * uncertainty / cost == 3)


# ---- N the run's numbers (math.md, section 5; the decision's claims cite these lines) ----------


def results() -> dict:
    return json.loads((HERE / "results.json").read_text(encoding="utf-8"))


def f4(x: float) -> str:
    return f"{x:.4f}".replace("-", "-")


def iv(pair: list[float]) -> str:
    return f"[{pair[0]:.4f}, {pair[1]:.4f}]"


def grid_of(r: dict) -> dict:
    return {
        rule: {
            "clean": [v["clean_30"]["flagged"], v["clean_30"]["players"]],
            "guard": {t: tuple(v["guard_80"][t]["table"]) for t in analysis.GUARD_TYPES},
        }
        for rule, v in r["rules"].items()
    }


def n1() -> None:
    r = results()
    d = analysis.decide(grid_of(r))
    ok = (d["decision"] == r["decision"] == "out of reach" and d["ship"] is None
          and not d["frontier"]["in_reach"] and not d["frontier_without_w5"]["in_reach"]
          and d["frontier_without_w5"]["close_rules"] == ["per_key-0.92", "per_key-0.94"]
          and not d["frontier"]["too_close_to_call"]
          and d["frontier"] == r["frontier"] and d["frontier_without_w5"] == r["frontier_without_w5"])
    check("N1 decide re-applied to the committed tables gives the committed outcome: out of reach; "
          "without W5 too close to call at per_key-0.92 and per_key-0.94; no candidate ships", ok)


def n2() -> None:
    r = results()
    f, pts, ivs = r["frontier"], r["frontier"]["points"], r["frontier"]["intervals"]
    x, y = f["least_share_within_margin"], f["least_loss_at_d3"]
    ok = x["rule"] == "per_key-0.85" and y["rule"] == "per_key-0.94"
    check(f"N2 the frontier over five types: x-dagger {f4(x['share'])} {iv(x['interval'])} at "
          f"per_key-0.85, its worst loss {f4(pts['per_key-0.85'][1])}; y-dagger {f4(y['loss'])} "
          f"{iv(y['interval'])} at per_key-0.94, its share {f4(pts['per_key-0.94'][0])} "
          f"{iv(ivs['per_key-0.94'][0])}; per_key-0.92 share {f4(pts['per_key-0.92'][0])} "
          f"{iv(ivs['per_key-0.92'][0])}, worst loss {f4(pts['per_key-0.92'][1])}; per_key-0.9 "
          f"share {f4(pts['per_key-0.9'][0])}, worst loss {f4(pts['per_key-0.9'][1])}", ok)


def n3() -> None:
    r = results()
    f = r["frontier_without_w5"]
    x, y = f["least_share_within_margin"], f["least_loss_at_d3"]
    g92 = r["rules"]["per_key-0.92"]["guard_80"]
    w1, w9b = -g92["W1"]["difference"], -g92["W9b"]["difference"]
    ok = x["rule"] == "per_key-0.92" and y["rule"] == "per_key-0.94" and w1 == w9b
    check(f"N3 the frontier without W5: x-dagger {f4(x['share'])} {iv(x['interval'])} at "
          f"per_key-0.92, its worst loss {f4(f['points']['per_key-0.92'][1])}, W1 {f4(w1)} and W9b "
          f"{f4(w9b)}; y-dagger {f4(y['loss'])} {iv(y['interval'])} at per_key-0.94", ok)


def n4() -> None:
    r = results()
    v = r["rules"]["bh-0.3"]
    g = v["guard_80"]
    parts = "; ".join(f"{t} {f4(g[t]['difference'])} {iv(g[t]['newcombe'])}" for t in analysis.GUARD_TYPES)
    c = r["candidates"]["bh-0.3"]
    ok = c["primary"] and not c["guard"]
    check(f"N4 the candidate bh-0.3: {v['clean_30']['flagged']} of {v['clean_30']['players']:,}, "
          f"{f4(v['clean_30']['share'])}, upper end {f4(c['upper'])}, at most 0.05; the guard "
          f"fails: {parts}; at 60 games {f4(v['clean_60']['share'])}", ok)


def n5() -> None:
    r = results()
    v = r["rules"]["per_key-0.8"]
    k = v["clean_30_by_key"]
    rec = "; ".join(f"{t} {f4(v['guard_80'][t]['champion'])}" for t in analysis.GUARD_TYPES)
    ok = v["clean_30"]["flagged"] == 1686
    check(f"N5 the champion: {v['clean_30']['flagged']:,} of {v['clean_30']['players']:,}, "
          f"{f4(v['clean_30']['share'])} {iv(v['clean_30']['clopper_pearson'])}, against EXP-0040's "
          f"1,645; W1 {k['W1']}, W9b {k['W9b']}, W5 {k['W5']}, W4.missed {k['W4.missed']}; at 60 "
          f"games {f4(v['clean_60']['share'])} {iv(v['clean_60']['clopper_pearson'])}; recall at 2 "
          f"at 80 games {rec}", ok)


def n6() -> None:
    r = results()
    pj = json.loads((HERE / "power.json").read_text(encoding="utf-8"))
    pred = pj["predicted"]["calibrated"]["decision"]
    plan = pj["planning_share"]["per_key-0.92"]
    meas = r["rules"]["per_key-0.92"]["clean_30"]["share"]
    w5p, w5m = pj["model"]["loss"]["per_key-0.92"]["W5"], -r["rules"]["per_key-0.92"]["guard_80"]["W5"]["difference"]
    ok = abs(meas - plan) < 3 * math.sqrt(plan * (1 - plan) / N)
    check(f"N6 the prediction against the run: out of reach {pred['out of reach']:g}, but for W5 "
          f"{pred['out of reach but for W5']:g}, stated about 0.4 and 0.55; per_key-0.92 planned "
          f"{f4(plan)}, measured {f4(meas)}; its W5 loss planned {f4(w5p)}, measured {f4(w5m)}", ok)


def n7() -> None:
    r = results()
    run = (HERE / "run.out").read_text(encoding="utf-8")
    wall = float(re.search(r"wall_seconds ([0-9.]+)", run).group(1))
    peak = float(re.search(r"run_peak_mem_mb ([0-9.]+)", run).group(1))
    a, b = r["compute"]["actual"], r["compute"]["budget"]
    ok = a == b and "exit 0" in run
    check(f"N7 the run: {a['profile_calls']:,} profile and {a['rank_calls']:,} rank calls of a budget "
          f"of {b['profile_calls']:,} and {b['rank_calls']:,}; {wall:g} seconds, {wall / 60:.1f} "
          f"minutes, {wall / 3600:.3f} CPU-hours; a peak of {peak:g} MB", ok)


def n8() -> None:
    r = results()
    n = analysis.CLEAN_PER_CELL * 6
    x = power.critical(n)
    champ = r["rules"]["per_key-0.8"]["clean_30"]["share"]
    check(f"N8 what a follow-up at this size can show (Result 11): at {n:,} clean players a share of "
          f"0.04 meets D3 with probability {stats.binom.cdf(x, n, 0.04):.4f} and 0.045 with "
          f"{stats.binom.cdf(x, n, 0.045):.4f}, against the champion's {champ:.3f}", x == 566)


def main() -> int:
    for f in (r0, r1, r2, r3, r4, r5, r6, r7, r8, r9, r10, p1, p2, p3, p4, p5, p6, p7, p8, n1, n2, n3, n4, n5, n6, n7, n8):
        f()
    return 1 if FAILURES else 0


if __name__ == "__main__":
    raise SystemExit(main())
