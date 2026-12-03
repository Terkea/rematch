"""EXP-0039's power analysis (preregistration.md, section 6): the section 9 rule, `decide` in
analysis.py, on simulated counts. No algorithm is called.

1. The clean arm, exact. At one floor the count of 1,536 clean players flagged is binomial (or
   Poisson-binomial over the cells, EXP-0038 math.md Result 4), and EXP-0013's hold is a function
   of it, so the chance that a floor whose true share is p is held is B(c*; 1536, p). The size is
   the smallest number of players a cell at which that chance is at least 0.80 at p = 0.035 for
   every larger size up to 400 a cell (a stable size: the binomial's power saw-tooths in n).
2. The clean arm across the grid, simulated. A clean player's flags are coupled across floors
   (math.md, Result 3) and are bounded below by the flags no W1 and W9b floor moves (Result 4).
   Each player draws one uniform u; they are flagged at floor f when u < p0 + w(f), where p0 is
   the unmoved share and w(f) the part W1 and W9b add. Shapes of w start at 0.126 at the reference
   (EXP-0038's 0.147 less 0.021) and p0 is 0.021 or 0.026 (EXP-0038 math.md, Result 9a). Each is
   decided by `decide` with a guard that always holds: the chance that the chosen floor's true
   share is above 0.05 (Result 5: at most 0.025 whatever the shape), the chance that no floor is
   chosen, and where the chosen floors fall.
3. The guard, simulated. One flaw type's paired table at the chosen floor is drawn from a
   multinomial: recall p0 at the reference floor, a share `loss` of players found at the
   reference and not at the floor, and a share `gain` the other way. `decide` is called with a
   clean count that makes the first candidate floor the chosen one, and "ship" is a pass. The
   guard's size is the smallest number of players a type (a multiple of the 6 cells) at which the
   full guard passes with probability at least 0.90 when all four tests churn by 0.10 with no net
   loss at recall 0.5, and a test whose recall falls by the margin passes at most 0.10 of the time
   at every recall simulated (Newcombe's interval is approximate, and at 25 a cell it is not);
   its power against larger losses is reported beside it.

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
_spec = importlib.util.spec_from_file_location("exp0039_analysis", HERE / "analysis.py")
assert _spec is not None and _spec.loader is not None
analysis = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(analysis)

EXP = "EXP-0039"
CELLS = 6
N_CLEAN = analysis.CLEAN_PER_CELL * CELLS
FLOORS = list(analysis.GRID)
REF = FLOORS[0]
FIRST = FLOORS[1]
TESTS = [f"{t}@{g}" for t in analysis.GUARD_TYPES for g in analysis.GUARD_GAMES]
CLEAN_SIMS = 4_000
GUARD_SIMS = 4_000
SIZE_SHARE = 0.035  # the true share at which the clean arm is sized (section 6)
SIZE_POWER = 0.80
MAX_PER_CELL = 400
SIZES = [15, 20, 25, 30, 35, 40]  # guard players a type and cell
POWER = 0.90
MARGIN_SIZE = 0.10  # the largest pass rate allowed to a test whose recall falls by the margin
W_REF = 0.126  # W1 and W9b's part at the reference: EXP-0038's 0.147 less W5's 0.021
UNMOVED = (0.021, 0.026)  # EXP-0038 math.md, Result 9a: 16 and 20 of 774


def r4(x: float) -> float:
    return round(float(x), 4)


def hold_cut(n: int) -> int:
    """c*: the largest count EXP-0013's rule holds at n players."""
    return max(x for x in range(n + 1) if analysis.clean_holds(x, n))


def clean_size() -> dict:
    """The smallest stable players a cell with power SIZE_POWER at SIZE_SHARE, by the exact
    binomial law (the hold cut from Clopper-Pearson, which is monotone in x)."""

    def cut(n: int) -> int:
        xs = np.arange(n + 1)
        held = xs[stats.beta.ppf(0.975, xs + 1, n - xs) <= analysis.TARGET]
        return int(held.max()) if held.size else -1  # -1: no count holds, power 0

    ok = [
        stats.binom.cdf(cut(6 * m), 6 * m, SIZE_SHARE) >= SIZE_POWER
        for m in range(1, MAX_PER_CELL + 1)
    ]
    stable = next(m for m in range(1, MAX_PER_CELL + 1) if all(ok[m - 1 :]))
    return {
        "criterion": "the smallest players a cell m such that B(c*; 6 m', 0.035) >= 0.80 for "
        f"every m' from m to {MAX_PER_CELL}",
        "chosen_players_per_cell": stable,
        "registered_players_per_cell": analysis.CLEAN_PER_CELL,
    }


