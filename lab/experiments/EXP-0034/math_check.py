"""EXP-0034: the maths, checked (ADR 0118; math.md in this folder).

Run from this folder in the lab image:

    python math_check.py

Each check prints one line, PASS or FAIL; the script exits 1 if any fails. The law of the rule is
implemented here a second time from math.md section 3, not imported, and compared with
analysis.py's. No check prints a false-alarm rate: before the run, nothing here shows the
decision quantity. With the decision, `numbers` will recompute what is quoted from results.json.

1. Source: the registered constants are bench/baseline.json's, bench::suite's and results.rs's.
2. Exhaustive, in IEEE doubles as the Rust computes them: Result 1, every part, every reachable
   state, every threshold.
3. Symbolic (sympy): Results 2, 3 and 4.
4. Enumeration: Result 5 against a brute force over the players.
5. Simulation (numpy, a seed from rematch_lab.experiments.seed): Result 4's law against draws of
   the model of section 2, both units, one split a part.
6. Agreement: analysis.py's splits, laws, thresholds and rule equal this file's, fraction for
   fraction (Result 8).

Standard library, numpy, sympy and rematch_lab only. Seconds of CPU.
"""

from __future__ import annotations

import itertools
import json
import math
import re
import sys
from fractions import Fraction
from pathlib import Path

import numpy as np
import sympy as sp

from rematch_lab.experiments import seed

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
sys.path.insert(0, str(HERE))
import analysis

FLAWS, PER_FLAW = 5, 3
FLAWED = FLAWS * PER_FLAW
B = Fraction(1, 10)
# (states' values or None, baseline counts, clean control a unit, installed tolerance, JSON key)
PARTS = {
    "plan_hit_rate": ((9, 6), False, "0.2"),
    "top1_precision": ((9, 5, 1), False, "0.2"),
    "top2_agreement": ((14, 1, 1), True, "0.25"),
}
JACCARD = (Fraction(1), Fraction(1, 2), Fraction(1, 3))
LEAN: dict[str, str] = {}
FAILURES: list[str] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    print(f"{'PASS' if ok else 'FAIL'}  {name}{': ' + detail if detail else ''}")
    if not ok:
        FAILURES.append(name)


# ---- this file's own implementation, from math.md section 3 ------------------------------------


def own_value(part: str, x: tuple[int, ...]) -> Fraction | None:
    if part == "plan_hit_rate":
        return Fraction(x[0], FLAWED)
    if part == "top1_precision":
        return Fraction(x[0], x[0] + x[1]) if x[0] + x[1] else None
    return sum(v * n for v, n in zip(JACCARD, x)) / sum(x)


def own_sizes(part: str, unit: str) -> list[int]:
    sizes = [1] * FLAWED if unit == "player" else [PER_FLAW] * FLAWS
    return sizes + [1] if PARTS[part][1] else sizes


def own_rho(counts: tuple[int, ...], b: Fraction) -> Fraction:
    best = Fraction(counts[0], sum(counts))
    return b / (1 - best)


def own_unit(comp: tuple[int, ...], rho: Fraction, pi: list[Fraction]) -> dict:
    out = {comp: 1 - rho}
    for s, p in enumerate(pi):
        x = tuple(sum(comp) if j == s else 0 for j in range(len(comp)))
        out[x] = out.get(x, 0) + rho * p
    return out


def own_law(split, rho, pi) -> dict:
    out = {tuple(0 for _ in pi): Fraction(1)}
    for comp in split:
        nxt: dict = {}
        for x, p in out.items():
            for y, q in own_unit(comp, rho, pi).items():
                z = tuple(a + c for a, c in zip(x, y))
                nxt[z] = nxt.get(z, 0) + p * q
        out = nxt
    return out


def own_vectors(n: int, k: int) -> list[tuple[int, ...]]:
    return [c for c in itertools.product(range(n + 1), repeat=k) if sum(c) == n]


