"""EXP-0038's power analysis (preregistration.md, section 6): the section 9 rule, `decide` in
analysis.py, on simulated counts. No algorithm is called.

1. The clean arm, exact. At one floor the count of 774 clean players flagged is binomial (or
   Poisson-binomial over the cells, math.md Result 4), and EXP-0013's hold is a function of it,
   so the chance that a floor whose true share is p is held is B(c*; 774, p).
2. The clean arm across the grid, simulated. The flags are coupled across floors as the identity
   makes them (math.md, Result 2): a player flagged at a floor is flagged at every lower one, so
   each player draws one uniform and is flagged at floor f when it is below p(f). Three shapes of
   p(f), each starting at EXP-0013's measured 0.155 at the reference floor, are decided by
   `decide` with a guard that always holds, to give the chance that the chosen floor's true share
   is above 0.05 (math.md, Result 3: at most 0.025 whatever the shape) and how far above the
   first floor with p(f) at most 0.025 the chosen one falls.
3. The guard, simulated. One flaw type's paired table at the chosen floor is drawn from a
   multinomial: recall p0 at the reference floor, a share `loss` of players found at the
   reference and not at the floor, and a share `gain` the other way. `decide` is called with a
   clean count that makes the first candidate floor the chosen one, and "ship" is a pass. The
   guard's sample size is the smallest number of players a type (a multiple of the 6 cells) at
   which the full guard passes with probability at least 0.90 when the two flaws within the
   grid's reach churn by 0.10 with no net loss (section 6); its error at the margin and its power
   against a loss are reported beside it, and the margin's pass rate with the interval at 0.80.

    python power.py > power.json
"""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import numpy as np
from scipy import stats

from rematch_lab.experiments import seed

HERE = Path(__file__).resolve().parent
_spec = importlib.util.spec_from_file_location("exp0038_analysis", HERE / "analysis.py")
assert _spec is not None and _spec.loader is not None
analysis = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(analysis)

EXP = "EXP-0038"
CELLS = 6
N_CLEAN = analysis.CLEAN_PER_CELL * CELLS
FLOORS = list(analysis.GRID)
REF = FLOORS[0]
FIRST = FLOORS[1]
TYPES = ["W1", "W4.missed", "W7.traps", "W9b", "W5"]
GAMES = [30, 80]
# The two flaws whose true excess lies within the grid (math.md, Result 5) at 80 games.
REACHABLE = ("W4.missed@80", "W7.traps@80")
CLEAN_SIMS = 4_000
GUARD_SIMS = 4_000
SIZES = [10, 15, 20, 25, 30, 40]  # players a type and cell
POWER = 0.90


def r4(x: float) -> float:
    return round(float(x), 4)


def hold_cut(n: int) -> int:
    """c*: the largest count EXP-0013's rule holds at n players."""
    return max(x for x in range(n + 1) if analysis.clean_holds(x, n))


def shapes() -> dict[str, list[float]]:
    """True clean shares along the grid, from EXP-0013's 0.155 at the reference floor."""
    k = len(FLOORS) - 1
    return {
        "linear to 0.01": [0.155 + (0.01 - 0.155) * i / k for i in range(k + 1)],
        "fast: halves every step": [0.155 * 0.5**i for i in range(k + 1)],
        "slow: linear to 0.04": [0.155 + (0.04 - 0.155) * i / k for i in range(k + 1)],
        "at the edge: 0.051 from the third floor": [0.155, 0.1] + [0.051] * (k - 1),
    }


def no_guard_failure() -> dict[float, dict[str, tuple[int, int, int, int]]]:
    """Every type unchanged and found by everyone: the guard holds at every floor."""
    unchanged = (analysis.GUARD_PER_CELL * CELLS, 0, 0, 0)
    return {f: {f"{t}@{g}": unchanged for t in TYPES for g in GAMES} for f in FLOORS}


def clean_selection() -> list[dict]:
    rng = np.random.default_rng(seed(EXP, "power/clean"))
    tables = no_guard_failure()
    out = []
    for name, p in shapes().items():
        u = rng.random((CLEAN_SIMS, N_CLEAN))
        chosen: list[int | None] = []
        for s in range(CLEAN_SIMS):
            counts = {f: int((u[s] < p[i]).sum()) for i, f in enumerate(FLOORS)}
            d = analysis.decide(counts, N_CLEAN, tables, REF)
            chosen.append(None if d["floor"] is None else FLOORS.index(d["floor"]))
        picked = [i for i in chosen if i is not None]
        good = next((i for i, x in enumerate(p) if x <= 0.025), None)
        out.append(
            {
                "shape": name,
                "true_shares": [r4(x) for x in p],
                "p_chosen_share_above_target": r4(sum(p[i] > 0.05 for i in picked) / CLEAN_SIMS),
                "p_no_floor": r4(chosen.count(None) / CLEAN_SIMS),
                "first_floor_at_or_below_0.025": None if good is None else FLOORS[good],
                "p_chosen_at_or_before_it": None
                if good is None
                else r4(sum(i <= good for i in picked) / CLEAN_SIMS),
                "chosen_floor": {
                    str(FLOORS[i]): r4(picked.count(i) / CLEAN_SIMS) for i in sorted(set(picked))
                },
            }
        )
    return out


