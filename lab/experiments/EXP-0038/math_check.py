"""EXP-0038's math_check (math.md, ADR 0118): every result of math.md, sections 1 to 4.

The floor identity (Result 1) is checked symbolically, in IEEE doubles at every floor of the
grid, and against the lines of `priority.rs` its proof reads. The monotonicity (Result 2) and the
selection error (Result 3) are checked on a model of the gate and on seeded simulations of
`decide`. The guard's interval is implemented a second time from the formula of math.md,
section 3, and compared with `rematch_lab.stats.newcombe_paired`; its size is re-simulated and
compared with the committed power.json. Nothing here calls the algorithm: no check prints a
share or a recall of the run. Randomness only from `seed("EXP-0038", "math_check/simulation")`.

Each check prints `PASS  <name>` or `FAIL  <name>: <detail>`; the script exits 1 if any fails.
"""

from __future__ import annotations

import json
import math
import re
import sys
from pathlib import Path

import numpy as np
import sympy as sp
from scipy import stats

from rematch_lab.experiments import DEFAULT_CAP, seed
from rematch_lab.stats import newcombe_paired

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
sys.path.insert(0, str(HERE))
import analysis  # noqa: E402

EXP = "EXP-0038"
GRID = list(analysis.GRID)
F = 0.02
N = analysis.CLEAN_PER_CELL * 6
M = analysis.GUARD_PER_CELL * 6
T = 0.05
ALPHA = 0.05
POWER_JSON = json.loads((HERE / "power.json").read_text(encoding="utf-8"))
RNG = np.random.default_rng(seed(EXP, "math_check/simulation"))
FAILURES: list[str] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    if "|" in name:  # a fixed name, then the figures it found (mutants match the name)
        name, found = name.split("|", 1)
        detail = found + (f"; {detail}" if detail else "")
    print(f"{'PASS' if ok else 'FAIL'}  {name}{': ' + detail if detail else ''}")
    if not ok:
        FAILURES.append(name)


def source(rel: str) -> str:
    return (REPO / rel).read_text(encoding="utf-8")


def hold_cut(n: int) -> int:
    """c*: the largest count with B(x; n, t) <= alpha / 2 (EXP-0013, Result 2)."""
    xs = np.arange(n + 1)
    return int(xs[stats.binom.cdf(xs, n, T) <= ALPHA / 2].max())


def newcombe(n11: int, n10: int, n01: int, n00: int, level: float) -> tuple[float, float]:
    """Math.md, section 3, written out again: Newcombe's method 10."""
    n = n11 + n10 + n01 + n00
    z = stats.norm.ppf(1 - (1 - level) / 2)

    def wil(k: int) -> tuple[float, float]:
        p = k / n
        mid = (p + z * z / (2 * n)) / (1 + z * z / n)
        half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
        return max(0.0, mid - half), min(1.0, mid + half)

    p1, p2 = (n11 + n10) / n, (n11 + n01) / n
    (l1, u1), (l2, u2) = wil(n11 + n10), wil(n11 + n01)
    root = math.sqrt((n11 + n10) * (n01 + n00) * (n11 + n01) * (n10 + n00))
    phi = (n11 * n00 - n10 * n01) / root if root > 0 else 0.0
    d = p1 - p2
    lo = d - math.sqrt(max((p1 - l1) ** 2 - 2 * phi * (p1 - l1) * (u2 - p2) + (u2 - p2) ** 2, 0))
    hi = d + math.sqrt(max((u1 - p1) ** 2 - 2 * phi * (u1 - p1) * (p2 - l2) + (p2 - l2) ** 2, 0))
    return lo, hi


# ---- the checks --------------------------------------------------------------------------------


