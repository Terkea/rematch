"""EXP-0042's diagnosis (preregistration.md, section 0; math.md, Results 1 to 3): why the champion
misses P1's planted W4.missed and W9b flaws, on P1's own units only.

A planning transcription, not a measurement: the lab forbids deciding on a re-implementation,
and nothing here decides. It re-runs T2's first run's P1 (PR #243, `ns2_tables.plant_series` on
the namespace `T2/dev/first-run`, n = 2000) through a Python copy of the champion's estimate
(`priority.rs` `estimate_with_prior`, the champion's `PriorRule` and `PerKey {0.8, 0.02}`), the
ranking gate (`mapping.rs` `claimable_weakness`: `min_evidence_met`) and the focus
(`ns2.focus_key`: confidence at least 0.7, a focus state), and checks itself against #243's
published per-key numbers (`controls-3-plantable/results.json`). It then reads, for each planted
unit, which gate stops the planted key, and what the challenger (no minimum evidence for
W4.missed and W9b, section 3) would change, assuming the planted key's timeline state is a focus
state (math.md, A3: the timeline's own gate is part of the lever).

It reads only P1's 2,000 units, whose draws #243 already used. The units the experiment plants
(the pool less these 2,000, section 7) are never read here.

Standard library only, so it runs on the host:

    python dev/diagnosis.py <tables dir> > dev/diagnosis.json

where <tables dir> is `data/t2-ns2/dev/2026-02-2026-03/27b5dbe56ca7a4f3` (its `reference.json`
sha256 is #243's `90348765…`).
"""

from __future__ import annotations

import gzip
import hashlib
import json
import math
import sys
from collections import Counter, defaultdict
from datetime import UTC, datetime
from pathlib import Path

NS = "T2/dev/first-run"
N_UNITS = 2000
PLANTABLE = ("W4.missed", "W4.allowed", "W5", "W7.traps", "W9a", "W9b")  # ns2_tables.PLANTABLE
KEYS = ("W4.missed", "W4.allowed", "W5", "W6", "W7.traps", "W7.prep", "W9a", "W9b")
RARE = ("W4.missed", "W9b")
#: The minimum evidence for W4.missed and W9b the frontier reads (40 is the champion's).
GRID = (0, 5, 10, 15, 20, 25, 30, 35, 40)
FACTOR = 3.0  # plant_series: three times the band's p75
# constants.rs n0 and min_evidence, and the trainability rows B0..B3.
N0 = {"W4.missed": 40, "W4.allowed": 40, "W5": 30, "W6": 30, "W7.traps": 40, "W7.prep": 40,
      "W9a": 30, "W9b": 40}
MIN_EVIDENCE = {"W4.missed": 40, "W4.allowed": 40, "W5": 15, "W6": 15, "W7.traps": 40,
                "W7.prep": 40, "W9a": 20, "W9b": 40}
TRAIN = {"W4.missed": (1, .9, .7, .5), "W4.allowed": (1, .9, .7, .5), "W5": (.6, .8, .9, .9),
         "W6": (.2, .4, .6, .7), "W7.traps": (.7, .7, .5, .3), "W7.prep": (.1, .2, .4, .7),
         "W9a": (.5, .8, .9, .9), "W9b": (.5, .8, .9, .9)}
BANDS = ("B0", "B1", "B2", "B3")
HALF_LIFE = 60.0
PRIOR_GAMES = 2.0
MAX_DISPERSION = 10.0
SHAPE_FLOOR = 1e-3
LEVEL_TAIL = 0.1  # the 80% interval's lower tail
FLOOR = 0.02  # RANK_MIN_EXCESS_PER_GAME
FOCUS_MIN_CONFIDENCE = 0.7
FOCUS_STATES = {"emerging", "active", "improving", "relapsed"}
# #243's published P1, champion half (controls-3-plantable/results.json).
PUBLISHED = {"W4.allowed": (329, 1.0), "W4.missed": (313, 0.472843), "W5": (364, 0.733516),
             "W7.traps": (334, 0.802395), "W9a": (336, 1.0), "W9b": (195, 0.274359)}
PUBLISHED_VALUE = 0.749065


def _h(s: str) -> str:
    return hashlib.sha256(s.encode()).hexdigest()


def _cf(a: float, b: float, x: float) -> float:
    tiny = 1e-300
    c, d = 1.0, 1 - (a + b) * x / (a + 1)
    d = 1 / (d if abs(d) > tiny else tiny)
    h = d
    for m in range(1, 5000):
        for aa in (m * (b - m) * x / ((a + 2 * m - 1) * (a + 2 * m)),
                   -(a + m) * (a + b + m) * x / ((a + 2 * m) * (a + 2 * m + 1))):
            d = 1 + aa * d
            d = 1 / (d if abs(d) > tiny else tiny)
            c = 1 + aa / c
            c = c if abs(c) > tiny else tiny
            h *= d * c
        if abs(d * c - 1) < 1e-15:
            break
    return h