def draw_table(rng: np.random.Generator, n: int, p0: float, loss: float, gain: float) -> tuple:
    """(n11, n10, n01, n00), the first share the candidate floor's: n10 gains, n01 losses."""
    x = rng.multinomial(n, [p0 - loss, gain, loss, 1 - p0 - gain])
    return tuple(int(v) for v in x)


def guard_pass(rng: np.random.Generator, per_cell: int, churn: dict[str, tuple]) -> float:
    """P(ship) when the clean arm picks the first candidate floor and each named test draws its
    table from (p0, loss, gain); the other tests are unchanged."""
    n = per_cell * CELLS
    counts = {f: (N_CLEAN if f == REF else 0) for f in FLOORS}
    ok = 0
    for _ in range(GUARD_SIMS):
        tables = {f"{t}@{g}": (n, 0, 0, 0) for t in TYPES for g in GAMES}
        for name, (p0, loss, gain) in churn.items():
            tables[name] = draw_table(rng, n, p0, loss, gain)
        d = analysis.decide(counts, N_CLEAN, {FIRST: tables}, REF)
        ok += d["decision"] == "ship"
    return ok / GUARD_SIMS


def guard_power() -> dict:
    rng = np.random.default_rng(seed(EXP, "power/guard"))
    rows = []
    for m in SIZES:
        no_loss = {name: (0.5, 0.05, 0.05) for name in REACHABLE}
        rows.append(
            {
                "players_per_cell": m,
                "players_per_type": m * CELLS,
                "pass_no_net_loss_churn_0.10": r4(guard_pass(rng, m, no_loss)),
                "pass_loss_0.10": {
                    str(p0): r4(guard_pass(rng, m, {"W7.traps@80": (p0, 0.10, 0.0)}))
                    for p0 in (0.3, 0.5, 0.7, 0.9, 0.95)
                },
                "pass_loss_0.15_p0_0.5": r4(guard_pass(rng, m, {"W7.traps@80": (0.5, 0.15, 0.0)})),
                "pass_loss_0.20_p0_0.5": r4(guard_pass(rng, m, {"W7.traps@80": (0.5, 0.20, 0.0)})),
            }
        )
    chosen = next(r for r in rows if r["pass_no_net_loss_churn_0.10"] >= POWER)
    m = chosen["players_per_cell"]
    return {
        "criterion": "the smallest players a cell at which the guard passes with probability at "
        "least 0.90 when W4.missed and W7.traps at 80 games each churn 0.05 each way at recall 0.5",
        "level": analysis.GUARD_LEVEL,
        "grid": rows,
        "chosen_players_per_cell": m,
        "registered_players_per_cell": analysis.GUARD_PER_CELL,
        "sensitivity_at_chosen": {
            "churn_0.20_no_net_loss": r4(
                guard_pass(rng, m, {name: (0.5, 0.10, 0.10) for name in REACHABLE})
            ),
            "churn_0.10_net_loss_0.05": r4(
                guard_pass(rng, m, {name: (0.5, 0.075, 0.025) for name in REACHABLE})
            ),
            "all_ten_tests_churn_0.10": r4(
                guard_pass(rng, m, {f"{t}@{g}": (0.5, 0.05, 0.05) for t in TYPES for g in GAMES})
            ),
        },
        "exp0001_six_a_type_unchanged_recall_5_of_6": newcombe_six(),
        "at_level_0.80": level_080(rng, m),
    }


def level_080(rng: np.random.Generator, per_cell: int) -> dict:
    """Why the level is not the template's 0.80: one test's pass rate at the margin (a loss of
    0.10, no gain) with the interval at 0.80, at the chosen size."""
    n = per_cell * CELLS
    out = {}
    for p0 in (0.3, 0.5, 0.7, 0.9, 0.95):
        ok = 0
        for _ in range(GUARD_SIMS):
            _, lo, _ = analysis.newcombe_paired(*draw_table(rng, n, p0, 0.10, 0.0), 0.80)
            ok += lo > -0.10
        out[str(p0)] = r4(ok / GUARD_SIMS)
    return out


def newcombe_six() -> dict:
    """K2's limit for this guard: EXP-0001's 6 players a type, nothing changed, 5 of 6 found."""
    d, lo, hi = analysis.newcombe_paired(5, 0, 0, 1, analysis.GUARD_LEVEL)
    return {"difference": r4(d), "newcombe": [r4(lo), r4(hi)], "holds": bool(lo > -0.10)}


def main() -> None:
    c = hold_cut(N_CLEAN)
    exact = {
        str(p): r4(stats.binom.cdf(c, N_CLEAN, p))
        for p in (0.01, 0.02, 0.025, 0.03, 0.035, 0.04, 0.045, 0.05)
    }
    out = {
        "experiment": EXP,
        "clean_players": N_CLEAN,
        "hold_cut": c,
        "p_hold_one_floor_by_true_share": exact,
        "clean_selection": clean_selection(),
        "guard": guard_power(),
    }
    print(json.dumps(out, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
