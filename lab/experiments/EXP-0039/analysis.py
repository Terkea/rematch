"""EXP-0039: a ranking floor for W1 and W9b only (preregistration.md, roadmap issue EXP-0039)

A registered grid of floors for W1 and W9b, one value for both, from today's 0.02 to 0.10 points
a game, with every other key kept at the cli's own floor (`RANK_MIN_EXCESS_PER_GAME`, ADR 0101).
At each floor:

- the clean arm: EXP-0013's design, imported (its frozen analysis.py and EXP-0002's generator,
  `inputs.sha256`), 1,536 players with every key at the peers' rate, on this experiment's seeds,
  built at 30 and 60 games; a player is flagged when the ranked list is not empty;
- the detection guard: players flawed on W1 or on W9b, the flaw's true excess 0.06 points a game
  in every band (the cost in B2 of the suite's two smallest flaws, EXP-0038 math.md Result 5), every
  other key at the peers' rate, built from EXP-0002's frozen primitives at 30 and 80 games; a hit
  is the flawed key in the top two.

How the per-key floor is applied without re-implementing the ranking (math.md, Results 1 and 2).
The cli has no knob for the floor. `at_floor` multiplies the `epl_per_event` of W1's and W9b's
benchmark rows by `c = F / f`, where `F` is the cli's own floor (read from its manifest). By
EXP-0038's Result 1, key by key, the production profile then credits a W1 or W9b estimate exactly
when its unscaled excess is at least `f`, and every other key's estimate is untouched. Scaling
alone would also multiply W1's and W9b's priorities by `c`, which a product per-key floor would
not (EXP-0038 math.md, Result 9c). So the ranking is not run on the scaled profile: `compose`
takes the reference build's profile (`c = 1`) and replaces each W1 or W9b estimate that the
scaled build does not credit by the scaled build's estimate. Every estimate of the composed
profile is then the product's at the per-key floor in every field the ranking reads, and
`cli lab rank` ranks it (math.md, Result 2). Every estimate at every floor is checked against the
reference build: W1's and W9b's keep the posterior, the interval, the reason and the minimum
evidence, scale the excess by `c` and are credited as the identity says; every other key's is
identical. A violation away from the floor's own value stops the run.

The rule (`decide`, section 9): the smallest grid floor whose 30-game clean count EXP-0013's rule
holds (its 95% Clopper-Pearson upper end at most 0.05); then the guard, at that floor only,
against the reference floor: for W1 and W9b at 30 and at 80 games, the lower end of the 90%
Newcombe interval of the paired difference in recall at 2 lies above -0.10.

    python analysis.py --out DIR              # the registered run: DIR/results.json, DIR/figures/
    python analysis.py --out DIR --scratch    # a feasibility run, on seed names under scratch/
"""

from __future__ import annotations

import argparse
import importlib.util
import math
from pathlib import Path
from types import ModuleType
from typing import Any

import numpy as np

import rematch_lab as lab
from rematch_lab.experiments import Budget, BudgetExceeded, seed, write_results
from rematch_lab.models import PlayerFacts, PlayerProfile, ProfileRequest, RankRequest
from rematch_lab.stats import newcombe_paired, wilson

EXP = "EXP-0039"
# The registered run's seed namespace, drawn by nothing before the freeze. A feasibility run
# (--scratch) draws its names under scratch/ instead (ADR 0106, Amendment 2).
SEED_NS = "EXP-0039"
SCRATCH_NS = "EXP-0039/scratch"
HERE = Path(__file__).resolve().parent
EXPERIMENTS = HERE.parent

# ---- the floor and its grid (section 3) --------------------------------------------------------
# The keys whose floor moves; every other key keeps the cli's own floor.
FLOORED = ("W1", "W9b")
# One floor for both keys, in points a game: today's 0.02 (the reference), then every 0.005 to
# 0.10. EXP-0038's grid; fixed before anything ran; never extended.
GRID = tuple(round(0.02 + 0.005 * i, 3) for i in range(17))
REFERENCE_FLOOR = 0.02  # the champion's RANK_MIN_EXCESS_PER_GAME (ADR 0101)