def ibeta(a: float, b: float, x: float) -> float:
    """The regularized incomplete beta I_x(a, b) (a continued fraction, Numerical Recipes 6.4)."""
    if x <= 0:
        return 0.0
    if x >= 1:
        return 1.0
    lb = math.lgamma(a + b) - math.lgamma(a) - math.lgamma(b) + a * math.log(x) + b * math.log1p(-x)
    if x < (a + 1) / (a + b + 2):
        return math.exp(lb) * _cf(a, b, x) / a
    return 1 - math.exp(lb) * _cf(b, a, 1 - x) / b


def beta_ppf(a: float, b: float, p: float) -> float:
    lo, hi = 0.0, 1.0
    for _ in range(90):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if ibeta(a, b, mid) < p else (lo, mid)
    return (lo + hi) / 2


def days(now: str, at: str) -> float:
    f = lambda s: datetime.strptime(s, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=UTC)  # noqa: E731
    return (f(now) - f(at)).total_seconds() / 86400


def estimate(key: str, pts: list[dict], games: int, now: str, row: dict) -> dict:
    """`estimate_with_prior` under the champion's prior rule, and the champion's flag inputs."""
    w = [(p["events"], p["opportunities"], 0.5 ** (max(0.0, days(now, p["played_at"])) / HALF_LIFE))
         for p in pts]
    k = sum(wi * e for e, _, wi in w)
    n = sum(wi * o for _, o, wi in w)
    n_u = sum(o for _, o, _ in w)
    k_u = sum(e for e, _, _ in w)
    if n > 0:
        s2 = sum(wi * wi * o for _, o, wi in w)
        rate = min(1.0, max(0.0, k / n))
        n_eff = n * n / s2
        var = rate * (1 - rate)
        g = [(e, o) for e, o, _ in w if o > 0]
        phi = 1.0
        if len(g) >= 2 and var > 0:
            phi = sum((e - o * rate) ** 2 / (o * var) for e, o in g) / (len(g) - 1)
            phi = min(MAX_DISPERSION, max(1.0, phi))
        n = n_eff / phi
        k = rate * n
    n0 = min(N0[key], PRIOR_GAMES * n / games) if games > 0 else N0[key]
    mu = row["pooledRate"]
    a = max(n0 * mu + k, SHAPE_FLOOR)
    b = max(n0 * (1 - mu) + n - k, SHAPE_FLOOR)
    mean = a / (a + b)
    low = min(beta_ppf(a, b, LEVEL_TAIL), mean)
    med = row["median"]
    excess = max(0.0, mean - med) * (n_u / games) * row["eplPerEvent"]
    return {"n_u": n_u, "k_u": k_u, "per_game": n_u / games, "excess": excess,
            "confidence": 1 - ibeta(a, b, med), "min_evidence": n_u >= MIN_EVIDENCE[key],
            "interval": low > med, "floor": excess >= FLOOR}


def raised(pts: list[dict], row: dict) -> list[dict]:
    """plant_series's raise: every point's events to ceil(rate x chances), at least one."""
    rate = min(1.0, FACTOR * row["p75"])
    return [{**p, "events": max(p["events"], min(p["opportunities"],
                                                 max(1, math.ceil(rate * p["opportunities"] - 1e-9))))}
            for p in pts]


def top_credit(epl: dict, key: str, top: int = 2) -> float:
    mine = epl.get(key, 0.0)
    if mine <= 0:
        return 0.0
    src = sorted((v for v in epl.values() if v > 0), reverse=True)
    if len(src) <= top:
        return 1.0
    cut = src[top - 1]
    if mine != cut:
        return 1.0 if mine > cut else 0.0
    return (top - sum(v > cut for v in src)) / sum(v == cut for v in src)


def focus(ests: dict, gate: dict[str, float], planted: str) -> str | None:
    """The first ranked key that `select_focuses` takes; the planted key's state is taken to be
    a focus state (P1's planted series is high throughout)."""
    ranked = []
    for k, e in ests.items():
        if e is None or e["k_u"] <= 0 or not (e["interval"] and e["floor"]):
            continue
        if e["n_u"] < gate.get(k, MIN_EVIDENCE[k]):
            continue
        ranked.append((-e["priority"], k))
    for _, k in sorted(ranked):
        state = "active" if k == planted else ests[k]["state"]
        if ests[k]["confidence"] >= FOCUS_MIN_CONFIDENCE and state in FOCUS_STATES:
            return k
    return None


def q(xs: list[float], f: float) -> float:
    xs = sorted(xs)
    return xs[int(f * (len(xs) - 1))]


