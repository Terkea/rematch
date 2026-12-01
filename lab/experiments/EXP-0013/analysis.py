"""EXP-0013: how often is a player with no weakness shown one? (preregistration.md, issue #108)

Clean synthetic players: every one of EXP-0002's five weaknesses (W1, W4.missed, W7.traps, W9b,
W5) is drawn at exactly the peers' rate (rho = 1), in EXP-0002's three rating bands and two
dispersions, on its two-games-a-day schedule. The generator is EXP-0002's frozen analysis.py,
imported (inputs.sha256), on this experiment's own seed namespace, so the draws are fresh. Each
player's first 30, 60 and 120 games go through the production profile (`cli lab profile`) and
ranking (`cli lab rank`); any ranked weakness is a false flag, since nothing is wrong with the
player. Nothing here re-implements the gate or the ranking: a player is flagged when the ranked
list `cli lab rank` returns is not empty.

The primary is the share of clean players flagged at 30 games, the first build at which anything
can rank (MIN_GAMES), with its two-sided 95% Clopper-Pearson interval; `decide` reads it against
ADR 0119's D3 target of 0.05.

    python analysis.py --out DIR    # DIR/results.json and DIR/figures/
"""

from __future__ import annotations

import argparse
import importlib.util
import math
from pathlib import Path
from types import ModuleType
from typing import Any

from scipy import stats

import rematch_lab as lab
from rematch_lab.experiments import Budget, BudgetExceeded, write_results
from rematch_lab.models import ProfileRequest, RankRequest
from rematch_lab.stats import wilson

EXP = "EXP-0013"
HERE = Path(__file__).resolve().parent
EXPERIMENTS = HERE.parent

# ---- the design (section 7) --------------------------------------------------------------------
RHO = 1.0  # the player's odds over the peers': exactly the peers' rate
CHECKPOINTS = (30, 60, 120)  # games; 30 is MIN_GAMES, the first build that can rank anything
PRIMARY_GAMES = 30
PLAYERS_PER_CELL = 129  # 6 cells (3 bands x 2 dispersions): 774 players (section 6)
SCHEDULE = "spread"  # EXP-0002's two games a day
CHUNK = 200  # players a cli call

# ---- the rule (section 9) ----------------------------------------------------------------------
TARGET = 0.05  # ADR 0119, D3: false weakness on clean players at most 0.05
LEVEL = 0.95  # the decision interval: two-sided 95% Clopper-Pearson
SECONDARY_LEVEL = 1 - 0.05 / 2  # 60 and 120 games: Bonferroni over the two

# ---- the compute budget (section 0) ------------------------------------------------------------
BUDGET = {"profile_calls": 2322, "rank_calls": 2322}  # one of each a player and checkpoint


def r6(x: float | None) -> float | None:
    return None if x is None or not math.isfinite(x) else round(float(x), 6)


def load_generator(players: int) -> ModuleType:
    """EXP-0002's frozen analysis.py, on this experiment's seed namespace: its seeds are
    `seed("EXP-0013", "players/<band>/1.0/<dispersion>")`, fresh draws of its scheme."""
    spec = importlib.util.spec_from_file_location(
        "exp0002", EXPERIMENTS / "EXP-0002" / "analysis.py"
    )
    if spec is None or spec.loader is None:
        raise SystemExit("EXP-0002's analysis.py is missing")
    gen = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(gen)
    gen.SEED_NS = EXP
    gen.PLAYERS_PER_CELL = players
    return gen


def cells(gen: ModuleType) -> list[tuple[str, str]]:
    return [(band, disp) for band in gen.BANDS for disp in gen.DISPERSIONS]


def seed_names(gen: ModuleType) -> list[str]:
    return [f"players/{band}/{RHO}/{disp}" for band, disp in cells(gen)]


def contract_key(w: Any) -> str:
    return w.id if w.variant is None else f"{w.id}.{w.variant}"


