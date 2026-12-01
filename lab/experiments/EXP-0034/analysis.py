"""EXP-0034: the false-alarm rate of the bench's three underived tolerances (preregistration.md).

The smoke suite has 15 flawed players (5 flaws, 3 players each) and one clean control. CI fails a
pull request when one of three of its metrics falls below the baseline's by more than the
tolerance in bench/baseline.json (`bench::results::regressions`, `fell`):

    now < was - tolerance - 1e-9.

- plan_hit_rate: the share of the 15 flawed players whose top weakness's drills train their flaw;
  9 of 15 at the baseline, tolerance 0.2.
- top1_precision: of the players with a ranked weakness, the share whose top weakness is their
  flaw; 9 of 14 at the baseline (the clean control has none), tolerance 0.2.
- top2_agreement: the mean, over the 16 players, of the Jaccard overlap of the top 2 with and
  without 10% of the games; 89/96 at the baseline (14 players at 1, one at 1/2, one at 1/3),
  tolerance 0.25.

Nothing here is simulated. Under the registered null, a version change redraws a unit's state
from the baseline's own distribution of states with a probability set so that a unit in the best
state leaves it with probability b = 0.10 (EXP-0001's churn), which keeps the expected count of
every state where it was. The unit is the player or the flaw (a flaw's three players take one
common state), and the rule is calibrated at the worse of the two. The baseline's split of states
over the flaws is not stored anywhere CI reads, so every split is enumerated, and the false-alarm
rate a tolerance can be held to is the largest over them. The law of the state counts after the
change is a convolution over units, computed exactly in rational arithmetic.

The rule under test is the bench crate's, restated in `fails`; math_check.py holds that statement
to the Rust source and to IEEE doubles. No algorithm step is called: the algorithm_id recorded is
the build the run was made with, for the record only.

    python analysis.py --out DIR    # DIR/results.json and DIR/figures/
"""

from __future__ import annotations

import argparse
from fractions import Fraction
from pathlib import Path
from typing import Any

import rematch_lab as lab
from rematch_lab.experiments import Budget, BudgetExceeded, write_results

EXP = "EXP-0034"

# ---- the design (section 7) --------------------------------------------------------------------
FLAWS = 5  # flaws in the smoke suite (bench::suite)
PER_FLAW = 3  # players a flaw (bench::suite SMOKE_PER_FLAW)
FLAWED = FLAWS * PER_FLAW  # 15
CHURN = Fraction(1, 10)  # 0.10, EXP-0001's registered churn (PRIMARY_CHURN)
SENSITIVITY_CHURN = (
    Fraction(1, 20),
    Fraction(1, 5),
)  # 0.05 and 0.20: reported, decide nothing
MODELS = ("player", "flaw")  # the unit that is redrawn; both registered (section 7)
UPTO = Fraction(1, 2)  # the threshold rows reported: every fall up to one half

# Each part: its states (the best first), the value of each state where the metric is a mean,
# the baseline's count of each state, whether the clean control is one of the part's units, and
# the tolerance installed in bench/baseline.json, as written there.
PARTS: dict[str, dict[str, Any]] = {
    "plan_hit_rate": {
        "states": ("hit", "miss"),
        "counts": (9, 6),
        "clean_unit": False,
        "installed": "0.2",
    },
    "top1_precision": {
        "states": ("flaw_first", "other_first", "none_ranked"),
        "counts": (9, 5, 1),
        "clean_unit": False,  # held at none_ranked: a flag on it fails clean_false_alarms (exact)
        "installed": "0.2",
    },
    "top2_agreement": {
        "states": ("1", "1/2", "1/3"),
        "counts": (14, 1, 1),
        "clean_unit": True,
        "installed": "0.25",
    },
    # Exploratory, deciding nothing (section 4): top2_agreement with an overlap of 0 that the
    # registered redraw cannot reach. A redrawn unit takes 0 with probability 1/16, taken from
    # the full overlap, and the half and third overlaps give way so the expected mean stays the
    # baseline's: 103/112 + 1/112 + 1/112 + 1/16 = 1, mean 89/96 (math.md, Result 9). The
    # redraw rate is the registered one, 4/5, so a unit at full overlap leaves it with
    # probability 4/5 x 9/112, about 0.064, not 0.10.
    "top2_agreement_zero": {
        "states": ("1", "1/2", "1/3", "0"),
        "counts": (14, 1, 1, 0),
        "clean_unit": True,
        "installed": "0.25",
        "fresh": (Fraction(103, 112), Fraction(1, 112), Fraction(1, 112), Fraction(1, 16)),
        "rho": Fraction(4, 5),
    },
}
DECIDED = ("plan_hit_rate", "top1_precision", "top2_agreement")
EXPLORATORY = ("top2_agreement_zero",)

