"""EXP-0040's champion/challenger rule (rematch_lab.arena, ADR 0109): W5's false flags on clean
players and its recall on W5-flawed players, on the registered players (seed namespace EXP-0040).

Each version is read from its own rule: the `reference` arm of `results.json`, the facts as they
are, through that version's cli (the `candidate` arm is the run's emulation and is not read).

- w5_clean_flagged_30 (primary): the share of the 12,288 clean players with W5 ranked at 30
  games, the quantity the decision read. Lower is better.
- w5_recall_at_2_80 (guard): the share of the 3,840 W5-flawed players (0.06 points a game) with
  W5 in the top two at 80 games. Higher is better, and only a loss beyond the registered margin
  of 0.10 is worse, as in the decision's rule (preregistration.md, section 9).

The intervals are EXP-0013's for a share without per-player flags across versions: each side's
Wilson interval and the MOVER interval of the challenger minus the champion, at 1 - 0.05/2
(Bonferroni over the two). results.json keeps the counts per version, not each player's flag
across versions, so the intervals are unpaired and err towards "no clear difference". The
primary reads worse when its interval lies wholly above 0 and better when wholly below; the
guard reads worse when its interval lies wholly below -0.10 and better when wholly above 0.
"""

from __future__ import annotations

from typing import Any

from rematch_lab import stats

# analysis.py was frozen before this rule and takes only --out (preregistration.md, section 10), so
# the arena passes it no --algorithm; it records the cli's algorithm_id, which the arena checks.
ALGORITHM_FLAG = False
ARM = "reference"
LEVEL = 1 - 0.05 / 2
GUARD_MARGIN = 0.10  # the registered non-inferiority margin in recall at 2

METRICS = [
    {
        "name": "w5_clean_flagged_30",
        "role": "primary",
        "label": "Clean players with W5 ranked, 30 games",
        "better": "lower",
    },
    {
        "name": "w5_recall_at_2_80",
        "role": "guard",
        "label": "W5-flawed players with W5 in the top two, 80 games",
        "better": "higher",
    },
]


def _r(x: float) -> float:
    return round(x, 6)


def measure(results: dict[str, Any]) -> dict[str, Any]:
    w5 = results["clean"]["30"]["w5"][ARM]
    n11, _n10, n01, _n00 = results["guard"]["80"]["table"]
    n = sum(results["guard"]["80"]["table"])
    return {
        "w5_clean_flagged_30": [w5["flagged"], w5["players"]],
        "w5_recall_at_2_80": [n11 + n01, n],
    }


def _share(counts: list[int]) -> tuple[float, tuple[float, float]]:
    k, n = counts
    return k / n, stats.wilson(k, n, LEVEL)


def metrics(m: dict[str, Any]) -> dict[str, Any]:
    out = {}
    for name in ("w5_clean_flagged_30", "w5_recall_at_2_80"):
        p, (lo, hi) = _share(m[name])
        out[name] = {"value": _r(p), "interval": [_r(lo), _r(hi)], "level": LEVEL, "n": m[name][1]}
    return out


def compare(champion: dict[str, Any], challenger: dict[str, Any]) -> dict[str, Any]:
    out = {}
    for name in ("w5_clean_flagged_30", "w5_recall_at_2_80"):
        if champion[name][1] != challenger[name][1]:
            raise ValueError("EXP-0040: the two runs do not have the same players")
        pa, ca = _share(champion[name])
        pb, cb = _share(challenger[name])
        d, lo, hi = stats.mover(pb, cb, pa, ca)
        if name == "w5_recall_at_2_80":
            verdict = (
                stats.WORSE if hi < -GUARD_MARGIN else stats.BETTER if lo > 0 else stats.NO_CLEAR
            )
        else:
            verdict = stats.verdict(lo, hi, "lower")
        row = {"effect": _r(d), "interval": [_r(lo), _r(hi)], "level": LEVEL, "verdict": verdict}
        if name == "w5_recall_at_2_80":
            row["margin"] = GUARD_MARGIN
        out[name] = row
    return out
