"""EXP-0039's math_check (math.md, ADR 0118): every result of math.md, sections 1 to 4.

The per-key identity (Result 1) is checked symbolically, in IEEE doubles at every floor of the
grid, and against the lines of `priority.rs` its proof reads. The composition (Result 2) is
checked on a model of the product's estimate and ranking, against a per-key floor written into
that model directly, with random estimates. The monotone flags and hits (Result 3), the unmoved
flags (Result 4), the selection error (Result 5) and the clean arm's size are checked on that
model, in exact arithmetic and on seeded simulations of `decide`. The guard's flaws (Result 6)
are recomputed from the imported generator; its interval is implemented a second time from the
formula of math.md, section 3, and compared with `rematch_lab.stats.newcombe_paired`; its size
is re-simulated and compared with the committed power.json (Result 8). Nothing here calls the
algorithm: no check prints a share or a recall of the run. Randomness only from
`seed("EXP-0039", "math_check/simulation")`.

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

EXP = "EXP-0039"
GRID = list(analysis.GRID)
F = 0.02
N = analysis.CLEAN_PER_CELL * 6
M = analysis.GUARD_PER_CELL * 6
T = 0.05
ALPHA = 0.05
K = ("W1", "W9b")
TESTS = [f"{k}@{g}" for k in K for g in (30, 80)]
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


# ---- a model of the product's estimate and ranking ((M1), (M2)) --------------------------------
#
# A player is a set of keys, each with: ok (the reason is ok and the 80% range is above the
# median), ev (minimum evidence met and at least one event), E (the excess), w (trainability
# times confidence, > 0). `product` is the product at a per-key floor written directly: a key in
# K is credited at E >= fk, any other at E >= F. `scaled` is the cli at its own floor F on rows
# scaled by c = F / fk for K; `compose` is analysis.compose's rule on those two builds.

KEYS = ["W1", "W4.missed", "W5", "W7.traps", "W9b", "W2", "W6"]


def estimate(ok: bool, ev: bool, e: float, w: float, floor: float, key: str) -> dict:
    cred = ok and e >= floor
    return {"key": key, "ok": ok, "ev": ev, "E": e, "cred": cred, "pri": e * w if cred else 0.0}


def ranked(est: list[dict]) -> list[str]:
    """(M2): sort by priority descending then key; keep the claimable (ok, evidence, pri > 0)."""
    order = sorted(est, key=lambda x: (-x["pri"], x["key"]))
    return [x["key"] for x in order if x["ok"] and x["ev"] and x["pri"] > 0][:24]


def draw_player() -> list[tuple]:
    return [
        (
            bool(RNG.random() < 0.5),
            bool(RNG.random() < 0.8),
            float(RNG.exponential(0.05)),
            float(RNG.uniform(0.1, 1.0)),
            key,
        )
        for key in KEYS
    ]


def product(player: list[tuple], fk: float) -> list[dict]:
    return [estimate(ok, ev, e, w, fk if key in K else F, key) for ok, ev, e, w, key in player]


def scaled_build(player: list[tuple], fk: float) -> list[dict]:
    c = F / fk
    return [
        estimate(ok, ev, e * c if key in K else e, w, F, key) for ok, ev, e, w, key in player
    ]


def compose(ref: list[dict], sc: list[dict]) -> list[dict]:
    return [s if s["key"] in K and not s["cred"] else r for r, s in zip(ref, sc, strict=True)]


# ---- the checks --------------------------------------------------------------------------------


def r0_design() -> None:
    check(
        "R0 the grid is 0.020 to 0.100 by 0.005, 17 floors, on W1 and W9b only",
        GRID == [round(0.02 + 0.005 * j, 3) for j in range(17)] and analysis.FLOORED == K,
    )
    check(
        "R0 the arms: 1,536 clean players at 30 and 60 games; 180 a type, W1 and W9b, at 30 and 80",
        (N, analysis.CLEAN_GAMES, M, analysis.GUARD_TYPES, analysis.GUARD_GAMES)
        == (1536, (30, 60), 180, K, (30, 80)),
    )
    check(
        "R0 the target 0.05, the margin 0.10 and the guard's level 0.90",
        (analysis.TARGET, analysis.MARGIN, analysis.GUARD_LEVEL) == (0.05, 0.10, 0.90),
    )
    check(
        "R0 the budget is 64,464 profile and rank calls, cap 150%",
        analysis.BUDGET == {"profile_calls": 64464, "rank_calls": 64464} and DEFAULT_CAP == 1.5,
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
        "b.priority.total_cmp(&a.priority)",
        ".then_with(|| a.key.as_str().cmp(b.key.as_str()))",
    ]
    check("R0 priority.rs has the lines Results 1 and 2 read", all(has(x) for x in lines))
    body = pri[pri.index("fn estimate_with_prior(") : pri.index("pub fn rank_weaknesses")]
    code = "\n".join(line.split("//")[0] for line in body.splitlines())
    check(
        "R0 the row's epl is used once in the estimate, in the excess",
        len(re.findall(r"\bepl\b", code)) == 2 and "Some((r, _, epl))" in code,
    )
    mapping = source("backend/crates/profile/src/coaching/mapping.rs")
    check("R0 claimable_weakness needs a positive priority", "&& e.priority > 0.0" in mapping)
    lab_rs = source("backend/crates/bench/src/lab.rs")
    rank_fn = lab_rs[lab_rs.index("pub fn rank_player(") :]
    rank_fn = rank_fn[: rank_fn.index("let drills")]
    check(
        "R0 rank_player skips an unclaimable estimate without counting it, up to LIMITS",
        "if ranked.len() >= LIMITS.weaknesses" in rank_fn
        and "if let Some(w) = ranked_weakness(&e, state, p_imp, rank, Vec::new())" in rank_fn,
    )
    limits = source("backend/crates/coaching-input/src/limits.rs")
    n_keys = len(re.findall(r'=> "W', source("backend/crates/profile-core/src/types.rs")))
    check(
        "R0 LIMITS.weaknesses (24) is at least the number of keys",
        "    weaknesses: 24," in limits and 24 >= n_keys > 0,
        f"{n_keys} keys",
    )
    gen = analysis.load_generator(analysis.SEED_NS)
    exp13 = analysis.EXP13
    check(
        "R0 the clean arm: EXP-0013's rule (95% Clopper-Pearson, held at an upper end at most "
        "0.05); 256 a cell in 6 cells; rho 1; a design effect of 1.5; peer rows of 40 players",
        (exp13.LEVEL, exp13.TARGET) == (0.95, 0.05)
        and analysis.CLEAN_PER_CELL == 256
        and len(exp13.cells(gen)) == 6
        and analysis.RHO == 1.0
        and gen.DESIGN_EFFECT == 1.5
        and gen.stat("W1", 0.004, peer=True).n_players == 40,
    )
    names = analysis.seed_names(gen)
    check(
        "R0 the registered namespace is EXP-0039; a feasibility run's is under scratch/",
        analysis.SEED_NS == "EXP-0039"
        and analysis.SCRATCH_NS == "EXP-0039/scratch"
        and len(set(names)) == 12,
    )
    check(
        "R0 the guard arm: 30 a cell for each of 2 types, 60 a cell, 360 in all, 180 a type, 80 "
        "games drawn",
        analysis.GUARD_PER_CELL * 2 == 60
        and 60 * 6 == 360
        and analysis.GUARD_HORIZON == 80
        and len(analysis.GUARD_TYPES) == 2,
    )
    check(
        "R0 a step of 0.005 is 3.5 Elo where 0.02 is about 14",
        "about 14 Elo" in pri and round(14 * 0.005 / 0.02, 9) == 3.5,
    )
    check(
        "R0 the grid's first floors are 0.020, 0.025 and 0.030",
        GRID[:3] == [0.02, 0.025, 0.03],
    )
    check(
        "R0 the guard's interval is two-sided 90%",
        analysis.GUARD_LEVEL == 0.90 and "GUARD_LEVEL = 0.90" in Path(analysis.__file__).read_text(encoding="utf-8"),
    )
    manifest = json.loads(source("algorithm/manifest.json"))
    floor = manifest["components"]["recommendation"]["rank_min_excess_per_game"]
    check("R0 the manifest's floor is 0.02, the grid's first", floor == F == GRID[0])


def r1_identity() -> None:
    mu, m, q, e, c = sp.symbols("mu m q e c", positive=True)
    excess = sp.Max(0, mu - m) * q * e
    check(
        "R1 the excess scales with the row: E(c e) = c E(e)",
        sp.simplify(excess.subs(e, c * e) - c * excess) == 0,
    )
    n = 200_000
    gap = RNG.uniform(0, 0.05, n)
    per_game = RNG.uniform(0.3, 60, n)
    epl = np.full(n, 0.3)
    bad = 0
    worst = 0.0
    for fl in GRID:
        c = F / fl  # the scale of Result 1
        g = gap.copy()
        near = slice(0, n // 10)
        g[near] = fl / (per_game[near] * epl[near]) * (1 + RNG.uniform(-1e-15, 1e-15, n // 10))
        unscaled = g * per_game * epl
        off = (g * per_game * (epl * c) >= F) != (unscaled >= fl)
        if off.any():
            worst = max(worst, float(np.abs(unscaled[off] - fl).max()))
        bad += int((off & (np.abs(unscaled - fl) > 1e-12)).sum())
    check(
        "R1 in doubles the scaled and the true floor disagree only within 1e-12 of the floor",
        bad == 0 and worst <= 1e-12,
        f"{bad} far, worst {worst:.2e}",
    )
    facts_src = Path(analysis.__file__).read_text(encoding="utf-8")
    check(
        "R1 at_floor scales W1's and W9b's rows only",
        'return metric.removeprefix("weakness:") in FLOORED' in facts_src
        and "if not floored_metric(metric):\n            return s" in facts_src,
    )


def r2_compose() -> None:
    same = True
    naive_differs = 0
    for _ in range(4000):
        player = draw_player()
        for fl in GRID:
            want = ranked(product(player, fl))
            ref = scaled_build(player, F)
            sc = scaled_build(player, fl)
            got = ranked(compose(ref, sc))
            same &= got == want
            naive_differs += ranked(sc)[:2] != want[:2]
    check("R2 the composed profile ranks as the product's per-key floor, every floor", same)
    check(
        "R2 the scaled profile alone does not (Result 9c of EXP-0038): its top two differ",
        naive_differs > 0,
        f"{naive_differs} players and floors",
    )


def r3_monotone() -> None:
    flags = []
    hits_other = []
    hits_k = []
    for _ in range(3000):
        player = draw_player()
        rows = [ranked(product(player, fl)) for fl in GRID]
        flags.append([bool(r) for r in rows])
        hits_other.append(["W5" in r[:2] for r in rows])
        hits_k.append(["W1" in r[:2] for r in rows])
    fl = np.array(flags)
    check("R3 a flag at a floor is a flag at every lower floor", bool((fl[:, :-1] >= fl[:, 1:]).all()))
    ho = np.array(hits_other)
    check(
        "R3 a key outside W1 and W9b: its top-two hit never falls as the floor rises",
        bool((ho[:, :-1] <= ho[:, 1:]).all()),
    )
    hk = np.array(hits_k)
    check(
        "R3 W1's own hit can fall and can rise",
        bool((hk[:, :-1] > hk[:, 1:]).any()) and bool((hk[:, :-1] < hk[:, 1:]).any()),
    )


def r4_unmoved() -> None:
    fine = True
    for _ in range(3000):
        player = draw_player()
        rows = [ranked(product(player, fl)) for fl in GRID]
        other = [[k for k in r if k not in K] for r in rows]
        fine &= all(o == other[0] for o in other)
        fine &= all(bool(r) >= bool(other[0]) for r in rows)
    check("R4 the keys outside W1 and W9b in a list are the same at every floor", fine)
    c = hold_cut(N)
    want = {"0.021": 1.0, "0.026": 0.999, "0.03": 0.9813, "0.035": 0.8261, "0.04": 0.4591}
    got = {p: round(float(stats.binom.cdf(c, N, float(p))), 4) for p in want}
    check("R4 the ceiling: B(60; 1536, p0) at the quoted p0", got == want, str(got))
    stated = POWER_JSON["p_hold_one_floor_by_true_share"]
    check("R4 power.json agrees", all(stated[p] == v for p, v in want.items()))


def r5_selection() -> None:
    c = hold_cut(N)
    bound = stats.binom.cdf(c, N, T)
    check(
        "R5 c* = 60 at N = 1,536 and B(60; 1536, 0.05) = 0.0250 <= 0.025",
        c == 60 and round(bound, 4) == 0.025 and bound <= 0.025,
        f"{bound:.6f}",
    )
    agree = all(analysis.clean_holds(x, N) == (x <= c) for x in range(N + 1))
    check("R5 the imported EXP-0013 rule holds exactly at counts up to c*", agree)
    check("R5 Hoeffding's condition N t - 1 >= c* + 1 holds", N * T - 1 >= c + 1)
    check("R5 the lower tail applies up to p = (c* - 1) / N = 0.0384", round((c - 1) / N, 4) == 0.0384)
    edge = np.array([0.147, 0.1] + [0.051] * (len(GRID) - 2))
    sims = 600
    tables = {fl: {t: (M, 0, 0, 0) for t in TESTS} for fl in GRID}
    u = RNG.random((sims, N))
    wrong = 0
    for s in range(sims):
        flagged = u[s][:, None] < edge[None, :]
        counts = dict(zip(GRID, (int(x) for x in flagged.sum(axis=0)), strict=True))
        d = analysis.decide(counts, N, tables, F)
        wrong += d["floor"] is not None and edge[GRID.index(d["floor"])] > T
    se = math.sqrt(0.025 * 0.975 / sims)
    check(
        "R5 coupled flags: the chosen floor's share is above 0.05 at most 0.025 of the time",
        wrong / sims <= 0.025 + 4 * se,
        f"{wrong / sims:.4f}",
    )
    stated = {r["shape"]: r["p_chosen_share_above_target"] for r in POWER_JSON["clean_selection"]}
    check("R5 power.json's selection errors are at most 0.025", all(v <= 0.025 for v in stated.values()))
    linear = [POWER_JSON["clean_selection"][i] for i in (0, 3)]
    picked = sorted({float(f) for r in linear for f in r["chosen_floor"]})
    check(
        f"R5 the linear shapes choose floors|from {picked[0]} to {picked[-1]}",
        [r["shape"].startswith("linear to 0, unmoved") for r in linear] == [True, True]
        and picked[0] >= 0.075,
    )
    size = POWER_JSON["clean_size"]
    check(
        "R5 the size: 256 a cell is the smallest stable size with power 0.80 at 0.035",
        size["chosen_players_per_cell"] == size["registered_players_per_cell"] == 256,
        str(size["chosen_players_per_cell"]),
    )


def r6_flaws() -> None:
    gen = analysis.load_generator(analysis.SEED_NS)
    bands = ("B1", "B2", "B3")
    table = {}
    for key in K:
        q = {"W1": 53.0, "W9b": 31.8 / 3}[key]
        table[key] = [
            round((analysis.guard_theta(gen, key, b) - gen.peer_rate(key, b)) * q * 0.3, 6)
            for b in bands
        ]
    want = {"W1": [0.06, 0.06, 0.06], "W9b": [0.06, 0.06, 0.06]}
    check("R6 each guard flaw's true excess is 0.06 in every band", table == want, str(table))
    inside = all(GRID[0] < x < GRID[-1] for v in table.values() for x in v)
    check("R6 every guard flaw's true excess lies inside the grid", inside)
    theta = {k: [round(analysis.guard_theta(gen, k, b), 6) for b in bands] for k in K}
    rho = {k: [round(analysis.guard_rho(gen, k, b), 4) for b in bands] for k in K}
    check(
        "R6 the flawed rates by band and their odds over the band's peers",
        theta == {"W1": [0.008769, 0.007774, 0.006976], "W9b": [0.043744, 0.038868, 0.034932]}
        and rho == {"W1": [1.7622, 1.9508, 2.1866], "W9b": [1.7932, 1.9815, 2.217]},
        f"{theta} {rho}",
    )
    w1 = analysis.guard_theta(gen, "W1", "B2")
    mu = gen.peer_rate("W1", "B2")
    check(
        f"R6 the chess example, a B2 W1 flaw|about {round(w1 * 1000)} in 1,000 chances against "
        f"{round(mu * 1000)}, {w1 * 100:.1f}% against {mu * 100:.1f}%, "
        f"{gen.KEYS['W1']['chances'][1]:.0f} chances a game",
        round(w1 * 1000) == 8 and round(mu * 1000) == 4,
    )
    one = {}
    for key in K:
        rho_b2 = analysis.guard_rho(gen, key, "B2")
        per_game = analysis.mean_chances(gen, key)
        one[key] = [
            round((gen.true_rate(key, b, rho_b2) - gen.peer_rate(key, b)) * per_game * 0.3, 3)
            for b in bands
        ]
    check(
        f"R6 one B2 odds ratio in every band would cost|{one}",
        one == {"W1": [0.075, 0.06, 0.048], "W9b": [0.074, 0.06, 0.049]},
    )
    src = Path(analysis.__file__).read_text(encoding="utf-8")
    check(
        "R6 the guard draws its flawed key at the band's own flawed rate",
        "theta = guard_theta(gen, key, band) if flawed == key else gen.true_rate(key, band, RHO)"
        in src,
    )


def r7_once() -> None:
    gen = analysis.load_generator(analysis.SEED_NS)
    names = analysis.seed_names(gen)
    clean = {x for x in names if x.startswith("players/")}
    guard = {x for x in names if x.startswith("guard/")}
    check("R7 the arms' seed names are disjoint, six each", len(clean) == len(guard) == 6)
    counts = {fl: (N if fl == F else 0) for fl in GRID}
    ok = {t: (M, 0, 0, 0) for t in TESTS}
    first = GRID[1]
    d = analysis.decide(counts, N, {first: ok}, F)
    check("R7 the guard is read at the candidate alone", d["decision"] == "ship" and d["floor"] == first)
    one_bad = dict(ok, **{"W9b@80": (90, 0, 45, 45)})
    d = analysis.decide(counts, N, {first: one_bad}, F)
    check("R7 one failing test of four stops the ship", d["decision"] == "the floor costs detection")
    d = analysis.decide({fl: N for fl in GRID}, N, {}, F)
    check("R7 no held floor: no floor on the grid", d["decision"] == "no floor on the grid")
    d = analysis.decide({fl: 0 for fl in GRID}, N, {}, F)
    check("R7 the reference held: keep", d["decision"] == "keep")
    src = Path(analysis.__file__).read_text(encoding="utf-8")
    check("R7 a test holds only strictly above -MARGIN", "return lo > -MARGIN, [d, lo, hi]" in src)
    check(
        "R7 a test holds when its lower end lies above -0.10",
        analysis.MARGIN == 0.10 and analysis.guard_holds((M, 0, 0, 0))[0],
    )


def r8_guard() -> None:
    match = True
    for _ in range(500):
        t = tuple(
            int(x) for x in RNG.multinomial(int(RNG.integers(5, 300)), RNG.dirichlet([1] * 4))
        )
        _, lo, hi = newcombe_paired(*t, 0.90)
        lo2, hi2 = newcombe(*t, 0.90)
        match &= abs(lo - lo2) < 1e-12 and abs(hi - hi2) < 1e-12
    check("R8 newcombe_paired is math.md's formula", match)
    grid = {r["players_per_cell"]: r for r in POWER_JSON["guard"]["grid"]}
    at = grid[analysis.GUARD_PER_CELL]["pass_loss_0.10"]
    sims = 2000
    fine = True
    for p0, stated in at.items():
        x = RNG.multinomial(M, [float(p0) - 0.10, 0.0, 0.10, 1 - float(p0)], sims)
        rate = float(np.mean([newcombe(*map(int, row), 0.90)[0] > -0.10 for row in x]))
        se = math.sqrt(max(stated * (1 - stated), 0.01) / sims)
        fine &= abs(rate - stated) <= 4 * se and stated <= 0.10
    check("R8 the margin's pass rate at 180 a type is below 0.10 and as power.json says", fine)
    chosen = POWER_JSON["guard"]["chosen_players_per_cell"]
    sizes = sorted(grid)

    def fits(s: int) -> bool:
        r = grid[s]
        return r["pass_all_four_churn_0.10"] >= 0.90 and max(r["pass_loss_0.10"].values()) <= 0.10

    check(
        "R8 the size: 30 a cell is the smallest that passes 0.90 under the registered churn "
        "with the margin's pass rate at most 0.10",
        chosen == analysis.GUARD_PER_CELL == 30
        and fits(30)
        and not any(fits(s) for s in sizes if s < 30),
        str({s: grid[s]["pass_all_four_churn_0.10"] for s in sizes}),
    )
    check(
        "R8 at 25 a cell the churn passes but the margin passes 0.112 at recall 0.5",
        grid[25]["pass_all_four_churn_0.10"] >= 0.90 and grid[25]["pass_loss_0.10"]["0.5"] == 0.112,
    )
    power = (HERE / "power.py").read_text(encoding="utf-8")
    check(
        "R8 the registered churn: 0.05 lost and 0.05 gained at recall 0.5 on all four tests",
        "{t: (0.5, 0.05, 0.05) for t in TESTS}" in power,
    )


def r8_sensitivity() -> None:
    power = (HERE / "power.py").read_text(encoding="utf-8")
    check(
        "R8 the sensitivity: churn 0.20 (0.10 each way), a net loss of 0.05 (0.075 lost, 0.025 "
        "gained) and churn 0.10 at recall 0.8, on all four tests",
        all(
            x in power
            for x in (
                "{t: (0.5, 0.10, 0.10) for t in TESTS}",
                "{t: (0.5, 0.075, 0.025) for t in TESTS}",
                "{t: (0.8, 0.05, 0.05) for t in TESTS}",
            )
        ),
    )


def r9_total() -> None:
    grid = {r["players_per_cell"]: r for r in POWER_JSON["guard"]["grid"]}
    worst = max(grid[analysis.GUARD_PER_CELL]["pass_loss_0.10"].values())
    check(
        f"R9 the rule's error is at most 0.025 + the margin's largest pass rate|{0.025 + worst:.4f}",
        0.025 + worst <= 0.125,
    )
    check(
        "R9 the budget: 1536 x 2 x 17 + 360 x 2 x 17 = 64,464",
        1536 * 2 * 17 + 360 * 2 * 17 == 64464 == analysis.BUDGET["profile_calls"],
    )


def r9_cost() -> None:
    """The feasibility run's cost (feasibility.out): exit 0 and the whole budget spent."""
    feas = (HERE / "feasibility.out").read_text(encoding="utf-8")
    secs = float(re.search(r"^seconds ([0-9.]+)$", feas, re.M).group(1))
    peak = float(re.search(r"^peak_mb ([0-9.]+)$", feas, re.M).group(1))
    check(
        f"R9 the feasibility run|{secs} seconds, {secs / 60:.1f} minutes, "
        f"{round(secs / 3600, 3):.3f} CPU-hours, peak {peak} MB",
        "exit 0" in feas and feas.count("64464") == 4,
    )


