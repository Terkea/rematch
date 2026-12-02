"""EXP-0013's math_check (math.md, ADR 0118): every result of math.md, sections 1 to 4.

The interval and the rule are computed here a second time from the binomial law (math.md,
Result 2), not from `analysis.py`'s Beta quantiles, and the two are compared at every count. The
sample size is recomputed from the binomial law for every N on power.py's grid and compared with
the committed power.json. Hoeffding's inequalities (Result 4) are checked on exact
Poisson-binomial laws of random chances, and the rule is simulated on six unequal cells from
`seed("EXP-0013", "math_check/simulation")`. No check prints a share of flagged players: nothing
here runs the algorithm.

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
from scipy import optimize, stats

from rematch_lab.experiments import seed

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
sys.path.insert(0, str(HERE))
import analysis  # noqa: E402

EXP = "EXP-0013"
CELLS = 6
N = analysis.PLAYERS_PER_CELL * CELLS
T = analysis.TARGET
ALPHA = 1 - analysis.LEVEL
ALPHA2 = 1 - analysis.SECONDARY_LEVEL
DELTA = 0.025
POWER = 0.80
FAILURES: list[str] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    print(f"{'PASS' if ok else 'FAIL'}  {name}{': ' + detail if detail else ''}")
    if not ok:
        FAILURES.append(name)


# ---- the rule from the binomial law (math.md, Result 2) ----------------------------------------


def upper(x: int, n: int, a: float) -> float:
    """U(x): the p at which B(x; n, p) = a/2."""
    if x == n:
        return 1.0
    return optimize.brentq(lambda p: stats.binom.cdf(x, n, p) - a / 2, 1e-15, 1 - 1e-15, xtol=1e-14)


def lower(x: int, n: int, a: float) -> float:
    """L(x): the p at which P_p(X >= x) = a/2."""
    if x == 0:
        return 0.0
    return optimize.brentq(
        lambda p: stats.binom.sf(x - 1, n, p) - a / 2, 1e-15, 1 - 1e-15, xtol=1e-14
    )


def cut_points(n: int, a: float, t: float = T) -> tuple[int, int]:
    """c* and r* from the binomial law at t."""
    xs = np.arange(n + 1)
    cdf = stats.binom.cdf(xs, n, t)
    sf = stats.binom.sf(xs - 1, n, t)  # P(X >= x)
    holds = xs[cdf <= a / 2]
    raises = xs[sf < a / 2]
    return int(holds.max()), int(raises.min())


def poisson_binomial(ps: np.ndarray) -> np.ndarray:
    law = np.array([1.0])
    for p in ps:
        law = np.convolve(law, [1 - p, p])
    return law


# ---- the checks --------------------------------------------------------------------------------


def r0_design() -> None:
    """The registered constants, against the pre-registration's figures and the Rust source."""
    check("R0 774 players in 6 cells of 129", N == 774 and analysis.PLAYERS_PER_CELL == 129)
    check(
        "R0 the budget is one profile and one ranking a player and checkpoint, 2,322 of each",
        analysis.BUDGET == {"profile_calls": N * 3, "rank_calls": N * 3} and N * 3 == 2322,
    )
    check("R0 the checkpoints are 30, 60 and 120", tuple(analysis.CHECKPOINTS) == (30, 60, 120))
    check(
        "R0 the target is 0.05, the decision level 95% and the secondaries' 97.5%",
        (T, analysis.LEVEL, analysis.SECONDARY_LEVEL) == (0.05, 0.95, 0.975),
    )
    pri = (REPO / "backend/crates/profile-core/src/stats/priority.rs").read_text(encoding="utf-8")
    check("R0 MIN_GAMES is 30 in priority.rs", "pub const MIN_GAMES: u32 = 30;" in pri)
    con = (REPO / "backend/crates/profile-core/src/constants.rs").read_text(encoding="utf-8")
    body = con[con.index("pub fn min_evidence") :]
    body = body[: body.index("\n}\n")]
    want = ["W1 | W2 | W11 => 1000.0", "W5 | W6 => 15.0", "W10 => 1500.0", "other => n0(other)"]
    n0 = con[con.index("pub fn n0") :]
    n0 = n0[: n0.index("\n}\n")]
    ok = all(w in body for w in want) and all(
        re.search(rf"\b{k}\b[^=]*=> 40\.0", n0) for k in ("W4Missed", "W7Traps", "W9b")
    )
    check("R0 min_evidence is 1,000 for W1, 15 for W5 and n0 = 40 for W4.missed, W7.traps, W9b", ok)