def run_players(gen: ModuleType, budget: Budget) -> tuple[str, list[dict[str, Any]]]:
    """One row per (cell, player, checkpoint): whether the ranked list is empty, and per key the
    estimate's `credible`, `min_evidence_met` and `reason` and whether it was ranked."""
    rows: list[dict[str, Any]] = []
    ids: set[str] = set()
    for band, disp in cells(gen):
        data = gen.simulate_cell(band, RHO, disp)
        batch = [
            (gen.facts(band, f"{band}-{disp}-{i:03d}-{g}", data, i, g, SCHEDULE, RHO), i, g)
            for i in range(PLAYERS_PER_CELL)
            for g in CHECKPOINTS
        ]
        for j in range(0, len(batch), CHUNK):
            part = batch[j : j + CHUNK]
            budget.spend("profile_calls", len(part))
            prof = lab.profile(ProfileRequest(players=[f for f, _, _ in part]))
            budget.spend("rank_calls", len(part))
            ranked = lab.rank(RankRequest(algorithm_id=prof.algorithm_id, players=prof.players))
            ids.update({prof.algorithm_id, ranked.algorithm_id})
            for (f, i, g), p, r in zip(part, prof.players, ranked.players, strict=True):
                if p.id != f.id or r.id != f.id:
                    raise SystemExit("cli responses out of order")
                on = {contract_key(w) for w in r.ranked}
                rows.append(
                    {
                        "band": band,
                        "disp": disp,
                        "player": i,
                        "games": g,
                        "flagged": bool(r.ranked),
                        "ranked": len(r.ranked),
                        "keys": {
                            e.key: {
                                "ranked": e.key in on,
                                "credible": e.credible,
                                "min_evidence_met": e.min_evidence_met,
                                "reason": e.reason,
                            }
                            for e in p.estimates
                            if e.key in data
                        },
                    }
                )
    if len(ids) != 1:
        raise SystemExit("the algorithm_id changed during the run")
    return ids.pop(), rows


# ---- the analysis (section 8) ------------------------------------------------------------------


def clopper_pearson(x: int, n: int, level: float) -> tuple[float, float]:
    """The two-sided exact interval of a binomial share: the Beta quantiles that invert the two
    one-sided binomial tests at (1 - level) / 2 each (math.md, Result 2)."""
    a = (1 - level) / 2
    lo = 0.0 if x == 0 else float(stats.beta.ppf(a, x, n - x + 1))
    hi = 1.0 if x == n else float(stats.beta.ppf(1 - a, x + 1, n - x))
    return lo, hi


def decide(flagged: int, players: int) -> dict[str, Any]:
    """Section 9: the share of clean players flagged at 30 games against D3's 0.05, read from its
    two-sided 95% Clopper-Pearson interval. Raise when the interval lies wholly above 0.05, hold
    when its upper end is at most 0.05, need more data otherwise."""
    lo, hi = clopper_pearson(flagged, players, LEVEL)
    if lo > TARGET:
        decision = "raise"
    elif hi <= TARGET:
        decision = "hold"
    else:
        decision = "need more data"
    return {"decision": decision, "interval": [lo, hi]}


def share(x: int, n: int, level: float) -> dict[str, Any]:
    lo, hi = clopper_pearson(x, n, level)
    wl, wh = wilson(x, n, 0.95)
    return {
        "flagged": x,
        "players": n,
        "share": r6(x / n) if n else None,
        "clopper_pearson": [r6(lo), r6(hi)],
        "level": r6(level),
        "wilson95": [r6(wl), r6(wh)],
    }


