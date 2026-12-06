"""Rematch's algorithm lab (ADR 0106): Python that drives the Rust algorithm, never a copy of it.

    import rematch_lab as lab
    facts = lab.analyse(players, nodes=12_000)   # games -> facts (database and Stockfish)
    profiles = lab.profile(facts)                # facts -> rates with 80% intervals
    ranking = lab.rank(profiles)                 # rates -> ranked weaknesses, focuses, drills
    tagged = lab.tag_motifs(lines)               # lines -> motif tags (EXP-0007)
    asked = lab.positions(games)                 # games -> the positions the engine is asked for
    found = lab.evaluate(fens, nodes=300_000)    # positions -> Stockfish searches (EXP-0008)
    judged = lab.judge(request)                  # games and searches -> judgements, accuracy
    observed = lab.observe(request)              # Lichess games -> eval-only weakness counts
    ref = lab.reference(sides)                   # observed sides -> the band reference (T2)
    traj = lab.trajectory(players)               # rated games -> the trajectory verdict (EXP-0015)
    states = lab.timeline(players)               # series points -> change states (EXP-0014)
    goals = lab.focus_target(items)              # rate and peer -> the weekly target (EXP-0011)
    held = lab.focus_progress(items)             # a focus's games -> met, not met (EXP-0011)
    drills = lab.trainer_sources(candidates)     # positions -> drillable, source (EXP-0012)
    run = lab.bench("smoke", out_dir="out")      # the Tier 1 benchmark (ADR 0100)
    manifest = lab.algorithm()                   # this build's manifest (ADR 0105)

The focus and trainer steps are the web's own TypeScript, run in Node (ADR 0115); the rest is
the Rust `cli`. Every response carries `schema_version` and the
`algorithm_id` that produced it.
"""

from . import models
from .bridge import (
    SCHEMA_VERSION,
    LabError,
    algorithm,
    algorithm_diff,
    analyse,
    bench,
    call_raw,
    check,
    evaluate,
    focus_progress,
    focus_target,
    judge,
    observe,
    positions,
    profile,
    rank,
    reference,
    tag_motifs,
    timeline,
    trainer_sources,
    trajectory,
)

__all__ = [
    "SCHEMA_VERSION",
    "LabError",
    "algorithm",
    "algorithm_diff",
    "analyse",
    "bench",
    "call_raw",
    "check",
    "evaluate",
    "focus_progress",
    "focus_target",
    "judge",
    "observe",
    "models",
    "positions",
    "profile",
    "rank",
    "reference",
    "tag_motifs",
    "timeline",
    "trainer_sources",
    "trajectory",
]