def own_thresholds(part: str) -> list[Fraction]:
    counts = PARTS[part][0]
    was = own_value(part, counts)
    vals = {own_value(part, x) for x in own_vectors(sum(counts), len(counts))}
    return sorted({was - v for v in vals if v is not None and v < was})


def own_tolerance(part: str, t: Fraction) -> float:
    ts = own_thresholds(part)
    i = ts.index(t)
    lower = ts[i - 1] if i else Fraction(0)
    return round(float((lower + t) / 2), 3)


def own_splits(part: str, unit: str) -> set:
    """Brute force: every assignment of states to the players, read as unit compositions, with
    units of one size sorted (they are interchangeable)."""
    counts = PARTS[part][0]
    sizes = own_sizes(part, unit)
    n = sum(counts)

    def arrangements(left: tuple[int, ...], length: int):
        """Every distinct sequence of states with these counts."""
        if length == 0:
            yield ()
            return
        for s, c in enumerate(left):
            if c:
                rest = tuple(x - (j == s) for j, x in enumerate(left))
                for tail in arrangements(rest, length - 1):
                    yield (s, *tail)

    out = set()
    for perm in arrangements(tuple(counts), n):
        comps, at = [], 0
        for size in sizes:
            chunk = perm[at : at + size]
            at += size
            comps.append(tuple(chunk.count(s) for s in range(len(counts))))
        # Units of one size have the same law given their composition, the clean control's
        # included, so each run of equal sizes is one class.
        canon: list = []
        for _, run in itertools.groupby(zip(sizes, comps), key=lambda sc: sc[0]):
            canon.extend(sorted((c for _, c in run), reverse=True))
        out.add(tuple(canon))
    return out


def baseline_json() -> dict:
    return json.loads((REPO / "bench/baseline.json").read_text(encoding="utf-8"))


def float_value(part: str, x: tuple[int, ...], reverse: bool) -> float | None:
    """The metric in IEEE doubles, the way `score` computes it."""
    if part == "plan_hit_rate":
        return x[0] / FLAWED
    if part == "top1_precision":
        return x[0] / (x[0] + x[1]) if x[0] + x[1] else None
    vals = [1 / 1] * x[0] + [1 / 2] * x[1] + [1 / 3] * x[2]
    if reverse:
        vals.reverse()
    total = 0.0
    for v in vals:
        total += v
    return total / len(vals)


def rust_fell(was: float, now: float | None, tol: float) -> bool:
    return now is not None and now < was - tol - 1e-9


# ---- the checks --------------------------------------------------------------------------------


