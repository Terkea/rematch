"""EXP-0040: W5's false weaknesses on clean players (preregistration.md, issue #230)

W5 (failing to convert a winning position) has no peer row by design: its benchmark is the
evaluation's own prediction (`model_baseline`, ADR 0101), and its posterior keeps the flat prior
Beta(1, 1) (`estimate_weakness_against_model`, the override `Some((0.5, 2.0))`). Every other key
is shrunk towards its benchmark's rate by the champion's prior rule (EXP-0006, ADR 0110): the
prior {pooled_rate, n0[key]}, worth at most two of the player's own games. The candidate gives W5
that same rule, centred on its evaluation baseline, and changes nothing else (math.md, Result 1
says why W5 flags clean players; Result 2 why this is the lever).

Two arms on the same players, the same draws:

- the reference: the facts as EXP-0002's generator writes them, W5's row in `model_reference`;
- the candidate: the same facts with W5's row also in `reference`. `compute_estimates` then takes
  it as W5's benchmark and calls `estimate_weakness`, the champion's prior rule, instead of
  `estimate_weakness_against_model`. Its W5 estimate is the one a product build with the
  candidate would give, except for `model_baseline` (false here, true there), which nothing in
  the ranking reads; every other key's estimate is the reference's (math.md, Result 2). Each
  player is checked against that identity, and the run stops on any violation.

The clean arm is EXP-0013's design, imported, at eight times EXP-0039's size: 12,288 players with every
key at the peers' rate, built at 30 and 60 games. The guard: players with a W5 flaw whose true
excess is 0.06 points a game in every band, every other key at the peers' rate, built at 30 and
80 games; a hit is W5 in the top two.

The rule (`decide`, section 9): the candidate's W5 share of clean players at 30 games is shown at
most 0.02 (its 95% Clopper-Pearson upper end, one-sided 97.5%), and the guard holds at 80 games
(the lower end of the 90% Newcombe interval of the paired difference in recall at 2 lies above
-0.10).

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

EXP = "EXP-0040"
# The registered run's seed namespace, drawn by nothing before the freeze. A feasibility run
# (--scratch) draws its names under scratch/ instead (ADR 0106, Amendment 2).
SEED_NS = "EXP-0040"
SCRATCH_NS = "EXP-0040/scratch"
HERE = Path(__file__).resolve().parent
EXPERIMENTS = HERE.parent

# ---- the change (section 3) --------------------------------------------------------------------
KEY = "W5"  # the one key whose estimate changes
ARMS = ("reference", "candidate")

# ---- the clean arm (section 7): EXP-0013's design, eight times EXP-0039's size -----------------
RHO = 1.0
CLEAN_PER_CELL = 2048  # 6 cells: 12,288 players (section 6)
CLEAN_GAMES = (30, 60)  # 30 decides; 60 is reported beside it
PRIMARY_GAMES = 30

# ---- the detection guard (section 7) -----------------------------------------------------------
# The W5 flaw's true excess, in points a game, in every band: the cost in B2 of the suite's two
# smallest flaws (EXP-0038 math.md, Result 5), the size EXP-0039's guard protected.
GUARD_EXCESS = 0.06
GUARD_PER_CELL = 640  # 3,840 W5-flawed players (section 6, power.py)
GUARD_GAMES = (30, 80)
GUARD_DECIDING = 80  # the checkpoint the rule reads; 30 is reported (math.md, Result 6)
GUARD_HORIZON = 80  # games drawn per guard player

SCHEDULE = "spread"  # EXP-0002's two games a day
CHUNK = 100  # players a cli call, per arm

# ---- the rule (section 9) ----------------------------------------------------------------------
BAR = 0.02  # W5's clean share at 30 games must be shown at most this (math.md, Result 4)
LEVEL = 0.95  # two-sided level of the Clopper-Pearson interval: its upper end is one-sided 97.5%
MARGIN = 0.10  # the guard's non-inferiority margin in recall at 2
GUARD_LEVEL = 0.90  # two-sided level of the guard's Newcombe interval (EXP-0038, EXP-0039)
PRIOR_TOL = 1e-12  # relative tolerance of the posterior's shapes against the prior rule
# The prior rule the candidate gives W5, for the identity check only (the cli applies it): W5's
# n0 (`constants.rs`) and the champion's cap in the player's own games (`variant.rs`, EXP-0006).
N0_W5 = 30.0
PRIOR_GAMES = 2.0
FLAT = (0.5, 2.0)  # today's W5 prior, `estimate_weakness_against_model`

# ---- the compute budget (section 0) ------------------------------------------------------------
_CLEAN_BUILDS = CLEAN_PER_CELL * 6 * len(CLEAN_GAMES) * len(ARMS)
_GUARD_BUILDS = GUARD_PER_CELL * 6 * len(GUARD_GAMES) * len(ARMS)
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


# EXP-0013's frozen analysis.py (inputs.sha256): its interval and generator loader.
EXP13 = load("exp0013", EXPERIMENTS / "EXP-0013" / "analysis.py")


def load_generator(namespace: str) -> ModuleType:
    """EXP-0002's frozen generator, through EXP-0013's loader, on this experiment's namespace."""
    gen = EXP13.load_generator(CLEAN_PER_CELL)
    gen.SEED_NS = namespace
    return gen


