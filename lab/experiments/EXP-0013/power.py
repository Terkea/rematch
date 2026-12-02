"""EXP-0013's power analysis (preregistration.md, section 6): the section 9 rule, `decide` in
analysis.py, on the count of flagged players at 30 games.

1. Exact. With N players each flagged with probability p, the count is Binomial(N, p) and the
   rule is a function of the count, so P(hold), P(raise) and P(need more data) are sums of the
   binomial law over the counts `decide` sends to each (math.md, Results 2 and 3). Done for every
   N that is a multiple of the 6 cells, from 300 to 2,100 players, at the boundary p = 0.05 and at
   0.05 minus and plus the minimum effect (section 5) and its two neighbours.
2. Simulated. The registered N with the six cells at different rates whose mean is p (rates in
   the ratio 0.5 : 0.7 : 0.9 : 1.1 : 1.3 : 1.5, and all equal), 20,000 draws a setting from
   `seed("EXP-0013", "power/simulation")`, each decided by `decide`. Math.md, Result 4 says the
   unequal cells can only help the power and only lower the error; this shows it at N.

No algorithm is called.

    python power.py > power.json
"""

from __future__ import annotations

import functools
import importlib.util
import json
import math
from pathlib import Path

import numpy as np
from scipy import stats

from rematch_lab.experiments import seed

HERE = Path(__file__).resolve().parent
_spec = importlib.util.spec_from_file_location("exp0013_analysis", HERE / "analysis.py")
assert _spec is not None and _spec.loader is not None
analysis = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(analysis)

CELLS = 6
GRID = range(300, 2101, CELLS)
POWER = 0.80
EFFECTS = (0.02, 0.025, 0.03)  # the minimum effect (0.025, section 5) and its neighbours
REGISTERED = analysis.PLAYERS_PER_CELL * CELLS
SIMS = 20_000
RATIOS = (0.5, 0.7, 0.9, 1.1, 1.3, 1.5)


def r4(x: float) -> float:
    return round(float(x), 4)


@functools.cache
def outcomes(n: int) -> tuple[str, ...]:
    """The rule's decision at every count 0..n."""
    return tuple(analysis.decide(x, n)["decision"] for x in range(n + 1))


def exact(n: int, p: float) -> dict[str, float]:
    pmf = stats.binom.pmf(np.arange(n + 1), n, p)
    out = outcomes(n)
    return {
        d: float(sum(pmf[x] for x in range(n + 1) if out[x] == d))
        for d in ("hold", "raise", "need more data")
    }


def thresholds(n: int) -> dict[str, int | None]:
    out = outcomes(n)
    holds = [x for x, d in enumerate(out) if d == "hold"]
    raises = [x for x, d in enumerate(out) if d == "raise"]
    return {
        "hold_at_most": max(holds) if holds else None,
        "raise_from": min(raises) if raises else None,
    }


def smallest(rows: list[dict], key: str) -> dict[str, int | None]:
    """The smallest N whose power meets POWER, and the smallest from which every larger N on the
    grid meets it too (the binomial lattice makes power saw-toothed in N)."""
    ok = [r[key] for r in rows]
    first = next((r["players"] for r, o in zip(rows, ok, strict=True) if o), None)
    stable = None
    for i in range(len(rows) - 1, -1, -1):
        if not ok[i]:
            break
        stable = rows[i]["players"]
    return {"smallest": first, "smallest_stable": stable}


def main() -> None:
    sensitivity = []
    for delta in EFFECTS:
        lo_p, hi_p = analysis.TARGET - delta, analysis.TARGET + delta
        rows = []
        for n in GRID:
            h = exact(n, lo_p)["hold"]
            r = exact(n, hi_p)["raise"]
            rows.append(
                {"players": n, "hold_power": h, "raise_power": r, "both": min(h, r) >= POWER}
            )
        sensitivity.append(
            {
                "effect": delta,
                "hold_at": r4(lo_p),
                "raise_at": r4(hi_p),
                **smallest(rows, "both"),
                "at_registered": {
                    "hold_power": r4(exact(REGISTERED, lo_p)["hold"]),
                    "raise_power": r4(exact(REGISTERED, hi_p)["raise"]),
                },
            }
        )

    at_n = {
        "players": REGISTERED,
        **thresholds(REGISTERED),
        "rows": [
            {"p": p, **{k: r4(v) for k, v in exact(REGISTERED, p).items()}}
            for p in (0.0, 0.01, 0.02, 0.025, 0.03, 0.04, 0.05, 0.06, 0.07, 0.075, 0.08, 0.1)
        ],
    }

    rng = np.random.default_rng(seed(analysis.EXP, "power/simulation"))
    per_cell = REGISTERED // CELLS
    simulated = []
    for p in (0.025, 0.05, 0.075):
        for spread, ratios in (("equal", (1.0,) * CELLS), ("unequal", RATIOS)):
            rates = np.array(ratios) * p
            counts = rng.binomial(per_cell, rates, size=(SIMS, CELLS)).sum(axis=1)
            out = outcomes(REGISTERED)
            decided = [out[int(c)] for c in counts]
            row = {"p": p, "cells": spread}
            for d in ("hold", "raise", "need more data"):
                share = sum(x == d for x in decided) / SIMS
                row[d] = r4(share)
                row[f"{d}_se"] = r4(math.sqrt(share * (1 - share) / SIMS))
            simulated.append(row)

    print(
        json.dumps(
            {
                "rule": "analysis.decide: two-sided 95% Clopper-Pearson interval of the share "
                "flagged at 30 games; raise when its lower end is above 0.05, hold when its upper "
                "end is at most 0.05, need more data otherwise",
                "power_target": POWER,
                "cells": CELLS,
                "grid": [GRID.start, GRID.stop - 1, GRID.step],
                "sensitivity": sensitivity,
                "registered": at_n,
                "simulation": {
                    "seed_name": "power/simulation",
                    "sims": SIMS,
                    "ratios": list(RATIOS),
                    "rows": simulated,
                },
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
