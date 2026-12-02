"""EXP-0038: the ranking floor that keeps a clean player unflagged (preregistration.md, issue #218)

A registered grid of ranking floors (`RANK_MIN_EXCESS_PER_GAME`, ADR 0101), one value for every
key, from today's 0.02 to 0.10 points a game. At each floor:

- the clean arm: EXP-0013's design, imported (its frozen analysis.py and EXP-0002's generator,
  `inputs.sha256`), 774 players with every key at the peers' rate, on this experiment's seeds,
  built at 30 and 60 games; a player is flagged when the ranked list is not empty;
- the detection guard: players flawed on one key at the odds over their peers of the bench
  suite's injected rate (`bench::suite::FLAWS`), every other key at the peers' rate, built from
  EXP-0002's frozen primitives at 30 and 80 games; a hit is the flawed key in the top two.

How the floor is varied without re-implementing the ranking (math.md, Result 1). The cli has no
knob for the floor. Its one use is `excess >= RANK_MIN_EXCESS_PER_GAME`, and the excess is
`max(0, mean - median) * chances a game * epl_per_event`, where `epl_per_event` comes from the
benchmark row in the facts and is read nowhere else on the lab path. So multiplying every row's
`epl_per_event` by `c = F / f`, where `F` is the cli's own floor (read from its manifest),
multiplies every excess and every priority by `c` and leaves the rest of each estimate alone:
the production profile and ranking then credit exactly the estimates whose unscaled excess is at
least `f`, in the same order. `at_floor` is that transformation and nothing else. Every estimate
at every floor is checked against the reference build (`c = 1`): the posterior, the interval, the
reason and the minimum evidence must be unchanged, the excess scaled by `c`, and `credible` must
be what the identity says. A violation away from the floor's own value stops the run.

The rule (`decide`, section 9): the smallest grid floor whose 30-game clean count EXP-0013's rule
holds (its 95% Clopper-Pearson upper end at most 0.05); then the guard, at that floor only,
against the reference floor: for every flaw type at 30 and at 80 games, the lower end of the 90%
Newcombe interval of the paired difference in recall at 2 lies above -0.10.

    python analysis.py --out DIR    # DIR/results.json and DIR/figures/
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
from rematch_lab.models import PlayerFacts, ProfileRequest, RankRequest
from rematch_lab.stats import newcombe_paired, wilson

EXP = "EXP-0038"
# The registered run's seed namespace (review.md, part one, concern 1): the feasibility run drew
# the namespace "EXP-0038", which is retired; this one was never drawn before the freeze.
SEED_NS = "EXP-0038/registered"
HERE = Path(__file__).resolve().parent
EXPERIMENTS = HERE.parent

# ---- the grid (section 3) ----------------------------------------------------------------------
# One floor for every key, in points a game: today's 0.02 (the reference), then every 0.005 to
# 0.10. Fixed before anything ran; never extended.
GRID = tuple(round(0.02 + 0.005 * i, 3) for i in range(17))
REFERENCE_FLOOR = 0.02  # the champion's RANK_MIN_EXCESS_PER_GAME (ADR 0101)

# ---- the clean arm (section 7): EXP-0013's design ----------------------------------------------
RHO = 1.0
CLEAN_PER_CELL = 129  # 6 cells: 774 players, EXP-0013's size (math.md, Result 6)
CLEAN_GAMES = (30, 60)  # 30 decides; 60 is reported beside it
PRIMARY_GAMES = 30

# ---- the detection guard (section 7) -----------------------------------------------------------
# The bench suite's injected rate of each flaw (backend/crates/bench/src/suite.rs, FLAWS), read
# against band B2's peers to give the flaw's odds over its peers, which every band then keeps.
SUITE_RATE = {"W1": 0.05, "W4.missed": 0.5, "W7.traps": 0.3, "W9b": 0.25, "W5": 0.5}
GUARD_PER_CELL = 20  # per flaw type and cell: 120 players a type, 600 in all (section 6)
GUARD_GAMES = (30, 80)
GUARD_HORIZON = 80  # games drawn per guard player

SCHEDULE = "spread"  # EXP-0002's two games a day
CHUNK = 200  # players a cli call

# ---- the rule (section 9) ----------------------------------------------------------------------
TARGET = 0.05  # ADR 0119, D3
MARGIN = 0.10  # the guard's non-inferiority margin in recall at 2, per flaw type
GUARD_LEVEL = 0.90  # two-sided level of the guard's Newcombe interval (section 6: not 0.80)
BOUNDARY = 1e-9  # an excess this close to a floor may round either way (math.md, Result 1)

# ---- the compute budget (section 0) ------------------------------------------------------------
_CLEAN_BUILDS = CLEAN_PER_CELL * 6 * len(CLEAN_GAMES) * len(GRID)
_GUARD_BUILDS = GUARD_PER_CELL * 6 * len(SUITE_RATE) * len(GUARD_GAMES) * len(GRID)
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


def load_generator() -> ModuleType:
    """EXP-0002's frozen generator, through EXP-0013's loader, on this experiment's namespace."""
    gen = EXP13.load_generator(CLEAN_PER_CELL)
    gen.SEED_NS = SEED_NS
    return gen