# ---- the clean arm (section 7): EXP-0013's design, twice the size ------------------------------
RHO = 1.0
CLEAN_PER_CELL = 256  # 6 cells: 1,536 players (section 6)
CLEAN_GAMES = (30, 60)  # 30 decides; 60 is reported beside it
PRIMARY_GAMES = 30

# ---- the detection guard (section 7) -----------------------------------------------------------
# Each guard flaw's true excess, in points a game, in every band: the cost in B2 of the suite's two
# smallest flaws, W4.missed and W7.traps (EXP-0038 math.md, Result 5). The flaw's odds over its
# peers are solved band by band, so the flaw costs the same in each (the pre-freeze review).
GUARD_EXCESS = 0.06
GUARD_TYPES = FLOORED
GUARD_PER_CELL = 30  # per flaw type and cell: 180 players a type, 360 in all (section 6)
GUARD_GAMES = (30, 80)
GUARD_HORIZON = 80  # games drawn per guard player

SCHEDULE = "spread"  # EXP-0002's two games a day
CHUNK = 200  # players a cli call

# ---- the rule (section 9) ----------------------------------------------------------------------
TARGET = 0.05  # ADR 0119, D3
MARGIN = 0.10  # the guard's non-inferiority margin in recall at 2, per flaw type
GUARD_LEVEL = 0.90  # two-sided level of the guard's Newcombe interval (EXP-0038, section 6)
BOUNDARY = 1e-9  # an excess this close to a floor may round either way (math.md, Result 1)

