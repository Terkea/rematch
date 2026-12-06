"""The interval rules the arena compares versions with (ADR 0109).

- `wilson(k, n, level)`: the Wilson score interval of a share.
- `newcombe_paired(n11, n10, n01, n00, level)`: Newcombe (1998) method 10, the interval of the
  difference of two paired shares; the first share is the challenger's, (n11 + n10) / n.
- `mover(d1, ci1, d2, ci2)`: the MOVER interval of d1 - d2 from two independent estimates and
  their intervals (Zou and Donner 2008); conservative when the two are positively correlated.
- `distance_interval(c, ci, target)`: the interval of |c - target| from an interval of c.
- `verdict(lo, hi, better)`: better, worse or no clear difference, from an interval of the
  challenger minus the champion.

The tournament's (ADR 0120, section 2; no vendored skill covers them):

- `holm(pvals, alpha, m)`: Holm's step-down, family-wise at `alpha` over `m` tests (by default
  the p-values given; a tournament passes every candidate ever listed, the untested ones as 1).
- `bh(pvals, q, m)`: Benjamini-Hochberg's step-up, false discovery rate `q` over `m` tests.
- `paired_bootstrap_p(a, b, seed=, n=)`: the two-sided p-value of mean(a - b) = 0 from `n`
  resamples of the centred paired differences, with a fixed seed (NumPy, imported on use).
- `pareto_front(rows, senses)`: the indices of the rows no other row dominates.

Standard library only, but for the bootstrap.
"""

from __future__ import annotations

import math
from statistics import NormalDist

BETTER = "better"
WORSE = "worse"
NO_CLEAR = "no clear difference"


def z_of(level: float) -> float:
    """The two-sided normal quantile of a confidence level."""
    return NormalDist().inv_cdf(1 - (1 - level) / 2)


def wilson(k: float, n: float, level: float) -> tuple[float, float]:
    if n <= 0:
        raise ValueError("a share needs n > 0")
    z = z_of(level)
    p = k / n
    den = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / den
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return max(0.0, centre - half), min(1.0, centre + half)


def newcombe_paired(
    n11: int, n10: int, n01: int, n00: int, level: float
) -> tuple[float, float, float]:
    n = n11 + n10 + n01 + n00
    p1 = (n11 + n10) / n
    p2 = (n11 + n01) / n
    l1, u1 = wilson(n11 + n10, n, level)
    l2, u2 = wilson(n11 + n01, n, level)
    den = math.sqrt((n11 + n10) * (n01 + n00) * (n11 + n01) * (n10 + n00))
    phi = (n11 * n00 - n10 * n01) / den if den > 0 else 0.0
    d = p1 - p2
    lo = d - math.sqrt(max((p1 - l1) ** 2 - 2 * phi * (p1 - l1) * (u2 - p2) + (u2 - p2) ** 2, 0))
    hi = d + math.sqrt(max((u1 - p1) ** 2 - 2 * phi * (u1 - p1) * (p2 - l2) + (p2 - l2) ** 2, 0))
    return d, lo, hi


def mover(
    d1: float, ci1: tuple[float, float], d2: float, ci2: tuple[float, float]
) -> tuple[float, float, float]:
    (l1, u1), (l2, u2) = ci1, ci2
    d = d1 - d2
    lo = d - math.sqrt((d1 - l1) ** 2 + (u2 - d2) ** 2)
    hi = d + math.sqrt((u1 - d1) ** 2 + (d2 - l2) ** 2)
    return d, lo, hi


def distance_interval(
    c: float, ci: tuple[float, float], target: float
) -> tuple[float, tuple[float, float]]:
    lo, hi = ci
    d = abs(c - target)
    if lo >= target:
        return d, (lo - target, hi - target)
    if hi <= target:
        return d, (target - hi, target - lo)
    return d, (0.0, max(target - lo, hi - target))


def verdict(lo: float, hi: float, better: str) -> str:
    """`better` is "higher" or "lower": the direction in which the challenger's change is good."""
    if better not in ("higher", "lower"):
        raise ValueError(f"better is higher or lower, not {better}")
    if lo > 0:
        return BETTER if better == "higher" else WORSE
    if hi < 0:
        return WORSE if better == "higher" else BETTER
    return NO_CLEAR


# ---- the tournament (ADR 0120, section 2) --------------------------------------------------------


