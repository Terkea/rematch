"""The lab's rules G9 to G11 (ADR 0121; rematch_lab.gates): one decision rule that the power
simulation shares, no loose numbers at the freeze, no follow-up without its feasibility."""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest
from conftest import clean_git_env

from rematch_lab import experiments, gates

EMPTY = {"rule_copies": [], "freezes": [], "next": []}
REAL = gates.EXPERIMENTS

ANALYSIS = """\
import argparse
from rematch_lab.experiments import write_results

FLOOR = 0.80
HIDE = 0.95


def decide(low: float, high: float) -> str:
    if low >= FLOOR and high <= HIDE:
        return "clears"
    if high < FLOOR:
        return "fails"
    return "inconclusive"


def simulate(lows, highs):
    return [decide(lo, hi) for lo, hi in zip(lows, highs)]


if __name__ == "__main__":
    p = argparse.ArgumentParser(); p.add_argument("--out", required=True); a = p.parse_args()
    write_results(a.out, {"algorithm_id": "unversioned", "decision": decide(0.9, 0.95)})
"""

# The power script with its own copy of the rule, as EXP-0019's _decide_np was: it says
# "clears" at a lower bound of 0.79, where the rule needs 0.80.
COPY_BY_NAME = """\
def _decide_fast(low, high):
    return "clears" if low > 0.79 else "fails" if high < 0.80 else "inconclusive"
"""

# A copy under another name: the thresholds redefined and compared, as EXP-0015's power.py.
COPY_BY_THRESHOLDS = """\
FLOOR, HIDE = 0.80, 0.95


def main(lows, highs):
    return [lo >= FLOOR and hi <= HIDE for lo, hi in zip(lows, highs)]
"""

# The way it should be: the simulation calls the analysis's rule.
SHARED = """\
import analysis


def main(lows, highs):
    return [analysis.decide(lo, hi) for lo, hi in zip(lows, highs)]
"""

PREREG = """\
# EXP-9998: a test

## 6. Power analysis

- Method: a simulation of the section 9 rule, seed `power/simulation`.

## 7. Design

- Seeds: `power/simulation`.

## 10. Analysis code

## 11. Deviations

None.
"""

EQUIVALENCE = """\
import random

RULE = "decide"
SEEDS = ("power/simulation",)


def simulated(low, high):
    if low > {cut} and high <= 0.95:
        return "clears"
    return "fails" if high < 0.80 else "inconclusive"


def cases(analysis, seed):
    rng = random.Random(seed)
    for i in range(400):
        low = rng.uniform(0.70, 0.90)
        high = low + rng.uniform(0.0, 0.10)
        yield f"case {{i}}", (low, high), {{}}, simulated(low, high)
"""


def make(root: Path, **files: str) -> Path:
    exp = root / "EXP-9998"
    exp.mkdir(parents=True, exist_ok=True)
    (exp / "analysis.py").write_text(ANALYSIS, encoding="utf-8")
    (exp / "preregistration.md").write_text(PREREG, encoding="utf-8")
    for name, text in files.items():
        path = exp / name.replace("__", "/")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return exp


def git(cwd: Path, *args: str) -> None:
    subprocess.run(
        ["git", "-c", "user.email=lab@example.invalid", "-c", "user.name=lab", *args],
        cwd=cwd,
        env=clean_git_env(),
        check=True,
        capture_output=True,
    )


# ---- G9 (a): the rule is defined once ---------------------------------------------------------


def test_a_shared_rule_passes(tmp_path: Path) -> None:
    exp = make(tmp_path, **{"power.py": SHARED})
    assert gates.rule_copies(exp) == ("decide", [])


def test_a_copy_named_like_the_rule_fails(tmp_path: Path) -> None:
    exp = make(tmp_path, **{"dev__power.py": COPY_BY_NAME})
    problems, warnings = gates.rule_copy_problems(exp, EMPTY)
    assert warnings == [] and len(problems) == 1
    assert "[sim] dev/power.py:_decide_fast is named like a decision rule" in problems[0]


def test_a_copy_of_the_thresholds_fails(tmp_path: Path) -> None:
    exp = make(tmp_path, **{"power.py": COPY_BY_THRESHOLDS})
    problems, _ = gates.rule_copy_problems(exp, EMPTY)
    assert len(problems) == 1
    assert "power.py:main compares against the rule's thresholds FLOOR, HIDE" in problems[0]


def test_one_threshold_is_not_a_copy(tmp_path: Path) -> None:
    exp = make(tmp_path, **{"arena.py": "FLOOR = 0.8\ndef clears(lo):\n    return lo >= FLOOR\n"})
    assert gates.rule_copies(exp)[1] == []