def r0_design() -> None:
    check(
        "R0 the grid is 0.020 to 0.100 by 0.005, 17 floors",
        GRID == [round(0.02 + 0.005 * j, 3) for j in range(17)] and GRID[-1] == 0.1,
    )
    check(
        "R0 the arms: 774 clean players at 30 and 60 games; 120 a type at 30 and 80",
        (N, analysis.CLEAN_GAMES, M, analysis.GUARD_GAMES) == (774, (30, 60), 120, (30, 80)),
    )
    check(
        "R0 the target 0.05, the margin 0.10 and the guard's level 0.90",
        (analysis.TARGET, analysis.MARGIN, analysis.GUARD_LEVEL) == (0.05, 0.10, 0.90),
    )
    check(
        "R0 the budget is 46,716 profile and rank calls",
        analysis.BUDGET == {"profile_calls": 46716, "rank_calls": 46716},
    )
    pri = source("backend/crates/profile-core/src/stats/priority.rs")
    # Since algo-8.0.1 (ADR 0120) the estimate reads its floor, interval and prior rule from a
    # pipeline spec passed in, and the champion's spec is these constants. A line the proof reads
    # is there as the run had it, or in its spec form with the champion's values.
    spec_src = REPO / "backend/crates/profile-core/src/pipeline.rs"
    spec_text = source(str(spec_src.relative_to(REPO))) if spec_src.exists() else ""
    champion_spec = (
        "level: INTERVAL_LEVEL," in spec_text
        and "min_excess: RANK_MIN_EXCESS_PER_GAME," in spec_text
        and "prior: PriorRule::CHAMPION," in spec_text
        and "pub const CHAMPION_FLAG: FlagRule = FlagRule::PerKey {" in spec_text
        and "FlagRule::PerKey { level, .. } => estimates" in pri
        and "let min_excess = rule.min_excess();" in pri
    )
    spec_lines = source("backend/crates/profile-core/src/stats/posterior.rs") + spec_text + pri
    spec_form = {
        "let credible = reason == EstimateReason::Ok && above && excess >= RANK_MIN_EXCESS_PER_GAME;": [
            "e.credible = e.reason == EstimateReason::Ok && sel && e.excess >= min_excess;"
        ],
        "post.interval.low > r.median,": [
            ".is_some_and(|m| lower_bound(&e.posterior, level) > m)",
            "    if level == INTERVAL_LEVEL {\n        return p.interval.low;\n    }",
        ],
        "estimate_with_prior(i, None, variant::current())": [
            "estimate_weakness_by(i, &PipelineSpec::champion())",
            "estimate_with_prior(i, None, spec)",
        ],
        "estimate_weakness_against_model_with(i, variant::current())": [
            "estimate_weakness_against_model_by(i, &PipelineSpec::champion())"
        ],
        "..estimate_with_prior(i, None, rule)": ["..estimate_with_prior(i, None, spec)"],
        "excess * train * confidence * (1.0 - fatigue)": [
            "e.excess * e.trainability * e.confidence * (1.0 - e.fatigue)"
        ],
    }

    def has(line: str) -> bool:
        return line in pri or (
            champion_spec and line in spec_form and all(x in spec_lines for x in spec_form[line])
        )

    lines = [
        "pub const RANK_MIN_EXCESS_PER_GAME: f64 = 0.02;",
        "let excess = (post.mean - r.median).max(0.0) * per_game * epl;",
        "let credible = reason == EstimateReason::Ok && above && excess >= RANK_MIN_EXCESS_PER_GAME;",
        "excess * train * confidence * (1.0 - fatigue)",
        ".filter(|e| (0.0..=MAX_EPL_PER_EVENT).contains(e))?;",
    ]
    check("R0 priority.rs has the lines Result 1 reads", all(has(x) for x in lines))
    body = pri[pri.index("fn estimate_with_prior(") : pri.index("pub fn rank_weaknesses")]
    code = "\n".join(line.split("//")[0] for line in body.splitlines())
    check(
        "R0 the row's epl is used once in the estimate, in the excess",
        len(re.findall(r"\bepl\b", code)) == 2 and "Some((r, _, epl))" in code,
    )
    mapping = source("backend/crates/profile/src/coaching/mapping.rs")
    check("R0 claimable_weakness needs a positive priority", "&& e.priority > 0.0" in mapping)
    suite = source("backend/crates/bench/src/suite.rs")
    ids = {"hang": "W1", "miss_mate": "W4.missed", "opening_blunder": "W7.traps"}
    ids |= {"low_clock_blunder": "W9b", "no_convert": "W5"}
    found = {ids[a]: float(b) for a, b in re.findall(r'\("(\w+)", ([0-9.]+), "\w+"\)', suite)}
    check("R0 the guard's rates are bench::suite::FLAWS", found == analysis.SUITE_RATE, str(found))
    exp13 = analysis.EXP13
    check(
        "R0 EXP-0013's rule decides the clean arm: two-sided 95% Clopper-Pearson, held at an "
        "upper end at most 0.05",
        (exp13.LEVEL, exp13.TARGET) == (0.95, 0.05),
    )
    check(
        "R0 the guard: 20 a cell, 100 a cell in all, 600 flawed players, 80 games drawn; its "
        "interval two-sided 90%, a test holding above -0.10",
        (analysis.GUARD_PER_CELL, analysis.GUARD_HORIZON, analysis.GUARD_LEVEL, analysis.MARGIN)
        == (20, 80, 0.90, 0.10)
        and 20 * len(analysis.SUITE_RATE) == 100
        and 100 * 6 == 600,
    )
    gen = analysis.load_generator()
    check(
        "R0 the clean arm: 129 a cell in 6 cells; rho 1; a design effect of 1.5; peer rows of 40 "
        "players",
        analysis.CLEAN_PER_CELL == 129
        and len(exp13.cells(gen)) == 6
        and analysis.RHO == 1.0
        and gen.DESIGN_EFFECT == 1.5
        and gen.stat("W1", 0.004, peer=True).n_players == 40,
    )
    check(
        "R0 a step of 0.005 is 3.5 Elo where 0.02 is about 14",
        "about 14 Elo" in pri and round(14 * 0.005 / 0.02, 9) == 3.5,
    )
    check("R0 the budget's cap is the default, 150%", DEFAULT_CAP == 1.5)
    check(
        "R0 the grid's first floors are 0.020, 0.025 and 0.030",
        GRID[:3] == [0.02, 0.025, 0.03],
    )
    manifest = json.loads(source("algorithm/manifest.json"))
    floor = manifest["components"]["recommendation"]["rank_min_excess_per_game"]
    check("R0 the manifest's floor is 0.02, the grid's first", floor == F == GRID[0])