def _padded(pvals: list[float], m: int | None) -> tuple[list[float], int]:
    m = len(pvals) if m is None else m
    if m < len(pvals):
        raise ValueError(f"m is {m}, fewer than the {len(pvals)} p-values given")
    if any(not 0 <= p <= 1 for p in pvals):
        raise ValueError("a p-value lies in [0, 1]")
    return list(pvals), m


def holm(pvals: list[float], alpha: float = 0.05, m: int | None = None) -> list[bool]:
    """Holm's step-down: in ascending order, the i-th smallest (from 0) is rejected while it is at
    most alpha / (m - i); the first that is not stops it. `m` counts the tests ever planned, the
    untested ones as p = 1 (they come last, so they never reject)."""
    ps, m = _padded(pvals, m)
    order = sorted(range(len(ps)), key=lambda i: ps[i])
    out = [False] * len(ps)
    for rank, i in enumerate(order):
        if ps[i] > alpha / (m - rank):
            break
        out[i] = True
    return out


def bh(pvals: list[float], q: float = 0.05, m: int | None = None) -> list[bool]:
    """Benjamini-Hochberg's step-up: the largest rank k (from 1) whose p-value is at most k q / m
    rejects every p-value up to it. `m` as in `holm`."""
    ps, m = _padded(pvals, m)
    order = sorted(range(len(ps)), key=lambda i: ps[i])
    k = 0
    for rank, i in enumerate(order, start=1):
        if ps[i] <= rank * q / m:
            k = rank
    out = [False] * len(ps)
    for i in order[:k]:
        out[i] = True
    return out


def paired_bootstrap_p(
    a: list[float], b: list[float], *, seed: int, n: int = 10_000
) -> float:
    """The two-sided p-value of mean(a - b) = 0: the share of `n` resamples of the centred
    differences whose mean is at least as far from 0 as the observed mean, counted with the
    observed one, (1 + hits) / (n + 1). Resampled in blocks, so memory stays small."""
    import numpy as np

    if len(a) != len(b):
        raise ValueError("a paired bootstrap needs the same units on both sides")
    if not a:
        raise ValueError("a paired bootstrap needs at least one unit")
    if n < 1:
        raise ValueError("a bootstrap needs at least one resample")
    d = np.asarray(a, dtype=float) - np.asarray(b, dtype=float)
    if not np.isfinite(np.asarray(a, dtype=float)).all() or not np.isfinite(
        np.asarray(b, dtype=float)
    ).all():
        raise ValueError("a paired bootstrap needs finite values (no NaN or infinity)")
    observed = abs(float(d.mean()))
    centred = d - d.mean()
    rng = np.random.default_rng(seed)
    units = len(d)
    block = max(1, 2_000_000 // units)
    hits = 0
    done = 0
    # A float tolerance, so a resample whose mean equals the observed one in exact arithmetic counts.
    tol = 1e-12 * max(1.0, observed)
    while done < n:
        rows = min(block, n - done)
        idx = rng.integers(0, units, size=(rows, units))
        means = np.abs(centred[idx].mean(axis=1))
        hits += int((means >= observed - tol).sum())
        done += rows
    return (1 + hits) / (n + 1)


SENSES = ("min", "max")


def pareto_front(rows: list[dict[str, float]], senses: dict[str, str]) -> list[int]:
    """The indices, in order, of the rows that no other row dominates: at least as good on every
    KPI of `senses` ("min" or "max") and strictly better on one. Equal rows are both kept."""
    if not senses:
        raise ValueError("a Pareto front needs at least one KPI")
    bad = [k for k, s in senses.items() if s not in SENSES]
    if bad:
        raise ValueError(f"a sense is min or max: {', '.join(bad)}")
    sign = {k: (1.0 if s == "max" else -1.0) for k, s in senses.items()}
    scored = [{k: sign[k] * float(row[k]) for k in senses} for row in rows]
    if any(not math.isfinite(v) for row in scored for v in row.values()):
        raise ValueError("a Pareto front needs finite values (no NaN or infinity)")

    def dominates(x: dict[str, float], y: dict[str, float]) -> bool:
        return all(x[k] >= y[k] for k in senses) and any(x[k] > y[k] for k in senses)

    return [
        i
        for i, row in enumerate(scored)
        if not any(dominates(other, row) for j, other in enumerate(scored) if j != i)
    ]