def test_a_baselined_copy_warns(tmp_path: Path) -> None:
    exp = make(tmp_path, **{"power.py": COPY_BY_THRESHOLDS})
    entry = {"experiment": "EXP-9998", "file": "power.py", "function": "main", "reason": "old"}
    problems, warnings = gates.rule_copy_problems(exp, {**EMPTY, "rule_copies": [entry]})
    assert problems == [] and len(warnings) == 1 and "[baselined: old]" in warnings[0]


def test_check_reports_a_copy(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("REMATCH_MATH_RULE", "warn")
    exp = make(tmp_path, **{"power.py": COPY_BY_NAME})
    assert any("[sim]" in p for p in experiments.check(exp))


def test_exp_0019s_decide_np_is_a_copy() -> None:
    problems, _ = gates.rule_copy_problems(REAL / "EXP-0019", EMPTY)
    assert any("analysis.py:_decide_np is named like a decision rule" in p for p in problems)
    assert any("analysis.py:simulate compares" in p for p in problems)
    # It is baselined, with its section 11 note, so it warns.
    problems, warnings = gates.rule_copy_problems(REAL / "EXP-0019")
    assert problems == [] and len(warnings) == 2
    deviations = (REAL / "EXP-0019" / "preregistration.md").read_text(encoding="utf-8")
    assert "G9" in deviations.split("## 11. Deviations", 1)[1]


def test_the_baseline_is_exactly_what_the_rule_finds_today() -> None:
    found = {
        (exp.name, f["file"], f["function"])
        for exp in experiments.experiments()
        for f in gates.rule_copies(exp)[1]
    }
    listed = {
        (e["experiment"], e["file"], e["function"]) for e in gates.load_baseline()["rule_copies"]
    }
    assert found == listed


# ---- G9 (b): the simulation decides as the rule does ------------------------------------------


def test_a_simulation_that_decides_as_the_rule_passes(tmp_path: Path) -> None:
    exp = make(tmp_path, **{gates.EQUIVALENCE: EQUIVALENCE.format(cut="0.80 - 1e-12")})
    assert gates.equivalence_problems(exp) == []


def test_a_simulation_that_decides_otherwise_fails(tmp_path: Path) -> None:
    exp = make(tmp_path, **{gates.EQUIVALENCE: EQUIVALENCE.format(cut="0.79")})
    problems = gates.equivalence_problems(exp)
    assert len(problems) == 1
    assert "the simulation decides differently from analysis.decide on" in problems[0]
    assert "simulated 'clears', the rule 'inconclusive'" in problems[0]


def test_an_unregistered_seed_fails(tmp_path: Path) -> None:
    exp = make(tmp_path, **{gates.EQUIVALENCE: EQUIVALENCE.format(cut="0.80 - 1e-12")})
    prereg = (exp / "preregistration.md").read_text(encoding="utf-8")
    (exp / "preregistration.md").write_text(
        prereg.replace("`power/simulation`", "`power/other`"), encoding="utf-8"
    )
    problems = gates.equivalence_problems(exp)
    assert any("seed 'power/simulation' is not in section 6 or 7" in p for p in problems)


def test_exp_0019s_simulation_decides_as_decide_tag(capsys: pytest.CaptureFixture[str]) -> None:
    assert gates.equivalence_problems(REAL / "EXP-0019") == []
    assert "1920 simulated decisions compared with analysis.decide_tag" in capsys.readouterr().out


# ---- G10: no loose numbers at the freeze ------------------------------------------------------

LOOSE = "# EXP-0099\n\n## 0. Value case\n\nThe rate is 0.44.\n\n## 11. Deviations\n\nNone.\n"
CLEAN = "# EXP-0099\n\n## 0. Value case\n\nThe rate rises.\n\n## 11. Deviations\n\nNone.\n"


def freeze_repo(root: Path, text: str) -> Path:
    exp = root / "lab" / "experiments" / "EXP-0099"
    exp.mkdir(parents=True)
    (exp / "preregistration.md").write_text(text, encoding="utf-8")
    (exp / "preregistration.md.freeze.claims.json").write_text(
        json.dumps({"schema": "claims-v1", "claims": []}), encoding="utf-8"
    )
    git(root, "init", "-q")
    git(root, "add", ".")
    git(root, "commit", "-qm", "register")
    git(root, "tag", "exp-0099-freeze")
    return exp


needs_node = pytest.mark.skipif(
    shutil.which("node") is None or not gates.CHECKER.is_file(), reason="no node or checker"
)


@needs_node
def test_a_freeze_with_a_loose_number_fails(tmp_path: Path) -> None:
    exp = freeze_repo(tmp_path, LOOSE)
    # Fixed after the tag: the freeze is what counts.
    (exp / "preregistration.md").write_text(CLEAN, encoding="utf-8")
    problems, warnings = gates.freeze_claims_problems(tmp_path, EMPTY)
    assert warnings == [] and len(problems) == 1
    assert "EXP-0099: [freeze] at exp-0099-freeze" in problems[0]
    assert "the number 0.44 is in no claimed quote" in problems[0]


@needs_node
def test_a_clean_freeze_passes(tmp_path: Path) -> None:
    freeze_repo(tmp_path, CLEAN)
    assert gates.freeze_claims_problems(tmp_path, EMPTY) == ([], [])


CITED = LOOSE


@needs_node
@pytest.mark.parametrize(
    "note",
    ["lab/experiments/EXP-0099/math.md:3 (the rate)", 'lab/experiments/EXP-0099/math.md@"rate is" ok'],
)
def test_a_literal_s_evidence_is_read_at_the_tag(tmp_path: Path, note: str) -> None:
    """A literal cites a file by line or anchor; the check reads it as the tag has it, so a
    checkout without the experiment's folder (any other pull request) still passes."""
    exp = tmp_path / "lab" / "experiments" / "EXP-0099"
    exp.mkdir(parents=True)
    (exp / "preregistration.md").write_text(CITED, encoding="utf-8")
    (exp / "math.md").write_text("# Maths\n\nThe rate is 0.44 here.\n", encoding="utf-8")
    claim = {"quote": "The rate is 0.44", "value": 0.44, "source": "literal:0.44"}
    claim |= {"rounding": "exact", "note": note}
    (exp / "preregistration.md.freeze.claims.json").write_text(
        json.dumps({"schema": "claims-v1", "claims": [claim]}), encoding="utf-8"
    )
    git(tmp_path, "init", "-q")
    git(tmp_path, "add", ".")
    git(tmp_path, "commit", "-qm", "register")
    git(tmp_path, "tag", "exp-0099-freeze")
    shutil.rmtree(exp)  # the checkout CI runs on has no EXP-0099 yet
    assert gates.freeze_claims_problems(tmp_path, EMPTY) == ([], [])


@needs_node
def test_a_baselined_freeze_warns(tmp_path: Path) -> None:
    freeze_repo(tmp_path, LOOSE)
    baseline = {**EMPTY, "freezes": [{"tag": "exp-0099-freeze", "reason": "before G10"}]}
    problems, warnings = gates.freeze_claims_problems(tmp_path, baseline)
    assert problems == [] and len(warnings) == 1


def test_the_freezes_run_without_the_lab_package(tmp_path: Path) -> None:
    """The claims job runs the module as a bare script (no pydantic, no numpy)."""
    done = subprocess.run(
        ["python", "-I", str(Path(gates.__file__)), "nonsense"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert done.returncode == 2 and "usage" in done.stderr


# ---- G11: no infeasible follow-ups ------------------------------------------------------------

MATH = "## 4. Derivations and proofs\n\n**Result 1 (n).** The design reaches 0.80 power.\n"


def decided(root: Path, next_items: str, math: str = MATH) -> Path:
    exp = make(root)
    (exp / "math.md").write_text(math, encoding="utf-8")
    (exp / "decision.md").write_text(f"# Decision\n\nShip.\n\n## Next\n\n{next_items}", "utf-8")
    return exp


def test_a_new_experiment_without_its_feasibility_fails(tmp_path: Path) -> None:
    exp = decided(tmp_path, "1. EXP-0999: measure the churn.\n2. An issue, no experiment.\n")
    problems, _ = gates.feasibility_problems(exp, EMPTY)
    assert len(problems) == 1
    assert "[math] decision.md Next item 1 names EXP-0999, a new experiment" in problems[0]


def test_a_follow_up_experiment_needs_its_feasibility_too(tmp_path: Path) -> None:
    exp = decided(tmp_path, "1. A follow-up experiment with fresh seeds.\n")
    problems, _ = gates.feasibility_problems(exp, EMPTY)
    assert len(problems) == 1 and "names a follow-up experiment" in problems[0]


def test_a_cited_feasibility_result_passes(tmp_path: Path) -> None:
    exp = decided(tmp_path, "1. EXP-0999: measure the churn (feasible: `math.md#Result 1`).\n")
    assert gates.feasibility_problems(exp, EMPTY) == ([], [])


def test_a_cited_result_that_math_md_lacks_fails(tmp_path: Path) -> None:
    exp = decided(tmp_path, "1. EXP-0999: measure the churn (`math.md#Result 7`).\n")
    problems, _ = gates.feasibility_problems(exp, EMPTY)
    assert len(problems) == 1 and "cites Result 7, which math.md does not state" in problems[0]


def test_an_experiment_with_a_folder_is_not_new(tmp_path: Path) -> None:
    exp = decided(tmp_path, "1. EXP-9998 again, and EXP-0997.\n")
    (tmp_path / "EXP-0997").mkdir()
    assert gates.feasibility_problems(exp, EMPTY) == ([], [])


def test_feasibility_is_a_math_problem_under_the_math_rule(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    exp = decided(tmp_path, "1. EXP-0999: measure the churn.\n")
    monkeypatch.setenv("REMATCH_MATH_RULE", "fail")
    assert any("G11" in p for p in experiments.gate_problems(exp))
    monkeypatch.setenv("REMATCH_MATH_RULE", "warn")
    assert experiments.gate_problems(exp) == []
    assert "warning: EXP-9998: [math] decision.md Next item 1" in capsys.readouterr().out


def test_the_committed_decisions_only_warn() -> None:
    found, listed = set(), set()
    for exp in experiments.experiments():
        problems, warnings = gates.feasibility_problems(exp)
        assert problems == []
        found |= {(exp.name, w.split(" names ", 1)[1].split(",", 1)[0]) for w in warnings}
    listed = {(e["experiment"], e["names"]) for e in gates.load_baseline()["next"]}
    assert found == listed


def test_the_sizing_rule_is_not_a_copy_of_the_decision_rule() -> None:
    # power.py's decide_size picks the design to run (EXP-0029); it is not the outcome rule.
    assert gates.RULE_NAME.match("decide")
    assert gates.RULE_NAME.match("_decide_np")
    assert gates.RULE_NAME.match("decide_tag")
    assert not gates.RULE_NAME.match("decide_size")
    assert not gates.RULE_NAME.match("decide_sizing")


# ---- G16: the live experiments fit the arena's budgets ----------------------------------------


def _live(tmp_path: Path, id_: str, rerun: str, cpu: float):
    from rematch_lab.arena import Live

    exp = tmp_path / id_
    exp.mkdir(exist_ok=True)
    return Live(exp=exp, id=id_, rerun=rerun, cpu_hours=cpu, minutes=60 * cpu)


def test_a_live_experiment_past_a_scopes_budget_fails(tmp_path: Path) -> None:
    from rematch_lab.arena import budget_problems

    # EXP-0029's case: 5.02 CPU-hours already live in release scope, plus a 3.45 re-run.
    lives = [
        _live(tmp_path, "EXP-9001", "release", 5.02),
        _live(tmp_path, "EXP-9002", "release", 3.45),
    ]
    problems = budget_problems(lives)
    assert len(problems) == 1
    assert "[budget] the release arena re-runs 8.47 CPU-hours" in problems[0]
    assert "past its budget of 8" in problems[0]
    assert budget_problems(lives[:1]) == []


def test_a_scope_counts_every_cheaper_scope(tmp_path: Path) -> None:
    from rematch_lab.arena import budget_problems

    # 0.6 per-pr + 0.6 per-pr is past per-pr's 1.0; weekly and release re-run them too, under 4 and 8.
    lives = [_live(tmp_path, f"EXP-90{i}", "per-pr", 0.6) for i in (11, 12)]
    assert [p.split(" arena")[0] for p in budget_problems(lives)] == ["[budget] the per-pr"]
    # A weekly experiment of 3.5 fits weekly alone (4.0), but not with 1.0 of per-pr ones.
    lives = [_live(tmp_path, "EXP-9021", "weekly", 3.5), _live(tmp_path, "EXP-9022", "per-pr", 1.0)]
    assert [p.split(" arena")[0] for p in budget_problems(lives)] == ["[budget] the weekly"]


def test_the_committed_live_experiments_fit_their_budgets() -> None:
    from rematch_lab.arena import budget_problems

    assert budget_problems() == []
def test_the_peak_memory_baseline_is_exactly_the_live_experiments_without_one() -> None:
    listed = {e["experiment"] for e in gates.load_baseline()["peak_memory"]}
    lacking = {
        exp.name
        for exp in experiments.experiments(None)
        if experiments.summary_meta(exp).get("live") == "true"
        and not experiments._positive(experiments.summary_meta(exp).get("run_peak_mem_mb"))
    }
    assert listed == lacking
