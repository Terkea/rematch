"""EXP-0033: the bench's coverage tolerance at the baseline it compares with (preregistration.md).

The smoke suite's coverage is the share of 60 target intervals (15 flawed players, 4 checkpoints
each; 5 flaws of 3 players) that hold the true rate. CI fails a pull request when the new coverage
is further from 0.8 than the baseline's by more than a tolerance (`bench::results::regressions`):

    |now - 0.8| > |was - 0.8| + tolerance + 1e-9.

Nothing here is simulated. Under the registered null (EXP-0001's churn: a unit loses all of its
covered intervals with probability b and gains all of its missed ones with the probability that
keeps the expected coverage where it was), the number of covered intervals after the change is a
sum of independent units, and its law is computed exactly by convolution, in rational arithmetic.
Two units are registered, because the evidence cannot say which is right (section 7): the player
(EXP-0001's model, 15 units of 4 intervals) and the flaw (5 units of 12: a flaw's 3 players share
one detector and one prior). The rule is calibrated at the worse of the two. The baseline's split
of its 48 covered intervals over the units is not stored anywhere CI reads, so every split is
enumerated and the false-alarm rate a tolerance can be held to is the largest over them.

The rule under test is the bench crate's, re-stated in `trips`; math_check.py holds that
statement to the Rust source. No algorithm step is called: the algorithm_id recorded is the
build the run was made with, for the record only.

    python analysis.py --out DIR    # DIR/results.json and DIR/figures/
"""

from __future__ import annotations

import argparse
from fractions import Fraction
from pathlib import Path
from typing import Any

import rematch_lab as lab
from rematch_lab.experiments import Budget, BudgetExceeded, write_results

EXP = "EXP-0033"

