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
    # Before the decision bench/baseline.json holds the installed tolerances; after it, a part
    # that ships holds the tolerance results.json decided (section 9).
    results = HERE / "results.json"
    decided = json.loads(results.read_text(encoding="utf-8"))["parts"] if results.is_file() else {}

    def holds(p: str) -> bool:
        d = decided.get(p, {}).get("decision", {})
        return tol[p] == float(PARTS[p][2]) or (
            d.get("outcome") == "ship" and tol[p] == d.get("tolerance")
        )

    ok_tol = all(holds(p) for p in PARTS) and all(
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


ZERO_FRESH = [Fraction(103, 112), Fraction(1, 112), Fraction(1, 112), Fraction(1, 16)]


def own_trips(part: str, law: dict, ts: list[Fraction]) -> dict[Fraction, Fraction]:
    """P(the fall is at least t) for each threshold, from this file's own metric."""
    counts = PARTS[part][0]
    was = own_value(part, counts)
    out = dict.fromkeys(ts, Fraction(0))
    for x, p in law.items():
        v = own_value(part, x[: len(counts)]) if x[len(counts) :] == () else None
        if part == "top2_agreement" and len(x) == 4:
            v = sum(w * n for w, n in zip((*JACCARD, Fraction(0)), x)) / sum(x)
        if v is None or v >= was:
            continue
        for t in ts:
            if was - v >= t:
                out[t] += p
    return out


def own_worst(part: str, unit: str, b: Fraction, zero: bool = False):
    """(worst, best) over every split, at each threshold, by this file's own implementation."""
    counts = PARTS[part][0]
    ts = own_thresholds(part) if not zero else zero_thresholds()
    if zero:
        rho, fresh = own_rho(counts, B), ZERO_FRESH
        every = {tuple((*c, 0) for c in s) for s in own_splits(part, unit)}
    else:
        rho = own_rho(counts, b)
        if rho > 1:
            return None
        fresh = [Fraction(x, sum(counts)) for x in counts]
        every = own_splits(part, unit)
    worst = dict.fromkeys(ts, Fraction(0))
    best = dict.fromkeys(ts, Fraction(1))
    for s in every:
        r = own_trips(part, own_law(s, rho, fresh), ts)
        for t in ts:
            worst[t] = max(worst[t], r[t])
            best[t] = min(best[t], r[t])
    return worst, best


def zero_thresholds() -> list[Fraction]:
    vals = {sum(w * n for w, n in zip((*JACCARD, Fraction(0)), x)) / 16 for x in own_vectors(16, 4)}
    was = Fraction(89, 96)
    return sorted({was - v for v in vals if v < was})


def numbers() -> None:
    """math.md section 5: every quoted number, recomputed here and checked against results.json."""
    r = json.loads((HERE / "results.json").read_text(encoding="utf-8"))
    six = lambda x: round(float(x), 6)
    alpha = Fraction(1, 5)
    star, installed_rate, below, inst_t, player_at = {}, {}, {}, {}, {}
    ok_dec, ok_rows, ok_mono = True, True, True
    for part, (counts, _, installed) in PARTS.items():
        res = r["parts"][part]
        wb = {u: own_worst(part, u, B) for u in ("player", "flaw")}
        ts = own_thresholds(part)
        reg = {t: max(wb["player"][0][t], wb["flaw"][0][t]) for t in ts}
        t_star = next(t for t in ts if reg[t] <= alpha)
        t_inst = min(t for t in ts if t > Fraction(installed) + Fraction(1, 10**9))
        ship = t_star <= t_inst
        star[part] = (t_star, own_tolerance(part, t_star), six(reg[t_star]), ship)
        installed_rate[part] = reg[t_inst]
        below[part] = six(reg[ts[ts.index(t_star) - 1]])
        inst_t[part] = t_inst
        player_at[part] = six(wb["player"][0][t_star])
        d = res["decision"]
        ok_dec &= (
            Fraction(d["threshold"]) == t_star
            and d["tolerance"] == own_tolerance(part, t_star)
            and d["false_alarm_rate"] == six(reg[t_star])
            and d["outcome"] == ("ship" if ship else "drop")
            and Fraction(res["installed"]["threshold"]) == t_inst
            and res["installed"]["false_alarm_rate"] == six(reg[t_inst])
        )
        for u in ("player", "flaw"):
            rows = res["models"][u]["rows"]
            ok_rows &= all(
                row["worst"] == six(wb[u][0][Fraction(row["threshold"])])
                and row["best"] == six(wb[u][1][Fraction(row["threshold"])])
                for row in rows
            )
            ok_rows &= res["installed"]["by_model"][u] == six(wb[u][0][t_inst])
            # Result 6: each rate is non-increasing in the fall, and no model is above the
            # registered worst.
            seq = [wb[u][0][t] for t in ts]
            ok_mono &= all(a >= b for a, b in itertools.pairwise(seq))
            ok_mono &= all(wb[u][0][t] <= reg[t] for t in ts)
    detail = "; ".join(
        f"{p} t* {s[0]}, tolerance {s[1]}, rate {s[2]}, {'ship' if s[3] else 'drop'}"
        for p, s in star.items()
    )
    check("N decision: t*, tolerance, false-alarm rate and outcome, every part", ok_dec, detail)
    check(
        "N installed rates and the step below t*",
        ok_rows,
        "installed: "
        + ", ".join(f"{p} {six(v)}" for p, v in installed_rate.items())
        + "; below t*: "
        + ", ".join(f"{p} {v}" for p, v in below.items())
        + "; installed thresholds: "
        + ", ".join(f"{p} {t}" for p, t in inst_t.items())
        + "; the player unit at t*: "
        + ", ".join(f"{p} {v}" for p, v in player_at.items()),
    )
    check(
        "R6 every worst rate falls with the fall, and the registered worst bounds both units",
        ok_mono,
    )
    ub_i = sum(six(v) for v in installed_rate.values())
    ub_d = sum(s[2] for s in star.values() if s[3])
    check(
        "N the union bound at the installed and the decided tolerances",
        r["union_bound"]["at_installed"] == round(ub_i, 6)
        and r["union_bound"]["at_decided"] == round(ub_d, 6),
        f"{round(ub_i, 6)} to {round(ub_d, 6)}",
    )
    # The churn: 0.05 and 0.20, each part's registered t* and whether it would still ship.
    ok, parts = True, []
    for part, (counts, _, installed) in PARTS.items():
        t_inst = min(
            t for t in own_thresholds(part) if t > Fraction(installed) + Fraction(1, 10**9)
        )
        for s in r["parts"][part]["sensitivity"]:
            b = Fraction(s["churn"])
            w = {u: own_worst(part, u, b) for u in ("player", "flaw")}
            if w["player"] is None:
                ok &= s["feasible"] is False
                parts.append(f"{part} at {float(b)}: no null")
                continue
            ts = own_thresholds(part)
            t = next(t for t in ts if max(w["player"][0][t], w["flaw"][0][t]) <= alpha)
            ok &= Fraction(s["threshold"]) == t
            parts.append(f"{part} at {float(b)}: t* {t}, {'ship' if t <= t_inst else 'drop'}")
    check("N sensitivity to the churn", ok, "; ".join(parts))
    # The zero-overlap variant: its t*, and the shipped threshold 1/16 under it.
    z = r["exploratory"]["top2_agreement_zero"]
    wz = {u: own_worst("top2_agreement", u, B, zero=True) for u in ("player", "flaw")}
    zt = zero_thresholds()
    regz = {t: max(wz["player"][0][t], wz["flaw"][0][t]) for t in zt}
    tz = next(t for t in zt if regz[t] <= alpha)
    sixteenth = Fraction(1, 16)
    ok = (
        Fraction(z["threshold"]) == tz
        and z["false_alarm_rate"] == six(regz[tz])
        and z["installed"]["false_alarm_rate"] == six(regz[Fraction(25, 96)])
        and all(
            next(x for x in z["rows"][u] if x["threshold"] == "1/16")["worst"]
            == six(wz[u][0][sixteenth])
            for u in ("player", "flaw")
        )
    )
    check(
        "N the zero-overlap variant",
        ok,
        f"t* {tz}, tolerance {z['tolerance']}, rate {six(regz[tz])}; at 1/16 flaw "
        f"{six(wz['flaw'][0][sixteenth])}, player {six(wz['player'][0][sixteenth])}; installed "
        f"{six(regz[Fraction(25, 96)])}",
    )
    # What each written tolerance fails, in IEEE doubles as the Rust computes it.
    base = baseline_json()["metrics"]
    fails = {}
    for part, (counts, _, _) in PARTS.items():
        tol = star[part][1]
        worst_pass = None
        for x in own_vectors(sum(counts), len(counts)):
            v = float_value(part, x, False)
            if v is not None and not rust_fell(base[part], v, tol):
                worst_pass = v if worst_pass is None else min(worst_pass, v)
        fails[part] = worst_pass
    check(
        "N the lowest value each written tolerance passes",
        abs(fails["plan_hit_rate"] - 6 / 15) < 1e-12
        and abs(fails["top1_precision"] - 8 / 15) < 1e-12
        and abs(fails["top2_agreement"] - 84 / 96) < 1e-12,
        f"plan 6 of 15, precision 8/15 ({fails['top1_precision']:.4f}), agreement 84/96 "
        f"({fails['top2_agreement']:.4f}); so they fail plan 5 of 15 or fewer, precision 1/2 or "
        f"lower, agreement 83/96 ({83 / 96:.3f}) or lower; before, precision 3/7 or lower and "
        f"agreement 64/96 ({64 / 96:.3f}) or lower",
    )
    check(
        "N the compute spent",
        r["compute"]["actual"]["laws"] == r["compute"]["budget"]["laws"] == 72,
        "72 laws of 72",
    )


def main() -> int:
    source()
    lattice()
    symbolic()
    enumeration()
    if any(f.startswith("R5 ") for f in FAILURES):
        # Every law below is computed over these splits. A wrong enumeration makes them prove
        # nothing, and a non-canonical one can hold tens of thousands of splits, so stop here.
        print("\nstopped: the enumeration of splits is wrong (R5), so no law over it is checked")
        print(f"{len(FAILURES)} failed")
        return 1
    simulation()
    agreement()
    zero()
    if (HERE / "results.json").is_file():
        numbers()
    print(f"\n{len(FAILURES)} failed" if FAILURES else "\nall passed")
    return 1 if FAILURES else 0


if __name__ == "__main__":
    raise SystemExit(main())
