"""EXP-0033: the maths, checked (ADR 0118; math.md in this folder).

Run from this folder in the lab image:

    python math_check.py

Each check prints one line, PASS or FAIL; the script exits 1 if any fails. The law of the rule is
implemented here a second time from math.md section 3, not imported, and compared with
analysis.py's. Before the results exist no check prints the decision's numbers (the trip rates
at the registered null, k* or the tolerance); with the decision, `numbers` will recompute them
from results.json.

1. Symbolic (sympy): Results 2 to 5 and the enumeration count of Result 6.
2. Exhaustive on the lattice, in IEEE doubles as the Rust computes them: Results 1 and 8.
3. Simulation (numpy, a seed from rematch_lab.experiments.seed): Result 3's law against draws of
   the model of section 2, both flip models, three splits.
4. Agreement: analysis.py's law, splits and rule equal this file's, fraction for fraction.

Standard library, numpy, sympy and rematch_lab only. About a minute of CPU.
"""

from __future__ import annotations

import json
import math
import sys
from fractions import Fraction
from pathlib import Path

import numpy as np
import sympy as sp

from rematch_lab.experiments import seed

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
sys.path.insert(0, str(HERE))
import analysis  # noqa: E402

P, R = 15, 4  # players, intervals a player
N = P * R
M = 48  # 0.8 * N
I0 = 48  # the registered baseline
B = Fraction(1, 10)
BAND = (0.65, 0.95)
LEAN: dict[str, str] = {}
FAILURES: list[str] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    print(f"{'PASS' if ok else 'FAIL'}  {name}{': ' + detail if detail else ''}")
    if not ok:
        FAILURES.append(name)


# ---- this file's own implementation, from math.md section 3 ------------------------------------


def own_rates(i0: int, b: Fraction, delta: Fraction) -> tuple[Fraction, Fraction]:
    """(loss, gain) of (M2), section 2."""
    c0 = Fraction(i0, N)
    if delta >= 0:
        return b, (delta + b * c0) / (1 - c0)
    return b + (-delta) / c0, b * c0 / (1 - c0)


def own_player(h: int, loss, gain, model: str) -> dict[int, Fraction]:
    out: dict[int, Fraction] = {}
    if model == "player":
        for lost in (0, 1):
            for gained in (0, 1):
                p = (loss if lost else 1 - loss) * (gain if gained else 1 - gain)
                n = (0 if lost else h) + ((R - h) if gained else 0)
                out[n] = out.get(n, 0) + p
        return out
    for kept in range(h + 1):
        for got in range(R - h + 1):
            p = (
                math.comb(h, kept)
                * (1 - loss) ** kept
                * loss ** (h - kept)
                * math.comb(R - h, got)
                * gain**got
                * (1 - gain) ** (R - h - got)
            )
            out[kept + got] = out.get(kept + got, 0) + p
    return out


def own_law(split, loss, gain, model):
    out = {0: Fraction(1)}
    for h in split:
        nxt: dict[int, Fraction] = {}
        for x, p in out.items():
            for y, q in own_player(h, loss, gain, model).items():
                nxt[x + y] = nxt.get(x + y, 0) + p * q
        out = nxt
    return out


def own_trips(now: int, was: int, k: int) -> bool:
    return abs(now - M) - abs(was - M) >= k + 1


def own_splits(i0: int) -> list[tuple[int, ...]]:
    out = []

    def rec(left, top, cur):
        if len(cur) == P:
            if left == 0:
                out.append(tuple(cur))
            return
        for x in range(min(top, left), -1, -1):
            rec(left - x, x, [*cur, x])

    rec(i0, R, [])
    return out


def rust_rule(now: int, was: int, k: int) -> bool:
    """(M1) in IEEE doubles, as `regressions` computes it."""
    tol = round((k + 0.5) / N, 3)
    return abs(now / N - 0.8) > abs(was / N - 0.8) + tol + 1e-9


# ---- the checks --------------------------------------------------------------------------------


def source() -> None:
    rs = (REPO / "backend/crates/bench/src/results.rs").read_text(encoding="utf-8")
    rule = "(is - 0.8).abs() > (was - 0.8).abs() + t.coverage + 1e-9"
    band = f"coverage_min: {BAND[0]}," in rs and f"coverage_max: {BAND[1]}," in rs
    inclusive = "(t.coverage_min..=t.coverage_max).contains(&c)" in rs
    check(
        "R1 the rule and the band are the bench crate's (results.rs)",
        rule in rs and band and inclusive,
    )
    base = json.loads((REPO / "bench/baseline.json").read_text(encoding="utf-8"))["metrics"]
    ok = (
        base["coverage_samples"] == N
        and round(base["coverage"] * N) == I0 == analysis.BASELINE_HITS
    )
    check(
        "R0 the registered baseline is bench/baseline.json's",
        ok and analysis.N == N and analysis.CENTRE == M,
    )