# ---- the compute budget (section 0) ------------------------------------------------------------
_CLEAN_BUILDS = CLEAN_PER_CELL * 6 * len(CLEAN_GAMES) * len(GRID)
_GUARD_BUILDS = GUARD_PER_CELL * 6 * len(GUARD_TYPES) * len(GUARD_GAMES) * len(GRID)
BUDGET = {
    "profile_calls": _CLEAN_BUILDS + _GUARD_BUILDS,
    "rank_calls": _CLEAN_BUILDS + _GUARD_BUILDS,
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


# EXP-0013's frozen analysis.py (inputs.sha256): its rule, interval and generator loader.
EXP13 = load("exp0013", EXPERIMENTS / "EXP-0013" / "analysis.py")


def load_generator(namespace: str) -> ModuleType:
    """EXP-0002's frozen generator, through EXP-0013's loader, on this experiment's namespace."""
    gen = EXP13.load_generator(CLEAN_PER_CELL)
    gen.SEED_NS = namespace
    return gen


def odds(p: float) -> float:
    return p / (1.0 - p)


def mean_chances(gen: ModuleType, key: str) -> float:
    """The generator's mean chances a game of a key (EXP-0002's `chances`)."""
    spec = gen.KEYS[key]["chances"]
    if spec[0] == "poisson":
        return float(spec[1])
    if spec[0] == "zip":
        return float(spec[1] * spec[2])
    raise SystemExit(f"{key}: no guard flaw for chances {spec[0]}")


def guard_theta(gen: ModuleType, key: str, band: str) -> float:
    """The flawed rate in a band whose true excess is GUARD_EXCESS: the excess
    (theta - mu) * chances a game * epl_per_event solved for theta (math.md, Result 6)."""
    epl = gen.stat(key, gen.peer_rate(key, band), peer=True).epl_per_event
    return gen.peer_rate(key, band) + GUARD_EXCESS / (mean_chances(gen, key) * epl)


def guard_rho(gen: ModuleType, key: str, band: str) -> float:
    """The flaw's odds over its band's peers (reported; the draws use the rate itself)."""
    return odds(guard_theta(gen, key, band)) / odds(gen.peer_rate(key, band))


def seed_names(gen: ModuleType) -> list[str]:
    clean = [f"players/{band}/{RHO}/{disp}" for band in gen.BANDS for disp in gen.DISPERSIONS]
    guard = [f"guard/{band}/{disp}" for band in gen.BANDS for disp in gen.DISPERSIONS]
    return clean + guard


def simulate_guard(gen: ModuleType, band: str, disp: str) -> dict[str, np.ndarray]:
    """One guard cell: per key, (players, games) chances and events, players in blocks of
    GUARD_PER_CELL by flaw type in GUARD_TYPES order; a block's own key at its flaw's odds, every
    other key at the peers' rate. EXP-0002's `chances` and `events`, from
    `seed(SEED_NS, "guard/<band>/<disp>")`."""
    rng = np.random.default_rng(seed(gen.SEED_NS, f"guard/{band}/{disp}"))
    players = GUARD_PER_CELL * len(GUARD_TYPES)
    out = {}
    for key, k in gen.KEYS.items():
        c = gen.chances(rng, k["chances"], players * GUARD_HORIZON).reshape(players, GUARD_HORIZON)
        e = np.zeros_like(c)
        for j, flawed in enumerate(GUARD_TYPES):
            block = slice(j * GUARD_PER_CELL, (j + 1) * GUARD_PER_CELL)
            theta = guard_theta(gen, key, band) if flawed == key else gen.true_rate(key, band, RHO)
            e[block] = gen.events(rng, c[block].ravel(), theta, k["per_game"], disp).reshape(
                c[block].shape
            )
        out[key] = np.stack([c, e])
    return out


def floored_metric(metric: str) -> bool:
    return metric.removeprefix("weakness:") in FLOORED


def at_floor(f: PlayerFacts, scale: float) -> PlayerFacts:
    """The facts with W1's and W9b's benchmark rows' `epl_per_event` times `scale`, and every
    other row unchanged (math.md, Result 1)."""

    def row(metric: str, s: Any) -> Any:
        if not floored_metric(metric):
            return s
        return s.model_copy(update={"epl_per_event": s.epl_per_event * scale})

    return f.model_copy(
        update={
            "reference": {k: row(k, s) for k, s in (f.reference or {}).items()},
            "model_reference": {k: row(k, s) for k, s in f.model_reference.items()},
        }
    )


class Identity:
    """The check of Result 1 on every estimate: against the reference build (scale 1), a build at
    floor `f` keeps W1's and W9b's posterior, interval, reason and minimum evidence, scales their
    excess by `c`, and credits them exactly when the identity says it must; every other key's
    estimate, and everything of the player but the estimates, is identical."""

    def __init__(self, cli_floor: float) -> None:
        self.cli_floor = cli_floor
        self.boundary = 0
        self.max_rel = 0.0

    def player(self, ref: PlayerProfile, p: PlayerProfile) -> None:
        if ref.model_dump(exclude={"estimates"}) != p.model_dump(exclude={"estimates"}):
            raise SystemExit(f"identity: {ref.id} changed beyond its estimates")
        if [e.key for e in ref.estimates] != [e.key for e in p.estimates]:
            raise SystemExit(f"identity: {ref.id}'s estimates are not in the same order")

    def compare(self, ref: Any, est: Any, floor: float, scale: float) -> None:
        if ref.key not in FLOORED:
            if est != ref:
                raise SystemExit(f"identity: {ref.key} changed at floor {floor}")
            return
        same = (
            est.posterior.mean == ref.posterior.mean
            and est.posterior.interval.low == ref.posterior.interval.low
            and est.posterior.interval.high == ref.posterior.interval.high
            and est.reason == ref.reason
            and est.min_evidence_met == ref.min_evidence_met
        )
        if not same:
            raise SystemExit(f"identity: {ref.key} changed beyond its excess at floor {floor}")
        want = ref.excess * scale
        rel = abs(est.excess - want) / want if want > 0 else abs(est.excess)
        self.max_rel = max(self.max_rel, rel)
        if rel > 1e-12:
            raise SystemExit(f"identity: {ref.key}'s excess is not scaled at floor {floor}")
        near = abs(ref.excess - floor) <= BOUNDARY
        if floor >= self.cli_floor:
            expect = ref.credible and ref.excess >= floor
            if est.credible != expect:
                if not near:
                    raise SystemExit(f"identity: {ref.key} credited wrongly at floor {floor}")
                self.boundary += 1
        elif ref.credible and not est.credible:
            raise SystemExit(f"identity: {ref.key} lost credit at a lower floor {floor}")


def compose(ref: PlayerProfile, scaled: PlayerProfile) -> PlayerProfile:
    """The product's profile at the per-key floor (math.md, Result 2): the reference build's
    estimates, except a W1 or W9b estimate that the scaled build does not credit, which is the
    scaled build's. Nothing is computed here; each estimate is one the cli returned."""
    out = [
        s if s.key in FLOORED and not s.credible else r
        for r, s in zip(ref.estimates, scaled.estimates, strict=True)
    ]
    return ref.model_copy(update={"estimates": out})


def contract_key(w: Any) -> str:
    return w.id if w.variant is None else f"{w.id}.{w.variant}"


def build(
    facts: list[PlayerFacts], cli_floor: float, budget: Budget, ident: Identity, ids: set[str]
) -> dict[float, list[list[str]]]:
    """Each player's ranked keys, in rank order, at every grid floor: one profile call a player
    and floor (the reference build, scale 1, first) and one rank call of the composed profile."""
    floors = sorted(GRID, key=lambda f: (f != cli_floor, f))
    ranked: dict[float, list[list[str]]] = {}
    ref_prof: list[PlayerProfile] = []
    for floor in floors:
        scale = cli_floor / floor
        out: list[list[str]] = []
        for j in range(0, len(facts), CHUNK):
            part = [at_floor(f, scale) for f in facts[j : j + CHUNK]]
            budget.spend("profile_calls", len(part))
            prof = lab.profile(ProfileRequest(players=part))
            ids.add(prof.algorithm_id)
            composed: list[PlayerProfile] = []
            for i, (f, p) in enumerate(zip(part, prof.players, strict=True)):
                if p.id != f.id:
                    raise SystemExit("cli responses out of order")
                if floor == cli_floor:
                    ref_prof.append(p)
                    composed.append(p)
                    continue
                ref = ref_prof[j + i]
                ident.player(ref, p)
                for r, e in zip(ref.estimates, p.estimates, strict=True):
                    ident.compare(r, e, floor, scale)
                composed.append(compose(ref, p))
            budget.spend("rank_calls", len(composed))
            rk = lab.rank(RankRequest(algorithm_id=prof.algorithm_id, players=composed))
            ids.add(rk.algorithm_id)
            for f, r in zip(part, rk.players, strict=True):
                if r.id != f.id:
                    raise SystemExit("cli responses out of order")
                out.append([contract_key(w) for w in r.ranked])
        ranked[floor] = out
    return ranked


def monotone(flags: dict[float, list[bool]]) -> bool:
    """Math.md, Result 3: a player flagged at a floor is flagged at every lower one."""
    rows = [flags[f] for f in GRID]
    return all(not (b and not a) for lo, hi in zip(rows, rows[1:]) for a, b in zip(lo, hi))


def unmoved(rows: dict[float, list[list[str]]]) -> list[int]:
    """Math.md, Result 4: each player's ranked keys other than W1 and W9b, the same at every
    floor; returns, per player, how many there are."""
    other = [[k for k in r if k not in FLOORED] for r in rows[GRID[0]]]
    for f in GRID:
        if [[k for k in r if k not in FLOORED] for r in rows[f]] != other:
            raise SystemExit(f"a key other than W1 and W9b moved at floor {f}")
    return [len(o) for o in other]


def run(gen: ModuleType, budget: Budget) -> tuple[str, float, dict, dict, Identity]:
    manifest = lab.algorithm()
    cli_floor = float(manifest["components"]["recommendation"]["rank_min_excess_per_game"])
    if cli_floor not in GRID:
        raise SystemExit(f"the cli's floor {cli_floor} is not on the grid")
    ident = Identity(cli_floor)
    ids: set[str] = set()
    cells = EXP13.cells(gen)
    clean_data = {cell: gen.simulate_cell(cell[0], RHO, cell[1]) for cell in cells}
    clean_meta = [(band, disp, i) for band, disp in cells for i in range(CLEAN_PER_CELL)]
    clean = {
        g: build(
            [
                gen.facts(b, f"{b}-{d}-{i:03d}-{g}", clean_data[(b, d)], i, g, SCHEDULE, RHO)
                for b, d, i in clean_meta
            ],
            cli_floor,
            budget,
            ident,
            ids,
        )
        for g in CLEAN_GAMES
    }
    del clean_data
    guard_data = {cell: simulate_guard(gen, cell[0], cell[1]) for cell in cells}
    guard_meta = [
        (band, disp, i, GUARD_TYPES[i // GUARD_PER_CELL])
        for band, disp in cells
        for i in range(GUARD_PER_CELL * len(GUARD_TYPES))
    ]
    guard = {
        g: build(
            [
                gen.facts(
                    b, f"guard-{b}-{d}-{t}-{i:03d}-{g}", guard_data[(b, d)], i, g, SCHEDULE, RHO
                )
                for b, d, i, t in guard_meta
            ],
            cli_floor,
            budget,
            ident,
            ids,
        )
        for g in GUARD_GAMES
    }
    if len(ids) != 1:
        raise SystemExit("the algorithm_id changed during the run")
    for g in CLEAN_GAMES:
        if not monotone({f: [bool(r) for r in clean[g][f]] for f in GRID}):
            raise SystemExit("a clean player's flag is not monotone in the floor")
    clean_arm = {"rows": clean, "meta": clean_meta}
    guard_arm = {"rows": guard, "meta": [(b, d, t) for b, d, _, t in guard_meta]}
    return ids.pop(), cli_floor, clean_arm, guard_arm, ident


# ---- the analysis (section 8) ------------------------------------------------------------------


def paired(ref: list[bool], cand: list[bool]) -> tuple[int, int, int, int]:
    """(n11, n10, n01, n00), the first share the candidate floor's."""
    n11 = sum(a and b for a, b in zip(cand, ref, strict=True))
    n10 = sum(a and not b for a, b in zip(cand, ref, strict=True))
    n01 = sum(b and not a for a, b in zip(cand, ref, strict=True))
    return n11, n10, n01, len(ref) - n11 - n10 - n01


def guard_holds(table: tuple[int, int, int, int]) -> tuple[bool, list[float]]:
    d, lo, hi = newcombe_paired(*table, GUARD_LEVEL)
    return lo > -MARGIN, [d, lo, hi]


def decide(
    clean_flagged: dict[float, int],
    clean_players: int,
    guard_tables: dict[float, dict[str, tuple[int, int, int, int]]],
    reference: float,
) -> dict[str, Any]:
    """Section 9. The candidate is the smallest grid floor whose 30-game clean count EXP-0013's
    rule holds (`clean_holds`). No candidate: "no floor on the grid". The candidate is the
    reference floor: "keep". Otherwise the guard at the candidate only, W1 and W9b at 30 and 80
    games: "ship" when every lower end lies above -MARGIN, else "the floor costs detection"."""
    floor = next((f for f in GRID if clean_holds(clean_flagged[f], clean_players)), None)
    if floor is None:
        return {"decision": "no floor on the grid", "floor": None, "guard": {}}
    if floor == reference:
        return {"decision": "keep", "floor": floor, "guard": {}}
    checks = {name: guard_holds(t) for name, t in sorted(guard_tables[floor].items())}
    held = all(ok for ok, _ in checks.values())
    return {
        "decision": "ship" if held else "the floor costs detection",
        "floor": floor,
        "guard": {name: {"holds": ok, "interval": iv} for name, (ok, iv) in checks.items()},
    }


def clean_holds(flagged: int, players: int) -> bool:
    """EXP-0013's rule, imported: its hold is the 95% Clopper-Pearson upper end at most 0.05."""
    return EXP13.decide(flagged, players)["decision"] == "hold"


def share(x: int, n: int) -> dict[str, Any]:
    lo, hi = EXP13.clopper_pearson(x, n, 0.95)
    wl, wh = wilson(x, n, 0.95)
    return {
        "flagged": x,
        "players": n,
        "share": r6(x / n),
        "clopper_pearson": [r6(lo), r6(hi)],
        "wilson95": [r6(wl), r6(wh)],
    }


def summarise(gen: ModuleType, cli_floor: float, clean: dict, guard: dict) -> dict[str, Any]:
    keys = list(gen.KEYS)
    n_clean = len(clean["meta"])
    flagged = {g: {f: [bool(r) for r in clean["rows"][g][f]] for f in GRID} for g in CLEAN_GAMES}
    counts = {f: sum(flagged[PRIMARY_GAMES][f]) for f in GRID}
    other = {g: unmoved(clean["rows"][g]) for g in CLEAN_GAMES}
    targets = [t for _, _, t in guard["meta"]]
    hits = {
        g: {
            f: [t in r[:2] for t, r in zip(targets, guard["rows"][g][f], strict=True)] for f in GRID
        }
        for g in GUARD_GAMES
    }
    tables: dict[float, dict[str, tuple[int, int, int, int]]] = {}
    for f in GRID:
        tables[f] = {}
        for g in GUARD_GAMES:
            for key in GUARD_TYPES:
                idx = [i for i, t in enumerate(targets) if t == key]
                ref = [hits[g][cli_floor][i] for i in idx]
                cand = [hits[g][f][i] for i in idx]
                tables[f][f"{key}@{g}"] = paired(ref, cand)
    rule = decide(counts, n_clean, tables, cli_floor)
    per_floor = []
    for f in GRID:
        row: dict[str, Any] = {"floor": f, "scale": r6(cli_floor / f)}
        row["clean"] = {str(g): share(sum(flagged[g][f]), n_clean) for g in CLEAN_GAMES}
        row["clean_holds"] = clean_holds(counts[f], n_clean)
        row["clean_by_key"] = {
            str(g): {key: sum(key in r for r in clean["rows"][g][f]) for key in keys}
            for g in CLEAN_GAMES
        }
        row["clean_floored_only"] = {
            str(g): sum(
                bool(r) and n == 0 for r, n in zip(clean["rows"][g][f], other[g], strict=True)
            )
            for g in CLEAN_GAMES
        }
        g_rows = {}
        for name, t in tables[f].items():
            d, lo, hi = newcombe_paired(*t, GUARD_LEVEL)
            n = sum(t)
            g_rows[name] = {
                "table": list(t),
                "recall": r6((t[0] + t[1]) / n),
                "recall_reference": r6((t[0] + t[2]) / n),
                "difference": r6(d),
                "newcombe90": [r6(lo), r6(hi)],
                # A loss is at most the reference recall, so a test whose reference recall is at
                # most the margin cannot show a loss beyond it: reported as uninformative
                # (section 4); it still enters the rule unchanged.
                "informative": (t[0] + t[2]) / n > MARGIN,
            }
        row["guard"] = g_rows
        per_floor.append(row)
    at = None if rule["floor"] is None else per_floor[GRID.index(rule["floor"])]["guard"]
    return {
        "decision": rule["decision"],
        "floor": rule["floor"],
        "guard_at_floor": {
            k: {
                "holds": v["holds"],
                "interval": [r6(x) for x in v["interval"]],
                "recall": at[k]["recall"] if at else None,
                "recall_reference": at[k]["recall_reference"] if at else None,
                "informative": at[k]["informative"] if at else None,
            }
            for k, v in rule["guard"].items()
        },
        # Clean players flagged by a key other than W1 and W9b, which no floor here moves
        # (math.md, Result 4): the D3 ceiling of a W1 and W9b floor, on these seeds.
        "clean_unmoved": {
            str(g): share(sum(n > 0 for n in other[g]), n_clean) for g in CLEAN_GAMES
        },
        "per_floor": per_floor,
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument(
        "--scratch",
        action="store_true",
        help="a feasibility run: draw every seed name under scratch/ (ADR 0106, Amendment 2)",
    )
    args = ap.parse_args()
    out_dir = Path(args.out)
    (out_dir / "figures").mkdir(parents=True, exist_ok=True)
    namespace = SCRATCH_NS if args.scratch else SEED_NS
    gen = load_generator(namespace)
    budget = Budget(BUDGET)
    design = {
        "floored_keys": list(FLOORED),
        "grid": list(GRID),
        "reference_floor": REFERENCE_FLOOR,
        "keys": list(gen.KEYS),
        "bands": list(gen.BANDS),
        "dispersions": list(gen.DISPERSIONS),
        "schedule": SCHEDULE,
        "clean_per_cell": CLEAN_PER_CELL,
        "clean_games": list(CLEAN_GAMES),
        "guard_types": list(GUARD_TYPES),
        "guard_excess": GUARD_EXCESS,
        "guard_per_cell": GUARD_PER_CELL,
        "guard_games": list(GUARD_GAMES),
        "guard_rho": {k: {b: r6(guard_rho(gen, k, b)) for b in gen.BANDS} for k in GUARD_TYPES},
        "seed_namespace": namespace,
        "seed_names": seed_names(gen),
        "target": TARGET,
        "margin": MARGIN,
        "guard_level": GUARD_LEVEL,
    }
    try:
        algorithm_id, cli_floor, clean, guard, ident = run(gen, budget)
    except BudgetExceeded as e:
        write_results(
            out_dir,
            {
                "experiment": EXP,
                "algorithm_id": lab.algorithm()["id"],
                "design": design,
                "failed": str(e),
                "compute": budget.record(),
            },
        )
        return 1
    body = summarise(gen, cli_floor, clean, guard)
    write_results(
        out_dir,
        {
            "experiment": EXP,
            "algorithm_id": algorithm_id,
            "cli_floor": cli_floor,
            "design": design,
            **body,
            "identity": {
                "boundary_estimates": ident.boundary,
                "max_relative_excess_error": ident.max_rel,
            },
            "compute": budget.record(),
        },
    )
    figure(out_dir / "figures", body)
    return 0


def figure(fig_dir: Path, body: dict[str, Any]) -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    rows = body["per_floor"]
    floors = [r["floor"] for r in rows]
    c = [r["clean"][str(PRIMARY_GAMES)] for r in rows]
    shares = [x["share"] for x in c]
    lo = [x["share"] - x["clopper_pearson"][0] for x in c]
    hi = [x["clopper_pearson"][1] - x["share"] for x in c]
    fig, (a, b) = plt.subplots(1, 2, figsize=(9, 3.6))
    a.errorbar(floors, shares, yerr=[lo, hi], marker="o", ms=3, capsize=2, color="black")
    a.axhline(TARGET, color="grey", lw=0.8, ls="--")
    a.axhline(body["clean_unmoved"][str(PRIMARY_GAMES)]["share"], color="grey", lw=0.8, ls=":")
    a.set_xlabel("W1 and W9b floor (points a game)")
    a.set_ylabel(f"clean players flagged at {PRIMARY_GAMES} games")
    styles = {(k, g): s for (k, g), s in zip(
        [(k, g) for k in GUARD_TYPES for g in GUARD_GAMES], ("-", "--", "-.", ":"), strict=True
    )}
    for (key, g), style in styles.items():
        b.plot(
            floors,
            [r["guard"][f"{key}@{g}"]["recall"] for r in rows],
            style,
            color="black",
            label=f"{key}, {g} games",
        )
    b.set_xlabel("W1 and W9b floor (points a game)")
    b.set_ylabel("recall at 2, flawed players")
    b.legend(frameon=False)
    fig.tight_layout()
    fig.savefig(fig_dir / "floor-grid.png", dpi=120, metadata={"Software": None})
    plt.close(fig)


if __name__ == "__main__":
    raise SystemExit(main())
