"""The template of an experiment's math_check.py (ADR 0118, docs/experiments/MATH-TEMPLATE.md).

Copy it to lab/experiments/EXP-NNNN/math_check.py and replace the toy with the experiment's own
results. `python -m rematch_lab.experiments check` runs it from the experiment folder, in the lab
image, and needs it to exit 0. It shows the three checks a script makes, on a toy: n games, each
won with probability p, and the win rate p̂ = ȳ with its 95% Wald interval.

1. Symbolic: each derivation's two sides, minus each other, simplify to 0 (sympy).
2. Simulation: the proof's model, simulated from a fixed seed with a known truth, gives the
   derived bias, variance and coverage within the simulation's own standard error.
3. Numbers: every number math.md, decision.md and summary.md quote, recomputed from the formulas
   and the committed results.json and power.json, within the stated rounding.

A result with a Lean proof in lab/lean/ names its theorem in `LEAN` (fourth check, `lake build`).
Each check prints one line, `PASS  <name>` or `FAIL  <name>: <detail>`, and the script exits 1
if any fails. The names are what math_check.mutants.json's `must_fail` lists: each mutant there
breaks one formula, and the checks it names must print FAIL (ADR 0121, G8; copy that file too
and rewrite its mutants for the experiment's own formulas).
"""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import numpy as np
import sympy as sp

HERE = Path(__file__).resolve().parent
# The toy's results; an experiment reads its committed results.json and power.json instead.
TOY_RESULTS = {"n": 400, "wins": 212, "rate": 0.53, "interval": [0.4811, 0.5789]}
# Theorem names in lab/lean/ that prove a result here (none for the toy).
LEAN: dict[str, str] = {}
FAILURES: list[str] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    """Prints one line per check; a failure is recorded and the script carries on."""
    print(f"{'PASS' if ok else 'FAIL'}  {name}{': ' + detail if detail else ''}")
    if not ok:
        FAILURES.append(name)


def load(name: str, default: dict) -> dict:
    path = HERE / name
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else default


def symbolic() -> None:
    """Result 1: E[p̂] = p. Result 2: Var[p̂] = p(1 − p)/n."""
    p, n = sp.symbols("p n", positive=True)
    mean_one = sum(v * (p if v == 1 else 1 - p) for v in (0, 1))
    var_one = sum((v - mean_one) ** 2 * (p if v == 1 else 1 - p) for v in (0, 1))
    check("Result 1: E[y] = p", sp.simplify(mean_one - p) == 0)
    # The mean of n independent copies: E is linear, and variances add over independent terms.
    check("Result 2: Var[p-hat] = p(1 - p)/n", sp.simplify(n * var_one / n**2 - p * (1 - p) / n) == 0)


def simulation(seed: int = 20261128, reps: int = 20_000) -> None:
    """The model of Results 1 and 2 and the interval's coverage, with a known p."""
    rng = np.random.default_rng(seed)
    p, n = 0.3, 400
    wins = rng.binomial(n, p, size=reps)
    rate = wins / n
    # Result 1: the bias is 0 within the Monte Carlo standard error of the mean.
    se_mean = rate.std(ddof=1) / math.sqrt(reps)
    check("simulation: no bias", abs(rate.mean() - p) < 4 * se_mean, f"{rate.mean() - p:.5f}")
    # Result 2: the variance matches p(1 − p)/n within its own SE (√(2/(reps − 1)) relative).
    want = p * (1 - p) / n
    ratio = rate.var(ddof=1) / want
    check("simulation: the variance", abs(ratio - 1) < 4 * math.sqrt(2 / (reps - 1)), f"{ratio:.4f}")
    # The 95% Wald interval covers p about 95% of the time (binomial SE of a proportion).
    half = 1.959964 * np.sqrt(rate * (1 - rate) / n)
    covered = float(np.mean((rate - half <= p) & (p <= rate + half)))
    ok = abs(covered - 0.95) < 4 * math.sqrt(0.95 * 0.05 / reps)
    check("simulation: the coverage", ok, f"{covered:.4f}, seed {seed}")


def numbers() -> None:
    """Every quoted number, recomputed from the formulas and the committed results."""
    r = load("results.json", TOY_RESULTS)
    rate = r["wins"] / r["n"]
    check("numbers: the rate", round(rate, 4) == r["rate"], f"{rate:.4f}, quoted {r['rate']}")
    half = 1.959964 * math.sqrt(rate * (1 - rate) / r["n"])
    got = [round(rate - half, 4), round(rate + half, 4)]
    check("numbers: the interval", got == r["interval"], f"{got}, quoted {r['interval']}")


if __name__ == "__main__":
    symbolic()
    simulation()
    numbers()
    for result, theorem in LEAN.items():
        print(f"lean: {result} is {theorem} (lab/lean/)")
    print(f"{'FAIL' if FAILURES else 'PASS'}: {len(FAILURES)} failed {', '.join(FAILURES)}".rstrip())
    sys.exit(1 if FAILURES else 0)
