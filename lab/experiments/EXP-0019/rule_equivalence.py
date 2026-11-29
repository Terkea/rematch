"""G9's equivalence contract for EXP-0019 (ADR 0121; rematch_lab.gates).

The power simulation (`analysis.py power`) decides with `_decide_np`, a vectorised copy of
section 9's rule, where the registered run calls `decide_tag`. This draws sessions the way the
simulation does (`_session`, from the registered seed `power/simulation`), takes `_decide_np`'s
decision on each, and hands the same counts to `decide_tag`. Both looks are covered: one session,
and two sessions pooled. The continuation rule is not compared here: that `simulate` gives a
second session where `follow_up` does not is a known difference (section 11, 2026-11-28).
"""

from __future__ import annotations

import json

import numpy as np

RULE = "decide_tag"
SEEDS = ("power/simulation",)
REPS = 40
#: (true precision, "unsure" share, labelled judged yes, false "yes"): the main scenarios and
#: the sensitivity and lenient-rater ones, so every guard can fail.
SCENARIOS = (
    (0.80, 0.05, 1.0, 0.0),
    (0.90, 0.05, 1.0, 0.0),
    (0.95, 0.05, 1.0, 0.0),
    (0.95, 0.20, 0.85, 0.0),
    (0.70, 0.10, 0.95, 0.20),
    (0.90, 0.0, 0.85, 0.10),
)


def _decision(clears: bool, fails: bool) -> str:
    return "clears" if clears else "fails" if fails else "inconclusive"


def outcome(result: dict) -> str:
    d = result["decision"]
    return d if d in ("clears", "fails") else "inconclusive"


def cases(a, seed: int):
    rng = np.random.default_rng(seed)
    pis = a.exp7_precision(json.loads(a.EXP7_RESULTS.read_text(encoding="utf-8")))
    nu, nl = a.n_unlabelled(a.BLOCKS), a.n_labelled(a.BLOCKS)
    for t in a.TAGS:
        pi = pis[t]
        n_u, n_l, n_neg = nu[t], nl[t], a.n_negatives(a.BLOCKS, t)
        for p, unsure, a_true, fy in SCENARIOS:
            b = max(0.0, (p - pi["estimate"]) / (1 - pi["estimate"]))
            one = a._session(n_u, n_l, n_neg, b, unsure, a_true, fy, rng, REPS)
            two = a._session(n_u, n_l, n_neg, b, unsure, a_true, fy, rng, REPS)
            pooled = tuple(x + y for x, y in zip(one, two, strict=True))
            for look, (yes, uns, ly, ny), k in (("look 1", one, 1), ("look 2", pooled, 2)):
                clears, fails = a._decide_np(pi, yes, uns, ly, ny, k * n_u, k * n_l, k * n_neg)
                for r in range(REPS):
                    u = {"n": k * n_u, "yes": int(yes[r]), "unsure": int(uns[r]),
                         "no": int(k * n_u - yes[r] - uns[r])}
                    lab = {"n": k * n_l, "yes": int(ly[r]), "no": int(k * n_l - ly[r]),
                           "unsure": 0}
                    neg = {"n": k * n_neg, "yes": int(ny[r]), "no": int(k * n_neg - ny[r]),
                           "unsure": 0}
                    label = f"{t} p={p} unsure={unsure} a={a_true} fy={fy} {look} rep {r}"
                    yield label, (pi, u, lab, neg), {}, _decision(bool(clears[r]), bool(fails[r]))
