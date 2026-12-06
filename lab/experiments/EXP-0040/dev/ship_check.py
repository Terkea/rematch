"""EXP-0040 ship check (decision.md, Next 1; preregistration.md, section 3).

Not the analysis, and it decides nothing: the check that the product change reproduces the run.
It imports the frozen `analysis.py` and replays its players, on the registered seeds, with its own
`build` replaced by two arms:

- product: the facts as they are (no emulation), through the product branch's cli
  (`$REMATCH_CLI`, algo-8.0.0 or later), which gives W5 the champion's prior itself;
- registered: the run's candidate arm, `analysis.candidate(facts)`, through the registered run's
  cli (`--registered-cli`, the `rematch-lab:cl` image's, algo-7.1.0+655b988093e6).

On every player the two must give the same ranked list (so the same W5 flag and the same top two)
and the same estimates, field for field, except W5's `model_baseline` mark (true in the product,
false in the emulation; the ranking never reads it). The run's `summarise` then reads the product
arm as `reference` and the registered arm as `candidate`, and both must equal `results.json`'s
candidate arm. Exit 0 only when all of it holds.

Run in the lab image with /repo the checkout and the registered cli mounted:

    python -P experiments/EXP-0040/dev/ship_check.py --registered-cli /opt/registered/cli --out DIR
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import os
import sys
from pathlib import Path
from typing import Any

import rematch_lab as lab
from rematch_lab.experiments import Budget
from rematch_lab.models import ProfileRequest, RankRequest

EXP_DIR = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("exp0040_analysis", EXP_DIR / "analysis.py")
assert spec is not None and spec.loader is not None
A = importlib.util.module_from_spec(spec)
spec.loader.exec_module(A)

REGISTERED: dict[str, Any] = {"cli": None, "ids": set()}
MISMATCH: list[str] = []
PLAYERS = {"checked": 0}


def with_cli(cli: str, fn, *args):
    old = os.environ.get("REMATCH_CLI")
    os.environ["REMATCH_CLI"] = cli
    try:
        return fn(*args)
    finally:
        if old is None:
            os.environ.pop("REMATCH_CLI", None)
        else:
            os.environ["REMATCH_CLI"] = old


def profile_and_rank(facts: list) -> tuple[Any, Any]:
    prof = lab.profile(ProfileRequest(players=facts))
    rk = lab.rank(RankRequest(algorithm_id=prof.algorithm_id, players=prof.players))
    for f, p, r in zip(facts, prof.players, rk.players, strict=True):
        if p.id != f.id or r.id != f.id:
            raise SystemExit("cli responses out of order")
    return prof, rk


def build(facts, budget, ident, ids, tally):
    """`analysis.build`'s contract: each player's ranked keys per arm, here product and registered."""
    budget.spend("profile_calls", 2 * len(facts))
    budget.spend("rank_calls", 2 * len(facts))
    product = os.environ.get("REMATCH_CLI", "cli")
    p_prof, p_rank = with_cli(product, profile_and_rank, facts)
    r_prof, r_rank = with_cli(REGISTERED["cli"], profile_and_rank, [A.candidate(f) for f in facts])
    ids.add(p_prof.algorithm_id)
    REGISTERED["ids"].add(r_prof.algorithm_id)
    out = {"reference": [], "candidate": []}
    for pp, rp, pr, rr in zip(p_prof.players, r_prof.players, p_rank.players, r_rank.players, strict=True):
        if pp.model_dump(exclude={"estimates"}) != rp.model_dump(exclude={"estimates"}):
            MISMATCH.append(f"{pp.id}: the profile differs beyond its estimates")
        for pe, re_ in zip(pp.estimates, rp.estimates, strict=True):
            a = pe.model_dump(exclude={"model_baseline"})
            b = re_.model_dump(exclude={"model_baseline"})
            if a != b:
                MISMATCH.append(f"{pp.id}: {pe.key}'s estimate differs")
            if pe.key == A.KEY and not (pe.model_baseline and not re_.model_baseline):
                MISMATCH.append(f"{pp.id}: W5's model_baseline marks are not product true, emulation false")
        pk = tuple(A.contract_key(w) for w in pr.ranked)
        rk = tuple(A.contract_key(w) for w in rr.ranked)
        if pk != rk:
            MISMATCH.append(f"{pp.id}: ranked {pk} against the registered {rk}")
        out["reference"].append(pk)
        out["candidate"].append(rk)
        p5, r5 = A.w5_of(pp), A.w5_of(rp)
        tally["evidence"] += p5.min_evidence_met
        tally["credible_reference"] += p5.credible
        tally["credible_candidate"] += r5.credible
        PLAYERS["checked"] += 1
    return out


def candidate_view(body: dict, arm: str) -> dict:
    """The numbers of one arm of a summary, keyed as results.json's candidate arm."""
    out: dict[str, Any] = {}
    for g, c in body["clean"].items():
        out[f"clean/{g}/w5"] = c["w5"][arm]
        out[f"clean/{g}/any"] = c["any"][arm]
        out[f"clean/{g}/by_key"] = c["by_key"][arm]
    for g, c in body["guard"].items():
        out[f"guard/{g}/recall"] = c[arm]
        out[f"guard/{g}/by_band"] = {b: v[arm] for b, v in c["by_band"].items()}
        out[f"guard/{g}/w5_flagged"] = c["w5_flagged"][arm]
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--registered-cli", required=True)
    args = ap.parse_args()
    REGISTERED["cli"] = args.registered_cli
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    A.build = build
    gen = A.load_generator(A.SEED_NS)
    budget = Budget(A.BUDGET)
    product_id, clean, guard, _ = A.run(gen, budget)
    body = A.summarise(gen, clean, guard)
    stored = json.loads((EXP_DIR / "results.json").read_text(encoding="utf-8"))
    want = candidate_view(stored, "candidate")
    got_product = candidate_view(body, "reference")
    got_registered = candidate_view(body, "candidate")
    diffs = [k for k in want if got_product[k] != want[k]]
    diffs_registered = [k for k in want if got_registered[k] != want[k]]
    report = {
        "product_algorithm_id": product_id,
        "registered_algorithm_ids": sorted(REGISTERED["ids"]),
        "results_algorithm_id": stored["algorithm_id"],
        "players": PLAYERS["checked"],
        "player_mismatches": len(MISMATCH),
        "first_mismatches": MISMATCH[:20],
        "product_vs_results_candidate": {"fields": len(want), "differ": diffs},
        "registered_rerun_vs_results_candidate": {"fields": len(want), "differ": diffs_registered},
        "clean_30_w5_flagged": got_product["clean/30/w5"]["flagged"],
        "clean_players": got_product["clean/30/w5"]["players"],
        "guard_80_recall_at_2": got_product["guard/80/recall"],
        "compute": budget.record(),
    }
    (out_dir / "ship_check.json").write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2, sort_keys=True))
    ok = not MISMATCH and not diffs and not diffs_registered
    print("SHIP CHECK", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
