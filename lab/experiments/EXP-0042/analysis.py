"""EXP-0042: strong flaws in rare-chance keys go unranked (preregistration.md).

DRAFT, NOT RUNNABLE. The registered rule (`decide`, section 9) and its constants are fixed here so
that `power.py` calls the rule itself (ADR 0121, G9). The run needs a pipeline spec stage the
champion does not have yet: a per-key minimum evidence (`PipelineSpec.min_evidence`, section 3),
read by the ranking gate and the timeline alike. Until that Rust change merges, `main` refuses
to run, and section 10 has no hash. The run body (T2's planting on the fresh units, the clean
arm on the seven-key generator) is written with the spec field and reviewed before the freeze.
"""

from __future__ import annotations

import argparse
from collections.abc import Mapping

from scipy import stats as sps

from rematch_lab.stats import newcombe_paired

EXP_ID = "EXP-0042"
SCRATCH_NS = "EXP-0042/scratch"

# ---- the primary: T2's planting on the fresh dev units (sections 4, 7) ---------------------------
PRIMARY_KEYS = ("W4.missed", "W9b")
#: The least gain in the planted key's hit share that matters, per key (section 5).
MIN_GAIN = 0.10
#: Newcombe's paired interval, two-sided; the primary reads its lower end.
PRIMARY_LEVEL = 0.95

# ---- the guard: D3's clean players (sections 4, 7) -----------------------------------------------
#: The largest increase in the 30-game clean share we accept (section 5).
GUARD_MARGIN = 0.01
#: Clopper-Pearson, two-sided; the guard reads its upper end (one-sided 0.025).
GUARD_LEVEL = 0.95
GAMES = 30
SECONDARY_GAMES = 60
BANDS = ("B1", "B2", "B3")
DISPERSIONS = ("none", "de1.5")
CELLS = tuple((b, d) for b in BANDS for d in DISPERSIONS)
#: Clean players a cell (power.json `guard.size`, section 6).
CLEAN_PER_CELL = 768
CLEAN_N = CLEAN_PER_CELL * len(CELLS)

#: The minimum evidence for W4.missed and W9b, in chances (section 3). The champion's is 40
#: (`constants.rs`); the candidate is 0; the frontier reads every value of the grid.
CHAMPION_MIN_EVIDENCE = 40
CANDIDATE = 0
GRID = (0, 5, 10, 15, 20, 25, 30, 35)

SHIP = "ship"
REACHABLE = "reachable, not by the candidate"
OUT_OF_REACH = "out of reach"
OUTCOMES = (SHIP, REACHABLE, OUT_OF_REACH)

Table = tuple[int, int, int, int]


def clopper_pearson(k: int, n: int, level: float) -> tuple[float, float]:
    """The exact two-sided interval of a binomial share."""
    if n <= 0 or not 0 <= k <= n:
        raise ValueError("a share needs 0 <= k <= n and n > 0")
    a = (1 - level) / 2
    lo = 0.0 if k == 0 else float(sps.beta.ppf(a, k, n - k + 1))
    hi = 1.0 if k == n else float(sps.beta.ppf(1 - a, k + 1, n - k))
    return lo, hi


def primary_holds(table: tuple[int, int, int, int]) -> bool:
    """One key's paired hits, (both, challenger only, champion only, neither): the Newcombe lower
    end of challenger minus champion lies strictly above `MIN_GAIN`."""
    n11, n10, n01, n00 = table
    if n11 + n10 + n01 + n00 == 0:
        return False
    _, lo, _ = newcombe_paired(n11, n10, n01, n00, PRIMARY_LEVEL)
    return lo > MIN_GAIN


def guard_holds(new_flags: int, n: int) -> bool:
    """The clean players flagged by the challenger and not the champion: the Clopper-Pearson upper
    end of their share lies strictly below `GUARD_MARGIN` (it bounds the D3 increase, math.md
    Result 4)."""
    return clopper_pearson(new_flags, n, GUARD_LEVEL)[1] < GUARD_MARGIN


def point_gain(table: Table) -> float:
    """Challenger minus champion in the planted key's hit share, on the point estimates."""
    n11, n10, n01, n00 = table
    return (n10 - n01) / (n11 + n10 + n01 + n00)


def reaches(primary: Mapping[str, Table], new_flags: int, n: int) -> bool:
    """A frontier point reaches (section 9): both keys' point gains are at least `MIN_GAIN`, and
    its point share of newly flagged clean players is at most `GUARD_MARGIN`."""
    return (all(point_gain(primary[k]) >= MIN_GAIN for k in PRIMARY_KEYS)
            and new_flags / n <= GUARD_MARGIN)


def decide(primary: Mapping[int, Mapping[str, Table]], new_flags: Mapping[int, int], n: int) -> str:
    """Section 9. `primary[m][key]` is the key's paired hit table at minimum evidence `m` against
    the champion; `new_flags[m]` the clean players flagged at `m` and not by the champion.

    Ship: the candidate's two primaries and its guard hold. Reachable, not by the candidate: it
    does not ship, and some grid point reaches on its point estimates. Out of reach: neither."""
    c = CANDIDATE
    if all(primary_holds(primary[c][k]) for k in PRIMARY_KEYS) and guard_holds(new_flags[c], n):
        return SHIP
    if any(reaches(primary[m], new_flags[m], n) for m in GRID):
        return REACHABLE
    return OUT_OF_REACH


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--scratch", action="store_true")
    ap.parse_args(argv)
    raise SystemExit(
        "EXP-0042 is a draft: the run needs PipelineSpec.min_evidence (section 3), not built yet"
    )


if __name__ == "__main__":
    main()
