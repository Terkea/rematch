"""The tournament harness (rematch_lab.tournament, ADR 0120 section 2), end to end on a toy:
TRN-TEST (fixtures/TRN-TEST) runs the champion, `holm-0.1` and `bh-0.2` through the real
`cli lab profile` and `cli lab rank` on the lab's committed profile fixture. And the leaderboard's
optional `spec_id`, which leaves the arena's records as they were."""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest
from conftest import clean_git_env

from rematch_lab import arena, tournament

HERE = Path(__file__).resolve().parent
FIXTURE = HERE / "fixtures" / "TRN-TEST"
LAB = HERE.parent


def git(cwd: Path, *args: str) -> str:
    return subprocess.run(
        ["git", "-c", "user.email=lab@example.invalid", "-c", "user.name=lab", *args],
        cwd=cwd,
        env=clean_git_env(),
        check=True,
        capture_output=True,
        text=True,
    ).stdout


def make_repo(tmp: Path, *, freeze: bool = True) -> Path:
    """A repository holding TRN-TEST and its three specs, committed and, by default, frozen."""
    trn = tmp / "lab" / "tournaments" / "TRN-TEST"
    trn.mkdir(parents=True)
    shutil.copy(FIXTURE / "plan.json", trn / "plan.json")
    shutil.copy(FIXTURE / "analysis.py", trn / "analysis.py")
    shutil.copytree(FIXTURE / "pipelines", tmp / "algorithm" / "pipelines")
    git(tmp, "init", "-q")
    git(tmp, "add", "-A")
    git(tmp, "commit", "-q", "-m", "plan TRN-TEST")
    if freeze:
        git(tmp, "tag", "trn-test-freeze")
    return trn


def run(trn: Path, *extra: str, report: Path | None = None) -> int:
    args = [str(trn), "--allow-uncapped", *extra]
    if report is not None:
        args += ["--json", str(report)]
    return tournament.main(args)


# ---- the toy, end to end ------------------------------------------------------------------------


def test_the_dev_run_writes_results_with_a_pareto_front_and_shares_one_analysis(
    tmp_path: Path,
) -> None:
    trn = make_repo(tmp_path)
    report_path = tmp_path / "report.json"
    assert run(trn, report=report_path) == 0
    results = json.loads((trn / "results-dev.json").read_text(encoding="utf-8"))
    assert set(results["specs"]) == {"champion", "holm-0.1", "bh-0.2"}
    assert set(results["comparisons"]) == {"holm-0.1", "bh-0.2"}
    assert results["m"] == 2 and results["candidates_ever"] == ["bh-0.2", "holm-0.1"]
    assert results["pareto"] and set(results["pareto"]) <= set(results["specs"])
    # Each spec ran under its own algorithm id (the spec is embedded in the manifest).
    ids = {s["algorithm_id"] for s in results["specs"].values()}
    assert len(ids) == 3
    for c in results["comparisons"].values():
        assert 0 < c["p"] <= 1 and c["direction"] in ("better", "worse", "none")
    # One analysis and one profile for three specs: they share the facts and the prior.
    runs = json.loads(report_path.read_text(encoding="utf-8"))["runs"]
    ran = {s: sum(r["stages"][s] == "ran" for r in runs) for s in tournament.STAGES}
    assert ran == {"analyse": 1, "profile": 1, "rank": 3}


def test_the_dev_run_is_deterministic(tmp_path: Path) -> None:
    trn = make_repo(tmp_path)
    assert run(trn) == 0
    first = (trn / "results-dev.json").read_bytes()
    assert run(trn, "--cache", str(tmp_path / "cold")) == 0
    assert (trn / "results-dev.json").read_bytes() == first


def test_nothing_runs_before_the_plan_is_frozen(tmp_path: Path) -> None:
    trn = make_repo(tmp_path, freeze=False)
    assert run(trn) == 2
    assert run(trn, "--promote", "holm-0.1") == 2
    assert not (trn / "results-dev.json").exists()
    assert not (trn.parent / tournament.SEALED_LOG).exists()


def test_a_plan_changed_after_its_freeze_is_not_frozen(tmp_path: Path) -> None:
    trn = make_repo(tmp_path)
    spec = tmp_path / "algorithm" / "pipelines" / "bh-0.2.json"
    spec.write_text(spec.read_text(encoding="utf-8").replace("0.2", "0.25"), encoding="utf-8")
    assert run(trn) == 2
    assert not (trn / "results-dev.json").exists()


