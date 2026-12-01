"""EXP-0033: the bench's coverage tolerance at the baseline it compares with (preregistration.md).

The smoke suite's coverage is the share of 60 target intervals (15 flawed players, 4 checkpoints
each) that hold the true rate. CI fails a pull request when the new coverage is further from 0.8
than the baseline's by more than a tolerance (`bench::results::regressions`):

    |now - 0.8| > |was - 0.8| + tolerance + 1e-9.

Nothing here is simulated. Under the registered null (EXP-0001's churn: each player loses all of
its covered intervals with probability b and gains all of its missed ones with the probability
that keeps the expected coverage where it was), the number of covered intervals after the change
is a sum of 15 independent players, and its law is computed exactly by convolution, in rational
arithmetic. The baseline's split of its 48 covered intervals over the 15 players is not stored
anywhere CI reads, so the rule is calibrated at the worst split: every way of placing 48 covered
intervals on 15 players with at most 4 each is enumerated, and the false-alarm rate a tolerance
can be held to is the largest over them.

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
N = PLAYERS * CHECKPOINTS  # 60, bench/baseline.json coverage_samples
TARGET = Fraction(4, 5)  # the CI rule's 0.8
CENTRE = 48  # TARGET * N, an integer at N = 60
BASELINE_HITS = 48  # bench/baseline.json: coverage 0.8 of 60
CHURN = Fraction(1, 10)  # 0.10, EXP-0001's registered churn (PRIMARY_CHURN)
# Player flips are EXP-0001's registered model; interval flips are reported.
MODELS = ("player", "interval")
SENSITIVITY_CHURN = (Fraction(1, 20), Fraction(1, 5))  # 0.05 and 0.20: reported, decide nothing
# The changes in expected coverage for detection: -0.15, -0.10, -0.05, +0.05 and +0.10.
CHANGES = (Fraction(-3, 20), Fraction(-1, 10), Fraction(-1, 20), Fraction(1, 20), Fraction(1, 10))
TABLE_HITS = range(39, 55)  # 39 to 54: inside the band [0.65, 0.95], where the null exists

# ---- the decision (section 9) ------------------------------------------------------------------
ALPHA = Fraction(1, 5)  # 0.20: EXP-0001 section 8, churn alone exceeds it 20% of the time
BAND_K = 9  # at 48 of 60 the absolute band [0.65, 0.95] passes exactly |i' - 48| <= 9

# Counted units (section 0): one exact law is one convolution of 15 players.
BUDGET = {"laws": 1288}


def mixes(hits: int) -> list[tuple[int, ...]]:
    """Every split of `hits` covered intervals over PLAYERS players with at most CHECKPOINTS
    each, as a non-increasing tuple (the law does not depend on the players' order)."""
    out: list[tuple[int, ...]] = []

    def rec(left: int, top: int, cur: list[int]) -> None:
        slots = PLAYERS - len(cur)
        if slots == 0:
            if left == 0:
                out.append(tuple(cur))
            return
        for x in range(min(top, left), -1, -1):
            if x * slots < left:
                break
            rec(left - x, x, [*cur, x])

    rec(hits, CHECKPOINTS, [])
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


def player_law(h: int, lose: Fraction, gain: Fraction, model: str) -> dict[int, Fraction]:
    """The law of one player's covered intervals after the change, from h of CHECKPOINTS."""
    if model == "player":
        out: dict[int, Fraction] = {}
        for lost in (False, True):
            for gained in (False, True):
                p = (lose if lost else 1 - lose) * (gain if gained else 1 - gain)
                n = (0 if lost else h) + ((CHECKPOINTS - h) if gained else 0)
                out[n] = out.get(n, Fraction(0)) + p
        return out
    return _add(_binomial(h, 1 - lose), _binomial(CHECKPOINTS - h, gain))


def law(mix: tuple[int, ...], lose: Fraction, gain: Fraction, model: str, budget: Budget):
    """The exact law of the suite's covered intervals after the change: a convolution."""
    budget.spend("laws")
    out = {0: Fraction(1)}
    for h in mix:
        out = _add(out, player_law(h, lose, gain, model))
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
    worst = [Fraction(0)] * (N + 1)
    best = [Fraction(1)] * (N + 1)
    where: list[tuple[int, ...]] = [()] * (N + 1)
    for mix in mixes(hits):
        r = trip_rates(law(mix, *lg, model, budget), hits)
        for k in range(N + 1):
            if not where[k] or r[k] > worst[k]:
                worst[k], where[k] = r[k], mix
            best[k] = min(best[k], r[k])
    return {"worst": worst, "best": best, "worst_mix": where, "lose": lg[0], "gain": lg[1]}


def smallest_k(worst: list[Fraction]) -> int:
    """The smallest k whose worst-split trip rate is at most ALPHA (it exists: math.md, Result 7)."""
    return next(k for k, r in enumerate(worst) if r <= ALPHA)


def decide(worst: list[Fraction]) -> dict[str, Any]:
    """Section 9: the smallest k whose worst-split null trip rate is at most ALPHA. Ship its
    tolerance when it is tighter than the absolute band (k < BAND_K); otherwise drop the paired
    coverage comparison from the gate."""
    k = smallest_k(worst)
    return {
        "k": k,
        "tolerance": tolerance(k),
        "false_alarm_rate": _r(worst[k]),
        "outcome": "ship" if k < BAND_K else "drop",
    }


def _r(x: Fraction) -> float:
    return round(float(x), 6)


def _f(x: Fraction) -> str:
    return f"{x.numerator}/{x.denominator}"


def _rows(res: dict[str, Any], upto: int) -> list[dict[str, Any]]:
    return [
        {
            "k": k,
            "tolerance": tolerance(k),
            "worst": _r(res["worst"][k]),
            "best": _r(res["best"][k]),
            "worst_mix": list(res["worst_mix"][k]),
        }
        for k in range(upto + 1)
    ]


def run(budget: Budget) -> dict[str, Any]:
    zero = Fraction(0)
    upto = 12  # the rows reported; k beyond the band's 9 by three steps
    primary = over_mixes(BASELINE_HITS, CHURN, zero, "player", budget)
    decision = decide(primary["worst"])
    k = decision["k"]

    interval = over_mixes(BASELINE_HITS, CHURN, zero, "interval", budget)
    sensitivity = []
    for churn in SENSITIVITY_CHURN:
        for model in MODELS:
            s = over_mixes(BASELINE_HITS, churn, zero, model, budget)
            kk = smallest_k(s["worst"])
            sensitivity.append(
                {"churn": _f(churn), "model": model, "k": kk, "rows": _rows(s, upto)}
            )
    detection = []
    for change in CHANGES:
        for model in MODELS:
            d = over_mixes(BASELINE_HITS, CHURN, change, model, budget)
            detection.append(
                {
                    "change": _f(change),
                    "model": model,
                    "at_k": k,
                    "lowest": _r(d["best"][k]),
                    "highest": _r(d["worst"][k]),
                    "at_band": {"lowest": _r(d["best"][BAND_K]), "highest": _r(d["worst"][BAND_K])},
                }
            )
    table = []
    for hits in TABLE_HITS:
        if hits == BASELINE_HITS:
            continue
        t = over_mixes(hits, CHURN, zero, "player", budget)
        kk = smallest_k(t["worst"])
        table.append(
            {
                "baseline_hits": hits,
                "mixes": len(mixes(hits)),
                "k": kk,
                "tolerance": tolerance(kk),
                "false_alarm_rate": _r(t["worst"][kk]),
            }
        )
    return {
        "primary": {
            "baseline_hits": BASELINE_HITS,
            "mixes": len(mixes(BASELINE_HITS)),
            "lose": _f(primary["lose"]),
            "gain": _f(primary["gain"]),
            "rows": _rows(primary, upto),
        },
        "decision": decision,
        "interval_flips": {"k": smallest_k(interval["worst"]), "rows": _rows(interval, upto)},
        "sensitivity": sensitivity,
        "detection": detection,
        "table": table,
    }


def figure(out_dir: Path, body: dict[str, Any]) -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    rows = body["primary"]["rows"]
    ks = [r["k"] for r in rows]
    fig, ax = plt.subplots(figsize=(6, 3.5))
    ax.step(ks, [r["worst"] for r in rows], where="mid", label="worst split (player flips)")
    ax.step(ks, [r["best"] for r in rows], where="mid", label="best split (player flips)")
    ax.step(
        ks,
        [r["worst"] for r in body["interval_flips"]["rows"]],
        where="mid",
        label="interval flips (any split)",
    )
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
                "intervals": N,
                "baseline_hits": BASELINE_HITS,
                "churn": _f(CHURN),
                "alpha": _f(ALPHA),
                "band_k": BAND_K,
            },
            **body,
            "compute": budget.record(),
        },
    )
    figure(out_dir, body)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
