"""TRN-TEST, the toy tournament of lab/tests/test_tournament.py: three specs on the lab's
committed profile fixture (lab/fixtures/profile-request.json, the plan's `inputs`), through the real `cli lab profile`
and `cli lab rank` with each spec in the request's `pipeline`.

The analyse stage reads the fixture's facts (a real tournament runs `cli lab analyse` or a
generator on its namespace's seeds); each stage's output is cached by rematch_lab.tournament.
"""

from __future__ import annotations

import json
import sys
from typing import Any

from rematch_lab import bridge, tournament

FIXTURE = "lab/fixtures/profile-request.json"  # the plan's one input


def call(step: str, payload: dict[str, Any]) -> dict[str, Any]:
    bridge.check(f"{step.capitalize()}Request", payload)
    out = json.loads(bridge.call_raw(["lab", step], json.dumps(payload), bridge.variant_env(None)))
    bridge.check(f"{step.capitalize()}Response", out)
    return out


def analyse(ctx: tournament.Context) -> Any:
    # The analysis sees no part of the spec today (tournament.analyse_part): facts are the
    # champion's, shared by every spec.
    return json.loads(ctx.input(FIXTURE).read_text(encoding="utf-8"))["players"]


def profile(ctx: tournament.Context, facts: Any) -> Any:
    return call("profile", {"schema_version": "lab-v1", "pipeline": ctx.spec, "players": facts})


def rank(ctx: tournament.Context, profiles: Any) -> Any:
    return call(
        "rank",
        {
            "schema_version": "lab-v1",
            "algorithm_id": profiles["algorithm_id"],
            "pipeline": ctx.spec,
            "first_report": False,
            "players": profiles["players"],
        },
    )


def score(ctx: tournament.Context, facts: Any, ranked: Any) -> dict[str, Any]:
    players = ranked["players"]
    return {
        "algorithm_id": ranked["algorithm_id"],
        "units": [p["id"] for p in players],
        "kpis": {
            "flagged_any": [1.0 if p["ranked"] else 0.0 for p in players],
            "shown": [float(len(p["ranked"])) for p in players],
        },
    }


if __name__ == "__main__":
    raise SystemExit(tournament.evaluate_main(sys.modules[__name__]))