def w5_chances(gen: ModuleType) -> float:
    """W5's mean chances a game in the generator: one with probability 0.4."""
    spec = gen.KEYS[KEY]["chances"]
    if spec[0] != "bernoulli":
        raise SystemExit(f"{KEY}: chances {spec[0]}, not bernoulli")
    return float(spec[1])


def guard_theta(gen: ModuleType, band: str) -> float:
    """The flawed W5 rate whose true excess over the evaluation baseline is GUARD_EXCESS:
    (theta - median) * chances a game * epl_per_event solved for theta (math.md, Result 6). The
    baseline row is the same in every band, so the rate is too."""
    row = gen.stat(KEY, gen.KEYS[KEY]["mu_b2"], peer=False)
    return row.median + GUARD_EXCESS / (w5_chances(gen) * row.epl_per_event)


def seed_names(gen: ModuleType) -> list[str]:
    clean = [f"players/{band}/{RHO}/{disp}" for band in gen.BANDS for disp in gen.DISPERSIONS]
    guard = [f"guard/{band}/{disp}" for band in gen.BANDS for disp in gen.DISPERSIONS]
    return clean + guard


def simulate_guard(gen: ModuleType, band: str, disp: str) -> dict[str, np.ndarray]:
    """One guard cell: per key, (players, games) chances and events; W5 at the flaw's rate, every
    other key at the peers' rate. EXP-0002's `chances` and `events`, from
    `seed(SEED_NS, "guard/<band>/<disp>")`."""
    rng = np.random.default_rng(seed(gen.SEED_NS, f"guard/{band}/{disp}"))
    out = {}
    for key, k in gen.KEYS.items():
        theta = guard_theta(gen, band) if key == KEY else gen.true_rate(key, band, RHO)
        c = gen.chances(rng, k["chances"], GUARD_PER_CELL * GUARD_HORIZON).reshape(
            GUARD_PER_CELL, GUARD_HORIZON
        )
        e = gen.events(rng, c.ravel(), theta, k["per_game"], disp).reshape(c.shape)
        out[key] = np.stack([c, e])
    return out


def candidate(f: PlayerFacts) -> PlayerFacts:
    """The candidate's facts (math.md, Result 2): W5's evaluation-baseline row also served as its
    benchmark row, so the cli estimates W5 with the champion's prior rule against it. Nothing
    else changes."""
    row = f.model_reference[KEY]
    return f.model_copy(update={"reference": {**(f.reference or {}), f"weakness:{KEY}": row}})