# ---- the decision (section 9) ------------------------------------------------------------------
ALPHA = Fraction(1, 5)  # 0.20: EXP-0001 section 8 and EXP-0033, a null change trips at most 20%

# Counted units (section 0): one exact law is one convolution over a split's units.
BUDGET = {"laws": 72}


def metric(part: str, x: tuple[int, ...]) -> Fraction | None:
    """The part's metric from the state counts after the change, as `bench::results::score`
    computes it, in exact arithmetic. None when the crate's metric is None (then no comparison)."""
    if part == "plan_hit_rate":
        return Fraction(x[0], FLAWED)
    if part == "top1_precision":
        ranked = x[0] + x[1]  # the clean control is held unranked
        return Fraction(x[0], ranked) if ranked else None
    values = (Fraction(1), Fraction(1, 2), Fraction(1, 3), Fraction(0))[: len(x)]
    return sum((v * n for v, n in zip(values, x, strict=True)), Fraction(0)) / sum(x)


def blocks(part: str, model: str) -> tuple[int, ...]:
    """The sizes of the units that are redrawn: players one by one, or a flaw's three together.
    The clean control, when it is one of the part's units, is a unit of its own in both models."""
    flawed = (1,) * FLAWED if model == "player" else (PER_FLAW,) * FLAWS
    return (*flawed, 1) if PARTS[part]["clean_unit"] else flawed


def compositions(size: int, k: int) -> list[tuple[int, ...]]:
    """Every way to put `size` players into `k` states, as count vectors."""
    if k == 1:
        return [(size,)]
    return [(a, *rest) for a in range(size, -1, -1) for rest in compositions(size - a, k - 1)]


def splits(sizes: tuple[int, ...], counts: tuple[int, ...]) -> list[tuple[tuple[int, ...], ...]]:
    """Every assignment of the baseline's state counts to units of the given sizes, one per class:
    units of the same size are interchangeable, so their compositions are kept non-increasing."""
    out: list[tuple[tuple[int, ...], ...]] = []
    k = len(counts)

    def rec(i: int, left: tuple[int, ...], cur: list[tuple[int, ...]]) -> None:
        if i == len(sizes):
            if not any(left):
                out.append(tuple(cur))
            return
        for c in compositions(sizes[i], k):
            if any(a > b for a, b in zip(c, left, strict=True)):
                continue
            if i > 0 and sizes[i - 1] == sizes[i] and c > cur[-1]:
                continue
            rec(i + 1, tuple(b - a for a, b in zip(c, left, strict=True)), [*cur, c])

    rec(0, tuple(counts), [])
    return out


def redraw(counts: tuple[int, ...], churn: Fraction) -> Fraction | None:
    """rho: the chance a unit is redrawn, set so that a unit in the best state leaves it with
    probability `churn` (section 2). None when no such rho exists (rho > 1)."""
    best = Fraction(counts[0], sum(counts))
    if best == 1:
        return None
    rho = churn / (1 - best)
    return rho if rho <= 1 else None