def main(tables: Path) -> dict:
    units = {}
    with gzip.open(tables / "units.jsonl.gz", "rt", encoding="utf-8") as fh:
        for line in fh:
            u = json.loads(line)
            units[u["id"]] = u
    chosen = sorted(units, key=lambda i: _h(NS + "\x00" + i))[:N_UNITS]
    drawn: Counter = Counter()
    rows: dict[str, list[dict]] = defaultdict(list)
    for uid in chosen:
        u = units[uid]
        key = PLANTABLE[int(_h(NS + "\x00" + uid), 16) % len(PLANTABLE)]
        drawn[key] += 1
        p = u["pre"]["player"]
        if not p["series"].get(key) or p["reference"].get(f"weakness:{key}") is None:
            continue
        bi = BANDS.index(p["band"])
        ests = {}
        for k in KEYS:
            pts, row = p["series"].get(k, []), p["reference"].get(f"weakness:{k}")
            if not pts or row is None:
                ests[k] = None
                continue
            e = estimate(k, raised(pts, row) if k == key else pts, p["games_in_window"], p["now"], row)
            e["priority"] = e["excess"] * TRAIN[k][bi] * e["confidence"]
            e["state"] = (p.get("outcomes", {}).get(k) or {}).get("state")
            ests[k] = e
        post = dict(u["post"]["epl"])
        post[key] = max(post.values(), default=0.0) + 1.0
        r = {"band": p["band"], "games": p["games_in_window"], **{x: ests[key][x] for x in (
            "n_u", "per_game", "excess", "min_evidence", "interval", "floor")}}
        for m in GRID:
            r[f"hit_at_{m}"] = focus(ests, dict.fromkeys(RARE, m), key) == key
        for arm, gate in (("champion", {}), ("challenger", dict.fromkeys(RARE, 0))):
            f = focus(ests, gate, key)
            r[f"{arm}_hit"] = f == key
            r[f"{arm}_credit"] = 0.0 if f is None else top_credit(post, f)
            r[f"{arm}_focus"] = f
        rows[key].append(r)

    out: dict = {"schema": "exp42-diagnosis-v1", "namespace": NS, "n_units": N_UNITS,
                 "drawn": dict(sorted(drawn.items())), "keys": {}}
    total = {"champion": 0.0, "challenger": 0.0}
    for key in PLANTABLE:
        rs = rows[key]
        n = len(rs)
        share = lambda pred: round(sum(1 for r in rs if pred(r)) / n, 6)  # noqa: E731
        why: Counter = Counter()
        for r in rs:
            if not r["challenger_hit"]:
                why["floor" if not r["floor"] else "interval" if not r["interval"] else
                    f"outranked by {r['challenger_focus']}" if r["challenger_focus"] else "no focus"] += 1
        stops: Counter = Counter()
        for r in rs:
            stops["+".join(g for g in ("min_evidence", "interval", "floor") if not r[g]) or "none"] += 1
        for arm in total:
            total[arm] += sum(r[f"{arm}_credit"] for r in rs)
        out["keys"][key] = {
            "n": n,
            "eligible_of_drawn": round(n / drawn[key], 6),
            "games": [q([r["games"] for r in rs], f) for f in (0.1, 0.5, 0.9)],
            "chances_per_game": [round(q([r["per_game"] for r in rs], f), 4) for f in (0.1, 0.5, 0.9)],
            "chances": [q([r["n_u"] for r in rs], f) for f in (0.1, 0.5, 0.9)],
            "excess": [round(q([r["excess"] for r in rs], f), 4) for f in (0.1, 0.5, 0.9)],
            "passes": {g: share(lambda r, g=g: r[g]) for g in ("min_evidence", "interval", "floor")},
            "fails": dict(stops.most_common()),
            "claimable": share(lambda r: r["min_evidence"] and r["interval"] and r["floor"]),
            "flagged_without_min_evidence": share(lambda r: r["interval"] and r["floor"]),
            "champion": {"hit": share(lambda r: r["champion_hit"]),
                         "credit": round(sum(r["champion_credit"] for r in rs) / n, 6)},
            "challenger": {"hit": share(lambda r: r["challenger_hit"]),
                           "credit": round(sum(r["challenger_credit"] for r in rs) / n, 6)},
            "paired_hits": {"both": sum(r["champion_hit"] and r["challenger_hit"] for r in rs),
                            "challenger_only": sum(r["challenger_hit"] and not r["champion_hit"] for r in rs),
                            "champion_only": sum(r["champion_hit"] and not r["challenger_hit"] for r in rs)},
            "challenger_misses": dict(why.most_common()),
            "hit_by_min_evidence": {str(m): share(lambda r, m=m: r[f"hit_at_{m}"]) for m in GRID},
            "published": {"n": PUBLISHED[key][0], "detected": PUBLISHED[key][1]},
        }
    n_all = sum(v["n"] for v in out["keys"].values())
    out["p1_value"] = {arm: round(v / n_all, 6) for arm, v in total.items()}
    out["published_value"] = PUBLISHED_VALUE
    out["reproduces_published"] = all(
        v["n"] == v["published"]["n"] and abs(v["champion"]["credit"] - v["published"]["detected"]) < 5e-6
        for v in out["keys"].values()) and abs(out["p1_value"]["champion"] - PUBLISHED_VALUE) < 5e-6
    return out


if __name__ == "__main__":
    print(json.dumps(main(Path(sys.argv[1])), indent=1, sort_keys=True))