# W5's fields that the prior does not touch: the data, the benchmark, the evidence, the reason.
SAME = (
    "key",
    "k",
    "n",
    "n_unweighted",
    "k_unweighted",
    "band_median",
    "band_p40",
    "trainability",
    "min_evidence_met",
    "reason",
    "invalid_points",
)


class Identity:
    """The check of Result 2 on every player: the candidate's build keeps everything of the
    reference's but W5's posterior and what follows from it (confidence, percentile, excess,
    precision, credit, priority) and the `model_baseline` mark; the reference's W5 posterior is
    the flat Beta(1, 1) updated by the counts, and the candidate's is the prior
    {baseline rate, min(n0[W5], 2 n / games)} updated by the same counts."""

    def __init__(self, mu: float) -> None:
        self.mu = mu
        self.players = 0
        self.max_rel = 0.0

    def _shapes(self, est: Any, mu: float, strength: float) -> None:
        for got, want in (
            (est.posterior.alpha, strength * mu + est.k),
            (est.posterior.beta, strength * (1.0 - mu) + est.n - est.k),
        ):
            rel = abs(got - want) / want
            self.max_rel = max(self.max_rel, rel)
            if rel > PRIOR_TOL:
                raise SystemExit(f"identity: W5's posterior is not the prior rule's ({got}, {want})")

    def player(self, ref: PlayerProfile, cand: PlayerProfile) -> None:
        if ref.model_dump(exclude={"estimates"}) != cand.model_dump(exclude={"estimates"}):
            raise SystemExit(f"identity: {ref.id} changed beyond its estimates")
        if [e.key for e in ref.estimates] != [e.key for e in cand.estimates]:
            raise SystemExit(f"identity: {ref.id}'s estimates are not in the same order")
        for r, c in zip(ref.estimates, cand.estimates, strict=True):
            if r.key != KEY:
                if c != r:
                    raise SystemExit(f"identity: {r.key} changed for {ref.id}")
                continue
            if any(getattr(r, a) != getattr(c, a) for a in SAME):
                raise SystemExit(f"identity: W5's data or benchmark changed for {ref.id}")
            if not (r.model_baseline and not c.model_baseline):
                raise SystemExit(f"identity: W5 is not marked as the arms say for {ref.id}")
            if r.n > 0:
                self._shapes(r, *FLAT)
                self._shapes(c, self.mu, min(N0_W5, PRIOR_GAMES * c.n / ref.games_in_window))
        self.players += 1


def contract_key(w: Any) -> str:
    return w.id if w.variant is None else f"{w.id}.{w.variant}"


def w5_of(p: PlayerProfile) -> Any:
    return next(e for e in p.estimates if e.key == KEY)


def build(
    facts: list[PlayerFacts], budget: Budget, ident: Identity, ids: set[str], tally: dict
) -> dict[str, list[tuple[str, ...]]]:
    """Each player's ranked keys, in rank order, in each arm: one profile call and one rank call
    a player and arm. `tally` counts W5's evidence and credit in each arm (exploratory)."""
    out: dict[str, list[tuple[str, ...]]] = {arm: [] for arm in ARMS}
    for j in range(0, len(facts), CHUNK):
        ref_facts = facts[j : j + CHUNK]
        part = ref_facts + [candidate(f) for f in ref_facts]
        budget.spend("profile_calls", len(part))
        prof = lab.profile(ProfileRequest(players=part))
        ids.add(prof.algorithm_id)
        for f, p in zip(part, prof.players, strict=True):
            if p.id != f.id:
                raise SystemExit("cli responses out of order")
        m = len(ref_facts)
        refs, cands = prof.players[:m], prof.players[m:]
        for r, c in zip(refs, cands, strict=True):
            ident.player(r, c)
            tally["evidence"] += w5_of(r).min_evidence_met
            tally["credible_reference"] += w5_of(r).credible
            tally["credible_candidate"] += w5_of(c).credible
        budget.spend("rank_calls", len(part))
        rk = lab.rank(RankRequest(algorithm_id=prof.algorithm_id, players=refs + cands))
        ids.add(rk.algorithm_id)
        for f, r in zip(part, rk.players, strict=True):
            if r.id != f.id:
                raise SystemExit("cli responses out of order")
        out["reference"] += [tuple(contract_key(w) for w in r.ranked) for r in rk.players[:m]]
        out["candidate"] += [tuple(contract_key(w) for w in r.ranked) for r in rk.players[m:]]
    return out