def unit_law(
    comp: tuple[int, ...], rho: Fraction, fresh: tuple[Fraction, ...]
) -> dict[tuple[int, ...], Fraction]:
    """One unit after the change: kept with probability 1 - rho, else every player of the unit
    takes one common state, drawn from the baseline's distribution."""
    size, k = sum(comp), len(comp)
    out: dict[tuple[int, ...], Fraction] = {comp: 1 - rho}
    for s, p in enumerate(fresh):
        x = tuple(size if j == s else 0 for j in range(k))
        out[x] = out.get(x, Fraction(0)) + rho * p
    return out


def _add(a: dict, b: dict) -> dict:
    out: dict[tuple[int, ...], Fraction] = {}
    for x, p in a.items():
        for y, q in b.items():
            z = tuple(i + j for i, j in zip(x, y, strict=True))
            out[z] = out.get(z, Fraction(0)) + p * q
    return out


def law(split, rho: Fraction, fresh: tuple[Fraction, ...], budget: Budget):
    """The exact law of the state counts after the change: a convolution over the units."""
    budget.spend("laws")
    out: dict[tuple[int, ...], Fraction] = {tuple(0 for _ in fresh): Fraction(1)}
    for comp in split:
        out = _add(out, unit_law(comp, rho, fresh))
    return out


def state_space(part: str) -> list[tuple[int, ...]]:
    """Every count vector the part's units can reach."""
    n = sum(PARTS[part]["counts"])
    return compositions(n, len(PARTS[part]["counts"]))


def baseline(part: str) -> Fraction:
    value = metric(part, PARTS[part]["counts"])
    assert value is not None
    return value


def thresholds(part: str) -> list[Fraction]:
    """Every positive fall the metric can make from the baseline, in increasing order. A
    tolerance between two neighbours fails exactly the falls at or above the upper one."""
    was = baseline(part)
    falls = {was - v for x in state_space(part) if (v := metric(part, x)) is not None}
    return sorted(f for f in falls if f > 0)


def fails(was: Fraction, now: Fraction | None, tolerance: Fraction) -> bool:
    """The CI rule `fell`, in exact arithmetic: now < was - tolerance - 1e-9 (math.md, Result 1
    holds it to IEEE doubles). A metric the crate leaves as None is not compared."""
    return now is not None and now < was - tolerance - Fraction(1, 10**9)


def tolerance_at(part: str, t: Fraction) -> float:
    """The tolerance installed for threshold t: the midpoint between t and the next lower
    threshold (0 below the first), rounded to three decimals (math.md, Result 1)."""
    ts = thresholds(part)
    lower = ([Fraction(0)] + ts)[ts.index(t)]
    return round(float((lower + t) / 2), 3)


def installed_threshold(part: str) -> Fraction:
    """The smallest fall the installed tolerance fails."""
    tol = Fraction(PARTS[part]["installed"])
    was = baseline(part)
    return next(t for t in thresholds(part) if fails(was, was - t, tol))


def trip_rates(part: str, dist: dict) -> dict[Fraction, Fraction]:
    """P(the fall is at least t), for every threshold t."""
    was = baseline(part)
    falls: dict[Fraction, Fraction] = {}
    for x, p in dist.items():
        v = metric(part, x)
        if v is not None and v < was:
            falls[was - v] = falls.get(was - v, Fraction(0)) + p
    return {t: sum((p for f, p in falls.items() if f >= t), Fraction(0)) for t in thresholds(part)}


def over_splits(part: str, model: str, churn: Fraction, budget: Budget):
    """For each threshold, the largest and the smallest trip rate over every split, and a worst
    split. None when the churn is infeasible for the part."""
    spec = PARTS[part]
    counts = spec["counts"]
    rho = spec["rho"] if "rho" in spec else redraw(counts, churn)
    if rho is None:
        return None
    n = sum(counts)
    fresh = spec["fresh"] if "fresh" in spec else tuple(Fraction(c, n) for c in counts)
    ts = thresholds(part)
    worst = dict.fromkeys(ts, Fraction(0))
    best = dict.fromkeys(ts, Fraction(1))
    where: dict[Fraction, Any] = dict.fromkeys(ts)
    every = splits(blocks(part, model), counts)
    for split in every:
        r = trip_rates(part, law(split, rho, fresh, budget))
        for t in ts:
            if where[t] is None or r[t] > worst[t]:
                worst[t], where[t] = r[t], split
            best[t] = min(best[t], r[t])
    return {
        "worst": worst,
        "best": best,
        "worst_split": where,
        "rho": rho,
        "splits": len(every),
    }