def r1_identity() -> None:
    mu, m, q, e, c, f = sp.symbols("mu m q e c f", positive=True)
    excess = sp.Max(0, mu - m) * q * e
    scaled = excess.subs(e, c * e)
    check(
        "R1 the excess scales with the row: E(c e) = c E(e)", sp.simplify(scaled - c * excess) == 0
    )
    check(
        "R1 c E >= F is E >= F / c for c > 0",
        sp.simplify((c * excess - sp.Symbol("F")) / c - (excess - sp.Symbol("F") / c)) == 0,
    )
    n = 200_000
    gap = RNG.uniform(0, 0.05, n)
    per_game = RNG.uniform(0.3, 60, n)
    epl = RNG.choice([0.3, 1.0], n)
    worst = 0.0
    bad = 0
    for fl in GRID:
        c = F / fl  # the scale of Result 1
        # Put a tenth of the draws a hair from the floor, where rounding can matter.
        g = gap.copy()
        near = slice(0, n // 10)
        g[near] = fl / (per_game[near] * epl[near]) * (1 + RNG.uniform(-1e-15, 1e-15, n // 10))
        unscaled = g * per_game * epl
        credit_scaled = g * per_game * (epl * c) >= F
        credit_true = unscaled >= fl
        off = credit_scaled != credit_true
        if off.any():
            worst = max(worst, float(np.abs(unscaled[off] - fl).max()))
        bad += int((off & (np.abs(unscaled - fl) > 1e-12)).sum())
    check(
        "R1 in doubles the scaled and the true floor disagree only within 1e-12 of the floor",
        bad == 0 and worst <= 1e-12,
        f"{bad} far, worst {worst:.2e}",
    )
    same = True
    keys = [f"k{i}" for i in range(8)]
    for _ in range(2000):
        pri = RNG.exponential(0.05, 8) * (RNG.random(8) < 0.7)
        base = sorted(keys, key=lambda k: (-pri[keys.index(k)], k))
        for fl in GRID:
            scale = F / fl
            moved = sorted(keys, key=lambda k: (-pri[keys.index(k)] * scale, k))
            same &= base == moved
    check("R1 scaling every priority by c keeps the ranking's order", same)


def gate(est: np.ndarray, fl: float) -> np.ndarray:
    """A model of (M1) and (M2): est[..., 0] reason ok and the range above the median, [1] the
    minimum evidence met, [2] the excess; claimable when all hold at floor fl."""
    return (est[..., 0] > 0) & (est[..., 1] > 0) & (est[..., 2] >= fl)


def r2_monotone() -> None:
    est = np.stack(
        [
            RNG.random((20_000, 5)) < 0.4,
            RNG.random((20_000, 5)) < 0.8,
            RNG.exponential(0.04, (20_000, 5)),
        ],
        axis=-1,
    ).astype(float)
    flags = np.array([gate(est, fl).any(axis=1) for fl in GRID])
    check(
        "R2 a flag at a floor is a flag at every lower floor", bool((flags[:-1] >= flags[1:]).all())
    )
    # The example of Result 2(b): the flawed key behind two clean keys of higher priority.
    excess = {"flaw": 0.08, "a": 0.03, "b": 0.03}
    priority = {"flaw": 0.01, "a": 0.02, "b": 0.02}

    def top2(fl: float) -> list[str]:
        kept = [k for k in excess if excess[k] >= fl]
        return sorted(kept, key=lambda k: (-priority[k], k))[:2]

    check(
        "R2 a top-two hit can rise with the floor",
        "flaw" not in top2(0.02) and "flaw" in top2(0.035),
    )


def r3_selection() -> None:
    c = hold_cut(N)
    bound = stats.binom.cdf(c, N, T)
    check("R3 B(c*; 774, 0.05) = 0.0178 <= 0.025", round(bound, 4) == 0.0178 and bound <= 0.025)
    check(
        "R3 Hoeffding's condition N t - 1 >= c* + 1 holds",
        N * T - 1 >= c + 1,
        f"{N * T - 1:.2f} >= {c + 1}",
    )
    edge = np.array([0.155, 0.1] + [0.051] * (len(GRID) - 2))
    sims = 1000
    tables = {
        fl: {f"{k}@{g}": (M, 0, 0, 0) for k in analysis.SUITE_RATE for g in (30, 80)} for fl in GRID
    }
    u = RNG.random((sims, N))
    wrong = 0
    for s in range(sims):
        flagged = u[s][:, None] < edge[None, :]
        counts = dict(zip(GRID, (int(x) for x in flagged.sum(axis=0)), strict=True))
        d = analysis.decide(counts, N, tables, F)
        wrong += d["floor"] is not None and edge[GRID.index(d["floor"])] > T
    se = math.sqrt(0.025 * 0.975 / sims)
    check(
        "R3 coupled flags: the chosen floor's share is above 0.05 at most 0.025 of the time",
        wrong / sims <= 0.025 + 4 * se,
        f"{wrong / sims:.4f}",
    )
    free = RNG.binomial(N, edge[None, 2:], (sims, len(GRID) - 2))
    uncoupled = float((free <= c).any(axis=1).mean())
    check(
        "R3 uncoupled flags would break the bound (the coupling is what carries it)",
        uncoupled > 0.025 + 4 * se,
        f"{uncoupled:.4f}",
    )
    stated = {r["shape"]: r["p_chosen_share_above_target"] for r in POWER_JSON["clean_selection"]}
    check(
        "R3 power.json's selection errors are at most 0.025",
        all(v <= 0.025 for v in stated.values()),
    )


def r4_power() -> None:
    c = hold_cut(N)
    check("R4 c* = 26 at N = 774", c == 26)
    agree = all(analysis.clean_holds(x, N) == (x <= c) for x in range(N + 1))
    check("R4 the imported EXP-0013 rule holds exactly at counts up to c*", agree)
    want = {
        "0.02": 0.9955,
        "0.025": 0.9446,
        "0.03": 0.7607,
        "0.035": 0.466,
        "0.04": 0.2092,
        "0.045": 0.0697,
        "0.05": 0.0178,
    }
    got = {p: round(float(stats.binom.cdf(c, N, float(p))), 4) for p in want}
    check("R4 B(26; 774, p) at the quoted p", got == want, str(got))
    stated = POWER_JSON["p_hold_one_floor_by_true_share"]
    check("R4 power.json agrees", all(stated[p] == v for p, v in want.items()))
    check("R4 Hoeffding's lower tail applies up to p = 0.0323", round((c - 1) / N, 4) == 0.0323)


def mean_chances(spec: tuple) -> float:
    kind = spec[0]
    if kind == "poisson":
        return spec[1]
    if kind == "one":
        return 1.0
    if kind == "zip":
        return spec[1] * spec[2]
    return spec[1]  # bernoulli


def r5_excess() -> None:
    gen = analysis.load_generator()
    table = {}
    for key, k in gen.KEYS.items():
        rho = analysis.guard_rho(gen, key)
        epl = gen.stat(key, 0.1, peer=k["peer"]).epl_per_event
        table[key] = [
            round(
                (gen.true_rate(key, b, rho) - gen.peer_rate(key, b))
                * mean_chances(k["chances"])
                * epl,
                3,
            )
            for b in ("B1", "B2", "B3")
        ]
    want = {
        "W1": [0.902, 0.731, 0.592],
        "W4.missed": [0.062, 0.060, 0.057],
        "W7.traps": [0.068, 0.060, 0.052],
        "W9b": [0.856, 0.731, 0.618],
        "W5": [0.140, 0.140, 0.140],
    }
    check("R5 each flaw's true excess by band", table == want, str(table))
    inside = {k for k, v in table.items() if all(GRID[0] <= x <= GRID[-1] for x in v)}
    check("R5 only W4.missed and W7.traps lie inside the grid", inside == {"W4.missed", "W7.traps"})
    rho = {k: round(analysis.guard_rho(gen, k), 3) for k in gen.KEYS}
    want_rho = {"W1": 13.105, "W4.missed": 2.333, "W7.traps": 3.857, "W9b": 16.333, "W5": 5.667}
    check("R5 the guard's odds over the peers", rho == want_rho, str(rho))


def r6_once() -> None:
    gen = analysis.load_generator()
    names = analysis.seed_names(gen)
    clean = {x for x in names if x.startswith("players/")}
    guard = {x for x in names if x.startswith("guard/")}
    check("R6 the arms' seed names are disjoint, six each", len(clean) == len(guard) == 6)
    counts = {fl: (N if fl == F else 0) for fl in GRID}
    ok = {f"{k}@{g}": (M, 0, 0, 0) for k in analysis.SUITE_RATE for g in (30, 80)}
    first = GRID[1]
    d = analysis.decide(counts, N, {first: ok}, F)
    check(
        "R6 the guard is read at the candidate alone",
        d["decision"] == "ship" and d["floor"] == first,
    )
    one_bad = dict(ok, **{"W7.traps@80": (60, 0, 30, 30)})
    d = analysis.decide(counts, N, {first: one_bad}, F)
    check("R6 one failing test of ten stops the ship", d["decision"] == "the floor costs detection")
    d = analysis.decide({fl: N for fl in GRID}, N, {}, F)
    check("R6 no held floor: no floor on the grid", d["decision"] == "no floor on the grid")
    d = analysis.decide({fl: 0 for fl in GRID}, N, {}, F)
    check("R6 the reference held: keep", d["decision"] == "keep")
    src = Path(analysis.__file__).read_text(encoding="utf-8")
    check("R6 a test holds only strictly above -MARGIN", "return lo > -MARGIN, [d, lo, hi]" in src)


def r7_guard() -> None:
    match = True
    for _ in range(500):
        t = tuple(
            int(x) for x in RNG.multinomial(int(RNG.integers(5, 200)), RNG.dirichlet([1] * 4))
        )
        _, lo, hi = newcombe_paired(*t, 0.90)
        lo2, hi2 = newcombe(*t, 0.90)
        match &= abs(lo - lo2) < 1e-12 and abs(hi - hi2) < 1e-12
    check("R7 newcombe_paired is math.md's formula", match)
    lo, hi = newcombe(5, 0, 0, 1, 0.90)
    check(
        "R7 K2: 6 a type, 5 of 6 found, nothing changed: [-0.2072, 0.2072], fails the margin",
        round(lo, 4) == -0.2072 and round(hi, 4) == 0.2072 and lo <= -0.10,
    )
    grid = {r["players_per_cell"]: r for r in POWER_JSON["guard"]["grid"]}
    at = grid[analysis.GUARD_PER_CELL]["pass_loss_0.10"]
    sims = 2000
    fine = True
    for p0, stated in at.items():
        x = RNG.multinomial(M, [float(p0) - 0.10, 0.0, 0.10, 1 - float(p0)], sims)
        rate = float(np.mean([newcombe(*map(int, row), 0.90)[0] > -0.10 for row in x]))
        se = math.sqrt(max(stated * (1 - stated), 0.01) / sims)
        fine &= abs(rate - stated) <= 4 * se and stated <= 0.10
    check("R7 the margin's pass rate at 120 a type is below 0.10 and as power.json says", fine)
    chosen = POWER_JSON["guard"]["chosen_players_per_cell"]
    below = grid[15]["pass_no_net_loss_churn_0.10"]
    check(
        "R7 the size: 20 a cell is the smallest that passes 0.90 under the registered churn",
        chosen == analysis.GUARD_PER_CELL == 20
        and grid[20]["pass_no_net_loss_churn_0.10"] >= 0.90 > below,
    )
    power = (HERE / "power.py").read_text(encoding="utf-8")
    check(
        "R7 the registered churn: 0.05 lost and 0.05 gained, 0.10 in all, at recall 0.5, on "
        "W4.missed and W7.traps at 80 games",
        "(0.5, 0.05, 0.05) for name in REACHABLE" in power
        and 'REACHABLE = ("W4.missed@80", "W7.traps@80")' in power,
    )
    check(
        "R7 the losses simulated: 0.10, 0.15 and 0.20; the sensitivity: churn 0.20, a net loss "
        "of 0.05 (0.075 lost, 0.025 gained), churn 0.10 on all 10 tests",
        all(
            x in power
            for x in ("(p0, 0.10, 0.0)", "(0.5, 0.15, 0.0)", "(0.5, 0.20, 0.0)")
            + ("(0.5, 0.10, 0.10)", "(0.5, 0.075, 0.025)", "for t in TYPES for g in GAMES}")
        )
        and len(analysis.SUITE_RATE) * len(analysis.GUARD_GAMES) == 10,
    )
    w80 = POWER_JSON["guard"]["at_level_0.80"]
    check(
        "R7 at level 0.80 the margin passes above 0.10 somewhere",
        max(w80.values()) > 0.10,
        str(w80),
    )


def r8_total() -> None:
    grid = {r["players_per_cell"]: r for r in POWER_JSON["guard"]["grid"]}
    worst = max(grid[analysis.GUARD_PER_CELL]["pass_loss_0.10"].values())
    check(
        "R8 the rule's error is at most 0.025 + 0.0875 = 0.1125, about 0.11",
        round(0.025 + worst, 4) == 0.1125,
        str(worst),
    )
    check(
        "R8 the budget: 774 x 2 x 17 + 600 x 2 x 17 = 46,716",
        774 * 2 * 17 + 600 * 2 * 17 == 46716 == analysis.BUDGET["profile_calls"],
    )


def r8_cost() -> None:
    """The feasibility run's cost, and G16's arithmetic from the live experiments' summaries."""
    feas = (HERE / "feasibility.out").read_text(encoding="utf-8")
    secs = float(re.search(r"^seconds ([0-9.]+)$", feas, re.M).group(1))
    peak = float(re.search(r"^peak_mb ([0-9.]+)$", feas, re.M).group(1))
    hours = round(secs / 3600, 3)
    check(
        f"R8 the feasibility run: {secs} seconds, {secs / 60:.1f} minutes, {hours} CPU-hours, "
        f"peak {peak} MB",
        "exit 0" in feas and "46716" in feas,
    )
    per_pr = release = 0.0
    for summary in sorted((REPO / "lab/experiments").glob("EXP-*/summary.md")):
        meta = dict(
            re.findall(r"^(\w+): (.+)$", summary.read_text(encoding="utf-8").split("---")[1], re.M)
        )
        if meta.get("live") != "true":
            continue
        cost = float(meta["run_cpu_hours"])
        release += cost
        per_pr += cost if meta.get("rerun") == "per-pr" else 0.0
    check(
        f"R8 the release arena re-runs {release:.3f} CPU-hours today, {release + hours:.3f} with "
        f"this run, of 8; per-pr {per_pr:.3f} of 1",
        release + hours <= 8,
    )


# ---- after the run: the numbers of math.md, section 5, and Result 9 --------------------------


def cp(x: int, n: int) -> tuple[float, float]:
    """Clopper-Pearson 95% from the binomial law, written out again (EXP-0013, Result 2)."""
    from scipy import optimize

    lo = (
        0.0
        if x == 0
        else optimize.brentq(lambda p: stats.binom.sf(x - 1, n, p) - 0.025, 1e-12, 1 - 1e-12)
    )
    hi = (
        1.0
        if x == n
        else optimize.brentq(lambda p: stats.binom.cdf(x, n, p) - 0.025, 1e-12, 1 - 1e-12)
    )
    return lo, hi


def numbers() -> None:
    res = json.loads((HERE / "results.json").read_text(encoding="utf-8"))
    rows = {r["floor"]: r for r in res["per_floor"]}
    check(
        f"N1 the decision|{res['decision']} at {res['floor']}, on {res['algorithm_id'][:11]}",
        res["decision"] == "the floor costs detection"
        and res["floor"] == 0.075
        and res["algorithm_id"] == "algo-7.1.0+655b988093e6"
        and res["design"]["seed_namespace"] == "EXP-0038/registered",
    )
    held = [f for f in GRID if rows[f]["clean"]["30"]["flagged"] <= hold_cut(N)]
    x, x70, x0 = (rows[f]["clean"]["30"]["flagged"] for f in (0.075, 0.07, 0.02))
    lo, hi = cp(x, N)
    check(
        f"N2 the candidate|at 0.075 {x} of {N}, {x / N:.3f} [{lo:.3f}, {hi:.3f}]; at 0.070 {x70}, upper end "
        f"{cp(x70, N)[1]:.3f}; the first held floor is {held[0]}",
        held[0] == 0.075 and hi <= T < cp(x70, N)[1],
    )
    lo0, hi0 = cp(x0, N)
    check(
        f"N3 the reference floor|at 0.02 {x0} of {N}, {x0 / N:.3f} [{lo0:.3f}, {hi0:.3f}]",
        abs(rows[0.02]["clean"]["30"]["clopper_pearson"][1] - hi0) < 1e-5,
    )
    fails = []
    for name, v in sorted(rows[0.075]["guard"].items()):
        t = tuple(v["table"])
        lo, hi = newcombe(*t, 0.90)
        n = sum(t)
        d = (t[1] - t[2]) / n
        ok = abs(lo - v["newcombe90"][0]) < 1e-5 and abs(hi - v["newcombe90"][1]) < 1e-5
        holds = lo > -0.10
        if not holds:
            fails.append(name)
        check(
            f"N4 {name}|{(t[0] + t[2]) / n:.3f} to {(t[0] + t[1]) / n:.3f}, {d:.3f} "
            f"[{lo:.3f}, {hi:.3f}], {'holds' if holds else 'fails'}",
            ok and holds == res["guard_at_floor"][name]["holds"],
        )
    check(
        "N4 three tests fail, all at 80 games, each with its upper end below zero",
        fails == ["W4.missed@80", "W5@80", "W7.traps@80"]
        and all(rows[0.075]["guard"][f]["newcombe90"][1] < 0 for f in fails),
    )
    k0, k75 = rows[0.02]["clean_by_key"], rows[0.075]["clean_by_key"]
    w5 = [rows[f]["clean_by_key"]["W5"] for f in GRID]
    check(
        f"N5 the ranked keys|at 30 games, 0.02 to 0.075: W1 {k0['W1']} to {k75['W1']}, W9b {k0['W9b']} "
        f"to {k75['W9b']}, W5 {k0['W5']} to {k75['W5']}, W4.missed {k0['W4.missed']} to "
        f"{k75['W4.missed']}, W7.traps {k0['W7.traps']}; W5's {w5[0]} unchanged up to 0.070",
        len(set(w5[: GRID.index(0.07) + 1])) == 1 and w5[GRID.index(0.075)] < w5[0],
    )
    y0, y75 = rows[0.02]["clean"]["60"]["flagged"], rows[0.075]["clean"]["60"]["flagged"]
    check(
        f"N6 the secondaries|at 60 games {y0} of {N} ({y0 / N:.3f}) at 0.02 and {y75} of {N} ({y75 / N:.3f}) at "
        f"0.075; macro recall at 80 games {rows[0.02]['guard_macro_80']:.3f} and "
        f"{rows[0.075]['guard_macro_80']:.3f}",
        y75 < y0,
    )
    ident = res["identity"]
    check(
        f"N7 the identity and the budget|{ident['boundary_estimates']} boundary estimates, largest relative "
        f"error {ident['max_relative_excess_error']:.1e}; {res['compute']['actual']['profile_calls']} "
        "profile and rank calls",
        ident["boundary_estimates"] == 0
        and res["compute"]["actual"] == res["compute"]["budget"] == analysis.BUDGET,
    )
    run = (HERE / "run.out").read_text(encoding="utf-8")
    peak = float(re.search(r"^run_peak_mem_mb ([0-9.]+)$", run, re.M).group(1))
    secs = float(re.search(r"^wall_seconds ([0-9.]+)$", run, re.M).group(1))
    check(
        f"N8 the registered run|{peak} MB, {secs} seconds, {secs / 60:.1f} minutes, "
        f"{secs / 3600:.3f} CPU-hours",
        "exit 0" in run,
    )


def r9_follow_up() -> None:
    res = json.loads((HERE / "results.json").read_text(encoding="utf-8"))
    k0 = res["per_floor"][0]["clean_by_key"]
    lo, hi = k0["W5"], k0["W5"] + k0["W4.missed"] + k0["W7.traps"]
    powers = [round(float(stats.binom.cdf(hold_cut(N), N, p)), 4) for p in (lo / N, hi / N, 0.03)]
    from scipy import optimize

    edge = optimize.brentq(lambda p: stats.binom.cdf(hold_cut(N), N, p) - 0.80, 0.01, 0.05)

    def stable(p: float) -> int:
        sizes = range(N, 6000, 6)
        ok = [stats.binom.cdf(hold_cut(n), n, p) >= 0.80 for n in sizes]
        return next(n for i, n in enumerate(sizes) if all(ok[i : i + 50]))

    check(
        f"R9 (a) the flags a W1 and W9b floor cannot move|{lo} to {hi} of {N}, {lo / N:.3f} to {hi / N:.3f}; "
        f"hold {powers[0]}, {powers[1]} and {powers[2]} at 0.03; below 0.80 past {edge:.4f}, "
        f"{(edge - lo / N) * N:.1f} flags beyond W5's; 0.80 at 0.03 from {stable(0.03)} players "
        f"and at 0.035 from {stable(0.035)}",
        powers == [0.9931, 0.9248, 0.7607],
    )
    gen = analysis.load_generator()
    th = {}
    for key, q in (("W1", 53.0), ("W9b", 31.8 / 3)):
        mu = gen.peer_rate(key, "B2")
        th[key] = [
            (round(mu + e / (q * 0.3), 5), round(odds(mu + e / (q * 0.3)) / odds(mu), 3))
            for e in (0.03, 0.05, 0.08)
        ]
    check(
        f"R9 (b) a guard that can fail|W1 at 0.03, 0.05, 0.08: {th['W1']}; W9b: {th['W9b']}",
        th["W1"][1] == (0.00714, 1.792) and th["W9b"][1] == (0.03572, 1.815),
    )
    pri = {"a": 0.010, "b": 0.012}
    scales = {"a": 1.0, "b": 0.5}  # per-key scales: a's floor kept, b's doubled
    order = sorted(pri, key=lambda k: -pri[k])
    scaled = sorted(pri, key=lambda k: -pri[k] * scales[k])
    check("R9 (c) per-key scales can swap two credited keys' order", order != scaled)


def odds(p: float) -> float:
    return p / (1 - p)


def main() -> int:
    r0_design()
    r1_identity()
    r2_monotone()
    r3_selection()
    r4_power()
    r5_excess()
    r6_once()
    r7_guard()
    r8_total()
    r8_cost()
    numbers()
    r9_follow_up()
    print(f"{len(FAILURES)} failed" if FAILURES else "all passed")
    return 1 if FAILURES else 0


if __name__ == "__main__":
    raise SystemExit(main())