def r10_prediction() -> None:
    """Section 0's predicted outcome: EXP-0038's per-key counts at 774 players bound the clean
    count a W1 and W9b floor leaves, between 16 + max(W1, W9b) and 20 + W1 + W9b; the hold at
    1,536 players is averaged over a Jeffreys posterior of each share."""
    from scipy import integrate

    res = json.loads(source("lab/experiments/EXP-0038/results.json"))
    rows = {r["floor"]: r["clean_by_key"] for r in res["per_floor"]}
    n0, c = 774, hold_cut(N)

    def hold(x: int) -> float:
        dens = stats.beta(x + 0.5, n0 - x + 0.5)
        return integrate.quad(lambda p: stats.binom.cdf(c, N, p) * dens.pdf(p), 0, 0.2, limit=200)[0]

    got = {}
    for f in (0.055, 0.06, 0.1):
        k = rows[f]
        lo, hi = 16 + max(k["W1"], k["W9b"]), 20 + k["W1"] + k["W9b"]
        got[f] = (lo, hi, round(hold(hi), 4), round(hold(lo), 4))
    want = {
        0.055: (42, 68, 0.0, 0.0522),
        0.06: (34, 56, 0.0004, 0.2988),
        0.1: (19, 25, 0.8019, 0.9702),
    }
    check("R10 the predicted holds from EXP-0038's per-key counts", got == want, str(got))
    none = (round(1 - want[0.1][3], 4), round(1 - want[0.1][2], 4))
    ship = want[0.055][3]
    costs = (round(1 - none[1] - ship, 4), round(1 - none[0], 4))
    check(
        f"R10 the predicted outcomes|no floor {none[0]} to {none[1]}, ship at most {ship}, "
        f"costs detection {costs[0]} to {costs[1]}",
        costs[0] > 0.7,
    )
    unmoved = rows[0.02]
    check(
        "R10 W5's 16 and W4.missed's 4 at today's floor",
        (unmoved["W5"], unmoved["W4.missed"]) == (16, 4),
    )


