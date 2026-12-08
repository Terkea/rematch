"""EXP-0041: can any flagging threshold bring D3 to 0.05 in the lab (preregistration.md, #236)

Every rankable key is flagged on its own today: the champion's flagging rule is `per_key` at
0.8, a key's 80% interval lying above the benchmark's median, with an excess of at least 0.02
points a game (ADR 0101). A clean player meets one test per key, and on the champion 0.134 of
EXP-0040's 12,288 clean players were shown some weakness at 30 games, against D3's 0.05
(ADR 0119). The flagging seam of algo-8.0.1 (ADR 0120, #237) makes the rule a stage of the
pipeline spec: `per_key`, Holm's step-down at a family-wise level, or Benjamini-Hochberg at a
false discovery rate, each over the profile's seventeen rankable estimates with the p-value
surrogate `1 - confidence` (algorithm/MATH.md, A6(d, e)).

The lab's profiles have five live keys, not seventeen (math.md, Results 2 and 10), so a family
rule here is a per-key threshold that pays the 17-key divisor with no relief from testing many
keys. The question is D3 as the KPI is measured in this lab, not family-wise flagging in
production. Two parts, one run, one rule (`decide`, section 9):

- The frontier (the bound, the experiment's value). Every rule of GRID ranks the same profiles:
  the clean players' share flagged on any key at 30 games against the worst loss, over
  EXP-0001's five flaw types, in recall at 2 at 80 games, paired against the champion. It says
  whether any rule on the grid reaches 0.05 within the guard's margin (math.md, Results 5 and 9),
  read also without W5, with intervals and a close-call flag.
- The race, pro forma. One candidate, `algorithm/pipelines/exp41-bh.json` (BH at 0.3), against the
  champion: the primary (the clean share's Clopper-Pearson upper end at most 0.05) and the guard
  (no flaw type's recall at 2 shown to fall by 0.10 or more). It is predicted to fail; it stays
  because it costs two rank calls a player and runs the spec seam end to end.

Every estimate comes from `cli lab profile` under the champion, once a player and checkpoint;
every rule is applied by `cli lab rank` with the spec in the request's `pipeline` (ADR 0120), so
nothing of the data is edited and nothing of the algorithm is re-implemented here.

    python analysis.py --out DIR              # the registered run: DIR/results.json, DIR/figures/
    python analysis.py --out DIR --scratch    # a feasibility run, on the namespace EXP-0041/scratch
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import math
from pathlib import Path
from types import ModuleType
from typing import Any

import numpy as np

import rematch_lab as lab
from rematch_lab import bridge
from rematch_lab.experiments import Budget, BudgetExceeded, seed, write_results
from rematch_lab.models import PlayerProfile, ProfileRequest, RankRequest, RankResponse
from rematch_lab.stats import newcombe_paired, wilson

EXP = "EXP-0041"
# The registered run's seed namespace, drawn by nothing before the freeze. A feasibility run, and
# power.py and math_check.py, draw only in SCRATCH_NS (ADR 0106, Amendment 2).
SEED_NS = "EXP-0041"
SCRATCH_NS = "EXP-0041/scratch"
HERE = Path(__file__).resolve().parent
EXPERIMENTS = HERE.parent
PIPELINES = HERE.parents[2] / "algorithm" / "pipelines"

# ---- the rules (section 3) ---------------------------------------------------------------------
FLOOR = 0.02  # RANK_MIN_EXCESS_PER_GAME: held fixed under every rule
# per_key: dense where the planning model puts a clean share of 0.05 (math.md, Result 8)
LEVELS = (0.8, 0.85, 0.9, 0.92, 0.94, 0.95, 0.96, 0.98, 0.99)
# holm and bh: up to 0.3, the least strict level the focus gate allows (math.md, Result 4)
ALPHAS = (0.05, 0.10, 0.20, 0.30)
QS = (0.05, 0.10, 0.20, 0.30)


def label(flag: dict[str, Any]) -> str:
    level = {"per_key": "level", "holm": "alpha", "bh": "q"}[flag["rule"]]
    return f"{flag['rule']}-{flag[level]:g}"


GRID: list[dict[str, Any]] = (
    [{"rule": "per_key", "level": v, "min_excess": FLOOR} for v in LEVELS]
    + [{"rule": "holm", "alpha": v, "min_excess": FLOOR} for v in ALPHAS]
    + [{"rule": "bh", "q": v, "min_excess": FLOOR} for v in QS]
)
CHAMPION = "per_key-0.8"
# The race's candidate, pro forma: its spec file (inputs.sha256) and the grid member it must equal.
# BH, not Holm: at the same level BH flags a superset of Holm's selection (math.md, Result 3);
# recall at 2 is not monotone, so that bounds no loss.
CANDIDATES = {"bh-0.3": "exp41-bh.json"}
RACE = (CHAMPION, *CANDIDATES)

# ---- the clean arm (section 7): EXP-0013's design ----------------------------------------------
RHO = 1.0
CLEAN_PER_CELL = 2048  # 6 cells: 12,288 players (section 6, power.py)
PRIMARY_GAMES = 30  # every rule; D3's checkpoint
SECOND_GAMES = 60  # the race's two rules only, reported

# ---- the detection guard (section 7): EXP-0001's five flaw types --------------------------------
GUARD_TYPES = ("W1", "W9b", "W4.missed", "W7.traps", "W5")
GUARD_EXCESS = 0.06  # true excess in points a game, every type and band (EXP-0039, EXP-0040)
GUARD_PER_CELL = 256  # players a type and cell: 1,536 a type, 7,680 in all (section 6)
GUARD_GAMES = 80

SCHEDULE = "spread"  # EXP-0002's two games a day
CHUNK = 100  # players a cli call

# ---- the rule (section 9) ----------------------------------------------------------------------
D3 = 0.05  # ADR 0119: the clean share at 30 games
K = len(CANDIDATES)  # one candidate: no Bonferroni
PRIMARY_LEVEL = 1 - 0.05 / K  # two-sided Clopper-Pearson: its upper end is one-sided 0.025
MARGIN = 0.10  # non-inferiority margin of each flaw type's recall at 2
# Two-sided Newcombe at 0.95, one-sided 0.025, not the house's 0.90: Newcombe is approximate, and
# at the margin it passes up to about 0.031 at 0.95 (math.md, Result 6b), within 0.05.
GUARD_LEVEL = 0.95
FRONTIER_LEVEL = 0.95  # the intervals the frontier reports and its close-call flag reads
WITHOUT_W5 = tuple(t for t in GUARD_TYPES if t != "W5")

# ---- the compute budget (section 0) ------------------------------------------------------------
_CLEAN = CLEAN_PER_CELL * 6
_GUARD = GUARD_PER_CELL * 6 * len(GUARD_TYPES)
BUDGET = {
    "profile_calls": 2 * _CLEAN + _GUARD,
    "rank_calls": _CLEAN * (len(GRID) + len(RACE)) + _GUARD * len(GRID),
}


def r6(x: float | None) -> float | None:
    return None if x is None or not math.isfinite(x) else round(float(x), 6)


def load(name: str, path: Path) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise SystemExit(f"{path} is missing")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


# EXP-0013's frozen analysis.py (inputs.sha256): its interval, cells and generator loader.
EXP13 = load("exp0013", EXPERIMENTS / "EXP-0013" / "analysis.py")


def load_generator(namespace: str) -> ModuleType:
    gen = EXP13.load_generator(CLEAN_PER_CELL)
    gen.SEED_NS = namespace
    return gen


# ---- the specs ---------------------------------------------------------------------------------


def read_spec(name: str) -> dict[str, Any]:
    return json.loads((PIPELINES / name).read_text(encoding="utf-8"))


def specs() -> dict[str, dict[str, Any]]:
    """Each grid rule's spec: the champion's file, a candidate's file, or the champion with the
    rule's flag. Stops when a file does not carry its grid member's rule, or when anything but the
    flag differs from the champion."""
    champion = read_spec("champion.json")
    out: dict[str, dict[str, Any]] = {}
    for flag in GRID:
        out[label(flag)] = {**champion, "name": f"exp41-{label(flag)}", "flag": flag}
    if label(champion["flag"]) != CHAMPION or champion["flag"] != out[CHAMPION]["flag"]:
        raise SystemExit("champion.json's flag is not the grid's per_key-0.8")
    out[CHAMPION] = champion
    for lab_, file in CANDIDATES.items():
        spec = read_spec(file)
        if spec["flag"] != out[lab_]["flag"]:
            raise SystemExit(f"{file} does not carry {lab_}")
        if {k: v for k, v in spec.items() if k not in ("name", "flag")} != {
            k: v for k, v in champion.items() if k not in ("name", "flag")
        }:
            raise SystemExit(f"{file} differs from the champion in more than its flag")
        out[lab_] = spec
    return out


# ---- the guard's draws -------------------------------------------------------------------------


def mean_chances(gen: ModuleType, key: str) -> float:
    spec = gen.KEYS[key]["chances"]
    return {
        "poisson": lambda: spec[1],
        "one": lambda: 1.0,
        "zip": lambda: spec[1] * spec[2],
        "bernoulli": lambda: spec[1],
    }[spec[0]]()


def benchmark(gen: ModuleType, key: str, band: str) -> Any:
    k = gen.KEYS[key]
    if k["peer"]:
        return gen.stat(key, gen.peer_rate(key, band), peer=True)
    return gen.stat(key, k["mu_b2"], peer=False)


def flaw_theta(gen: ModuleType, key: str, band: str) -> float:
    """The flawed rate whose true excess is GUARD_EXCESS: (theta - median) * chances a game *
    epl_per_event = GUARD_EXCESS, solved for theta (math.md, Result 7)."""
    row = benchmark(gen, key, band)
    return row.median + GUARD_EXCESS / (mean_chances(gen, key) * row.epl_per_event)


def simulate_guard(gen: ModuleType, flaw: str, band: str, disp: str) -> dict[str, np.ndarray]:
    """One guard block: per key, (players, games) chances and events; `flaw` at its flawed rate,
    every other key at the peers' rate. EXP-0002's `chances` and `events`, from
    `seed(namespace, "guard/<flaw>/<band>/<disp>")`."""
    rng = np.random.default_rng(seed(gen.SEED_NS, f"guard/{flaw}/{band}/{disp}"))
    out = {}
    for key, k in gen.KEYS.items():
        theta = flaw_theta(gen, key, band) if key == flaw else gen.true_rate(key, band, RHO)
        c = gen.chances(rng, k["chances"], GUARD_PER_CELL * GUARD_GAMES).reshape(
            GUARD_PER_CELL, GUARD_GAMES
        )
        e = gen.events(rng, c.ravel(), theta, k["per_game"], disp).reshape(c.shape)
        out[key] = np.stack([c, e])
    return out


def seed_names(gen: ModuleType) -> list[str]:
    clean = [f"players/{band}/{RHO}/{disp}" for band, disp in EXP13.cells(gen)]
    guard = [f"guard/{t}/{band}/{disp}" for t in GUARD_TYPES for band, disp in EXP13.cells(gen)]
    return clean + guard


# ---- the calls ---------------------------------------------------------------------------------


def rank_under(spec: dict[str, Any], profiles: list[PlayerProfile], algorithm_id: str) -> Any:
    """`cli lab rank` with `spec` in the request's `pipeline` (it wins over the cli's)."""
    payload = json.loads(bridge.to_json(RankRequest(algorithm_id=algorithm_id, players=profiles)))
    payload["pipeline"] = spec
    bridge.check("RankRequest", payload)
    out = json.loads(bridge.call_raw(["lab", "rank"], json.dumps(payload), bridge.variant_env(None)))
    bridge.check("RankResponse", out)
    return RankResponse.model_validate(out)


class Calls:
    """The run's cli calls, with the algorithm ids each spec was stamped with."""

    def __init__(self, budget: Budget, spec_of: dict[str, dict[str, Any]]) -> None:
        self.budget = budget
        self.spec_of = spec_of
        self.profile_ids: set[str] = set()
        self.rank_ids: dict[str, set[str]] = {r: set() for r in spec_of}

    def ranked(self, facts: list, rules: list[str]) -> dict[str, list[tuple[str, ...]]]:
        """Each player's ranked keys in rank order under each rule: one profile call a player
        (the champion's), one rank call a player and rule."""
        self.budget.spend("profile_calls", len(facts))
        prof = lab.profile(ProfileRequest(players=facts))
        self.profile_ids.add(prof.algorithm_id)
        for f, p in zip(facts, prof.players, strict=True):
            if p.id != f.id:
                raise SystemExit("cli responses out of order")
        out: dict[str, list[tuple[str, ...]]] = {}
        for rule in rules:
            self.budget.spend("rank_calls", len(facts))
            rk = rank_under(self.spec_of[rule], prof.players, prof.algorithm_id)
            self.rank_ids[rule].add(rk.algorithm_id)
            for f, r in zip(facts, rk.players, strict=True):
                if r.id != f.id:
                    raise SystemExit("cli responses out of order")
            out[rule] = [tuple(EXP13.contract_key(w) for w in r.ranked) for r in rk.players]
        return out