def source() -> None:
    rs = (REPO / "backend/crates/bench/src/results.rs").read_text(encoding="utf-8")
    suite = (REPO / "backend/crates/bench/src/suite.rs").read_text(encoding="utf-8")
    rule = "if is < was - tol - 1e-9 {" in rs
    ratio = "right_top1 as f64 / with_top1 as f64" in rs
    clean_not_right = "flawed.iter().filter(|c| c.target_rank == Some(1)).count()" in rs
    check(
        "R1 the rule and the metrics are the bench crate's (results.rs)",
        rule and ratio and clean_not_right and "top2_agreement: mean(&agreement)," in rs,
    )
    per_flaw = re.search(r"SMOKE_PER_FLAW: usize = (\d+);", suite)
    check(
        "R0 the suite is 5 flaws of 3 players and one clean control (suite.rs)",
        per_flaw is not None
        and int(per_flaw.group(1)) == PER_FLAW
        and "5 * SMOKE_PER_FLAW + 1" in suite
        and analysis.FLAWS == FLAWS
        and analysis.PER_FLAW == PER_FLAW,
    )
    base = baseline_json()
    m, tol = base["metrics"], base["tolerance"]
    a = round(m["recall_at_1"] * FLAWED)
    ranked = round(a / m["top1_precision"])
    ok_prec = (
        m["clean_top1_false_alarms"] == 0
        and m["clean_players"] == 1
        and a / ranked == m["top1_precision"]
        and (a, ranked - a, FLAWED - ranked) == PARTS["top1_precision"][0]
    )
    ok_plan = (
        round(m["plan_hit_rate"] * FLAWED),
        FLAWED - round(m["plan_hit_rate"] * FLAWED),
    ) == (PARTS["plan_hit_rate"][0])
    # Every multiset of 16 Jaccard values of two sets of at most two keys with the baseline mean.
    support = (Fraction(1), Fraction(1, 2), Fraction(1, 3), Fraction(0))
    players = FLAWED + 1
    fits = [
        c
        for c in own_vectors(players, 4)
        if abs(float(sum(v * n for v, n in zip(support, c)) / players) - m["top2_agreement"])
        < 1e-12
    ]
    ok_agree = fits == [(*PARTS["top2_agreement"][0], 0)]
    ok_tol = all(float(PARTS[p][2]) == tol[p] for p in PARTS) and all(
        analysis.PARTS[p]["counts"] == PARTS[p][0]
        and analysis.PARTS[p]["installed"] == PARTS[p][2]
        and analysis.PARTS[p]["clean_unit"] == PARTS[p][1]
        for p in PARTS
    )
    check(
        "R0 the registered states and tolerances are bench/baseline.json's",
        ok_prec and ok_plan and ok_agree and ok_tol,
        f"precision {ok_prec}, plan {ok_plan}, agreement {fits}, tolerances {ok_tol}",
    )


def lattice() -> None:
    base = baseline_json()["metrics"]
    bad, gaps = [], []
    for part, (counts, _, installed) in PARTS.items():
        was_f = base[part]
        was = own_value(part, counts)
        ts = own_thresholds(part)
        gaps.append(min(b - a for a, b in zip([Fraction(0), *ts], ts)))
        states = own_vectors(sum(counts), len(counts))
        for tol, rule in [(own_tolerance(part, t), t) for t in ts] + [(float(installed), None)]:
            for x in states:
                v = own_value(part, x)
                exact = (
                    (v is not None and was - v >= rule)
                    if rule is not None
                    else (v is not None and v < was - Fraction(installed) - Fraction(1, 10**9))
                )
                for rev in (False, True):
                    if rust_fell(was_f, float_value(part, x, rev), tol) != exact:
                        bad.append((part, x, tol))
    check(
        "R1 the float rule at each threshold's tolerance fails exactly the falls at or above it",
        not bad,
        f"{len(bad)} differ; smallest gap between thresholds {float(min(gaps)):.4f}",
    )
    same = all(analysis.thresholds(p) == own_thresholds(p) for p in PARTS) and all(
        analysis.tolerance_at(p, t) == own_tolerance(p, t) for p in PARTS for t in own_thresholds(p)
    )
    check("R1 analysis.py's thresholds and tolerances are this file's", same)
    inst = []
    for part, (counts, _, installed) in PARTS.items():
        was = own_value(part, counts)
        tol = Fraction(installed) + Fraction(1, 10**9)
        inst.append(
            analysis.installed_threshold(part) == min(t for t in own_thresholds(part) if t > tol)
        )
    check(
        "R7 the installed tolerance fails exactly the falls above it",
        all(inst)
        and analysis.installed_threshold("plan_hit_rate") == Fraction(4, 15)
        and analysis.installed_threshold("top1_precision") == Fraction(3, 14)
        and analysis.installed_threshold("top2_agreement") == Fraction(25, 96),
    )