def test_a_freeze_on_a_commit_with_results_does_not_count(tmp_path: Path) -> None:
    trn = make_repo(tmp_path, freeze=False)
    (trn / "results-dev.json").write_text("{}\n", encoding="utf-8")
    git(tmp_path, "add", "-A")
    git(tmp_path, "commit", "-q", "-m", "results first")
    git(tmp_path, "tag", "trn-test-freeze")
    plan = tournament.load_plan(trn)
    assert any("already holds results" in p for p in tournament.frozen_problems(trn, plan))


def test_the_sealed_set_opens_twice_and_never_a_third_time(tmp_path: Path) -> None:
    trn = make_repo(tmp_path)
    # Promotion follows the dev run.
    assert run(trn, "--promote", "holm-0.1") == 2
    assert run(trn) == 0
    assert run(trn, "--promote", "holm-0.1") == 0
    assert run(trn, "--promote", "bh-0.2", "--date", "2026-12-07") == 0
    assert run(trn, "--promote", "bh-0.2") == 2
    log = json.loads((trn.parent / tournament.SEALED_LOG).read_text(encoding="utf-8"))
    assert [(e["opening"], e["candidate"]) for e in log] == [(1, "holm-0.1"), (2, "bh-0.2")]
    assert all(e["namespace"] == "sealed:TRN-TEST" for e in log)
    sealed = json.loads((trn / "results-sealed.json").read_text(encoding="utf-8"))
    assert [o["candidate"] for o in sealed["openings"]] == ["holm-0.1", "bh-0.2"]
    assert all(o["alpha"] == 0.025 for o in sealed["openings"])


def test_promote_refuses_the_champion_and_strangers(tmp_path: Path) -> None:
    trn = make_repo(tmp_path)
    assert run(trn) == 0
    assert run(trn, "--promote", "champion") == 2
    assert run(trn, "--promote", "nobody") == 2
    assert not (trn.parent / tournament.SEALED_LOG).exists()


def test_the_sealed_namespace_does_not_run_without_a_logged_opening(tmp_path: Path) -> None:
    trn = make_repo(tmp_path)
    with pytest.raises(tournament.Refused):
        tournament.check_opening(trn, "sealed:TRN-TEST", "0" * 64)
    tournament.check_opening(trn, "TRN-TEST/dev", "0" * 64)  # the dev namespace is open


def test_a_plan_over_its_budget_is_refused_before_anything_runs(tmp_path: Path) -> None:
    trn = make_repo(tmp_path)
    assert run(trn, "--max-cpu-hours", "0.001") == 2
    assert not (trn / "results-dev.json").exists()
    assert not (trn / tournament.CACHE).exists()


def test_the_dry_run_costs_the_plan_and_says_whether_it_is_frozen(tmp_path: Path) -> None:
    trn = make_repo(tmp_path, freeze=False)
    report = tmp_path / "dry.json"
    assert run(trn, "--dry-run", report=report) == 0
    out = json.loads(report.read_text(encoding="utf-8"))
    # One shared analysis (0.001) and three specs (0.001 each).
    assert out["cpu_hours"] == pytest.approx(0.004) and out["analyses"] == 1
    assert out["frozen"] is False and out["m"] == 2


# ---- m: every candidate ever listed --------------------------------------------------------------


def test_m_counts_a_candidate_dropped_from_the_plan(tmp_path: Path) -> None:
    trn = make_repo(tmp_path, freeze=False)
    plan = json.loads((trn / "plan.json").read_text(encoding="utf-8"))
    plan["candidates"]["holm-0.05"] = "algorithm/pipelines/holm-0.1.json"
    (trn / "plan.json").write_text(json.dumps(plan), encoding="utf-8")
    git(tmp_path, "commit", "-q", "-am", "a third candidate")
    del plan["candidates"]["holm-0.05"]
    (trn / "plan.json").write_text(json.dumps(plan), encoding="utf-8")
    git(tmp_path, "commit", "-q", "-am", "dropped")
    assert tournament.candidates_ever(trn, plan) == ["bh-0.2", "holm-0.05", "holm-0.1"]
    plan["dropped"] = ["bh-0.3"]
    assert len(tournament.candidates_ever(trn, plan)) == 4


def test_a_plan_past_max_candidates_is_refused(tmp_path: Path) -> None:
    trn = make_repo(tmp_path, freeze=False)
    plan = json.loads((trn / "plan.json").read_text(encoding="utf-8"))
    plan["dropped"] = ["a", "b", "c"]  # 2 + 3 = 5, past 4
    problems = tournament.plan_problems(trn, plan)
    assert any("past max_candidates" in p for p in problems)