def build_rows(gen: ModuleType, calls: Calls, data: dict, band: str, disp: str, per_cell: int,
               prefix: str, games: int, rules: list[str]) -> dict[str, list[tuple[str, ...]]]:
    rows: dict[str, list[tuple[str, ...]]] = {r: [] for r in rules}
    for j in range(0, per_cell, CHUNK):
        facts = [
            gen.facts(band, f"{prefix}{band}-{disp}-{i:04d}-{games}", data, i, games, SCHEDULE, RHO)
            for i in range(j, min(j + CHUNK, per_cell))
        ]
        got = calls.ranked(facts, rules)
        for r in rules:
            rows[r] += got[r]
    return rows


def run(gen: ModuleType, calls: Calls) -> tuple[dict, dict, list, list]:
    """The clean rows at 30 (every rule) and 60 (the race), and the guard rows at 80 (every
    rule), with each player's (band, dispersion[, flaw])."""
    rules = [label(f) for f in GRID]
    clean = {PRIMARY_GAMES: {r: [] for r in rules}, SECOND_GAMES: {r: [] for r in RACE}}
    guard = {r: [] for r in rules}
    clean_meta: list[tuple[str, str]] = []
    guard_meta: list[tuple[str, str, str]] = []
    for band, disp in EXP13.cells(gen):
        data = gen.simulate_cell(band, RHO, disp)
        clean_meta += [(band, disp)] * CLEAN_PER_CELL
        for g, rs in ((PRIMARY_GAMES, rules), (SECOND_GAMES, list(RACE))):
            got = build_rows(gen, calls, data, band, disp, CLEAN_PER_CELL, "", g, rs)
            for r in rs:
                clean[g][r] += got[r]
        del data
    for flaw in GUARD_TYPES:
        for band, disp in EXP13.cells(gen):
            data = simulate_guard(gen, flaw, band, disp)
            guard_meta += [(flaw, band, disp)] * GUARD_PER_CELL
            got = build_rows(
                gen, calls, data, band, disp, GUARD_PER_CELL, f"guard-{flaw}-", GUARD_GAMES, rules
            )
            for r in rules:
                guard[r] += got[r]
            del data
    return clean, guard, clean_meta, guard_meta