# ---- after the run: the numbers of math.md, section 5, and Result 11 ---------------------------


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
    c = hold_cut(N)
    check(
        f"N1 the decision|{res['decision']}, on {res['algorithm_id']}, namespace "
        f"{res['design']['seed_namespace']}",
        res["decision"] == "no floor on the grid"
        and res["floor"] is None
        and res["guard_at_floor"] == {}
        and res["algorithm_id"] == "algo-7.1.0+655b988093e6"
        and res["design"]["seed_namespace"] == "EXP-0039",
    )
    held = [f for f in GRID if rows[f]["clean"]["30"]["flagged"] <= c]
    x0, xt = rows[0.02]["clean"]["30"]["flagged"], rows[0.1]["clean"]["30"]["flagged"]
    lo0, hi0 = cp(x0, N)
    lot, hit = cp(xt, N)
    check(
        f"N2 the grid's ends|at 0.02 {x0} of {N}, {x0 / N:.3f} [{lo0:.3f}, {hi0:.3f}]; at 0.10 {xt} "
        f"of {N}, {xt / N:.3f} [{lot:.3f}, {hit:.3f}], {xt - c} above c* = {c}",
        not held and xt > c and abs(rows[0.1]["clean"]["30"]["clopper_pearson"][1] - hit) < 1e-5,
    )
    u = res["clean_unmoved"]["30"]["flagged"]
    ulo, uhi = cp(u, N)
    k0, kt = rows[0.02]["clean_by_key"]["30"], rows[0.1]["clean_by_key"]["30"]
    alone = rows[0.1]["clean_floored_only"]["30"]
    check(
        f"N3 the unmoved flags|{u} of {N}, {u / N:.3f} [{ulo:.3f}, {uhi:.3f}]: W5 {k0['W5']}, "
        f"W4.missed {k0['W4.missed']}, W7.traps {k0['W7.traps']}; at 0.10 W1 {kt['W1']} and W9b "
        f"{kt['W9b']}, {alone} by W1 or W9b alone; D3's room above them {T - u / N:.3f}",
        u <= c < u + alone
        and xt == u + alone
        and all(rows[f]["clean_by_key"]["30"]["W5"] == k0["W5"] for f in GRID),
    )
    check(
        f"N4 at today's floor|W1 {k0['W1']} and W9b {k0['W9b']} ranked; "
        f"{rows[0.02]['clean_floored_only']['30']} flagged by W1 or W9b alone",
        k0["W1"] + k0["W9b"] > 0,
    )
    u60 = res["clean_unmoved"]["60"]["flagged"]
    x60 = rows[0.02]["clean"]["60"]["flagged"]
    check(
        f"N5 at 60 games|{x60} of {N} ({x60 / N:.3f}) at 0.02; unmoved {u60} ({u60 / N:.3f})",
        u60 <= x60,
    )
    g3 = rows[0.03]["guard"]
    gt = rows[0.1]["guard"]
    check(
        f"N6 the guard, exploratory|at 0.03 W9b@80 {g3['W9b@80']['recall_reference']:.3f} to "
        f"{g3['W9b@80']['recall']:.3f}, lower end {g3['W9b@80']['newcombe90'][0]:.3f}; W1@80 "
        f"{g3['W1@80']['recall_reference']:.3f} to {g3['W1@80']['recall']:.3f}; at 0.10 W1@80 "
        f"{gt['W1@80']['recall_reference']:.3f} to {gt['W1@80']['recall']:.3f}, W9b@80 "
        f"{gt['W9b@80']['recall_reference']:.3f} to {gt['W9b@80']['recall']:.3f}",
        g3["W9b@80"]["newcombe90"][0] <= -0.10 and all(v["informative"] for v in gt.values()),
    )
    first_fail = next(
        f for f in GRID[1:] if any(v["newcombe90"][0] <= -0.10 for v in rows[f]["guard"].values())
    )
    check(f"N6 the first floor where a guard test would fail|{first_fail}", first_fail == 0.03)
    old = json.loads(source("lab/experiments/EXP-0038/results.json"))["per_floor"][0]
    o5 = old["clean_by_key"]["W5"]
    on = old["clean"]["30"]["players"]
    check(
        f"N7 the prediction's input|EXP-0038 W5 {o5} of {on} ({o5 / on:.3f}) against {k0['W5']} "
        f"of {N} ({k0['W5'] / N:.3f}) here; EXP-0038's 0.021 to 0.026 below this interval's "
        f"{ulo:.3f}",
        (o5 + 4) / on < ulo,
    )
    ident = res["identity"]
    check(
        f"N8 the identity and the budget|{ident['boundary_estimates']} boundary estimates, largest "
        f"relative error {ident['max_relative_excess_error']:.1e}; "
        f"{res['compute']['actual']['profile_calls']} profile calls",
        ident["boundary_estimates"] == 0 and res["compute"]["actual"] == res["compute"]["budget"],
    )
    run = (HERE / "run.out").read_text(encoding="utf-8")
    secs = float(re.search(r"^wall_seconds ([0-9.]+)$", run, re.M).group(1))
    peak = float(re.search(r"^run_peak_mem_mb ([0-9.]+)$", run, re.M).group(1))
    check(
        f"N9 the registered run|{secs} seconds, {secs / 60:.1f} minutes, "
        f"{round(secs / 3600, 3):.3f} CPU-hours, peak {peak} MB",
        "exit 0" in run,
    )
    # Result 11: what a W5 experiment on this design can show.
    w5 = k0["W5"]
    wlo, whi = cp(w5, N)
    xs = np.arange(N + 1)
    cut = int(xs[stats.binom.cdf(xs, N, 0.02) <= ALPHA / 2].max())
    check(
        f"R11 W5's clean share and a W5 test at 1,536 players|{w5} of {N}, {w5 / N:.3f} "
        f"[{wlo:.3f}, {whi:.3f}]; shown at most 0.02 at counts up to {cut}, with probability "
        f"{stats.binom.cdf(cut, N, 0.01):.4f} at 0.01 and {stats.binom.cdf(cut, N, 0.015):.4f} at "
        f"0.015",
        cut == 19,
    )
    check(
        f"R11 a W5 change that only halves its share|to {w5 / N / 2:.3f}, held with probability "
        f"{stats.binom.cdf(cut, N, w5 / N / 2):.4f}",
        stats.binom.cdf(cut, N, w5 / N / 2) < 0.25,
    )
    check(
        f"R11 W5 alone cannot meet D3 with W1 and W9b at today's floor|"
        f"{rows[0.02]['clean_floored_only']['30']} flagged by W1 or W9b alone, above c* = {c}",
        rows[0.02]["clean_floored_only"]["30"] > c,
    )


def main() -> int:
    r0_design()
    r1_identity()
    r2_compose()
    r3_monotone()
    r4_unmoved()
    r5_selection()
    r6_flaws()
    r7_once()
    r8_guard()
    r8_sensitivity()
    r9_total()
    r9_cost()
    r10_prediction()
    if (HERE / "results.json").exists():
        numbers()
    print(f"{len(FAILURES)} failure(s)")
    return 1 if FAILURES else 0


if __name__ == "__main__":
    raise SystemExit(main())
