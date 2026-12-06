"""The tournament harness (rematch_lab.tournament, ADR 0120 section 2), end to end on a toy:
TRN-TEST (fixtures/TRN-TEST) runs the champion, `holm-0.1` and `bh-0.2` through the real
`cli lab profile` and `cli lab rank` on the lab's committed profile fixture. And the leaderboard's
optional `spec_id`, which leaves the arena's records as they were."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from conftest import clean_git_env

from rematch_lab import arena, gates, tournament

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


@pytest.fixture(autouse=True)
def identity(monkeypatch: pytest.MonkeyPatch) -> None:
    """promote commits its opening, as the operator."""
    for who in ("AUTHOR", "COMMITTER"):
        monkeypatch.setenv(f"GIT_{who}_NAME", "lab")
        monkeypatch.setenv(f"GIT_{who}_EMAIL", "lab@example.invalid")


def push(tmp: Path) -> None:
    git(tmp, "push", "-q", "origin", "HEAD:refs/heads/main")


def make_repo(tmp: Path, *, freeze: bool = True) -> Path:
    """A repository holding TRN-TEST and its three specs, committed with an origin and, by
    default, frozen with the tag pushed."""
    trn = tmp / "lab" / "tournaments" / "TRN-TEST"
    trn.mkdir(parents=True)
    shutil.copy(FIXTURE / "plan.json", trn / "plan.json")
    shutil.copy(FIXTURE / "analysis.py", trn / "analysis.py")
    shutil.copytree(FIXTURE / "pipelines", tmp / "algorithm" / "pipelines")
    # The plan's one input, the lab's committed profile fixture, at its path in the repository.
    (tmp / "lab" / "fixtures").mkdir(parents=True)
    shutil.copy(LAB / "fixtures" / "profile-request.json", tmp / "lab" / "fixtures")
    git(tmp, "init", "-q")
    git(tmp, "add", "-A")
    git(tmp, "commit", "-q", "-m", "plan TRN-TEST")
    origin = tmp.parent / f"{tmp.name}-origin.git"
    git(tmp.parent, "init", "-q", "--bare", str(origin))
    git(tmp, "remote", "add", "origin", str(origin))
    push(tmp)
    if freeze:
        git(tmp, "tag", "trn-test-freeze")
        git(tmp, "push", "-q", "origin", "trn-test-freeze")
    return trn


def dev(trn: Path, *extra: str, report: Path | None = None) -> int:
    """The dev run as the operator does it: a first run under a new freeze, library or build
    commits its dev-log entry and stops until origin has it; the operator pushes and runs again."""
    first = run(trn, *extra, report=report)
    if first != 2:
        return first
    repo = Path(git(trn, "rev-parse", "--show-toplevel").strip())
    push(repo)
    return run(trn, *extra, report=report)


def promote(trn: Path, name: str, *extra: str) -> int:
    """--promote as the operator does it: it commits the opening and stops until the opening is
    on origin; the operator pushes and runs it again."""
    first = run(trn, "--promote", name, *extra)
    if first != 2:
        return first
    repo = Path(git(trn, "rev-parse", "--show-toplevel").strip())
    push(repo)
    return run(trn, "--promote", name, *extra)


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
    assert dev(trn, report=report_path) == 0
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
    # The profile reads the flag and the excess too (the flagging seam), so only the analysis
    # is shared here.
    assert ran == {"analyse": 1, "profile": 3, "rank": 3}


def test_the_dev_run_is_deterministic(tmp_path: Path) -> None:
    trn = make_repo(tmp_path)
    assert dev(trn) == 0
    first = (trn / "results-dev.json").read_bytes()
    assert dev(trn, "--cache", str(tmp_path / "cold")) == 0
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
    assert dev(trn) == 0
    assert promote(trn, "holm-0.1") == 0
    assert promote(trn, "bh-0.2", "--date", "2026-12-07") == 0
    assert promote(trn, "bh-0.2") == 2
    log = json.loads((trn.parent / tournament.SEALED_LOG).read_text(encoding="utf-8"))
    assert [(e["opening"], e["candidate"]) for e in log] == [(1, "holm-0.1"), (2, "bh-0.2")]
    assert all(e["namespace"] == "sealed:TRN-TEST" for e in log)
    sealed = json.loads((trn / "results-sealed.json").read_text(encoding="utf-8"))
    assert [o["candidate"] for o in sealed["openings"]] == ["holm-0.1", "bh-0.2"]
    assert all(o["alpha"] == 0.025 for o in sealed["openings"])


def test_promote_refuses_the_champion_and_strangers(tmp_path: Path) -> None:
    trn = make_repo(tmp_path)
    assert dev(trn) == 0
    assert run(trn, "--promote", "champion") == 2
    assert run(trn, "--promote", "nobody") == 2
    assert not (trn.parent / tournament.SEALED_LOG).exists()


def test_the_sealed_namespace_does_not_run_without_a_logged_opening(tmp_path: Path) -> None:
    trn = make_repo(tmp_path)
    with pytest.raises(tournament.Refused):
        tournament.check_opening(trn, "sealed:TRN-TEST", "0" * 64, None)
    tournament.check_opening(trn, "TRN-TEST/dev", "0" * 64, None)  # the dev namespace is open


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
    plan = tournament.load_plan(trn)
    champ, _ = tournament.read_spec(trn, "algorithm/pipelines/champion.json")
    holm, _ = tournament.read_spec(trn, "algorithm/pipelines/holm-0.1.json")

    def keys(spec: dict, ns: str = "TRN-TEST/dev", build: str = "algo-x") -> dict:
        return tournament.stage_keys(trn, plan, spec, ns, build)

    a, b = keys(champ), keys(holm)
    # The analysis reads none of name, prior, flag or excess; the profile reads the flag.
    assert a["analyse"] == b["analyse"]
    assert a["profile"] != b["profile"] and a["rank"] != b["rank"]
    assert keys(champ, ns="sealed:TRN-TEST")["analyse"] != a["analyse"]
    assert keys(champ, build="algo-y")["analyse"] != a["analyse"]
    reprior = {**champ, "prior": {**champ["prior"], "prior_games": 3}}
    assert keys(reprior)["analyse"] == a["analyse"] and keys(reprior)["profile"] != a["profile"]
    reexcess = {**champ, "excess": {"rule": "gravity"}}
    assert keys(reexcess)["profile"] != a["profile"]
    # A field the harness does not know (a future stage) is the analysis's, never shared.
    future = {**champ, "detectors": {"w2": "v2"}}
    assert keys(future)["analyse"] != a["analyse"]
    assert tournament.analyse_part(future) == {"detectors": {"w2": "v2"}}
    assert tournament.analyse_part(champ) == {}


def test_stage_keys_hold_the_library_and_the_plans_inputs(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    trn = make_repo(tmp_path, freeze=False)
    plan = tournament.load_plan(trn)
    champ, _ = tournament.read_spec(trn, "algorithm/pipelines/champion.json")
    before = tournament.stage_keys(trn, plan, champ, "TRN-TEST/dev", "algo-x")
    data = tmp_path / "lab" / "fixtures" / "profile-request.json"
    data.write_text(data.read_text(encoding="utf-8") + " ", encoding="utf-8")
    after = tournament.stage_keys(trn, plan, champ, "TRN-TEST/dev", "algo-x")
    assert after["analyse"] != before["analyse"]
    lib = tmp_path / "lib"
    lib.mkdir()
    (lib / "bridge.py").write_text("x = 1\n", encoding="utf-8")
    monkeypatch.setattr(tournament, "LIBRARY", lib)
    one = tournament.stage_keys(trn, plan, champ, "TRN-TEST/dev", "algo-x")
    (lib / "bridge.py").write_text("x = 2\n", encoding="utf-8")
    two = tournament.stage_keys(trn, plan, champ, "TRN-TEST/dev", "algo-x")
    assert one["analyse"] != two["analyse"]


def test_a_plan_input_that_is_missing_is_a_problem(tmp_path: Path) -> None:
    trn = make_repo(tmp_path, freeze=False)
    plan = tournament.load_plan(trn)
    plan["inputs"] = ["lab/fixtures/nowhere.json"]
    assert any("nowhere.json" in p for p in tournament.plan_problems(trn, plan))


# ---- the reviewer's findings (2026-12-06) -------------------------------------------------------


def run_analysis(trn: Path, namespace: str, env: dict[str, str] | None = None) -> subprocess.CompletedProcess:
    """analysis.py run by hand, as someone screening a spec outside the harness would."""
    return subprocess.run(
        [sys.executable, "-P", str(trn / "analysis.py"), "--out", str(trn.parent / "out"),
         "--spec", "algorithm/pipelines/holm-0.1.json", "--name", "holm-0.1",
         "--namespace", namespace, "--cache", str(trn.parent / "hand-cache")],
        cwd=trn,
        env={**clean_git_env(), "PYTHONPATH": str(LAB), **(env or {})},
        capture_output=True,
        text=True,
        check=False,
    )


def test_analysis_py_refuses_to_run_before_the_freeze(tmp_path: Path) -> None:
    trn = make_repo(tmp_path, freeze=False)
    done = run_analysis(trn, "TRN-TEST/dev")
    assert done.returncode != 0 and "not frozen" in done.stderr
    assert not (trn.parent / "out" / "results.json").exists()


def test_a_freeze_tag_moved_after_the_dev_run_is_refused(tmp_path: Path) -> None:
    trn = make_repo(tmp_path)
    assert dev(trn) == 0
    tagged = git(tmp_path, "rev-parse", "trn-test-freeze^{commit}").strip()
    results = json.loads((trn / "results-dev.json").read_text(encoding="utf-8"))
    assert results["freeze_commit"] == tagged
    plan = json.loads((trn / "plan.json").read_text(encoding="utf-8"))
    plan["alpha"] = 0.2
    (trn / "plan.json").write_text(json.dumps(plan), encoding="utf-8")
    git(tmp_path, "commit", "-q", "-am", "a looser alpha, after seeing the results")
    git(tmp_path, "tag", "-f", "trn-test-freeze")
    assert run(trn) == 2
    assert run(trn, "--promote", "holm-0.1") == 2
    assert json.loads((trn / "results-dev.json").read_text(encoding="utf-8")) == results


def test_a_freeze_tag_after_committed_results_is_refused(tmp_path: Path) -> None:
    trn = make_repo(tmp_path, freeze=False)
    (trn / "results-dev.json").write_text("{}\n", encoding="utf-8")
    git(tmp_path, "add", "-A")
    git(tmp_path, "commit", "-q", "-m", "results before any freeze")
    git(tmp_path, "rm", "-q", str(trn / "results-dev.json"))
    git(tmp_path, "commit", "-q", "-m", "hide them")
    git(tmp_path, "tag", "trn-test-freeze")
    problems = tournament.frozen_problems(trn, tournament.load_plan(trn))
    assert any("before the freeze" in p for p in problems)


def test_an_opening_token_is_bound_to_its_namespace_and_used_once(tmp_path: Path) -> None:
    trn = make_repo(tmp_path)
    assert dev(trn) == 0
    assert promote(trn, "holm-0.1") == 0
    # The logged opening's number is no key: the sealed set does not reopen by hand.
    done = run_analysis(trn, "sealed:TRN-TEST", {tournament.OPENING_ENV: "TRN-TEST#1"})
    assert done.returncode != 0 and "sealed" in done.stderr
    _, sha = tournament.read_spec(trn, "algorithm/pipelines/holm-0.1.json")
    entry = tournament.all_openings(trn)[0]
    token = tournament.issue_token(trn, entry, sha)
    with pytest.raises(tournament.Refused):
        tournament.check_opening(trn, "TRN-TEST/other", sha, token, entry["build"])
    tournament.check_opening(trn, "sealed:TRN-TEST", sha, token, entry["build"])
    with pytest.raises(tournament.Refused):
        tournament.check_opening(trn, "sealed:TRN-TEST", sha, token, entry["build"])  # used


def test_a_sealed_rerun_with_other_code_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    trn = make_repo(tmp_path)
    assert dev(trn) == 0
    assert promote(trn, "holm-0.1") == 0
    _, sha = tournament.read_spec(trn, "algorithm/pipelines/holm-0.1.json")
    entry = tournament.all_openings(trn)[0]
    assert entry["library_sha256"] == tournament.library_sha256()
    token = tournament.issue_token(trn, entry, sha)
    with pytest.raises(tournament.Refused):
        tournament.check_opening(trn, "sealed:TRN-TEST", sha, token, "algo-9.9.9+000000000000")
    lib = tmp_path / "lib"
    lib.mkdir()
    (lib / "bridge.py").write_text("edited = True\n", encoding="utf-8")
    monkeypatch.setattr(tournament, "LIBRARY", lib)
    token = tournament.issue_token(trn, entry, sha)
    with pytest.raises(tournament.Refused):
        tournament.check_opening(trn, "sealed:TRN-TEST", sha, token, entry["build"])


def test_a_promote_waits_for_no_one_holding_the_log(tmp_path: Path) -> None:
    trn = make_repo(tmp_path)
    assert dev(trn) == 0
    lock = trn.parent / tournament.LOCK
    lock.write_text("", encoding="utf-8")
    assert run(trn, "--promote", "holm-0.1") == 2
    assert not (trn.parent / tournament.SEALED_LOG).exists() or not json.loads(
        (trn.parent / tournament.SEALED_LOG).read_text(encoding="utf-8")
    )
    lock.unlink()
    assert promote(trn, "holm-0.1") == 0
    assert not lock.exists()


def test_a_reset_sealed_log_does_not_reset_the_count(tmp_path: Path) -> None:
    trn = make_repo(tmp_path)
    assert dev(trn) == 0
    assert promote(trn, "holm-0.1") == 0
    assert promote(trn, "bh-0.2") == 0
    git(tmp_path, "add", "-A")
    git(tmp_path, "commit", "-q", "-m", "two openings")
    log = trn.parent / tournament.SEALED_LOG
    log.write_text("[]\n", encoding="utf-8")
    assert promote(trn, "bh-0.2") == 2  # the git history still has both
    (trn / "results-sealed.json").unlink()
    git(tmp_path, "commit", "-q", "-am", "forget them")
    assert promote(trn, "bh-0.2") == 2


def test_results_sealed_count_without_a_committed_log(tmp_path: Path) -> None:
    trn = make_repo(tmp_path)
    assert dev(trn) == 0
    assert promote(trn, "holm-0.1") == 0
    assert promote(trn, "bh-0.2") == 0
    (trn.parent / tournament.SEALED_LOG).unlink()
    assert promote(trn, "bh-0.2") == 2


def test_m_follows_a_renamed_folder(tmp_path: Path) -> None:
    trn = make_repo(tmp_path, freeze=False)
    plan = json.loads((trn / "plan.json").read_text(encoding="utf-8"))
    plan["candidates"]["holm-0.05"] = "algorithm/pipelines/holm-0.1.json"
    (trn / "plan.json").write_text(json.dumps(plan, indent=2), encoding="utf-8")
    git(tmp_path, "commit", "-q", "-am", "a third candidate")
    del plan["candidates"]["holm-0.05"]
    (trn / "plan.json").write_text(json.dumps(plan, indent=2), encoding="utf-8")
    git(tmp_path, "commit", "-q", "-am", "dropped")
    new = trn.parent / "TRN-0002"
    git(tmp_path, "mv", str(trn), str(new))
    git(tmp_path, "commit", "-q", "-m", "a fresh start")
    assert "holm-0.05" in tournament.candidates_ever(new, plan)


def test_a_namespace_another_tournament_used_is_refused(tmp_path: Path) -> None:
    trn = make_repo(tmp_path, freeze=False)
    other = trn.parent / "TRN-0002"
    other.mkdir()
    shutil.copy(trn / "analysis.py", other / "analysis.py")
    plan = json.loads((trn / "plan.json").read_text(encoding="utf-8"))
    plan["tournament"] = "TRN-0002"
    plan["namespaces"]["sealed"] = "sealed:TRN-0002"  # but the dev namespace is TRN-TEST's
    (other / "plan.json").write_text(json.dumps(plan, indent=2), encoding="utf-8")
    problems = tournament.plan_problems(other, plan)
    assert any("TRN-TEST/dev" in p and "TRN-TEST" in p for p in problems)
    # Even once TRN-TEST's folder is gone, its committed plan remembers the namespace.
    git(tmp_path, "rm", "-rq", str(trn))
    git(tmp_path, "commit", "-q", "-m", "TRN-TEST removed")
    assert any("TRN-TEST/dev" in p for p in tournament.plan_problems(other, plan))


# ---- origin is the record (the re-review, 2026-12-06) ----------------------------------------


def test_a_freeze_moved_after_dev_results_were_deleted_is_refused(tmp_path: Path) -> None:
    trn = make_repo(tmp_path)
    assert dev(trn) == 0
    (trn / "results-dev.json").unlink()
    plan = json.loads((trn / "plan.json").read_text(encoding="utf-8"))
    plan["alpha"] = 0.2
    (trn / "plan.json").write_text(json.dumps(plan), encoding="utf-8")
    git(tmp_path, "commit", "-q", "-am", "a looser alpha, results hidden")
    git(tmp_path, "tag", "-f", "trn-test-freeze")
    assert run(trn) == 2  # origin's tag is on the first commit
    assert not (trn / "results-dev.json").exists()


def test_a_freeze_not_on_origin_is_refused(tmp_path: Path) -> None:
    trn = make_repo(tmp_path, freeze=False)
    git(tmp_path, "tag", "trn-test-freeze")
    assert run(trn) == 2
    git(tmp_path, "push", "-q", "origin", "trn-test-freeze")
    assert dev(trn) == 0
    results = json.loads((trn / "results-dev.json").read_text(encoding="utf-8"))
    assert results["freeze_commit"] == git(tmp_path, "rev-parse", "trn-test-freeze^{commit}").strip()


def test_an_unreachable_origin_refuses_the_run(tmp_path: Path) -> None:
    trn = make_repo(tmp_path)
    git(tmp_path, "remote", "set-url", "origin", str(tmp_path / "nowhere.git"))
    assert run(trn) == 2


def test_an_opening_runs_only_once_it_is_on_origin(tmp_path: Path) -> None:
    trn = make_repo(tmp_path)
    assert dev(trn) == 0
    assert run(trn, "--promote", "holm-0.1") == 2
    assert not (trn / "results-sealed.json").exists()
    # The opening is committed, not pushed; a second try reuses it, and does not open another.
    assert "TRN-TEST" in git(tmp_path, "show", "HEAD:lab/tournaments/sealed-log.json")
    assert run(trn, "--promote", "holm-0.1") == 2
    assert len(tournament.all_openings(trn)) == 1
    push(tmp_path)
    assert run(trn, "--promote", "holm-0.1") == 0
    assert len(tournament.all_openings(trn)) == 1


def test_a_fresh_clone_cannot_open_the_sealed_set_again(tmp_path: Path) -> None:
    repo = tmp_path / "a"
    repo.mkdir()
    trn = make_repo(repo)
    assert dev(trn) == 0
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "the dev results")
    push(repo)
    assert promote(trn, "holm-0.1") == 0
    assert promote(trn, "bh-0.2") == 0
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "the sealed results")
    push(repo)
    clone = tmp_path / "b"
    git(tmp_path, "clone", "-q", "-b", "main", str(tmp_path / "a-origin.git"), str(clone))
    other = clone / "lab" / "tournaments" / "TRN-TEST"
    assert run(other, "--promote", "bh-0.2") == 2
    assert len(tournament.all_openings(other)) == 2


def test_a_dev_run_is_logged_on_origin_before_it_runs(tmp_path: Path) -> None:
    trn = make_repo(tmp_path)
    assert run(trn) == 2  # the entry is committed, not pushed
    assert not (trn / "results-dev.json").exists()
    entry = json.loads(git(tmp_path, "show", "HEAD:lab/tournaments/TRN-TEST/dev-log.json"))[0]
    tagged = git(tmp_path, "rev-parse", "trn-test-freeze^{commit}").strip()
    assert entry["freeze_commit"] == tagged and entry["run"] == 1
    assert entry["library_sha256"] == tournament.library_sha256()
    push(tmp_path)
    assert run(trn) == 0
    assert run(trn) == 0  # the same freeze, library and build: no new entry
    assert len(json.loads((trn / "dev-log.json").read_text(encoding="utf-8"))) == 1


def test_a_tag_moved_and_force_pushed_after_a_logged_dev_run_is_caught(tmp_path: Path) -> None:
    trn = make_repo(tmp_path)
    assert dev(trn) == 0
    (trn / "results-dev.json").unlink()  # never committed
    plan = json.loads((trn / "plan.json").read_text(encoding="utf-8"))
    plan["alpha"] = 0.2
    (trn / "plan.json").write_text(json.dumps(plan), encoding="utf-8")
    git(tmp_path, "commit", "-q", "-am", "a looser alpha")
    git(tmp_path, "tag", "-f", "trn-test-freeze")
    git(tmp_path, "push", "-q", "-f", "origin", "trn-test-freeze")
    push(tmp_path)
    assert run(trn) == 2  # the pushed dev log names the first freeze
    problems = gates.tournament_problems(tmp_path)
    assert any("TRN-TEST" in p and "dev-log" in p for p in problems)


def test_the_build_is_read_from_the_cli_not_a_flag(tmp_path: Path) -> None:
    trn = make_repo(tmp_path)
    with pytest.raises(SystemExit):
        tournament.main([str(trn), "--allow-uncapped", "--build", "algo-9.9.9+000000000000"])


# ---- the CI gates -------------------------------------------------------------------------------


def test_the_gate_passes_committed_results_under_their_freeze(tmp_path: Path) -> None:
    trn = make_repo(tmp_path)
    assert dev(trn) == 0
    assert promote(trn, "holm-0.1") == 0
    git(tmp_path, "add", "-A")
    git(tmp_path, "commit", "-q", "-m", "results")
    assert gates.tournament_problems(tmp_path) == []


def test_the_gate_catches_a_moved_freeze_tag(tmp_path: Path) -> None:
    trn = make_repo(tmp_path)
    assert dev(trn) == 0
    git(tmp_path, "add", "-A")
    git(tmp_path, "commit", "-q", "-m", "results")
    git(tmp_path, "tag", "-f", "trn-test-freeze")
    problems = gates.tournament_problems(tmp_path)
    assert any("TRN-TEST" in p and "freeze" in p for p in problems)


def test_the_gate_catches_results_committed_before_the_freeze(tmp_path: Path) -> None:
    trn = make_repo(tmp_path, freeze=False)
    (trn / "results-dev.json").write_text('{"freeze_commit": null}\n', encoding="utf-8")
    git(tmp_path, "add", "-A")
    git(tmp_path, "commit", "-q", "-m", "results first")
    git(tmp_path, "tag", "trn-test-freeze")
    assert any("before the freeze" in p for p in gates.tournament_problems(tmp_path))


def test_the_gate_catches_a_third_opening_anywhere_in_history(tmp_path: Path) -> None:
    make_repo(tmp_path)
    log = tmp_path / "lab" / "tournaments" / tournament.SEALED_LOG
    entries = [
        {"tournament": "TRN-TEST", "opening": n, "candidate": c, "spec_sha256": "0" * 64,
         "namespace": "sealed:TRN-TEST", "date": "2026-12-06"}
        for n, c in ((1, "holm-0.1"), (2, "bh-0.2"))
    ]
    log.write_text(json.dumps(entries), encoding="utf-8")
    git(tmp_path, "add", "-A")
    git(tmp_path, "commit", "-q", "-m", "two openings")
    assert not any("openings" in p for p in gates.tournament_problems(tmp_path))
    third = {**entries[1], "opening": 2, "candidate": "holm-0.1", "date": "2026-12-07"}
    log.write_text(json.dumps([third]), encoding="utf-8")  # a reset log with another opening
    git(tmp_path, "commit", "-q", "-am", "reset")
    assert any("3 openings" in p for p in gates.tournament_problems(tmp_path))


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