def summarise(rows: list[dict[str, Any]], keys: list[str]) -> dict[str, Any]:
    at = {g: [r for r in rows if r["games"] == g] for g in CHECKPOINTS}
    n = len(at[PRIMARY_GAMES])
    x = sum(r["flagged"] for r in at[PRIMARY_GAMES])
    rule = decide(x, n)
    primary = {
        "games": PRIMARY_GAMES,
        **share(x, n, LEVEL),
        "decision": rule["decision"],
        "decision_interval": [r6(v) for v in rule["interval"]],
    }
    confirmatory = [
        {"games": g, **share(sum(r["flagged"] for r in at[g]), len(at[g]), SECONDARY_LEVEL)}
        for g in CHECKPOINTS
        if g != PRIMARY_GAMES
    ]

    # Exploratory, uncorrected, deciding nothing.
    flags: dict[tuple, dict[int, bool]] = {}
    for r in rows:
        flags.setdefault((r["band"], r["disp"], r["player"]), {})[r["games"]] = r["flagged"]
    ever = sum(any(v.values()) for v in flags.values())
    by_cell = [
        {
            "band": band,
            "disp": disp,
            "games": g,
            **share(
                sum(r["flagged"] for r in at[g] if (r["band"], r["disp"]) == (band, disp)),
                sum(1 for r in at[g] if (r["band"], r["disp"]) == (band, disp)),
                0.95,
            ),
        }
        for band, disp in sorted({(r["band"], r["disp"]) for r in rows})
        for g in CHECKPOINTS
    ]
    by_key = []
    for key in keys:
        for g in CHECKPOINTS:
            ks = [r["keys"][key] for r in at[g]]
            m = len(ks)
            by_key.append(
                {
                    "key": key,
                    "games": g,
                    "ranked": share(sum(k["ranked"] for k in ks), m, 0.95),
                    "credible": share(sum(k["credible"] for k in ks), m, 0.95),
                    "credible_below_min_evidence": share(
                        sum(k["credible"] and not k["min_evidence_met"] for k in ks), m, 0.95
                    ),
                    "min_evidence_met": r6(sum(k["min_evidence_met"] for k in ks) / m),
                    "reasons": {
                        reason: sum(k["reason"] == reason for k in ks)
                        for reason in sorted({k["reason"] for k in ks})
                    },
                }
            )
    any_credible = [
        {
            "games": g,
            **share(
                sum(any(k["credible"] for k in r["keys"].values()) for r in at[g]), len(at[g]), 0.95
            ),
        }
        for g in CHECKPOINTS
    ]
    ranked_counts = {
        g: {c: sum(r["ranked"] == c for r in at[g]) for c in sorted({r["ranked"] for r in at[g]})}
        for g in CHECKPOINTS
    }
    return {
        "primary": primary,
        "confirmatory": confirmatory,
        "exploratory": {
            "ever_flagged": share(ever, len(flags), 0.95),
            "by_cell": by_cell,
            "by_key": by_key,
            "any_credible": any_credible,
            "ranked_counts": {
                str(g): {str(c): v for c, v in d.items()} for g, d in ranked_counts.items()
            },
        },
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    out_dir = Path(args.out)
    (out_dir / "figures").mkdir(parents=True, exist_ok=True)
    gen = load_generator(PLAYERS_PER_CELL)
    budget = Budget(BUDGET)
    design = {
        "rho": RHO,
        "keys": list(gen.KEYS),
        "bands": list(gen.BANDS),
        "dispersions": list(gen.DISPERSIONS),
        "schedule": SCHEDULE,
        "checkpoints": list(CHECKPOINTS),
        "players_per_cell": PLAYERS_PER_CELL,
        "seed_namespace": EXP,
        "seed_names": seed_names(gen),
        "target": TARGET,
        "level": LEVEL,
        "secondary_level": SECONDARY_LEVEL,
    }
    try:
        algorithm_id, rows = run_players(gen, budget)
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
    body = summarise(rows, list(gen.KEYS))
    write_results(
        out_dir,
        {
            "experiment": EXP,
            "algorithm_id": algorithm_id,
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

    rows = [body["primary"], *body["confirmatory"]]
    rows.sort(key=lambda r: r["games"])
    games = [r["games"] for r in rows]
    shares = [r["share"] for r in rows]
    lo = [r["share"] - r["clopper_pearson"][0] for r in rows]
    hi = [r["clopper_pearson"][1] - r["share"] for r in rows]
    fig, ax = plt.subplots(figsize=(5, 3.6))
    ax.errorbar(games, shares, yerr=[lo, hi], marker="o", ms=4, capsize=3, color="black")
    ax.axhline(TARGET, color="grey", lw=0.8, ls="--")
    ax.set_xscale("log")
    ax.set_xticks(games, [str(g) for g in games])
    ax.set_xlabel("games")
    ax.set_ylabel("clean players with a ranked weakness")
    fig.tight_layout()
    fig.savefig(fig_dir / "false-flags.png", dpi=120, metadata={"Software": None})
    plt.close(fig)


if __name__ == "__main__":
    raise SystemExit(main())