def registered_worst(per_model: dict[str, Any]) -> dict[Fraction, Fraction]:
    """At each threshold, the worse of the registered models' worst-split rates."""
    ts = per_model[MODELS[0]]["worst"].keys()
    return {t: max(per_model[m]["worst"][t] for m in MODELS) for t in ts}


def smallest_threshold(worst: dict[Fraction, Fraction]) -> Fraction | None:
    """The smallest threshold whose worst null trip rate is at most ALPHA, or None."""
    return next((t for t in sorted(worst) if worst[t] <= ALPHA), None)


def decide(part: str, worst: dict[Fraction, Fraction], installed: Fraction) -> dict[str, Any]:
    """Section 9, for one part: t* is the smallest fall whose worst null trip rate (over both
    registered models and every split) is at most ALPHA. Since that rate is non-increasing in
    the fall (math.md, Result 6), t* <= the installed threshold exactly when the installed
    tolerance's worst rate is at most ALPHA. Then ship: write the tolerance for t*, or keep the
    installed tolerance unchanged when t* is the installed threshold (the same pass set).
    Otherwise drop the part from the gate."""
    t = smallest_threshold(worst)
    ship = t is not None and t <= installed
    if not ship:
        tolerance = None
    elif t == installed:
        tolerance = float(PARTS[part]["installed"])
    else:
        tolerance = tolerance_at(part, t)
    return {
        "threshold": None if t is None else _f(t),
        "false_alarm_rate": None if t is None else _r(worst[t]),
        "outcome": "ship" if ship else "drop",
        "tolerance": tolerance,
    }


def _r(x: Fraction) -> float:
    return round(float(x), 6)


def _f(x: Fraction) -> str:
    return f"{x.numerator}/{x.denominator}"


def _rows(part: str, res: dict[str, Any]) -> list[dict[str, Any]]:
    return [
        {
            "threshold": _f(t),
            "tolerance": tolerance_at(part, t),
            "worst": _r(res["worst"][t]),
            "best": _r(res["best"][t]),
            "worst_split": [list(c) for c in res["worst_split"][t]],
        }
        for t in thresholds(part)
        if t <= UPTO
    ]


def run_part(part: str, budget: Budget) -> dict[str, Any]:
    null = {m: over_splits(part, m, CHURN, budget) for m in MODELS}
    worst = registered_worst(null)
    installed = installed_threshold(part)
    decision = decide(part, worst, installed)
    sensitivity = []
    for churn in SENSITIVITY_CHURN:
        s = {m: over_splits(part, m, churn, budget) for m in MODELS}
        if any(v is None for v in s.values()):
            sensitivity.append({"churn": _f(churn), "feasible": False})
            continue
        t = smallest_threshold(registered_worst(s))
        sensitivity.append(
            {
                "churn": _f(churn),
                "feasible": True,
                "threshold": None if t is None else _f(t),
                "by_model": {
                    m: None if (u := smallest_threshold(s[m]["worst"])) is None else _f(u)
                    for m in MODELS
                },
            }
        )
    return {
        "baseline": _f(baseline(part)),
        "counts": dict(zip(PARTS[part]["states"], PARTS[part]["counts"], strict=True)),
        "rho": _f(null[MODELS[0]]["rho"]),
        "installed": {
            "tolerance": float(PARTS[part]["installed"]),
            "threshold": _f(installed),
            "false_alarm_rate": _r(worst[installed]),
            "by_model": {m: _r(null[m]["worst"][installed]) for m in MODELS},
        },
        "decision": decision,
        "models": {
            m: {
                "splits": null[m]["splits"],
                "threshold": None if (u := smallest_threshold(null[m]["worst"])) is None else _f(u),
                "rows": _rows(part, null[m]),
            }
            for m in MODELS
        },
        "sensitivity": sensitivity,
    }