def shapes() -> dict[str, list[float]]:
    """True clean shares along the grid: the unmoved share p0 plus W1 and W9b's part."""
    k = len(FLOORS) - 1
    w = {
        "linear to 0": [W_REF * (1 - i / k) for i in range(k + 1)],
        "fast: halves every step": [W_REF * 0.5**i for i in range(k + 1)],
        "slow: linear to 0.02": [W_REF + (0.02 - W_REF) * i / k for i in range(k + 1)],
    }
    out = {}
    for p0 in UNMOVED:
        for name, part in w.items():
            out[f"{name}, unmoved {p0}"] = [p0 + x for x in part]
    out["at the edge: 0.051 from the third floor"] = [0.147, 0.1] + [0.051] * (k - 1)
    out["unmoved 0.045, W1 and W9b to 0"] = [0.045 + x for x in w["linear to 0"]]
    return out


def no_guard_failure() -> dict[float, dict[str, tuple[int, int, int, int]]]:
    """Every test unchanged and found by everyone: the guard holds at every floor."""
    unchanged = (analysis.GUARD_PER_CELL * CELLS, 0, 0, 0)
    return {f: {t: unchanged for t in TESTS} for f in FLOORS}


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
        out.append(
            {
                "shape": name,
                "true_shares": [r4(x) for x in p],
                "p_chosen_share_above_target": r4(sum(p[i] > 0.05 for i in picked) / CLEAN_SIMS),
                "p_no_floor": r4(chosen.count(None) / CLEAN_SIMS),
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
        tables = {t: (n, 0, 0, 0) for t in TESTS}
        for name, (p0, loss, gain) in churn.items():
            tables[name] = draw_table(rng, n, p0, loss, gain)
        d = analysis.decide(counts, N_CLEAN, {FIRST: tables}, REF)
        ok += d["decision"] == "ship"
    return ok / GUARD_SIMS


def guard_power() -> dict:
    rng = np.random.default_rng(seed(EXP, "power/guard"))
    rows = []
    for m in SIZES:
        rows.append(
            {
                "players_per_cell": m,
                "players_per_type": m * CELLS,
                "pass_all_four_churn_0.10": r4(
                    guard_pass(rng, m, {t: (0.5, 0.05, 0.05) for t in TESTS})
                ),
                "pass_loss_0.10": {
                    str(p0): r4(guard_pass(rng, m, {"W1@80": (p0, 0.10, 0.0)}))
                    for p0 in (0.3, 0.5, 0.7, 0.9, 0.95)
                },
                "pass_loss_0.15_p0_0.5": r4(guard_pass(rng, m, {"W1@80": (0.5, 0.15, 0.0)})),
                "pass_loss_0.20_p0_0.5": r4(guard_pass(rng, m, {"W1@80": (0.5, 0.20, 0.0)})),
            }
        )
    chosen = next(
        r
        for r in rows
        if r["pass_all_four_churn_0.10"] >= POWER and max(r["pass_loss_0.10"].values()) <= MARGIN_SIZE
    )
    m = chosen["players_per_cell"]
    return {
        "criterion": "the smallest players a cell at which the guard passes with probability at "
        "least 0.90 when all four tests churn 0.05 each way at recall 0.5, and a test at the "
        "margin passes at most 0.10 of the time at every recall simulated",
        "level": analysis.GUARD_LEVEL,
        "grid": rows,
        "chosen_players_per_cell": m,
        "registered_players_per_cell": analysis.GUARD_PER_CELL,
        "sensitivity_at_chosen": {
            "all_four_churn_0.20_no_net_loss": r4(
                guard_pass(rng, m, {t: (0.5, 0.10, 0.10) for t in TESTS})
            ),
            "all_four_churn_0.10_net_loss_0.05": r4(
                guard_pass(rng, m, {t: (0.5, 0.075, 0.025) for t in TESTS})
            ),
            "all_four_churn_0.10_recall_0.8": r4(
                guard_pass(rng, m, {t: (0.8, 0.05, 0.05) for t in TESTS})
            ),
        },
    }


def main() -> None:
    c = hold_cut(N_CLEAN)
    exact = {
        str(p): r4(stats.binom.cdf(c, N_CLEAN, p))
        for p in (0.021, 0.026, 0.03, 0.035, 0.04, 0.045, 0.05)
    }
    out = {
        "experiment": EXP,
        "clean_players": N_CLEAN,
        "hold_cut": c,
        "clean_size": clean_size(),
        "p_hold_one_floor_by_true_share": exact,
        "clean_selection": clean_selection(),
        "guard": guard_power(),
    }
    print(json.dumps(out, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