# ---- the analysis (section 8) ------------------------------------------------------------------


def paired(ref: list[bool], cand: list[bool]) -> tuple[int, int, int, int]:
    """(n11, n10, n01, n00), the first share the candidate's."""
    n11 = sum(a and b for a, b in zip(cand, ref, strict=True))
    n10 = sum(a and not b for a, b in zip(cand, ref, strict=True))
    n01 = sum(b and not a for a, b in zip(cand, ref, strict=True))
    return n11, n10, n01, len(ref) - n11 - n10 - n01


def loss(table: tuple[int, int, int, int] | list[int]) -> float:
    """The point loss in recall, reference minus rule: (n01 - n10) / n."""
    return (table[2] - table[1]) / sum(table)


def primary_holds(flagged: int, players: int) -> tuple[bool, float]:
    """The primary: the PRIMARY_LEVEL Clopper-Pearson upper end of the clean share at most D3."""
    hi = EXP13.clopper_pearson(flagged, players, PRIMARY_LEVEL)[1]
    return hi <= D3, hi


def guard_holds(tables: dict[str, Any]) -> tuple[bool, dict[str, list[float]]]:
    """Every flaw type's GUARD_LEVEL Newcombe lower end of the paired difference above -MARGIN."""
    ivs = {t: list(newcombe_paired(*tables[t], GUARD_LEVEL)) for t in GUARD_TYPES}
    return all(iv[1] > -MARGIN for iv in ivs.values()), ivs


