"""EXP-0042's math_check (math.md): Results 1 to 4 on dense numeric grids and a seeded
simulation, and the quoted numbers from the band rows, `dev/diagnosis.json` and `power.json`.

Standard library only: the identities are checked on grids, not with sympy (each check says so).
Each check prints `PASS  <name>: <values>` or `FAIL  <name>: <detail>`; the script exits 1 if any
fails. The claims of decision.md, summary.md and plain.md cite its PASS lines.

    python math_check.py > math_check.out
"""

from __future__ import annotations

import json
import math
import random
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
FAILURES: list[str] = []

FLOOR = 0.02  # RANK_MIN_EXCESS_PER_GAME
MIN_EVIDENCE = 40.0  # constants.rs, W4.missed and W9b
PRIOR_GAMES = 2.0  # the champion's prior cap
#: T2's dev reference rows (reference.json sha256 90348765…, PR #243; the same as power.py's
#: ROWS): share of games with a chance, mean chances in such a game, median, EPL per event.
ROWS = {
    "W4.missed": {
        "B1": (10919 / 36175, 3.232713618463229, 0.11386378452457105, 0.20322668208235026),
        "B2": (8788 / 37085, 2.776172052799272, 0.09069111151549471, 0.2057910710417626),
        "B3": (7169 / 38359, 2.5928302413167805, 0.07604978084975081, 0.18887956600279748),
    },
    "W9b": {
        "B1": (757 / 36175, 4.463672391017173, 0.14033709338281974, 0.35316174399865224),
        "B2": (1277 / 37085, 6.012529365700861, 0.11509845193578097, 0.3381664472173263),
        "B3": (2180 / 38359, 7.270642201834862, 0.09672359880084123, 0.32434344713702573),
    },
}


def check(name: str, ok: bool, detail: str = "") -> None:
    print(f"{'PASS' if ok else 'FAIL'}  {name}{': ' + detail if detail else ''}")
    if not ok:
        FAILURES.append(name)


def chances_per_game(key: str, band: str) -> float:
    f, lam, _, _ = ROWS[key][band]
    return f * lam


def max_excess(key: str, band: str) -> float:
    """Result 1: the excess at a rate of 1, (1 - median) c e."""
    _, _, med, epl = ROWS[key][band]
    return (1 - med) * chances_per_game(key, band) * epl


def least_rate(key: str, band: str) -> float:
    """Result 1: the rate whose excess is the floor, median + F / (c e)."""
    _, _, med, epl = ROWS[key][band]
    return med + FLOOR / (chances_per_game(key, band) * epl)


def games_to_gate(key: str, band: str) -> int:
    """Result 2: the games at which c a game reach the minimum evidence."""
    return math.ceil(MIN_EVIDENCE / chances_per_game(key, band))


def prior_weight_bound(games: int) -> float:
    """Result 3: the prior's largest weight in the posterior mean."""
    return PRIOR_GAMES / (games + PRIOR_GAMES)


def results() -> None:
    rng = random.Random(20261206)
    # Result 1 (numeric grid): the excess never exceeds (1 - m) c e, and is F at the least rate.
    worst = 0.0
    for _ in range(20000):
        m, theta = rng.random(), rng.random()
        c, e = rng.uniform(0.01, 30), rng.uniform(0.01, 1)
        excess = max(0.0, theta - m) * c * e
        worst = max(worst, excess - (1 - m) * c * e)
        star = m + FLOOR / (c * e)
        worst = max(worst, abs(max(0.0, star - m) * c * e - FLOOR) - 1e-12)
    check("Result 1: the floor's bound (grid)", worst <= 1e-12, f"{worst:.1e}")
    # Result 2 (exact): ceil(M / c) games meet the gate, one fewer does not.
    ok = True
    for _ in range(20000):
        c = rng.uniform(0.01, 30)
        g = math.ceil(MIN_EVIDENCE / c)
        ok &= g * c >= MIN_EVIDENCE - 1e-9 and (g - 1) * c < MIN_EVIDENCE
    check("Result 2: the gate in games (grid)", ok)
    # Result 3 (numeric grid): with n0' = min(n0, 2 n / G) the prior's weight n0' / (n0' + n)
    # is at most 2 / (G + 2).
    worst = -1.0
    for _ in range(20000):
        games, n, n0 = rng.randint(1, 500), rng.uniform(0.01, 5000), rng.uniform(1, 600)
        strength = min(n0, PRIOR_GAMES * n / games)
        worst = max(worst, strength / (strength + n) - prior_weight_bound(games))
    check("Result 3: the prior's weight (grid)", worst <= 1e-12, f"{worst:.1e}")
    # Result 4 (seeded simulation): with the interval and the floor fixed, the flags at a lower
    # minimum evidence contain those at a higher one, so the newly flagged are nested.
    grid = (0, 5, 10, 15, 20, 25, 30, 35, 40)
    nested = True
    for _ in range(20000):
        chances = rng.randint(0, 80)
        passes = rng.random() < 0.3  # the interval and the floor, held fixed
        flags = [passes and chances >= m for m in grid]
        nested &= all(a or not b for a, b in zip(flags, flags[1:], strict=False))
    check("Result 4: lower gates only add flags (simulation)", nested)