# ---- the design (section 7) --------------------------------------------------------------------
PLAYERS = 15  # flawed players in the smoke suite (bench::suite, three a flaw)
CHECKPOINTS = 4  # target intervals a player: at 30, 45, 60 and 80 games
FLAWS = 5  # flaws in the smoke suite, 3 players each
N = PLAYERS * CHECKPOINTS  # 60, bench/baseline.json coverage_samples
TARGET = Fraction(4, 5)  # the CI rule's 0.8
CENTRE = 48  # TARGET * N, an integer at N = 60
BASELINE_HITS = 48  # bench/baseline.json: coverage 0.8 of 60
CHURN = Fraction(1, 10)  # 0.10, EXP-0001's registered churn (PRIMARY_CHURN)
# A model is (units, intervals a unit, whether a unit's intervals flip together).
MODELS = {
    "player": (PLAYERS, CHECKPOINTS, True),  # EXP-0001's registered model
    "flaw": (FLAWS, N // FLAWS, True),  # a flaw's three players flip together
    "interval": (PLAYERS, CHECKPOINTS, False),  # every interval on its own: reported
}
REGISTERED = ("player", "flaw")  # the primary takes the worse of the two at every k
SENSITIVITY_CHURN = (Fraction(1, 20), Fraction(1, 5))  # 0.05 and 0.20: reported, decide nothing
# The changes in expected coverage for detection: -0.15, -0.10, -0.05, +0.05 and +0.10.
CHANGES = (Fraction(-3, 20), Fraction(-1, 10), Fraction(-1, 20), Fraction(1, 20), Fraction(1, 10))
TABLE_HITS = range(39, 55)  # 39 to 54: inside the band [0.65, 0.95], where the null exists
UPTO = 12  # the k rows reported

# ---- the decision (section 9) ------------------------------------------------------------------
ALPHA = Fraction(1, 5)  # 0.20: EXP-0001 section 8, churn alone exceeds it 20% of the time
BAND_K = 9  # at 48 of 60 the absolute band [0.65, 0.95] passes exactly |i' - 48| <= 9
REACH = 48  # at 48 of 60 no run is more than 48 intervals further from 0.8 than the baseline

# Counted units (section 0): one exact law is one convolution over a split's units.
BUDGET = {"laws": 2782}


def mixes(hits: int, units: int = PLAYERS, size: int = CHECKPOINTS) -> list[tuple[int, ...]]:
    """Every split of `hits` covered intervals over `units` units with at most `size` each, as a
    non-increasing tuple (the law does not depend on the units' order)."""
    out: list[tuple[int, ...]] = []

    def rec(left: int, top: int, cur: list[int]) -> None:
        slots = units - len(cur)
        if slots == 0:
            if left == 0:
                out.append(tuple(cur))
            return
        for x in range(min(top, left), -1, -1):
            if x * slots < left:
                break
            rec(left - x, x, [*cur, x])

    rec(hits, size, [])
    return out


def rates(hits: int, churn: Fraction, change: Fraction) -> tuple[Fraction, Fraction] | None:
    """(lose, gain): the chance a covered interval is lost and a missed one gained, set so that the
    expected coverage moves by exactly `change` (section 2). None when no such rates exist."""
    c0 = Fraction(hits, N)
    if c0 in (0, 1):
        return None
    if change >= 0:
        lose, gain = churn, (change + churn * c0) / (1 - c0)
    else:
        lose, gain = churn + (-change) / c0, churn * c0 / (1 - c0)
    return (lose, gain) if 0 <= lose <= 1 and 0 <= gain <= 1 else None


def _binomial(n: int, p: Fraction) -> dict[int, Fraction]:
    out: dict[int, Fraction] = {}
    for x in range(n + 1):
        c = 1
        for i in range(x):
            c = c * (n - i) // (i + 1)
        out[x] = c * p**x * (1 - p) ** (n - x)
    return out


def _add(a: dict[int, Fraction], b: dict[int, Fraction]) -> dict[int, Fraction]:
    out: dict[int, Fraction] = {}
    for x, p in a.items():
        for y, q in b.items():
            out[x + y] = out.get(x + y, Fraction(0)) + p * q
    return out


def unit_law(h: int, lose: Fraction, gain: Fraction, model: str) -> dict[int, Fraction]:
    """The law of one unit's covered intervals after the change, from h of its intervals."""
    _, size, together = MODELS[model]
    if together:
        out: dict[int, Fraction] = {}
        for lost in (False, True):
            for gained in (False, True):
                p = (lose if lost else 1 - lose) * (gain if gained else 1 - gain)
                n = (0 if lost else h) + ((size - h) if gained else 0)
                out[n] = out.get(n, Fraction(0)) + p
        return out
    return _add(_binomial(h, 1 - lose), _binomial(size - h, gain))


def law(mix: tuple[int, ...], lose: Fraction, gain: Fraction, model: str, budget: Budget):
    """The exact law of the suite's covered intervals after the change: a convolution."""
    budget.spend("laws")
    out = {0: Fraction(1)}
    for h in mix:
        out = _add(out, unit_law(h, lose, gain, model))
    return out


def trips(now: int, was: int, k: int) -> bool:
    """The CI rule at the tolerance round((k + 1/2)/N, 3), on counts: further from 0.8 by more
    than k intervals (math.md, Result 1)."""
    return abs(now - CENTRE) - abs(was - CENTRE) >= k + 1


def tolerance(k: int) -> float:
    return round((k + 0.5) / N, 3)


def trip_rates(dist: dict[int, Fraction], was: int) -> list[Fraction]:
    """P(the rule trips) at k = 0, 1, ..., N."""
    return [
        sum((p for n, p in dist.items() if trips(n, was, k)), Fraction(0)) for k in range(N + 1)
    ]


def over_mixes(hits: int, churn: Fraction, change: Fraction, model: str, budget: Budget):
    """For each k, the largest and the smallest trip rate over every split, and a worst split."""
    lg = rates(hits, churn, change)
    if lg is None:
        return None
    units, size, _ = MODELS[model]
    worst = [Fraction(0)] * (N + 1)
    best = [Fraction(1)] * (N + 1)
    where: list[tuple[int, ...]] = [()] * (N + 1)
    for mix in mixes(hits, units, size):
        r = trip_rates(law(mix, *lg, model, budget), hits)
        for k in range(N + 1):
            if not where[k] or r[k] > worst[k]:
                worst[k], where[k] = r[k], mix
            best[k] = min(best[k], r[k])
    return {"worst": worst, "best": best, "worst_mix": where, "lose": lg[0], "gain": lg[1]}


def registered_worst(per_model: dict[str, dict[str, Any]]) -> list[Fraction]:
    """At each k, the worse of the registered models' worst-split rates."""
    return [max(per_model[m]["worst"][k] for m in REGISTERED) for k in range(N + 1)]


def smallest_k(worst: list[Fraction]) -> int:
    """The smallest k whose worst-split trip rate is at most ALPHA (it exists: math.md, Result 7)."""
    return next(k for k, r in enumerate(worst) if r <= ALPHA)


def decide(worst: list[Fraction]) -> dict[str, Any]:
    """Section 9: k* is the smallest k whose worst null trip rate (over the registered models and
    every split) is at most ALPHA. Ship its tolerance as a gate when it is tighter than the band
    (k* < BAND_K); ship it as a tripwire, looser than the band, when BAND_K <= k* < REACH; drop
    the paired comparison when no slack the rule can reach holds the rate."""
    k = smallest_k(worst)
    outcome = "ship" if k < BAND_K else "tripwire" if k < REACH else "drop"
    return {"k": k, "tolerance": tolerance(k), "false_alarm_rate": _r(worst[k]), "outcome": outcome}


def _r(x: Fraction) -> float:
    return round(float(x), 6)


def _f(x: Fraction) -> str:
    return f"{x.numerator}/{x.denominator}"


def _rows(res: dict[str, Any]) -> list[dict[str, Any]]:
    return [
        {
            "k": k,
            "tolerance": tolerance(k),
            "worst": _r(res["worst"][k]),
            "best": _r(res["best"][k]),
            "worst_mix": list(res["worst_mix"][k]),
        }
        for k in range(UPTO + 1)
    ]


def run(budget: Budget) -> dict[str, Any]:
    zero = Fraction(0)
    null = {m: over_mixes(BASELINE_HITS, CHURN, zero, m, budget) for m in MODELS}
    worst = registered_worst(null)
    decision = decide(worst)

    sensitivity = []
    for churn in SENSITIVITY_CHURN:
        s = {m: over_mixes(BASELINE_HITS, churn, zero, m, budget) for m in MODELS}
        sensitivity.append(
            {
                "churn": _f(churn),
                "k_registered": smallest_k(registered_worst(s)),
                "models": {m: {"k": smallest_k(s[m]["worst"]), "rows": _rows(s[m])} for m in s},
            }
        )
    detection = []
    for change in CHANGES:
        for model in MODELS:
            d = over_mixes(BASELINE_HITS, CHURN, change, model, budget)
            detection.append(
                {
                    "change": _f(change),
                    "model": model,
                    "rows": [
                        {"k": j, "lowest": _r(d["best"][j]), "highest": _r(d["worst"][j])}
                        for j in range(UPTO + 1)
                    ],
                }
            )
    table = []
    for hits in TABLE_HITS:
        if hits == BASELINE_HITS:
            continue
        t = {m: over_mixes(hits, CHURN, zero, m, budget) for m in REGISTERED}
        tw = registered_worst(t)
        kk = smallest_k(tw)
        table.append(
            {
                "baseline_hits": hits,
                "k": kk,
                "tolerance": tolerance(kk),
                "false_alarm_rate": _r(tw[kk]),
                "k_by_model": {m: smallest_k(t[m]["worst"]) for m in REGISTERED},
            }
        )
    return {
        "primary": {
            "baseline_hits": BASELINE_HITS,
            "lose": _f(null["player"]["lose"]),
            "gain": _f(null["player"]["gain"]),
            "worst": [_r(w) for w in worst[: UPTO + 1]],
            "models": {
                m: {
                    "splits": len(mixes(BASELINE_HITS, *MODELS[m][:2])),
                    "k": smallest_k(null[m]["worst"]),
                    "rows": _rows(null[m]),
                }
                for m in MODELS
            },
        },
        "decision": decision,
        "sensitivity": sensitivity,
        "detection": detection,
        "table": table,
    }


def figure(out_dir: Path, body: dict[str, Any]) -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    models = body["primary"]["models"]
    ks = list(range(UPTO + 1))
    fig, ax = plt.subplots(figsize=(6, 3.5))
    for m, label in (
        ("player", "player flips, worst split"),
        ("flaw", "flaw flips, worst split"),
        ("interval", "interval flips (any split)"),
    ):
        ax.step(ks, [r["worst"] for r in models[m]["rows"]], where="mid", label=label)
    ax.axhline(float(ALPHA), color="grey", linestyle="--", label="registered rate")
    ax.axvline(BAND_K, color="grey", linestyle=":", label="absolute band")
    ax.set_xlabel("k: the rule trips beyond k intervals further from 0.8")
    ax.set_ylabel("false-alarm rate")
    ax.legend(fontsize=7)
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
                "players": PLAYERS,
                "checkpoints": CHECKPOINTS,
                "flaws": FLAWS,
                "intervals": N,
                "baseline_hits": BASELINE_HITS,
                "churn": _f(CHURN),
                "registered_models": list(REGISTERED),
                "alpha": _f(ALPHA),
                "band_k": BAND_K,
                "reach": REACH,
            },
            **body,
            "compute": budget.record(),
        },
    )
    figure(out_dir, body)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