def intervals(v: dict[str, Any], types: tuple[str, ...]) -> tuple[list[float], list[float]]:
    """A rule's FRONTIER_LEVEL interval of its clean share (Clopper-Pearson) and of its worst loss:
    each type's loss interval from Newcombe's interval of the paired difference, and the worst
    loss between the largest lower end and the largest upper end (math.md, Result 9)."""
    xl, xh = EXP13.clopper_pearson(v["clean"][0], v["clean"][1], FRONTIER_LEVEL)
    lo, hi = [], []
    for t in types:
        _, dl, dh = newcombe_paired(*v["guard"][t], FRONTIER_LEVEL)
        lo.append(-dh)
        hi.append(-dl)
    return [xl, xh], [max(lo), max(hi)]


def frontier(
    grid: dict[str, dict[str, Any]], types: tuple[str, ...] = GUARD_TYPES
) -> dict[str, Any]:
    """The bound (math.md, Results 5 and 9): each rule's clean share at 30 games and its worst point
    loss over `types` at 80; the Pareto set; the least clean share within the margin and the least
    worst loss at a clean share of at most D3, each with its rule's interval; whether any rule
    reaches D3 within the margin; and whether that point verdict is too close to call: some rule's
    intervals reach the other side (section 9's wording rule)."""
    pts = {
        r: (v["clean"][0] / v["clean"][1], max(loss(v["guard"][t]) for t in types))
        for r, v in grid.items()
    }
    ivs = {r: intervals(v, types) for r, v in grid.items()}
    pareto = sorted(
        r for r, (x, y) in pts.items()
        if not any(x2 <= x and y2 <= y and (x2, y2) != (x, y) for x2, y2 in pts.values())
    )
    reach = sorted(r for r, (x, y) in pts.items() if x <= D3 and y < MARGIN)
    within = sorted((x, r) for r, (x, y) in pts.items() if y < MARGIN)
    at_d3 = sorted((y, r) for r, (x, y) in pts.items() if x <= D3)
    could_reach = sorted(r for r, (xi, yi) in ivs.items() if xi[0] <= D3 and yi[0] < MARGIN)
    could_fail = sorted(r for r, (xi, yi) in ivs.items() if xi[1] > D3 or yi[1] >= MARGIN)
    close = [r for r in could_reach if r not in reach] if not reach else (
        reach if all(r in could_fail for r in reach) else []
    )
    return {
        "points": {r: [r6(x), r6(y)] for r, (x, y) in pts.items()},
        "intervals": {r: [[r6(a) for a in xi], [r6(a) for a in yi]] for r, (xi, yi) in ivs.items()},
        "pareto": pareto,
        "least_share_within_margin": None if not within else {
            "rule": within[0][1], "share": r6(within[0][0]),
            "interval": [r6(a) for a in ivs[within[0][1]][0]]},
        "least_loss_at_d3": None if not at_d3 else {
            "rule": at_d3[0][1], "loss": r6(at_d3[0][0]),
            "interval": [r6(a) for a in ivs[at_d3[0][1]][1]]},
        "reaching": reach,
        "in_reach": bool(reach),
        "too_close_to_call": bool(close),
        "close_rules": close,
    }