def lattice() -> None:
    bad = [
        (i, w, k)
        for k in range(N)
        for w in range(N + 1)
        for i in range(N + 1)
        if rust_rule(i, w, k) != own_trips(i, w, k)
    ]
    check(
        "R1 the float rule at round((k + 1/2)/n, 3) is the integer rule, every (I, i0, k)",
        not bad,
        f"{len(bad)} differ",
    )
    same = [i for i in range(N + 1) if (BAND[0] <= i / N <= BAND[1]) != (not own_trips(i, I0, 9))]
    check(
        "R8 at 48 of 60 the band [0.65, 0.95] passes exactly the runs the rule passes at k = 9",
        not same,
        f"{same}",
    )


def symbolic() -> None:
    b, d, h = sp.symbols("b delta h", positive=True)
    i0 = sp.Symbol("i0", positive=True)
    c0 = i0 / N
    for name, delta in (("+", d), ("-", -d)):
        if name == "+":
            loss, gain = b, (delta + b * c0) / (1 - c0)
        else:
            loss, gain = b + d / c0, b * c0 / (1 - c0)
        mean = i0 * (1 - loss) + (N - i0) * gain
        check(f"R2 E[I] = i0 + n*delta, delta {name}", sp.simplify(mean - (i0 + N * delta)) == 0)
    # own_rates against the same formulas, numerically at the registered null
    loss, gain = own_rates(I0, B, Fraction(0))
    check("R2 the null rates keep E[I] = i0", I0 * (1 - loss) + (N - I0) * gain == I0)
    t, ell, g = sp.symbols("t ell g")
    for split in ((4,) * 12 + (0,) * 3, (4,) * 10 + (2,) * 4 + (0,)):
        for model in ("player", "interval"):
            if model == "player":
                G = sp.prod(
                    [((1 - ell) * t**hj + ell) * ((1 - g) + g * t ** (R - hj)) for hj in split]
                )
            else:
                G = sp.prod(
                    [(ell + (1 - ell) * t) ** hj * ((1 - g) + g * t) ** (R - hj) for hj in split]
                )
            sub = {ell: sp.Rational(1, 10), g: sp.Rational(2, 5)}
            poly = sp.Poly(sp.expand(G.subs(sub)), t)
            law = own_law(split, Fraction(1, 10), Fraction(2, 5), model)
            ok = all(sp.Rational(law.get(x, 0)) == poly.coeff_monomial(t**x) for x in range(N + 1))
            label = "+".join(f"{split.count(v)}x{v}" for v in sorted(set(split), reverse=True))
            check(
                f"R3 the convolution is the generating function's expansion ({model}, {label})", ok
            )
    # Result 4: interval flips do not depend on the split.
    ref = own_law((4,) * 12 + (0,) * 3, B, Fraction(2, 5), "interval")
    same = all(own_law(s, B, Fraction(2, 5), "interval") == ref for s in own_splits(I0))
    G4 = (ell + (1 - ell) * t) ** I0 * ((1 - g) + g * t) ** (N - I0)
    poly = sp.Poly(sp.expand(G4.subs({ell: sp.Rational(1, 10), g: sp.Rational(2, 5)})), t)
    is_binom = all(sp.Rational(ref.get(x, 0)) == poly.coeff_monomial(t**x) for x in range(N + 1))
    check(
        "R4 under interval flips every split has the same law, Bin(i0, 1-l) + Bin(n-i0, g)",
        same and is_binom,
    )
    # Result 5: the variance under player flips.
    L, A = sp.symbols("L A")
    hj = sp.Symbol("h")
    x = hj * L + (R - hj) * A
    ex = lambda e: sp.expand(e).subs({L**2: L, A**2: A}).subs({L: 1 - ell, A: g})  # noqa: E731
    var = sp.simplify(ex(x**2) - ex(x) ** 2)
    want = hj**2 * ell * (1 - ell) + (R - hj) ** 2 * g * (1 - g)
    check(
        "R5 Var X_j = h^2 l(1-l) + (r-h)^2 g(1-g) under player flips", sp.simplify(var - want) == 0
    )
    l_, g_ = B, Fraction(2, 5)
    worst_var, worst_split = None, None
    ok = True
    for s in own_splits(I0):
        law = own_law(s, l_, g_, "player")
        mu = sum(x * p for x, p in law.items())
        v = sum(x * x * p for x, p in law.items()) - mu * mu
        f = l_ * (1 - l_) * sum(h * h for h in s) + g_ * (1 - g_) * sum((R - h) ** 2 for h in s)
        ok &= v == f
        if worst_var is None or v > worst_var:
            worst_var, worst_split = v, s
    packed = sum(1 for h in worst_split if h not in (0, R)) <= 1
    check(
        "R5 the formula holds for every split, and the widest split packs the covered intervals",
        ok and packed,
    )


def enumeration() -> None:
    q = sp.Symbol("q")
    gauss = sp.Poly(
        sp.expand(
            sp.cancel(
                sp.prod([1 - q ** (P + R - i) for i in range(R)])
                / sp.prod([1 - q ** (i + 1) for i in range(R)])
            )
        ),
        q,
    )
    ok = True
    for i0 in range(N + 1):
        got = analysis.mixes(i0)
        ok &= len(got) == len(set(got)) == gauss.coeff_monomial(q**i0) == len(own_splits(i0))
        ok &= all(len(s) == P and sum(s) == i0 and all(0 <= h <= R for h in s) for s in got)
    check(
        "R6 analysis.mixes lists every split once: the Gaussian binomial count, every i0", bool(ok)
    )