def odds(p: float) -> float:
    return p / (1.0 - p)


def guard_rho(gen: ModuleType, key: str) -> float:
    """The flaw's odds over its peers: the suite's rate against band B2's peer rate."""
    return odds(SUITE_RATE[key]) / odds(gen.peer_rate(key, "B2"))


def seed_names(gen: ModuleType) -> list[str]:
    clean = [f"players/{band}/{RHO}/{disp}" for band in gen.BANDS for disp in gen.DISPERSIONS]
    guard = [f"guard/{band}/{disp}" for band in gen.BANDS for disp in gen.DISPERSIONS]
    return clean + guard


def simulate_guard(gen: ModuleType, band: str, disp: str) -> dict[str, np.ndarray]:
    """One guard cell: per key, (players, games) chances and events, players in blocks of
    GUARD_PER_CELL by flaw type in key order; a block's own key at its flaw's odds, every other
    key at the peers' rate. EXP-0002's `chances` and `events`, from
    `seed(SEED_NS, "guard/<band>/<disp>")`."""
    rng = np.random.default_rng(seed(SEED_NS, f"guard/{band}/{disp}"))
    types = list(gen.KEYS)
    players = GUARD_PER_CELL * len(types)
    out = {}
    for key, k in gen.KEYS.items():
        c = gen.chances(rng, k["chances"], players * GUARD_HORIZON).reshape(players, GUARD_HORIZON)
        e = np.zeros_like(c)
        for j, flawed in enumerate(types):
            rho = guard_rho(gen, key) if flawed == key else RHO
            block = slice(j * GUARD_PER_CELL, (j + 1) * GUARD_PER_CELL)
            theta = gen.true_rate(key, band, rho)
            e[block] = gen.events(rng, c[block].ravel(), theta, k["per_game"], disp).reshape(
                c[block].shape
            )
        out[key] = np.stack([c, e])
    return out


def at_floor(f: PlayerFacts, scale: float) -> PlayerFacts:
    """The facts with every benchmark row's `epl_per_event` times `scale` (math.md, Result 1)."""

    def row(s: Any) -> Any:
        return s.model_copy(update={"epl_per_event": s.epl_per_event * scale})

    return f.model_copy(
        update={
            "reference": {k: row(s) for k, s in (f.reference or {}).items()},
            "model_reference": {k: row(s) for k, s in f.model_reference.items()},
        }
    )


class Identity:
    """The check of Result 1 on every estimate: against the reference build (scale 1), a build
    at floor `f` keeps the posterior, the interval, the reason and the minimum evidence, scales
    the excess by `c`, and credits an estimate exactly when the identity says it must."""

    def __init__(self, cli_floor: float) -> None:
        self.cli_floor = cli_floor
        self.boundary = 0
        self.max_rel = 0.0

    def compare(self, ref: Any, est: Any, floor: float, scale: float) -> None:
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


def contract_key(w: Any) -> str:
    return w.id if w.variant is None else f"{w.id}.{w.variant}"