def symbolic() -> None:
    rho, b, c = sp.symbols("rho b c", positive=True)
    # Result 2: a unit of size s, composition n_s, fresh pi_s: E[count_s] = (1-rho) n_s + rho s pi_s;
    # summed over units with sum n_s = N pi_s and sum s = N, this is N pi_s.
    n_s, s, pi, total = sp.symbols("n_s s pi N", positive=True)
    one = (1 - rho) * n_s + rho * s * pi
    summed = (1 - rho) * total * pi + rho * total * pi
    check(
        "R2 the redraw keeps every state's expected count",
        sp.simplify(summed - total * pi) == 0 and sp.expand(one.subs({rho: 0}) - n_s) == 0,
    )
    leave = (b / (1 - c)) * (1 - c)
    each = all(
        own_rho(counts, B) * (1 - Fraction(counts[0], sum(counts))) == B
        and own_rho(counts, B) == analysis.redraw(counts, B)
        for counts, _, _ in PARTS.values()
    )
    check(
        "R2 a unit in the best state leaves it with probability b",
        sp.simplify(leave - b) == 0 and each,
    )
    # Result 3: a binary player is EXP-0001's (M5): lose b, gain b c / (1 - c).
    r = b / (1 - c)
    gain = r * c
    check(
        "R3 at the player unit the binary redraw is EXP-0001's (M5)",
        sp.simplify(gain - b * c / (1 - c)) == 0,
    )
    # A flaw of size S with h hits: EXP-0033's flips against the common redraw.
    h, S = sp.symbols("h S", nonnegative=True)
    g = b * c / (1 - c)
    flips = b * (1 - g) * h**2 + g * (1 - b) * (S - h) ** 2 + b * g * (S - 2 * h) ** 2
    common = g * (S - h) ** 2 + b * h**2
    check(
        "R3 the common redraw's second moment exceeds EXP-0033's flaw flips by 2bg h(S - h)",
        sp.simplify(common - flips - 2 * b * g * h * (S - h)) == 0,
    )
    # Result 4: the law is the generating function's expansion, plan_hit_rate, flaw split.
    t = sp.Symbol("t")
    counts = PARTS["plan_hit_rate"][0]
    rr = own_rho(counts, B)
    pi = [Fraction(x, sum(counts)) for x in counts]
    split = ((3, 0), (3, 0), (2, 1), (1, 2), (0, 3))
    G = sp.prod(
        [
            (1 - sp.Rational(rr)) * t ** comp[0]
            + sp.Rational(rr) * (sp.Rational(pi[0]) * t**3 + sp.Rational(pi[1]))
            for comp in split
        ]
    )
    poly = sp.Poly(sp.expand(G), t)
    law = own_law(split, rr, pi)
    ok = all(
        sp.Rational(sum((p for x, p in law.items() if x[0] == k), Fraction(0)))
        == poly.coeff_monomial(t**k)
        for k in range(FLAWED + 1)
    )
    check(
        "R4 the convolution is the generating function's expansion (plan, a flaw split)",
        ok,
    )


def enumeration() -> None:
    ok, total = True, {}
    for part in PARTS:
        total[part] = 0
        for unit in ("player", "flaw"):
            mine = own_splits(part, unit)
            theirs = analysis.splits(tuple(own_sizes(part, unit)), PARTS[part][0])
            ok &= len(theirs) == len(set(theirs)) and set(theirs) == mine
            total[part] += len(mine)
    check(
        "R5 analysis.splits lists every split once, every part, both units",
        ok,
        "splits over both units: plan {plan_hit_rate}, precision {top1_precision}, "
        "agreement {top2_agreement}".format(**total),
    )
    # The budget: one law per split, part and feasible churn (0.10, 0.05, 0.20; 0.20 has no
    # null for top2_agreement).
    laws = sum(
        total[p]
        * sum(analysis.redraw(PARTS[p][0], b) is not None for b in (B, *analysis.SENSITIVITY_CHURN))
        for p in PARTS
    )
    laws += total["top2_agreement"]  # the overlap-0 variant: the same splits, churn 0.10 only
    check(
        "R5 the compute budget is one law per split, part and feasible churn",
        laws == analysis.BUDGET["laws"],
        f"{laws} laws",
    )