def simulation(sims: int = 200_000) -> None:
    rng = np.random.default_rng(seed("EXP-0033", "math_check/simulation"))
    loss, gain = own_rates(I0, B, Fraction(0))
    worst = 0.0
    for split in ((4,) * 12 + (0,) * 3, (4,) * 3 + (3,) * 12, (4,) * 10 + (2,) * 4 + (0,)):
        hv = np.array(split)
        for model in ("player", "interval"):
            if model == "player":
                kept = hv * (rng.random((sims, P)) >= float(loss))
                got = (R - hv) * (rng.random((sims, P)) < float(gain))
            else:
                kept = rng.binomial(hv, 1 - float(loss), size=(sims, P))
                got = rng.binomial(R - hv, float(gain), size=(sims, P))
            now = (kept + got).sum(1)
            law = own_law(split, loss, gain, model)
            mean_ok = abs(now.mean() - I0) < 4 * now.std() / math.sqrt(sims)
            for k in range(13):
                p = float(sum(v for x, v in law.items() if own_trips(x, I0, k)))
                hat = float(np.mean(np.abs(now - M) - abs(I0 - M) >= k + 1))
                se = math.sqrt(max(p * (1 - p), 1e-12) / sims)
                worst = max(worst, abs(hat - p) / se if se > 1e-6 else abs(hat - p) * 1e6)
            worst = worst if mean_ok else float("inf")
    check(
        "R3 the exact trip rates match draws of the model, both flips, three splits, k = 0 to 12",
        worst < 4,
        f"largest gap {worst:.2f} SE",
    )


def agreement() -> None:
    zero = Fraction(0)
    budget = analysis.Budget({"laws": 10_000})
    loss, gain = own_rates(I0, B, zero)
    ok = analysis.rates(I0, B, zero) == (loss, gain)
    for delta in (Fraction(-3, 20), Fraction(-1, 20), Fraction(1, 10)):
        ok &= analysis.rates(I0, B, delta) == own_rates(I0, B, delta)
    for model in ("player", "interval"):
        for s in own_splits(I0):
            ok &= analysis.law(s, loss, gain, model, budget) == own_law(s, loss, gain, model)
    ok &= all(
        analysis.trips(i, w, k) == own_trips(i, w, k)
        for k in range(N)
        for w in range(N + 1)
        for i in range(N + 1)
    )
    check("R9 analysis.py's rates, law and rule equal this file's, fraction for fraction", bool(ok))
    # Result 7: the worst rate over splits is non-increasing in k and reaches 0.
    worst = [Fraction(0)] * (N + 1)
    for s in own_splits(I0):
        law = own_law(s, loss, gain, "player")
        for k in range(N + 1):
            worst[k] = max(
                worst[k], sum((p for x, p in law.items() if own_trips(x, I0, k)), Fraction(0))
            )
    mono = all(worst[k + 1] <= worst[k] for k in range(N)) and worst[N] == 0
    res = analysis.over_mixes(I0, B, zero, "player", budget)
    check(
        "R7 the worst split's trip rate falls with k to 0, and analysis.over_mixes finds it",
        mono and res["worst"] == worst,
    )
    # The rule of section 9 on cases whose answer is known; and on this file's own worst rates.
    a = Fraction(1, 5)
    cases = [
        ([Fraction(1, 2), Fraction(3, 10), a, Fraction(0)], 2, "ship"),
        ([Fraction(1, 2)] * 9 + [Fraction(1, 10), Fraction(0)], 9, "drop"),
        ([Fraction(1, 2)] * 8 + [a, Fraction(0)], 8, "ship"),
    ]
    ok = all(
        analysis.decide(w)["k"] == k and analysis.decide(w)["outcome"] == o for w, k, o in cases
    )
    kstar = next(k for k, w in enumerate(worst) if w <= a)
    d = analysis.decide(worst)
    ok &= d["k"] == kstar and d["tolerance"] == round((kstar + 0.5) / N, 3)
    ok &= d["outcome"] == ("ship" if kstar < 9 else "drop")
    check(
        "R9 decide takes the smallest k at or under 0.20 and ships only below the band's 9",
        bool(ok),
    )
    again = analysis.over_mixes(I0, B, zero, "player", budget)
    check(
        "R9 two runs give the same fractions",
        again["worst"] == res["worst"] and again["best"] == res["best"],
    )


if __name__ == "__main__":
    source()
    lattice()
    symbolic()
    enumeration()
    simulation()
    agreement()
    for result, theorem in LEAN.items():
        print(f"lean: {result} is {theorem} (lab/lean/)")
    print(
        f"{'FAIL' if FAILURES else 'PASS'}: {len(FAILURES)} failed {', '.join(FAILURES)}".rstrip()
    )
    sys.exit(1 if FAILURES else 0)