def arm_rows(
    gen: ModuleType,
    budget: Budget,
    ident: Identity,
    ids: set[str],
    games: tuple[int, ...],
    draw: Any,
    prefix: str,
    per_cell: int,
) -> tuple[dict[int, dict[str, list]], list[tuple[str, str]], dict[int, dict[str, int]]]:
    """One arm, cell by cell (so the draws of one cell are in memory at a time): each
    checkpoint's ranked keys per player and arm, the players' (band, dispersion), and the
    tallies."""
    rows: dict[int, dict[str, list]] = {g: {arm: [] for arm in ARMS} for g in games}
    tallies = {
        g: {"evidence": 0, "credible_reference": 0, "credible_candidate": 0} for g in games
    }
    meta: list[tuple[str, str]] = []
    for band, disp in EXP13.cells(gen):
        data = draw(band, disp)
        meta += [(band, disp)] * per_cell
        for g in games:
            # The facts are built one CHUNK at a time, so a cell's facts are never all in memory.
            for j in range(0, per_cell, CHUNK):
                facts = [
                    gen.facts(band, f"{prefix}{band}-{disp}-{i:04d}-{g}", data, i, g, SCHEDULE, RHO)
                    for i in range(j, min(j + CHUNK, per_cell))
                ]
                got = build(facts, budget, ident, ids, tallies[g])
                for arm in ARMS:
                    rows[g][arm] += got[arm]
        del data
    return rows, meta, tallies


def run(gen: ModuleType, budget: Budget) -> tuple[str, dict, dict, Identity]:
    ident = Identity(gen.stat(KEY, gen.KEYS[KEY]["mu_b2"], peer=False).pooled_rate)
    ids: set[str] = set()
    clean = arm_rows(
        gen,
        budget,
        ident,
        ids,
        CLEAN_GAMES,
        lambda b, d: gen.simulate_cell(b, RHO, d),
        "",
        CLEAN_PER_CELL,
    )
    guard = arm_rows(
        gen,
        budget,
        ident,
        ids,
        GUARD_GAMES,
        lambda b, d: simulate_guard(gen, b, d),
        "guard-",
        GUARD_PER_CELL,
    )
    if len(ids) != 1:
        raise SystemExit("the algorithm_id changed during the run")
    return ids.pop(), {"rows": clean[0], "meta": clean[1], "tally": clean[2]}, {
        "rows": guard[0],
        "meta": guard[1],
        "tally": guard[2],
    }, ident


# ---- the analysis (section 8) ------------------------------------------------------------------


def paired(ref: list[bool], cand: list[bool]) -> tuple[int, int, int, int]:
    """(n11, n10, n01, n00), the first share the candidate's."""
    n11 = sum(a and b for a, b in zip(cand, ref, strict=True))
    n10 = sum(a and not b for a, b in zip(cand, ref, strict=True))
    n01 = sum(b and not a for a, b in zip(cand, ref, strict=True))
    return n11, n10, n01, len(ref) - n11 - n10 - n01


def w5_holds(flagged: int, players: int) -> tuple[bool, float]:
    """The primary criterion: the 95% Clopper-Pearson upper end of W5's clean share at most BAR."""
    hi = EXP13.clopper_pearson(flagged, players, LEVEL)[1]
    return hi <= BAR, hi


def guard_holds(table: tuple[int, int, int, int]) -> tuple[bool, list[float]]:
    d, lo, hi = newcombe_paired(*table, GUARD_LEVEL)
    return lo > -MARGIN, [d, lo, hi]