def decide(grid: dict[str, dict[str, Any]]) -> dict[str, Any]:
    """Section 9. `grid[rule]` holds `clean` = [flagged, players] at 30 games and `guard[type]` =
    the paired table at 80 games against the champion (the rule's share first).

    - "ship": the candidate's primary and guard hold (pro forma; predicted below 0.01).
    - "reachable, not by a candidate": it does not ship, and the frontier has a rule with a
      clean share at most D3 and a worst loss under the margin. A follow-up registers it.
    - "out of reach but for W5": no rule reaches D3 within the margin over the five types, but
      one does over the four without W5. The owner gets W5's loss at that rule (section 9).
    - "out of reach": not even without W5. D3's lab target goes back to the owner.

    The frontiers carry `too_close_to_call`, which changes the wording, never the outcome.
    """
    verdicts: dict[str, Any] = {}
    passing = []
    for c in CANDIDATES:
        ok, hi = primary_holds(*grid[c]["clean"])
        held, ivs = guard_holds(grid[c]["guard"])
        verdicts[c] = {"primary": ok, "upper": hi, "guard": held, "intervals": ivs}
        if ok and held:
            hits = sum(t[0] + t[1] for t in grid[c]["guard"].values())
            passing.append((-hits, grid[c]["clean"][0], c))
    front = frontier(grid)
    front_w5 = frontier(grid, WITHOUT_W5)
    if passing:
        decision, ship = "ship", min(passing)[2]
    elif front["in_reach"]:
        decision, ship = "reachable, not by a candidate", None
    elif front_w5["in_reach"]:
        decision, ship = "out of reach but for W5", None
    else:
        decision, ship = "out of reach", None
    return {"decision": decision, "ship": ship, "candidates": verdicts, "frontier": front,
            "frontier_without_w5": front_w5}


