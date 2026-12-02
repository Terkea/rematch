"""EXP-0013's champion/challenger rule (rematch_lab.arena, ADR 0109): D3, the share of clean
players shown a ranked weakness, on the registered clean players (seed namespace EXP-0013).

EXP-0013 measured one version (preregistration.md, section 9). Section 0 registered what the
arena does with it: the guard of the ranking experiments (EXP-0010, EXP-0026), comparing the 30-
and 60-game shares of a challenger with the champion's on the same seeds. Lower is better.

- clean_flagged_30 (primary): the share flagged at 30 games, the first eligible build.
- clean_flagged_60 (guard): the share at 60 games, where W4.missed, W7.traps and W5 have cleared
  their minimum evidence and can flag (math.md, Result 7). The 30-game share cannot see them.

The rule is EXP-0002's for a share without per-player flags: each side's Wilson interval, and the
MOVER interval of the challenger minus the champion (rematch_lab.stats.mover), each at 1 - 0.05/2
(Bonferroni over the two). Worse when it lies wholly above 0, better when wholly below.
results.json keeps the counts, not each player's flag, so the intervals are unpaired: the positive
correlation of two versions on the same seeds is ignored, which errs towards "no clear
difference", never towards a verdict. A ranking experiment that needs more power than this
registers its own paired rule.

How small a change it can see: on the champion's own record (774 players a side) the interval of
a difference of zero is about plus or minus 0.041 at 30 games and 0.054 at 60, so a challenger
that moves either share by less than that reads "no clear difference". EXP-0010 and EXP-0026 may
therefore need their own paired rule.
"""

from __future__ import annotations

from typing import Any

from rematch_lab import stats

# analysis.py was frozen before this rule and takes only --out (preregistration.md, section 10), so
# the arena passes it no --algorithm; it records the cli's algorithm_id, which the arena checks.
ALGORITHM_FLAG = False
CHECKPOINTS = {"30": "primary", "60": "guard"}
LEVEL = 1 - 0.05 / 2

METRICS = [
    {
        "name": f"clean_flagged_{g}",
        "role": role,
        "label": f"Clean players shown a ranked weakness, {g} games",
        "better": "lower",
    }
    for g, role in CHECKPOINTS.items()
]


def _r(x: float) -> float:
    return round(x, 6)


def measure(results: dict[str, Any]) -> dict[str, Any]:
    rows = [results["primary"], *results["confirmatory"]]
    by_games = {str(r["games"]): [r["flagged"], r["players"]] for r in rows}
    return {g: by_games[g] for g in CHECKPOINTS}


def _share(counts: list[int]) -> tuple[float, tuple[float, float]]:
    k, n = counts
    return k / n, stats.wilson(k, n, LEVEL)


def metrics(m: dict[str, Any]) -> dict[str, Any]:
    out = {}
    for g in CHECKPOINTS:
        p, (lo, hi) = _share(m[g])
        out[f"clean_flagged_{g}"] = {
            "value": _r(p),
            "interval": [_r(lo), _r(hi)],
            "level": LEVEL,
            "n": m[g][1],
        }
    return out


def compare(champion: dict[str, Any], challenger: dict[str, Any]) -> dict[str, Any]:
    out = {}
    for g in CHECKPOINTS:
        if champion[g][1] != challenger[g][1]:
            raise ValueError("EXP-0013: the two runs do not have the same players")
        pa, ca = _share(champion[g])
        pb, cb = _share(challenger[g])
        d, lo, hi = stats.mover(pb, cb, pa, ca)
        out[f"clean_flagged_{g}"] = {
            "effect": _r(d),
            "interval": [_r(lo), _r(hi)],
            "level": LEVEL,
            "verdict": stats.verdict(lo, hi, "lower"),
        }
    return out
