"""The mutants of the maths checks (ADR 0121, G8): a check that cannot fail is a problem."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from rematch_lab import experiments
from rematch_lab import mutants as mutation

# A toy check in the experiments' style: one PASS or FAIL line per check, exit 1 on a failure.
SCRIPT = '''import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
FAILURES = []


def check(name, ok, detail=""):
    print(f"{'PASS' if ok else 'FAIL'}  {name}{': ' + detail if detail else ''}")
    if not ok:
        FAILURES.append(name)


n, wins = 400, 212
rate = wins / n
check("the rate", round(rate, 4) == 0.53, f"{rate:.4f}")
variance = rate * (1 - rate) / n
check("the variance", abs(variance - 0.000622750) < 1e-9)
check("the folder", (HERE / "math_check.py").is_file())
sys.exit(1 if FAILURES else 0)
'''

# The same checks made constant-true: they pass whatever the formulas give.
WEAK = SCRIPT.replace("round(rate, 4) == 0.53", "True").replace(
    "abs(variance - 0.000622750) < 1e-9", "variance == variance"
)

GOOD = [
    {
        "id": "rate-off-by-one",
        "why": "One win too many.",
        "find": "rate = wins / n",
        "replace": "rate = (wins + 1) / n",
        "must_fail": ["the rate"],
    },
    {
        "id": "variance-drops-n",
        "why": "The variance of the mean is not divided by n.",
        "find": "variance = rate * (1 - rate) / n",
        "replace": "variance = rate * (1 - rate)",
        "must_fail": ["the variance"],
    },
    {
        "id": "variance-off-by-one-n",
        "why": "An off-by-one in the sample size.",
        "find": "variance = rate * (1 - rate) / n",
        "replace": "variance = rate * (1 - rate) / (n - 1)",
        "must_fail": ["the variance"],
    },
]


def folder(tmp_path: Path, mutants: list[dict], script: str = SCRIPT) -> Path:
    d = tmp_path / "EXP-9999"
    d.mkdir()
    (d / "math_check.py").write_text(script, encoding="utf-8")
    sidecar = {"schema": mutation.SCHEMA, "mutants": mutants}
    (d / mutation.SIDECAR).write_text(json.dumps(sidecar), encoding="utf-8")
    return d


def problems(d: Path, **kw) -> list[str]:
    base = mutation.run_script(d, mutation.SCRIPT)
    assert base.returncode == 0, base.stdout + base.stderr
    return mutation.mutant_problems(d, base.stdout, **kw)


def leftovers(d: Path) -> list[Path]:
    return list(d.glob(f"{mutation.TEMP_PREFIX}*"))


def test_good_mutants_are_all_killed(tmp_path: Path) -> None:
    d = folder(tmp_path, GOOD)
    assert problems(d) == []
    assert leftovers(d) == []


def test_a_constant_true_check_lets_its_mutant_survive(tmp_path: Path) -> None:
    weak = WEAK
    d = folder(tmp_path, GOOD, weak)
    found = problems(d)
    assert [p.split(":")[0] for p in found] == [f"mutant {m['id']} survived" for m in GOOD]
    assert all("the script exits 0" in p for p in found)


def test_a_mutant_must_fail_every_check_it_names(tmp_path: Path) -> None:
    # The mutant breaks the rate, and so the script exits 1, but "the variance" still passes.
    wrong = [*GOOD[1:], {**GOOD[0], "must_fail": ["the rate", "the folder"]}]
    found = problems(folder(tmp_path, wrong))
    assert found == ["mutant rate-off-by-one survived in the folder: no FAIL line"]


def test_a_crash_is_not_a_kill(tmp_path: Path) -> None:
    crash = [*GOOD[1:], {**GOOD[0], "replace": "rate = wins / undefined_name"}]
    found = problems(folder(tmp_path, crash))
    assert len(found) == 1 and "survived in the rate" in found[0] and "NameError" in found[0]


#: Replaces the rate's formula: the mutant flushes the rate's FAIL line, then is SIGKILLed, as the
#: OOM killer does to one of several parallel mutants in a memory-capped container.
KILLED_AFTER = (
    "rate = (wins + 1) / n\n"
    "check('the rate', round(rate, 4) == 0.53)\n"
    "import os, signal\n"
    "sys.stdout.flush()\n"
    "os.kill(os.getpid(), signal.SIGKILL)\n"
)
#: The same, SIGKILLed before the rate's check prints, and only on its first run (a marker file
#: at {once} records it): judged on that run the mutant would seem to survive.
KILLED_ONCE = (
    "import os, signal\n"
    "if not os.path.exists({once!r}):\n"
    "    open({once!r}, 'w').close()\n"
    "    os.kill(os.getpid(), signal.SIGKILL)\n"
    "rate = (wins + 1) / n\n"
)
posix = pytest.mark.skipif(not hasattr(__import__("signal"), "SIGKILL"), reason="POSIX signals")


@posix
def test_a_run_killed_by_a_signal_is_neither_a_kill_nor_a_survival(tmp_path: Path) -> None:
    # Its output already holds the FAIL line it must print, but a run cut short by a signal
    # proves nothing either way: judged as it stands, the verdict would depend on where the
    # signal fell. Killed again when run alone, it is a problem of its own.
    killed = [*GOOD[1:], {**GOOD[0], "replace": KILLED_AFTER}]
    found = problems(folder(tmp_path, killed))
    assert found == ["mutant rate-off-by-one was killed by signal 9 (out of memory?), "
                     "so its output proves nothing"]


@posix
def test_a_mutant_killed_by_a_signal_is_run_again_alone(tmp_path: Path) -> None:
    marker = tmp_path / "killed-once"
    killed = [*GOOD[1:], {**GOOD[0], "replace": KILLED_ONCE.format(once=str(marker))}]
    d = folder(tmp_path, killed)
    assert problems(d) == []
    assert marker.is_file()
    assert leftovers(d) == []


@pytest.mark.parametrize(("find", "times"), [("rate = wins / nobody", 0), ("variance", 3)])
def test_a_find_that_does_not_occur_exactly_once_is_a_problem(
    tmp_path: Path, find: str, times: int
) -> None:
    bad = [*GOOD[1:], {**GOOD[0], "find": find}]
    found = problems(folder(tmp_path, bad))
    assert found == [f'mutant rate-off-by-one: its "find" occurs {times} times in math_check.py; '
                     "exactly once"]


def test_an_unknown_check_name_is_a_problem(tmp_path: Path) -> None:
    bad = [*GOOD[1:], {**GOOD[0], "must_fail": ["the rat"]}]
    found = problems(folder(tmp_path, bad))
    assert found == ['mutant rate-off-by-one: "the rat" is no PASS line of the unmutated '
                     "math_check.py"]


def test_a_check_name_may_carry_its_detail(tmp_path: Path) -> None:
    # "the rate" prints `PASS  the rate: 0.5300`; its name is the text before the detail.
    assert mutation.statuses("PASS  the rate: 0.5300\nFAIL  the rates\n", "the rate") == {"PASS"}
    assert mutation.statuses("ok   constants: a: 1\nFAIL constants: a: 2\n", "constants: a") == {
        "PASS",
        "FAIL",
    }


def test_the_sidecar_needs_three_well_formed_mutants(tmp_path: Path) -> None:
    d = folder(tmp_path, [GOOD[0], {**GOOD[1], "id": GOOD[0]["id"]}, {"id": "x"}])
    found = problems(d)
    assert f"{mutation.SIDECAR} has 3 mutant(s); at least 3" not in found
    assert "mutant rate-off-by-one: its id is used twice" in found
    assert any(p.startswith("mutant x: ") and '"why"' in p for p in found)
    (d / mutation.SIDECAR).write_text(json.dumps({"schema": mutation.SCHEMA, "mutants": GOOD[:2]}))
    assert problems(d) == [f"{mutation.SIDECAR} has 2 mutant(s); at least 3"]
    (d / mutation.SIDECAR).unlink()
    assert problems(d) == [f"no {mutation.SIDECAR} (at least 3 mutants; ADR 0121, G8)"]


def test_the_temp_file_is_removed_even_on_a_timeout(tmp_path: Path) -> None:
    slow = [*GOOD[1:], {**GOOD[0], "replace": "import time; time.sleep(60); rate = wins / n"}]
    d = folder(tmp_path, slow)
    found = problems(d, timeout=2)
    assert found == ["mutant rate-off-by-one ran past 2 s"]
    assert leftovers(d) == []


def test_the_math_rule_runs_the_mutants(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    weak = WEAK
    d = folder(tmp_path, GOOD, weak)
    found = experiments.math_problems(d)
    assert found[0] == (
        f"EXP-9999: [math] mutant rate-off-by-one survived: the script exits 0 ({GOOD[0]['why']})"
    )
    assert len(found) == len(GOOD)
    assert experiments.math_problems(d, mutants=False) == []
    # REMATCH_MATH_RULE=warn prints it instead (ADR 0118).
    monkeypatch.setenv("REMATCH_MATH_RULE", "warn")
    assert experiments.apply_math_rule(found) == []
    assert "warning: EXP-9999: [math] mutant rate-off-by-one survived" in capsys.readouterr().out
    monkeypatch.setenv("REMATCH_MATH_RULE", "fail")
    assert experiments.apply_math_rule(found) == found


def test_mutants_run_only_where_something_changed() -> None:
    exp = experiments.EXPERIMENTS / "EXP-0001"
    here = experiments.repo_path(exp)
    runner = experiments.repo_path(Path(mutation.__file__))
    assert experiments.mutants_due(exp, None)
    assert experiments.mutants_due(exp, {f"{here}/math.md"})
    assert not experiments.mutants_due(exp, {f"{here}0/math.md", "docs/progress.md"})
    assert experiments.mutants_due(exp, {runner})


def committed_folders() -> list[Path]:
    found = sorted(experiments.EXPERIMENTS.glob("EXP-*/math_check.py"))
    algorithm = experiments.ALGORITHM / "math_check.py"
    return [p.parent for p in [*found, *([algorithm] if algorithm.is_file() else [])]]


@pytest.mark.parametrize("d", committed_folders(), ids=lambda d: d.name)
def test_every_committed_math_check_has_well_formed_mutants(d: Path) -> None:
    # Static only: the mutants themselves run in `experiments check` (lab.yml).
    mutants, found = mutation.load(d)
    source = (d / mutation.SCRIPT).read_text(encoding="utf-8")
    found += [m["id"] for m in mutants if source.count(m["find"]) != 1]
    assert found == []