def decide(
    w5_flagged: int, players: int, guard_table: tuple[int, int, int, int]
) -> dict[str, Any]:
    """Section 9. W5's clean share under the candidate at 30 games not shown at most BAR: "not
    enough". Shown, and the guard at 80 games holds: "ship". Shown, and it fails: "the prior costs
    detection"."""
    ok, hi = w5_holds(w5_flagged, players)
    if not ok:
        return {"decision": "not enough", "w5_upper": hi, "guard": None}
    held, iv = guard_holds(guard_table)
    return {
        "decision": "ship" if held else "the prior costs detection",
        "w5_upper": hi,
        "guard": {"holds": held, "interval": iv},
    }


def share(x: int, n: int) -> dict[str, Any]:
    lo, hi = EXP13.clopper_pearson(x, n, LEVEL)
    wl, wh = wilson(x, n, 0.95)
    return {
        "flagged": x,
        "players": n,
        "share": r6(x / n),
        "clopper_pearson": [r6(lo), r6(hi)],
        "wilson95": [r6(wl), r6(wh)],
    }


def paired_report(table: tuple[int, int, int, int], level: float) -> dict[str, Any]:
    d, lo, hi = newcombe_paired(*table, level)
    n = sum(table)
    return {
        "table": list(table),
        "candidate": r6((table[0] + table[1]) / n),
        "reference": r6((table[0] + table[2]) / n),
        "difference": r6(d),
        "newcombe": [r6(lo), r6(hi)],
        "level": level,
    }