def r1_symbolic() -> None:
    ps = sp.symbols("p1:4", nonnegative=True)
    n = len(ps)
    pbar = sum(ps) / n
    lhs = n * pbar * (1 - pbar) - sum(p * (1 - p) for p in ps)
    rhs = sum((p - pbar) ** 2 for p in ps)
    check("R1 the variance gap is the sum of squared deviations", sp.simplify(lhs - rhs) == 0)


def r2_rule() -> None:
    # The beta-binomial identity on a grid.
    worst = 0.0
    for n in (10, 77, N):
        for x in range(0, n, max(1, n // 40)):
            for p in (0.001, 0.02, 0.05, 0.3, 0.9):
                worst = max(
                    worst, abs(stats.binom.cdf(x, n, p) - (1 - stats.beta.cdf(p, x + 1, n - x)))
                )
    check("R2 B(x; n, p) = 1 - I_p(x + 1, n - x)", worst < 1e-10, f"largest gap {worst:.1e}")
    # The interval inverts the two binomial tests, at every count of N.
    gap = 0.0
    for x in range(N + 1):
        lo, hi = analysis.clopper_pearson(x, N, analysis.LEVEL)
        gap = max(gap, abs(lo - lower(x, N, ALPHA)), abs(hi - upper(x, N, ALPHA)))
    check(
        "R2 analysis.py's bounds invert the binomial tests at every count", gap < 1e-9, f"{gap:.1e}"
    )
    c, r = cut_points(N, ALPHA)
    check("R2 c* = 26 and r* = 52 at N = 774", (c, r) == (26, 52), f"{c}, {r}")
    seen = [analysis.decide(x, N)["decision"] for x in range(N + 1)]
    want = ["hold" if x <= c else "raise" if x >= r else "need more data" for x in range(N + 1)]
    check(
        "R2 decide holds exactly at x <= c* and raises exactly at x >= r*", seen == want and c < r
    )


def r3_error() -> None:
    c, r = cut_points(N, ALPHA)
    hold_t = stats.binom.cdf(c, N, T)
    raise_t = stats.binom.sf(r - 1, N, T)
    check(
        "R3 the boundary errors are 0.0178 and 0.0208",
        round(hold_t, 4) == 0.0178 and round(raise_t, 4) == 0.0208,
        f"{hold_t:.4f}, {raise_t:.4f}",
    )
    grid = np.linspace(0, 0.2, 2001)
    hold = stats.binom.cdf(c, N, grid)
    rais = stats.binom.sf(r - 1, N, grid)
    ok = bool(np.all(hold[grid >= T] <= ALPHA / 2) and np.all(rais[grid <= T] < ALPHA / 2))
    check("R3 hold at p >= t and raise at p <= t each at most 0.025", ok)


def r4_hoeffding() -> None:
    rng = np.random.default_rng(seed(EXP, "math_check/simulation"))
    bad = 0
    for _ in range(40):
        n = int(rng.integers(20, 200))
        ps = rng.beta(0.5, 6, n)
        law = poisson_binomial(ps)
        pbar = float(ps.mean())
        binom = stats.binom.pmf(np.arange(n + 1), n, pbar)
        for b in range(0, int(math.floor(n * pbar - 1)) + 1):
            bad += law[b:].sum() < binom[b:].sum() - 1e-12
        for c in range(int(math.ceil(n * pbar + 1)), n + 1):
            bad += law[: c + 1].sum() < binom[: c + 1].sum() - 1e-12
    check(
        "R4 Hoeffding's two inequalities on 40 random Poisson-binomial laws",
        bad == 0,
        f"{bad} violations",
    )
    c, r = cut_points(N, ALPHA)
    conds = [
        c + 1 <= N * T - 1,
        r - 1 >= N * T + 1,
        N * (T - DELTA) + 1 <= c,
        N * (T + DELTA) - 1 >= r,
    ]
    check("R4 the four conditions hold at N = 774", all(conds), str(conds))
    # The rule on six unequal cells: the error no larger, the power no smaller than the binomial's.
    sims = 20_000
    ratios = np.array([0.5, 0.7, 0.9, 1.1, 1.3, 1.5])
    m = analysis.PLAYERS_PER_CELL
    ok = True
    detail = []
    for pbar, outcome, bound, side in (
        (T, "hold", stats.binom.cdf(c, N, T), "at most"),
        (T, "raise", stats.binom.sf(r - 1, N, T), "at most"),
        (T - DELTA, "hold", stats.binom.cdf(c, N, T - DELTA), "at least"),
        (T + DELTA, "raise", stats.binom.sf(r - 1, N, T + DELTA), "at least"),
    ):
        counts = rng.binomial(m, ratios * pbar, size=(sims, CELLS)).sum(axis=1)
        hit = np.mean(counts <= c) if outcome == "hold" else np.mean(counts >= r)
        se = math.sqrt(max(hit * (1 - hit), 1e-6) / sims)
        ok &= bool(hit <= bound + 4 * se) if side == "at most" else bool(hit >= bound - 4 * se)
        detail.append(f"{outcome}@{pbar:g} {hit:.4f} {side} {bound:.4f}")
    check("R4 simulation of six unequal cells against the binomial bounds", ok, "; ".join(detail))


def r5_size() -> None:
    power = json.loads((HERE / "power.json").read_text(encoding="utf-8"))
    grid = range(300, 2101, CELLS)
    rows = {}
    for n in grid:
        c, r = cut_points(n, ALPHA)
        rows[n] = (c, r)

    def found(delta: float) -> tuple[int | None, int | None]:
        ok = [
            min(
                stats.binom.cdf(rows[n][0], n, T - delta),
                stats.binom.sf(rows[n][1] - 1, n, T + delta),
            )
            >= POWER
            for n in grid
        ]
        ns = list(grid)
        first = next((n for n, o in zip(ns, ok, strict=True) if o), None)
        stable = None
        for n, o in zip(reversed(ns), reversed(ok), strict=True):
            if not o:
                break
            stable = n
        return first, stable

    c, r = rows[N]
    hold = stats.binom.cdf(c, N, T - DELTA)
    rais = stats.binom.sf(r - 1, N, T + DELTA)
    check(
        "R5 the power at 774 is 0.9446 to hold and 0.8133 to raise",
        round(hold, 4) == 0.9446 and round(rais, 4) == 0.8133 and min(hold, rais) >= POWER,
        f"{hold:.4f}, {rais:.4f}",
    )
    got = {d: found(d) for d in (0.02, 0.025, 0.03)}
    check(
        "R5 the smallest N is 744, stably 774; 1,158 for 0.02 and 552 for 0.03",
        got[0.025] == (744, 774) and got[0.02][1] == 1158 and got[0.03][1] == 552,
        str(got),
    )
    sens = {s["effect"]: s for s in power["sensitivity"]}
    reg = power["registered"]
    same = (
        reg["players"] == N
        and (reg["hold_at_most"], reg["raise_from"]) == (c, r)
        and all((sens[d]["smallest"], sens[d]["smallest_stable"]) == got[d] for d in got)
        and sens[DELTA]["at_registered"]
        == {"hold_power": round(hold, 4), "raise_power": round(rais, 4)}
    )
    check("R5 power.json agrees with the binomial law", same)


def r6_secondaries() -> None:
    c, r = cut_points(N, ALPHA2)
    each = max(stats.binom.cdf(c, N, T), stats.binom.sf(r - 1, N, T))
    check(
        "R6 each secondary errs at most 0.0125 a side, the two at most 0.025",
        each <= ALPHA2 / 2 and 2 * each <= 0.025,
        f"{each:.4f}",
    )


def r7_minimums() -> None:
    w4 = stats.poisson.sf(39, 30)
    w5 = stats.binom.sf(14, 30, 0.4)
    w1 = stats.poisson.cdf(999, 53 * 30)
    k = np.arange(31)
    w9 = float(np.sum(stats.binom.pmf(k, 30, 1 / 3) * stats.poisson.cdf(39, 31.8 * k)))
    check(
        "R7 at 30 games: W4.missed 0.0463, W5 0.1754, W1 and W9b short below 1e-4, W7.traps never",
        round(w4, 4) == 0.0463 and round(w5, 4) == 0.1754 and w1 < 1e-4 and w9 < 1e-4 and 30 < 40,
        f"{w4:.4f}, {w5:.4f}, {w1:.1e}, {w9:.1e}",
    )
    k = np.arange(61)
    at60 = [
        stats.poisson.sf(39, 60),
        stats.binom.sf(14, 60, 0.4),
        stats.poisson.sf(999, 53 * 60),
        1 - float(np.sum(stats.binom.pmf(k, 60, 1 / 3) * stats.poisson.cdf(39, 31.8 * k))),
        1.0 if 60 >= 40 else 0.0,
    ]
    check(
        "R7 at 60 games every key reaches its minimum with probability above 0.99",
        min(at60) > 0.99,
        f"{min(at60):.4f}",
    )
    gen = analysis.load_generator(1)
    keys = gen.KEYS
    same = (
        keys["W1"]["chances"] == ("poisson", 53.0)
        and keys["W4.missed"]["chances"] == ("poisson", 1.0)
        and keys["W7.traps"]["chances"] == ("one",)
        and keys["W9b"]["chances"] == ("zip", 1 / 3, 31.8)
        and keys["W5"]["chances"] == ("bernoulli", 0.4)
    )
    check("R7 the chances are EXP-0002's generator's", same)


def r8_two_looks() -> None:
    """Section 9 with its one follow-up: a second run of N on new seeds, the rule on the pooled
    2N, and a second need more data recorded as hold by default (D3 not shown exceeded)."""
    c1, r1 = cut_points(N, ALPHA)
    c2, r2 = cut_points(2 * N, ALPHA)

    def stages(p: float) -> tuple[float, float, float]:
        f1 = stats.binom.pmf(np.arange(N + 1), N, p)
        f2 = stats.binom.pmf(np.arange(N + 1), N, p)
        hold, rais = float(f1[: c1 + 1].sum()), float(f1[r1:].sum())
        pooled = np.convolve(f1[c1 + 1 : r1], f2)  # first count c1 + 1 .. r1 - 1, then the second
        offset = c1 + 1
        totals = np.arange(pooled.size) + offset
        hold += float(pooled[totals <= c2].sum())
        rais += float(pooled[totals >= r2].sum())
        return hold, rais, 1 - hold - rais

    h05, r05, _ = stages(T)
    _, _, d06 = stages(0.06)
    check(
        "R8 two looks: at 0.05 the procedure holds 0.033 and raises 0.034, and at 0.06 keeps the "
        "minimums by default",
        round(h05, 3) == 0.033 and round(r05, 3) == 0.034 and (c2, r2) == (60, 96),
        f"{h05:.4f}, {r05:.4f}, {d06:.4f}",
    )
    rows = {p: stages(p) for p in (0.055, 0.06, 0.065)}
    check(
        "R8 two looks: hold by default at 0.055, 0.06 and 0.065 is",
        [round(rows[p][2], 3) for p in rows] == [0.836, 0.573, 0.274],
        ", ".join(f"{rows[p][2]:.3f}" for p in rows),
    )


# ---- the numbers (math.md, section 5), from the committed results.json ----------------------


def numbers() -> None:
    path = HERE / "results.json"
    if not path.is_file():
        print("numbers: no results.json yet")
        return
    res = json.loads(path.read_text(encoding="utf-8"))
    p = res["primary"]
    x, n = p["flagged"], p["players"]
    lo, hi = lower(x, n, ALPHA), upper(x, n, ALPHA)
    want = "raise" if lo > T else "hold" if hi <= T else "need more data"
    check(
        "N1 the primary is",
        n == N
        and abs(p["share"] - x / n) < 1e-6
        and abs(p["clopper_pearson"][0] - lo) < 1e-6
        and abs(p["clopper_pearson"][1] - hi) < 1e-6
        and p["decision"] == want == "raise"
        and x >= cut_points(N, ALPHA)[1],
        f"{x} of {n}, {x / n:.3f} [{lo:.3f}, {hi:.3f}], {want}",
    )
    for row in res["confirmatory"]:
        xs = row["flagged"]
        a, b = lower(xs, n, ALPHA2), upper(xs, n, ALPHA2)
        ok = abs(row["clopper_pearson"][0] - a) < 1e-6 and abs(row["clopper_pearson"][1] - b) < 1e-6
        check(
            f"N2 at {row['games']} games the share is",
            ok,
            f"{xs} of {n}, {xs / n:.3f} [{a:.3f}, {b:.3f}]",
        )
    ever = res["exploratory"]["ever_flagged"]["flagged"]
    check(
        "N3 ever flagged over the three checkpoints",
        ever >= max(x, *(r["flagged"] for r in res["confirmatory"])),
        f"{ever} of {n}, {ever / n:.3f}",
    )
    at = {
        g: {k["key"]: k for k in res["exploratory"]["by_key"] if k["games"] == g} for g in (30, 60)
    }
    ranked30 = {k: v["ranked"]["flagged"] for k, v in at[30].items()}
    held = {k: v["credible_below_min_evidence"]["flagged"] for k, v in at[30].items()}
    flags = sum(ranked30.values())
    past = ranked30["W1"] + ranked30["W9b"]
    held_back = sum(held.values())
    by_count = res["exploratory"]["ranked_counts"]["30"]
    check(
        "N4 at 30 games, ranked weaknesses and the keys past their minimums",
        flags == sum(int(c) * v for c, v in by_count.items()) and held["W1"] == held["W9b"] == 0,
        f"{flags} ranked weaknesses on {x} players; W1 {ranked30['W1']}, W9b {ranked30['W9b']}, "
        f"together {past}; W5 {ranked30['W5']}, W4.missed {ranked30['W4.missed']}, "
        f"W7.traps {ranked30['W7.traps']}",
    )
    check(
        "N5 W1 and W9b alone flag",
        ranked30["W1"] / n > T and ranked30["W9b"] / n > T,
        f"{ranked30['W1'] / n:.3f} and {ranked30['W9b'] / n:.3f} of clean players at 30 games",
    )
    others = flags - past
    floor_only = (x - others) / n
    anycred = next(a for a in res["exploratory"]["any_credible"] if a["games"] == 30)["flagged"]
    check(
        "N6 Result 9: without the held-back keys' flags the share is at least",
        floor_only > T and ranked30["W9b"] / n > T,
        f"{floor_only:.3f} ({x - others} of {n}); the minimums held back {held_back} credible "
        f"estimates (W5 {held['W5']}, W4.missed {held['W4.missed']}, W7.traps "
        f"{held['W7.traps']}); any credible estimate {anycred / n:.3f}",
    )
    r60 = {k: v["ranked"]["flagged"] / n for k, v in at[60].items()}
    check(
        "N7 at 60 games each key alone flags from",
        min(r60.values()) > T,
        f"{min(r60.values()):.3f} to {max(r60.values()):.3f} (W7.traps {r60['W7.traps']:.3f}, "
        f"W1 {r60['W1']:.3f}, W9b {r60['W9b']:.3f}, W4.missed {r60['W4.missed']:.3f}, "
        f"W5 {r60['W5']:.3f})",
    )
    cells = [c["share"] for c in res["exploratory"]["by_cell"] if c["games"] == 30]
    check(
        "N8 the six cells at 30 games run from",
        min(cells) > T,
        f"{min(cells):.3f} to {max(cells):.3f}",
    )
    check(
        "N9 the target is exceeded about",
        3 <= x / n / T < 3.2,
        f"{x / n / T:.1f} times at 30 games",
    )


if __name__ == "__main__":
    r0_design()
    r1_symbolic()
    r2_rule()
    r3_error()
    r4_hoeffding()
    r5_size()
    r6_secondaries()
    r7_minimums()
    r8_two_looks()
    numbers()
    print(
        f"{'FAIL' if FAILURES else 'PASS'}: {len(FAILURES)} failed {', '.join(FAILURES)}".rstrip()
    )
    sys.exit(1 if FAILURES else 0)