def run(budget: Budget) -> dict[str, Any]:
    parts = {p: run_part(p, budget) for p in DECIDED}
    # Exploratory: the overlap-0 variant of top2_agreement, at the registered redraw rate only.
    exploratory = {}
    for p in EXPLORATORY:
        null = {m: over_splits(p, m, CHURN, budget) for m in MODELS}
        worst = registered_worst(null)
        t = smallest_threshold(worst)
        inst = installed_threshold(p)
        exploratory[p] = {
            "rho": _f(null[MODELS[0]]["rho"]),
            "fresh": [_f(x) for x in PARTS[p]["fresh"]],
            "threshold": None if t is None else _f(t),
            "tolerance": None if t is None else tolerance_at(p, t),
            "false_alarm_rate": None if t is None else _r(worst[t]),
            "installed": {"threshold": _f(inst), "false_alarm_rate": _r(worst[inst])},
            "rows": {m: _rows(p, null[m]) for m in MODELS},
        }
    # Exploratory: the chance that at least one of the three parts trips is at most the sum,
    # at the installed tolerances and at the gated parts' tolerances after the decision.
    at_decided = [
        parts[p]["decision"]["false_alarm_rate"]
        for p in DECIDED
        if parts[p]["decision"]["outcome"] == "ship"
    ]
    return {
        "parts": parts,
        "exploratory": exploratory,
        "union_bound": {
            "at_installed": _r(
                sum(
                    (Fraction(str(parts[p]["installed"]["false_alarm_rate"])) for p in DECIDED),
                    Fraction(0),
                )
            ),
            "at_decided": _r(sum((Fraction(str(x)) for x in at_decided), Fraction(0))),
        },
    }


def figure(out_dir: Path, body: dict[str, Any]) -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, axes = plt.subplots(1, len(DECIDED), figsize=(10, 3.2), sharey=True)
    for ax, part in zip(axes, DECIDED, strict=True):
        res = body["parts"][part]
        for m in MODELS:
            rows = res["models"][m]["rows"]
            ax.step(
                [float(Fraction(r["threshold"])) for r in rows],
                [r["worst"] for r in rows],
                where="post",
                label=f"{m}, worst split",
            )
        ax.axhline(float(ALPHA), color="grey", linestyle="--", label="registered rate")
        ax.axvline(
            float(Fraction(res["installed"]["threshold"])),
            color="grey",
            linestyle=":",
            label="installed",
        )
        ax.set_title(part, fontsize=9)
        ax.set_xlabel("fall the rule fails at")
    axes[0].set_ylabel("false-alarm rate")
    axes[0].legend(fontsize=7)
    fig.tight_layout()
    fig.savefig(out_dir / "figures" / "null-trip-rate.png", dpi=120)
    plt.close(fig)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    out_dir = Path(args.out)
    (out_dir / "figures").mkdir(parents=True, exist_ok=True)
    algorithm_id = lab.algorithm()["id"]
    budget = Budget(BUDGET)
    try:
        body = run(budget)
    except BudgetExceeded as e:
        write_results(
            out_dir,
            {
                "experiment": EXP,
                "algorithm_id": algorithm_id,
                "failed": str(e),
                "compute": budget.record(),
            },
        )
        return 1
    write_results(
        out_dir,
        {
            "experiment": EXP,
            "algorithm_id": algorithm_id,
            "design": {
                "flaws": FLAWS,
                "players_a_flaw": PER_FLAW,
                "churn": _f(CHURN),
                "models": list(MODELS),
                "alpha": _f(ALPHA),
            },
            **body,
            "compute": budget.record(),
        },
    )
    figure(out_dir, body)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