def test_a_plan_cannot_seal_the_dev_namespace(tmp_path: Path) -> None:
    trn = make_repo(tmp_path, freeze=False)
    plan = json.loads((trn / "plan.json").read_text(encoding="utf-8"))
    plan["namespaces"] = {"dev": "sealed:TRN-TEST", "sealed": "sealed:TRN-TEST"}
    assert any("dev namespace" in p for p in tournament.plan_problems(trn, plan))
    plan["namespaces"] = {"dev": "TRN-TEST/dev", "sealed": "TRN-TEST/holdout"}
    assert any("sealed namespace" in p for p in tournament.plan_problems(trn, plan))


# ---- the stage cache ---------------------------------------------------------------------------


def test_stage_keys_share_what_a_stage_does_not_read(tmp_path: Path) -> None:
    trn = make_repo(tmp_path, freeze=False)
    champ, _ = tournament.read_spec(trn, "algorithm/pipelines/champion.json")
    holm, _ = tournament.read_spec(trn, "algorithm/pipelines/holm-0.1.json")
    a = tournament.stage_keys(trn, champ, "TRN-TEST/dev", "algo-x")
    b = tournament.stage_keys(trn, holm, "TRN-TEST/dev", "algo-x")
    assert a["analyse"] == b["analyse"] and a["profile"] == b["profile"]
    assert a["rank"] != b["rank"]
    # Another namespace, build or engine fact is another analysis.
    assert tournament.stage_keys(trn, champ, "sealed:TRN-TEST", "algo-x")["analyse"] != a["analyse"]
    assert tournament.stage_keys(trn, champ, "TRN-TEST/dev", "algo-y")["analyse"] != a["analyse"]
    faster = {**champ, "facts": {"engine_nodes": 500000}}
    assert tournament.stage_keys(trn, faster, "TRN-TEST/dev", "algo-x")["analyse"] != a["analyse"]
    reprior = {**champ, "prior": {**champ["prior"], "prior_games": 3}}
    keys = tournament.stage_keys(trn, reprior, "TRN-TEST/dev", "algo-x")
    assert keys["analyse"] == a["analyse"] and keys["profile"] != a["profile"]


# ---- the leaderboard's spec_id ------------------------------------------------------------------


def test_every_committed_arena_record_validates_without_a_spec_id() -> None:
    board = arena.load_board(LAB / "leaderboard.json")
    assert board["records"]
    for record in board["records"]:
        assert "spec_id" not in record
        assert arena.record_problems(record) == [], record["experiment"]


def test_a_record_may_name_its_spec() -> None:
    record = dict(arena.load_board(LAB / "leaderboard.json")["records"][0])
    record["spec_id"] = arena.spec_id("exp41-bh", "ab" * 32)
    assert record["spec_id"] == "exp41-bh@abababababab"
    assert arena.record_problems(record) == []
    assert arena.record_problems({**record, "spec_id": "no hash"})
    assert arena.record_problems({**record, "spec_id": 7})


def test_a_spec_record_neither_replaces_nor_stands_for_the_versions_own() -> None:
    record = dict(arena.load_board(LAB / "leaderboard.json")["records"][0])
    board = {"schema": arena.SCHEMA, "specs": {}, "records": []}
    arena.upsert(board, record)
    arena.upsert(board, {**record, "spec_id": "exp41-bh@abababababab"})
    assert len(board["records"]) == 2
    live = arena.Live(
        exp=LAB / "experiments" / record["experiment"],
        id=record["experiment"],
        rerun="per-pr",
        cpu_hours=0.1,
        minutes=1,
        namespace=record["seed_namespace"],
    )
    # A record that matches the experiment's current files in all but its spec_id is not found.
    exp = live.exp
    current = {
        **record,
        "analysis_sha256": arena.ex.analysis_hash(exp),
        "inputs_sha256": arena.inputs_sha256(exp),
        "rule_sha256": arena.sha256((exp / "arena.py").read_bytes()),
    }
    own = {"schema": arena.SCHEMA, "specs": {}, "records": [current]}
    assert arena.find_record(own, live, record["algorithm_id"]) == current
    spec_only = {**own, "records": [{**current, "spec_id": "exp41-bh@abababababab"}]}
    assert arena.find_record(spec_only, live, record["algorithm_id"]) is None