def summarise(gen: ModuleType, clean: dict, guard: dict) -> dict[str, Any]:
    keys = list(gen.KEYS)
    n_clean = len(clean["meta"])
    w5 = {
        g: {arm: [KEY in r for r in clean["rows"][g][arm]] for arm in ARMS} for g in CLEAN_GAMES
    }
    hits = {
        g: {arm: [KEY in r[:2] for r in guard["rows"][g][arm]] for arm in ARMS}
        for g in GUARD_GAMES
    }
    tables = {g: paired(hits[g]["reference"], hits[g]["candidate"]) for g in GUARD_GAMES}
    rule = decide(sum(w5[PRIMARY_GAMES]["candidate"]), n_clean, tables[GUARD_DECIDING])
    clean_out: dict[str, Any] = {}
    for g in CLEAN_GAMES:
        rows = clean["rows"][g]
        clean_out[str(g)] = {
            "w5": {arm: share(sum(w5[g][arm]), n_clean) for arm in ARMS},
            # Same players in both arms: W5's flags, candidate against reference (exploratory).
            "w5_paired": paired_report(paired(w5[g]["reference"], w5[g]["candidate"]), 0.95),
            # Any ranked key: D3's share in each arm (confirmatory secondary, deciding nothing).
            "any": {arm: share(sum(bool(r) for r in rows[arm]), n_clean) for arm in ARMS},
            # Flagged by keys other than W5 alone: what no W5 change moves (math.md, Result 7).
            "other_keys": share(
                sum(any(k != KEY for k in r) for r in rows["reference"]), n_clean
            ),
            "by_key": {arm: {k: sum(k in r for r in rows[arm]) for k in keys} for arm in ARMS},
            "w5_evidence_met": clean["tally"][g]["evidence"],
            "w5_credible": {
                "reference": clean["tally"][g]["credible_reference"],
                "candidate": clean["tally"][g]["credible_candidate"],
            },
        }
    guard_out: dict[str, Any] = {}
    for g in GUARD_GAMES:
        t = tables[g]
        rep = paired_report(t, GUARD_LEVEL)
        # A loss beyond the margin needs a reference recall above it; a test is marked informative
        # only when it could lose the margin and still keep half its detections, a reference
        # recall above twice the margin (section 4, math.md Result 5c). The rule reads 80 games.
        rep["informative"] = (t[0] + t[2]) / sum(t) > 2 * MARGIN
        rep["by_band"] = {
            band: {
                arm: r6(
                    sum(h for h, (b, _) in zip(hits[g][arm], guard["meta"], strict=True) if b == band)
                    / sum(b == band for b, _ in guard["meta"])
                )
                for arm in ARMS
            }
            for band in gen.BANDS
        }
        rep["w5_evidence_met"] = guard["tally"][g]["evidence"]
        # Exploratory, never read by `decide`: W5 anywhere in the list (a flag, not a top two), the
        # quantity the planning model measures, so the run shows the gap that math.md's Results 3
        # and 7 call a lower bound.
        flags = [
            [KEY in r for r in guard["rows"][g][arm]] for arm in ("reference", "candidate")
        ]
        rep["w5_flagged"] = paired_report(paired(*flags), GUARD_LEVEL)
        guard_out[str(g)] = rep
    return {
        "decision": rule["decision"],
        "w5_upper": r6(rule["w5_upper"]),
        "guard_at_80": None
        if rule["guard"] is None
        else {"holds": rule["guard"]["holds"], "interval": [r6(x) for x in rule["guard"]["interval"]]},
        "clean": clean_out,
        "guard": guard_out,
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
        "key": KEY,
        "arms": list(ARMS),
        "keys": list(gen.KEYS),
        "bands": list(gen.BANDS),
        "dispersions": list(gen.DISPERSIONS),
        "schedule": SCHEDULE,
        "clean_per_cell": CLEAN_PER_CELL,
        "clean_games": list(CLEAN_GAMES),
        "guard_excess": GUARD_EXCESS,
        "guard_theta": {b: r6(guard_theta(gen, b)) for b in gen.BANDS},
        "guard_per_cell": GUARD_PER_CELL,
        "guard_games": list(GUARD_GAMES),
        "seed_namespace": namespace,
        "seed_names": seed_names(gen),
        "bar": BAR,
        "level": LEVEL,
        "margin": MARGIN,
        "guard_level": GUARD_LEVEL,
    }
    try:
        algorithm_id, clean, guard, ident = run(gen, budget)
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
    body = summarise(gen, clean, guard)
    write_results(
        out_dir,
        {
            "experiment": EXP,
            "algorithm_id": algorithm_id,
            "design": design,
            **body,
            "identity": {
                "players": ident.players,
                "max_relative_shape_error": ident.max_rel,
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

    fig, (a, b) = plt.subplots(1, 2, figsize=(9, 3.6))
    x = np.arange(len(CLEAN_GAMES))
    for j, arm in enumerate(ARMS):
        s = [body["clean"][str(g)]["w5"][arm] for g in CLEAN_GAMES]
        mid = [v["share"] for v in s]
        err = [
            [v["share"] - v["clopper_pearson"][0] for v in s],
            [v["clopper_pearson"][1] - v["share"] for v in s],
        ]
        a.errorbar(x + 0.1 * (2 * j - 1), mid, yerr=err, fmt="o" if j else "s", capsize=3,
                   color="black", mfc="white" if j else "black", label=arm)
    a.axhline(BAR, color="grey", lw=0.8, ls="--")
    a.set_xticks(x, [f"{g} games" for g in CLEAN_GAMES])
    a.set_ylabel("clean players flagged on W5")
    a.legend(frameon=False)
    for j, arm in enumerate(ARMS):
        b.plot(list(GUARD_GAMES), [body["guard"][str(g)][arm] for g in GUARD_GAMES],
               "-o" if j else "-s", color="black", mfc="white" if j else "black", label=arm)
    b.set_xlabel("games")
    b.set_ylabel("recall at 2, W5 flaw of 0.06")
    b.legend(frameon=False)
    fig.tight_layout()
    fig.savefig(fig_dir / "w5-arms.png", dpi=120, metadata={"Software": None})
    plt.close(fig)


if __name__ == "__main__":
    raise SystemExit(main())