def share(x: int, n: int, level: float = 0.95) -> dict[str, Any]:
    lo, hi = EXP13.clopper_pearson(x, n, level)
    wl, wh = wilson(x, n, 0.95)
    return {
        "flagged": x,
        "players": n,
        "share": r6(x / n),
        "clopper_pearson": [r6(lo), r6(hi)],
        "level": level,
        "wilson95": [r6(wl), r6(wh)],
    }


def paired_report(table: tuple[int, int, int, int], level: float) -> dict[str, Any]:
    d, lo, hi = newcombe_paired(*table, level)
    n = sum(table)
    return {
        "table": list(table),
        "rule": r6((table[0] + table[1]) / n),
        "champion": r6((table[0] + table[2]) / n),
        "difference": r6(d),
        "newcombe": [r6(lo), r6(hi)],
        "level": level,
    }


def summarise(gen: ModuleType, clean: dict, guard: dict, guard_meta: list) -> dict[str, Any]:
    rules = [label(f) for f in GRID]
    n = len(clean[PRIMARY_GAMES][CHAMPION])
    hits = {r: [t in row[:2] for row, (t, _, _) in zip(guard[r], guard_meta, strict=True)]
            for r in rules}
    by_type = {t: [i for i, (f, _, _) in enumerate(guard_meta) if f == t] for t in GUARD_TYPES}
    grid: dict[str, dict[str, Any]] = {}
    for r in rules:
        grid[r] = {
            "clean": [sum(bool(row) for row in clean[PRIMARY_GAMES][r]), n],
            "guard": {
                t: paired([hits[CHAMPION][i] for i in idx], [hits[r][i] for i in idx])
                for t, idx in by_type.items()
            },
        }
    rule = decide(grid)
    per_rule: dict[str, Any] = {}
    for r in rules:
        rows = clean[PRIMARY_GAMES][r]
        per_rule[r] = {
            "clean_30": share(*grid[r]["clean"]),
            "clean_30_by_key": {k: sum(k in row for row in rows) for k in gen.KEYS},
            "clean_30_paired": paired_report(
                paired([bool(x) for x in clean[PRIMARY_GAMES][CHAMPION]],
                       [bool(x) for x in rows]), 0.95),
            "guard_80": {t: paired_report(grid[r]["guard"][t], GUARD_LEVEL) for t in GUARD_TYPES},
            "guard_80_pooled_recall": r6(sum(hits[r]) / len(hits[r])),
            "guard_80_pooled_loss": r6(
                sum(loss(grid[r]["guard"][t]) for t in GUARD_TYPES) / len(GUARD_TYPES)
            ),
            # The flawed key anywhere in the list: a flag, not a top two (exploratory).
            "guard_80_flagged": {
                t: r6(sum(t in guard[r][i] for i in idx) / len(idx)) for t, idx in by_type.items()
            },
        }
    for r in RACE:
        per_rule[r]["clean_60"] = share(sum(bool(x) for x in clean[SECOND_GAMES][r]), n)
    c = rule["candidates"]
    return {
        "decision": rule["decision"],
        "ship": rule["ship"],
        "candidates": {
            k: {
                "primary": v["primary"],
                "upper": r6(v["upper"]),
                "guard": v["guard"],
                "intervals": {t: [r6(x) for x in iv] for t, iv in v["intervals"].items()},
            }
            for k, v in c.items()
        },
        "frontier": rule["frontier"],
        # The frontier over the four types other than W5, whose 80-game evidence is the thinnest
        # (math.md, Result 8); it decides only between the two "out of reach" outcomes.
        "frontier_without_w5": rule["frontier_without_w5"],
        "rules": per_rule,
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--scratch", action="store_true",
                    help="a feasibility run: draw in EXP-0041/scratch (ADR 0106, Amendment 2)")
    args = ap.parse_args()
    out_dir = Path(args.out)
    (out_dir / "figures").mkdir(parents=True, exist_ok=True)
    namespace = SCRATCH_NS if args.scratch else SEED_NS
    gen = load_generator(namespace)
    spec_of = specs()
    budget = Budget(BUDGET)
    calls = Calls(budget, spec_of)
    design = {
        "grid": [label(f) for f in GRID],
        "champion": CHAMPION,
        "candidates": dict(CANDIDATES),
        "specs": spec_of,
        "keys": list(gen.KEYS),
        "bands": list(gen.BANDS),
        "dispersions": list(gen.DISPERSIONS),
        "schedule": SCHEDULE,
        "clean_per_cell": CLEAN_PER_CELL,
        "guard_types": list(GUARD_TYPES),
        "guard_excess": GUARD_EXCESS,
        "guard_theta": {
            t: {b: r6(flaw_theta(gen, t, b)) for b in gen.BANDS} for t in GUARD_TYPES
        },
        "guard_per_cell": GUARD_PER_CELL,
        "guard_games": GUARD_GAMES,
        "seed_namespace": namespace,
        "seed_names": seed_names(gen),
        "d3": D3,
        "primary_level": PRIMARY_LEVEL,
        "margin": MARGIN,
        "guard_level": GUARD_LEVEL,
    }
    try:
        clean, guard, _, guard_meta = run(gen, calls)
    except BudgetExceeded as e:
        write_results(out_dir, {"experiment": EXP, "algorithm_id": lab.algorithm()["id"],
                                "design": design, "failed": str(e), "compute": budget.record()})
        return 1
    if len(calls.profile_ids) != 1 or any(len(v) != 1 for v in calls.rank_ids.values()):
        raise SystemExit("an algorithm_id changed during the run")
    algorithm_id = next(iter(calls.profile_ids))
    if next(iter(calls.rank_ids[CHAMPION])) != algorithm_id:
        raise SystemExit("the champion's rank id is not the build's")
    body = summarise(gen, clean, guard, guard_meta)
    write_results(
        out_dir,
        {
            "experiment": EXP,
            "algorithm_id": algorithm_id,
            "algorithm_ids": {r: next(iter(v)) for r, v in sorted(calls.rank_ids.items())},
            "design": design,
            **body,
            "compute": budget.record(),
        },
    )
    figure(out_dir / "figures", body)
    return 0


def figure(fig_dir: Path, body: dict[str, Any]) -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, ax = plt.subplots(figsize=(6, 4))
    marks = {"per_key": "s", "holm": "o", "bh": "^"}
    for r, (x, y) in sorted(body["frontier"]["points"].items()):
        kind = r.rsplit("-", 1)[0]
        ax.plot(x, y, marks[kind], color="black", mfc="black" if r in RACE else "white")
        ax.annotate(r, (x, y), fontsize=6, xytext=(3, 3), textcoords="offset points")
    ax.axvline(D3, color="grey", lw=0.8, ls="--")
    ax.axhline(MARGIN, color="grey", lw=0.8, ls=":")
    ax.set_xlabel("clean players flagged on any key, 30 games")
    ax.set_ylabel("worst flaw type's loss in recall at 2, 80 games")
    fig.tight_layout()
    fig.savefig(fig_dir / "frontier.png", dpi=120, metadata={"Software": None})
    plt.close(fig)


if __name__ == "__main__":
    raise SystemExit(main())