def simulation(reps: int = 40_000) -> None:
    rng = np.random.default_rng(seed("EXP-0034", "math_check/simulation"))
    worst_gap = 0.0
    for part, (counts, _, _) in PARTS.items():
        r = float(own_rho(counts, B))
        pi = np.array(counts) / sum(counts)
        for unit in ("player", "flaw"):
            split = min(own_splits(part, unit))
            law = own_law(split, own_rho(counts, B), [Fraction(x, sum(counts)) for x in counts])
            redrawn = rng.random((reps, len(split))) < r
            fresh = rng.choice(len(counts), size=(reps, len(split)), p=pi)
            sizes = np.array([sum(cp) for cp in split])
            comps = np.array(split)
            out = np.where(redrawn[..., None], 0, comps[None, :, :])
            for k in range(len(counts)):
                out[..., k] += np.where(redrawn & (fresh == k), sizes[None, :], 0)
            totals = out.sum(axis=1)
            keys, freq = np.unique(totals, axis=0, return_counts=True)
            draws = {tuple(int(v) for v in kk): f / reps for kk, f in zip(keys, freq)}
            for x in set(law) | set(draws):
                p = float(law.get(x, 0))
                se = math.sqrt(max(p * (1 - p), 1 / reps) / reps)
                worst_gap = max(worst_gap, abs(draws.get(x, 0.0) - p) / se)
    check(
        "R4 the exact law matches a seeded simulation of the model, every part, both units",
        worst_gap < 4.5,
        f"largest gap {worst_gap:.2f} SE",
    )


def agreement() -> None:
    ok = True
    for part, (counts, _, _) in PARTS.items():
        rho = own_rho(counts, B)
        ok &= analysis.redraw(counts, B) == rho
        pi = [Fraction(x, sum(counts)) for x in counts]
        for unit in ("player", "flaw"):
            for split in sorted(own_splits(part, unit)):
                budget = analysis.Budget({"laws": 10**6})
                if analysis.law(split, rho, tuple(pi), budget) != own_law(split, rho, pi):
                    ok = False
    check("R8 analysis.py's rates and laws equal this file's, fraction for fraction", ok)
    infeasible = analysis.redraw(PARTS["top2_agreement"][0], Fraction(1, 5)) is None
    check("R2 churn 0.20 is infeasible for top2_agreement (rho > 1)", infeasible)


def zero() -> None:
    """Result 9: the overlap-0 variant keeps the baseline mean, and its law is this file's."""
    spec = analysis.PARTS["top2_agreement_zero"]
    fresh = [Fraction(1) - Fraction(1, 16) - 2 * Fraction(1, 112), Fraction(1, 112)]
    fresh += [Fraction(1, 112), Fraction(1, 16)]
    values = (*JACCARD, Fraction(0))
    counts = (14, 1, 1, 0)
    mean = sum(v * p for v, p in zip(values, fresh))
    base = sum(v * n for v, n in zip(values, counts)) / sum(counts)
    rho = own_rho(PARTS["top2_agreement"][0], B)
    # E[mean after] = (1 - rho) * base + rho * mean, which is base exactly when mean is.
    ok = (
        tuple(fresh) == spec["fresh"]
        and sum(fresh) == 1
        and mean == base == Fraction(89, 96)
        and spec["rho"] == rho
        and spec["counts"] == counts
    )
    splits = {
        tuple((*c, 0) for c in s)
        for unit in ("player", "flaw")
        for s in own_splits("top2_agreement", unit)
    }
    same = all(
        analysis.law(s, rho, tuple(fresh), analysis.Budget({"laws": 10**6}))
        == own_law(s, rho, fresh)
        for s in splits
    )
    check(
        "R9 the overlap-0 variant keeps the expected mean, and its law is this file's",
        ok and same,
    )


def main() -> int:
    source()
    lattice()
    symbolic()
    enumeration()
    simulation()
    agreement()
    zero()
    print(f"\n{len(FAILURES)} failed" if FAILURES else "\nall passed")
    return 1 if FAILURES else 0


if __name__ == "__main__":
    raise SystemExit(main())