#: The numbers decision.md, summary.md, plain.md and math.md quote, at the rounding they quote.
QUOTED = {
    "N1 W4.missed B2 chances a game": 0.6579,
    "N1 W9b B1 chances a game": 0.0934,
    "N1 W9b B2 chances a game": 0.2070,
    "N2 W9b B2 excess at rate one": 0.0620,
    "N2 W9b B1 excess at rate one": 0.0284,
    "N3 W9b B2 least rate": 0.4008,
    "N3 W4.missed B2 least rate": 0.2384,
    "N4 W4.missed B2 games to the gate": 61,
    "N4 W9b B2 games to the gate": 194,
    "N4 chances a game the gate needs in thirty games": 1.3333,
    "N5 prior weight at thirty games": 0.0625,
}


def quoted(name: str, value: float) -> None:
    want = QUOTED[name]
    ok = round(value, 4) == want if isinstance(want, float) else value == want
    check(name, ok, f"{value:.4f}" if isinstance(want, float) else f"{value}")


def numbers() -> None:
    for key, band in (("W4.missed", "B2"), ("W9b", "B1"), ("W9b", "B2")):
        quoted(f"N1 {key} {band} chances a game", chances_per_game(key, band))
    quoted("N2 W9b B2 excess at rate one", max_excess("W9b", "B2"))
    quoted("N2 W9b B1 excess at rate one", max_excess("W9b", "B1"))
    quoted("N3 W9b B2 least rate", least_rate("W9b", "B2"))
    quoted("N3 W4.missed B2 least rate", least_rate("W4.missed", "B2"))
    quoted("N4 W4.missed B2 games to the gate", games_to_gate("W4.missed", "B2"))
    quoted("N4 W9b B2 games to the gate", games_to_gate("W9b", "B2"))
    quoted("N4 chances a game the gate needs in thirty games", MIN_EVIDENCE / 30)
    quoted("N5 prior weight at thirty games", prior_weight_bound(30))

    d = json.loads((HERE / "dev" / "diagnosis.json").read_text(encoding="utf-8"))
    published = all(v["n"] == v["published"]["n"]
                    and abs(v["champion"]["credit"] - v["published"]["detected"]) < 5e-6
                    for v in d["keys"].values())
    total = sum(v["champion"]["credit"] * v["n"] for v in d["keys"].values()) / sum(
        v["n"] for v in d["keys"].values())
    check("N6 the replica reproduces #243", published and d["reproduces_published"]
          and abs(total - d["published_value"]) < 5e-6, f"{total:.6f}")
    # The floor stops no plant the gate lets through (W4.missed and W9b).
    only_floor = sum(n for k in ("W4.missed", "W9b") for s, n in d["keys"][k]["fails"].items()
                     if "floor" in s and "min_evidence" not in s)
    check("N7 every floor stop is a gate stop too", only_floor == 0, f"{only_floor}")
    gates = all(d["keys"][k]["claimable"] == d["keys"][k]["passes"]["min_evidence"]
                for k in ("W4.missed", "W9b", "W5", "W7.traps"))
    check("N8 the gate is the champion's only stop on four keys", gates)

    p = json.loads((HERE / "power.json").read_text(encoding="utf-8"))
    front = p["frontier_30"]
    rising = all(front[str(a)] >= front[str(b)] for a, b in zip((0, 10, 20, 30), (10, 20, 30, 35)))
    check("N9 the clean rise falls as the gate rises", rising, f"{front['0']:.4f}")
    reaches = [m for m in (0, 5, 10, 15, 20, 25, 30, 35)
               if front[str(m)] <= 0.01 and all(
                   p["hit_by_min_evidence"][k][str(m)] - p["hit_by_min_evidence"][k]["40"] >= 0.10
                   for k in ("W4.missed", "W9b"))]
    check("N10 no grid value reaches at the model", reaches == [], f"{len(reaches)}")


if __name__ == "__main__":
    results()
    numbers()
    print(f"{'FAIL' if FAILURES else 'PASS'}: {len(FAILURES)} failed {', '.join(FAILURES)}".rstrip())
    sys.exit(1 if FAILURES else 0)