def build(
    facts: list[PlayerFacts], cli_floor: float, budget: Budget, ident: Identity, ids: set[str]
) -> dict[float, list[list[str]]]:
    """Each player's ranked keys, in rank order, at every grid floor: one profile and one rank
    call a player and floor, the reference build (scale 1) first."""
    floors = sorted(GRID, key=lambda f: (f != cli_floor, f))
    ranked: dict[float, list[list[str]]] = {}
    ref_est: list[dict[str, Any]] = []
    for floor in floors:
        scale = cli_floor / floor
        out: list[list[str]] = []
        for j in range(0, len(facts), CHUNK):
            part = [at_floor(f, scale) for f in facts[j : j + CHUNK]]
            budget.spend("profile_calls", len(part))
            prof = lab.profile(ProfileRequest(players=part))
            budget.spend("rank_calls", len(part))
            rk = lab.rank(RankRequest(algorithm_id=prof.algorithm_id, players=prof.players))
            ids.update({prof.algorithm_id, rk.algorithm_id})
            for i, (f, p, r) in enumerate(zip(part, prof.players, rk.players, strict=True)):
                if p.id != f.id or r.id != f.id:
                    raise SystemExit("cli responses out of order")
                est = {e.key: e for e in p.estimates}
                if floor == cli_floor:
                    ref_est.append(est)
                else:
                    ref = ref_est[j + i]
                    for key, e in est.items():
                        ident.compare(ref[key], e, floor, scale)
                out.append([contract_key(w) for w in r.ranked])
        ranked[floor] = out
    return ranked


def monotone(flags: dict[float, list[bool]]) -> bool:
    """Math.md, Result 2: a player flagged at a floor is flagged at every lower one."""
    rows = [flags[f] for f in GRID]
    return all(not (b and not a) for lo, hi in zip(rows, rows[1:]) for a, b in zip(lo, hi))


def run(gen: ModuleType, budget: Budget) -> tuple[str, float, dict, dict, Identity]:
    manifest = lab.algorithm()
    cli_floor = float(manifest["components"]["recommendation"]["rank_min_excess_per_game"])
    if cli_floor not in GRID:
        raise SystemExit(f"the cli's floor {cli_floor} is not on the grid")
    ident = Identity(cli_floor)
    ids: set[str] = set()
    cells = EXP13.cells(gen)
    types = list(gen.KEYS)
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
        (band, disp, i, types[i // GUARD_PER_CELL])
        for band, disp in cells
        for i in range(GUARD_PER_CELL * len(types))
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
    reference floor: "keep". Otherwise the guard at the candidate only, every type and
    checkpoint: "ship" when every lower end lies above -MARGIN, else "the floor costs
    detection"."""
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
            for key in keys:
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
            key: sum(key in r for r in clean["rows"][PRIMARY_GAMES][f]) for key in keys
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
            }
        row["guard"] = g_rows
        for g in GUARD_GAMES:
            row[f"guard_macro_{g}"] = r6(
                sum(g_rows[f"{key}@{g}"]["recall"] for key in keys) / len(keys)
            )
        per_floor.append(row)
    return {
        "decision": rule["decision"],
        "floor": rule["floor"],
        "guard_at_floor": {
            k: {
                "holds": v["holds"],
                "interval": [r6(x) for x in v["interval"]],
                "recall": per_floor[GRID.index(rule["floor"])]["guard"][k]["recall"],
                "recall_reference": per_floor[GRID.index(rule["floor"])]["guard"][k][
                    "recall_reference"
                ],
            }
            for k, v in rule["guard"].items()
        },
        "per_floor": per_floor,
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    out_dir = Path(args.out)
    (out_dir / "figures").mkdir(parents=True, exist_ok=True)
    gen = load_generator()
    budget = Budget(BUDGET)
    design = {
        "grid": list(GRID),
        "reference_floor": REFERENCE_FLOOR,
        "keys": list(gen.KEYS),
        "bands": list(gen.BANDS),
        "dispersions": list(gen.DISPERSIONS),
        "schedule": SCHEDULE,
        "clean_per_cell": CLEAN_PER_CELL,
        "clean_games": list(CLEAN_GAMES),
        "guard_per_cell": GUARD_PER_CELL,
        "guard_games": list(GUARD_GAMES),
        "guard_rho": {k: r6(guard_rho(gen, k)) for k in gen.KEYS},
        "seed_namespace": SEED_NS,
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
    a.set_xlabel("ranking floor (points a game)")
    a.set_ylabel(f"clean players flagged at {PRIMARY_GAMES} games")
    for g, style in zip(GUARD_GAMES, ("-", "--"), strict=True):
        b.plot(
            floors, [r[f"guard_macro_{g}"] for r in rows], style, color="black", label=f"{g} games"
        )
    b.set_xlabel("ranking floor (points a game)")
    b.set_ylabel("macro recall at 2, flawed players")
    b.legend(frameon=False)
    fig.tight_layout()
    fig.savefig(fig_dir / "floor-grid.png", dpi=120, metadata={"Software": None})
    plt.close(fig)


if __name__ == "__main__":
    raise SystemExit(main())
