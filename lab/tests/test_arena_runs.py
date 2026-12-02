"""The arena's runs (ADR 0109, ADR 0121 G17): each experiment's run is its own child process,
measured by `experiments.run_measured`; one run's crash, OOM kill or timeout fails that
experiment only; `--jobs N` runs several at once within a memory budget, and the verdicts and
the written leaderboard are byte for byte what one-at-a-time gives (and what the arena gave
before runs were isolated: `fixtures/arena-golden/`)."""

from __future__ import annotations

import json
import subprocess
import threading
import time
from pathlib import Path

import pytest

from rematch_lab import arena, experiments

GOLDEN = Path(__file__).resolve().parent / "fixtures" / "arena-golden"
CHAMPION = "algo-1.1.0+fa5e2186e1dd"
CHALLENGER = "algo-2.0.0+222222222222"

ANALYSIS = """\
import argparse, json, os, signal, sys, time
from pathlib import Path
from rematch_lab.experiments import write_results
p = argparse.ArgumentParser(); p.add_argument("--out", required=True)
p.add_argument("--algorithm"); p.add_argument("--seed-namespace", default="{exp_id}")
a = p.parse_args()
here = Path(__file__).parent
behave = (here / "behave.txt").read_text().strip() if (here / "behave.txt").is_file() else ""
if behave == "crash":
    sys.exit("analysis: a deliberate crash")
if behave == "oom":
    os.kill(os.getpid(), signal.SIGKILL)
if behave == "slow":
    time.sleep(30)
ballast = bytearray({ballast_mb} * 1024 * 1024)
hits = json.loads((here / "hits.json").read_text())[a.algorithm]
write_results(a.out, {{"algorithm_id": a.algorithm, "hits": hits,
                      "settings": {{"seed_namespace": a.seed_namespace}}}})
"""

RULE = """\
from rematch_lab import stats
METRICS = [{"name": "hits", "role": "primary", "label": "Hits", "better": "higher"},
           {"name": "misses", "role": "guard", "label": "Misses", "better": "lower"}]
def measure(results):
    return {"hits": results["hits"]}
def metrics(m):
    n = len(m["hits"]); k = sum(m["hits"])
    return {"hits": {"value": k / n, "interval": list(stats.wilson(k, n, 0.95)), "level": 0.95},
            "misses": {"value": 1 - k / n, "interval": None, "level": None}}
def compare(champion, challenger):
    pairs = list(zip(champion["hits"], challenger["hits"], strict=True))
    n11 = sum(1 for a, b in pairs if a and b); n10 = sum(1 for a, b in pairs if b and not a)
    n01 = sum(1 for a, b in pairs if a and not b); n00 = len(pairs) - n11 - n10 - n01
    d, lo, hi = stats.newcombe_paired(n11, n10, n01, n00, 0.975)
    return {"hits": {"effect": d, "interval": [lo, hi], "level": 0.975,
                     "verdict": stats.verdict(lo, hi, "higher")},
            "misses": {"effect": -d, "interval": [-hi, -lo], "level": 0.975,
                       "verdict": stats.verdict(-hi, -lo, "lower")}}
"""

SUMMARY = """\
---
id: {exp_id}
title: A fake
status: decided
algorithm: {champion}
issue: 1
updated: 2026-11-24
live: true
rerun: per-pr
run_cpu_hours: 0.1
run_minutes: {minutes}
{peak}---

- A bullet.
"""

# Three experiments: no clear difference, better, and a clear regression.
HITS = {
    "EXP-9101": {CHAMPION: [1] * 20 + [0] * 10, CHALLENGER: [1] * 20 + [0] * 10},
    "EXP-9102": {CHAMPION: [1] * 10 + [0] * 30, CHALLENGER: [1] * 40},
    "EXP-9103": {CHAMPION: [1] * 20 + [0] * 10, CHALLENGER: [0] * 30},
}


def fake(
    root: Path,
    exp_id: str,
    hits: dict[str, list[int]],
    *,
    minutes: float = 1,
    peak_mb: float | None = None,
    ballast_mb: int = 0,
    behave: str = "",
) -> Path:
    exp = root / exp_id
    exp.mkdir(parents=True)
    (exp / "analysis.py").write_text(
        ANALYSIS.format(exp_id=exp_id, ballast_mb=ballast_mb), encoding="utf-8"
    )
    (exp / "arena.py").write_text(RULE, encoding="utf-8")
    (exp / "hits.json").write_text(json.dumps(hits), encoding="utf-8")
    if behave:
        (exp / "behave.txt").write_text(behave, encoding="utf-8")
    peak = f"run_peak_mem_mb: {peak_mb:g}\n" if peak_mb is not None else ""
    (exp / "summary.md").write_text(
        SUMMARY.format(exp_id=exp_id, champion=CHAMPION, minutes=minutes, peak=peak),
        encoding="utf-8",
    )
    return exp


def build_fixture(root: Path) -> None:
    for exp_id, hits in HITS.items():
        fake(root, exp_id, hits)


@pytest.fixture
def lab_dirs(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setattr(experiments, "EXPERIMENTS", tmp_path / "experiments")
    (tmp_path / "experiments").mkdir()
    return tmp_path


def run(lab_dirs: Path, *extra: str, name: str = "arena") -> tuple[int, dict, bytes]:
    board = lab_dirs / f"{name}-leaderboard.json"
    out = lab_dirs / f"{name}.json"
    code = arena.main(
        [
            "--champion",
            CHAMPION,
            "--challenger",
            CHALLENGER,
            "--leaderboard",
            str(board),
            "--overrides",
            str(lab_dirs / "overrides.json"),
            "--json",
            str(out),
            "--date",
            "2026-11-24",
            *extra,
        ]
    )
    written = board.read_bytes() if board.is_file() else b""
    return code, json.loads(out.read_text(encoding="utf-8")), written


def without_runs(report: dict) -> dict:
    """The report without the per-run measurements (peak memory varies from run to run)."""
    return {k: v for k, v in report.items() if k != "runs"}


# ---- equivalence ------------------------------------------------------------------------------


def test_isolated_runs_reproduce_the_single_process_arena_byte_for_byte(lab_dirs: Path) -> None:
    """The golden files are what the arena wrote on this fixture before its runs were isolated."""
    build_fixture(lab_dirs / "experiments")
    code, report, board = run(lab_dirs, "--write")
    assert code == 1
    assert board == (GOLDEN / "leaderboard.json").read_bytes()
    golden = json.loads((GOLDEN / "arena.json").read_text(encoding="utf-8"))
    assert without_runs(report) == golden
    assert experiments.canonical(without_runs(report)) == experiments.canonical(golden)


@pytest.mark.parametrize("jobs", ["2", "3", "8"])
def test_jobs_change_nothing_but_the_wall_clock(lab_dirs: Path, jobs: str) -> None:
    build_fixture(lab_dirs / "experiments")
    one = run(lab_dirs, "--write", "--jobs", "1", name="one")
    many = run(lab_dirs, "--write", "--jobs", jobs, name="many")
    assert one[0] == many[0]
    assert one[2] == many[2]
    assert without_runs(one[1]) == without_runs(many[1])
    # The runs are listed in plan order (by experiment, champion first), whatever finished first.
    keys = [(r["experiment"], r["algorithm_id"]) for r in many[1]["runs"]]
    assert keys == [(p["experiment"], p["algorithm_id"]) for p in many[1]["plan"]]


# ---- failures ---------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("behave", "says"),
    [
        ("crash", "exited with status 1"),
        ("oom", "killed by SIGKILL"),
    ],
)
def test_a_failed_run_fails_its_experiment_only(lab_dirs: Path, behave: str, says: str) -> None:
    root = lab_dirs / "experiments"
    fake(root, "EXP-9101", HITS["EXP-9101"])
    fake(root, "EXP-9102", HITS["EXP-9102"], behave=behave)
    code, report, board = run(lab_dirs, "--write")
    assert code == 3
    verdicts = {e["experiment"]: e["verdict"] for e in report["experiments"]}
    assert verdicts == {"EXP-9101": "no clear difference", "EXP-9102": arena.RUN_FAILED}
    failed = [p for p in report["problems"] if p.startswith("EXP-9102")]
    assert len(failed) == 2  # both sides ran and failed
    assert all(says in p for p in failed)
    if behave == "oom":
        assert all("out of memory" in p for p in failed)
    else:
        # The analysis's own last words, so the cause is in the report (a missing
        # DATABASE_URL was only "exited with status 1" before).
        assert all(p.endswith("analysis: a deliberate crash") for p in failed)
    # The experiment that ran is recorded; the one that failed is not.
    assert {r["experiment"] for r in json.loads(board)["records"]} == {"EXP-9101"}
    statuses = {(r["experiment"], r["status"]) for r in report["runs"]}
    assert statuses == {("EXP-9101", "ok"), ("EXP-9102", "failed")}


def test_a_run_past_its_time_fails_its_experiment_only(
    lab_dirs: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = lab_dirs / "experiments"
    fake(root, "EXP-9101", HITS["EXP-9101"])
    fake(root, "EXP-9102", HITS["EXP-9102"], minutes=0.001, behave="slow")
    code, report, _ = run(lab_dirs)
    assert code == 3
    assert report["experiments"][0]["verdict"] == "no clear difference"
    assert report["experiments"][1]["verdict"] == arena.RUN_FAILED
    assert any("EXP-9102" in p and "stopped at" in p for p in report["problems"])


# ---- peak memory ------------------------------------------------------------------------------


def test_each_run_reports_its_measured_peak(lab_dirs: Path) -> None:
    root = lab_dirs / "experiments"
    fake(root, "EXP-9101", HITS["EXP-9101"], ballast_mb=64, peak_mb=500)
    code, report, _ = run(lab_dirs)
    assert code == 0
    assert len(report["runs"]) == 2
    for r in report["runs"]:
        assert r["status"] == "ok"
        assert r["declared_peak_mem_mb"] == 500
        # The ballast is resident (bytearray zero-fills it), so the peak is at least that.
        assert r["peak_mem_mb"] is not None and r["peak_mem_mb"] >= 64
        assert r["seconds"] >= 0
    text = arena.render(report)
    assert "Peak memory" in text and "EXP-9101" in text


def test_a_peak_past_the_declared_one_is_noted(lab_dirs: Path) -> None:
    root = lab_dirs / "experiments"
    fake(root, "EXP-9101", HITS["EXP-9101"], ballast_mb=64, peak_mb=10)
    code, report, _ = run(lab_dirs)
    # Noted, never a verdict: G17's gate is `experiments check`.
    assert code == 0
    assert any("EXP-9101" in n and "10 MB" in n for n in report["notes"])


# ---- the scheduler ----------------------------------------------------------------------------


def schedule(tasks: list[tuple[str, float | None]], jobs: int, budget: float | None) -> dict:
    """Runs `run_plan` with tasks that sleep, recording the most at once (count and memory)."""
    lock = threading.Lock()
    state = {"running": 0, "mem": 0.0, "max_running": 0, "max_mem": 0.0, "order": []}

    def runner(task: dict) -> str:
        peak = task["peak"] or 0.0
        with lock:
            state["running"] += 1
            state["mem"] += peak
            state["order"].append(task["name"])
            state["max_running"] = max(state["max_running"], state["running"])
            state["max_mem"] = max(state["max_mem"], state["mem"])
        time.sleep(0.05)
        with lock:
            state["running"] -= 1
            state["mem"] -= peak
        return task["name"]

    items = [{"name": n, "peak": p} for n, p in tasks]
    results = arena.run_plan(items, runner, jobs=jobs, budget_mb=budget, peak=lambda t: t["peak"])
    state["results"] = results
    return state


def test_run_plan_returns_results_in_plan_order() -> None:
    tasks = [(f"t{i}", 100.0) for i in range(6)]
    state = schedule(tasks, jobs=3, budget=None)
    assert state["results"] == [f"t{i}" for i in range(6)]
    assert state["max_running"] == 3


def test_run_plan_keeps_the_declared_peaks_within_the_budget() -> None:
    tasks = [("a", 600.0), ("b", 600.0), ("c", 300.0), ("d", 300.0)]
    state = schedule(tasks, jobs=4, budget=1000)
    assert state["max_mem"] <= 1000
    assert state["results"] == ["a", "b", "c", "d"]


def test_run_plan_runs_an_undeclared_or_oversized_peak_alone() -> None:
    tasks = [("a", 100.0), ("big", 5000.0), ("b", 100.0), ("unknown", None), ("c", 100.0)]
    state = schedule(tasks, jobs=4, budget=1000)
    assert state["results"] == ["a", "big", "b", "unknown", "c"]
    # "big" and "unknown" each ran with nothing beside them.
    assert state["max_running"] <= 2


def test_run_plan_without_a_budget_ignores_the_peaks() -> None:
    tasks = [("a", None), ("b", None), ("c", None)]
    state = schedule(tasks, jobs=3, budget=None)
    assert state["max_running"] == 3


def test_the_budget_counts_the_declared_peak_with_its_slack(lab_dirs: Path) -> None:
    exp = fake(lab_dirs / "experiments", "EXP-9101", HITS["EXP-9101"], peak_mb=500)
    live = arena.live_experiments("per-pr")[0]
    assert live.exp == exp
    assert live.peak_mem_mb == 500
    assert arena.budget_peak(live) == pytest.approx(500 * experiments.PEAK_SLACK)


# ---- the whole process tree -------------------------------------------------------------------

TREE_ANALYSIS = """\
import argparse, json, subprocess, sys, time
from pathlib import Path
p = argparse.ArgumentParser(); p.add_argument("--out", required=True)
p.add_argument("--pid-file"); p.add_argument("--hang", action="store_true")
a = p.parse_args()
# A child that holds {child_mb} MB for a second (as `cli` or Stockfish would), then exits.
code = "import os, sys, time; b = bytearray({child_mb} * 1024 * 1024); "
code += "open(sys.argv[1], 'w').write(str(os.getpid())) if len(sys.argv) > 1 else None; "
code += "time.sleep(30 if len(sys.argv) > 1 else 1.0)"
child = subprocess.Popen([sys.executable, "-c", code] + ([a.pid_file] if a.pid_file else []))
if a.hang:
    time.sleep(60)
child.wait()
Path(a.out, "results.json").write_text(json.dumps({{"ok": True}}))
"""


def tree_exp(root: Path, child_mb: int = 120) -> Path:
    exp = root / "EXP-9200"
    exp.mkdir(parents=True)
    (exp / "analysis.py").write_text(TREE_ANALYSIS.format(child_mb=child_mb), encoding="utf-8")
    return exp


def test_the_peak_counts_the_runs_children(tmp_path: Path) -> None:
    """`cli` and Stockfish run as children of the analysis; their memory is the run's too."""
    exp = tree_exp(tmp_path, child_mb=120)
    out = tmp_path / "out"
    out.mkdir()
    _, peak = experiments.run_measured(exp, out)
    assert peak is not None and peak >= 120


SEQUENTIAL_ANALYSIS = """import argparse, json, subprocess, sys
from pathlib import Path
p = argparse.ArgumentParser(); p.add_argument("--out", required=True)
a = p.parse_args()
# Three children one after another (as EXP-0009's threads call `cli` again and again).
code = "import time; b = bytearray(150 * 1024 * 1024); time.sleep(0.8)"
for _ in range(3):
    subprocess.run([sys.executable, "-c", code], check=True)
Path(a.out, "results.json").write_text(json.dumps({"ok": True}))
"""


def test_children_that_never_coexist_are_not_added_up(tmp_path: Path) -> None:
    """The peak is the most the tree held at once, not the sum of every process it ever ran:
    an 8 GB container ran EXP-0009, whose per-process sum came to 25 GB."""
    exp = tmp_path / "EXP-9201"
    exp.mkdir()
    (exp / "analysis.py").write_text(SEQUENTIAL_ANALYSIS, encoding="utf-8")
    out = tmp_path / "out"
    out.mkdir()
    _, peak = experiments.run_measured(exp, out)
    assert peak is not None and 150 <= peak < 300


def gone(pid: int) -> bool:
    """No such process, or a zombie (PID 1 in a container may never reap it)."""
    try:
        status = Path(f"/proc/{pid}/status").read_text(encoding="ascii")
    except OSError:
        return True
    return any(line.split()[1] == "Z" for line in status.splitlines() if line.startswith("State:"))


def test_a_timeout_kills_the_whole_process_tree(tmp_path: Path) -> None:
    exp = tree_exp(tmp_path, child_mb=1)
    out = tmp_path / "out"
    out.mkdir()
    pid_file = tmp_path / "child.pid"
    start = time.monotonic()
    with pytest.raises(subprocess.TimeoutExpired):
        experiments.run_measured(exp, out, ["--pid-file", str(pid_file), "--hang"], timeout=3)
    # Waiting for the child's stderr would hang for its 30 s if it were left alive.
    assert time.monotonic() - start < 15
    child = int(pid_file.read_text(encoding="ascii"))
    deadline = time.monotonic() + 5
    while not gone(child) and time.monotonic() < deadline:
        time.sleep(0.1)
    assert gone(child)


# ---- the time limit ---------------------------------------------------------------------------


def test_the_time_limit_scales_with_the_runs_sharing_the_machine(
    lab_dirs: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake(lab_dirs / "experiments", "EXP-9101", HITS["EXP-9101"], minutes=2)
    seen: list[float] = []
    real = experiments.run_measured

    def spy(exp, out, args=None, env=None, timeout=None):
        seen.append(timeout)
        return real(exp, out, args, env, timeout)

    monkeypatch.setattr(experiments, "run_measured", spy)
    monkeypatch.setenv("ARENA_SLOWDOWN", "1")
    run(lab_dirs, "--jobs", "1", name="one")
    run(lab_dirs, "--jobs", "3", name="three")
    assert seen[:2] == [2 * 60 * arena.RUN_CAP] * 2
    assert seen[2:] == [3 * 2 * 60 * arena.RUN_CAP] * 2


def test_a_run_slower_than_its_declared_minutes_is_noted(
    lab_dirs: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # 0.001 minutes is 0.06 s, which no Python start-up meets; the slowdown keeps it running.
    fake(lab_dirs / "experiments", "EXP-9101", HITS["EXP-9101"], minutes=0.001)
    monkeypatch.setenv("ARENA_SLOWDOWN", "200")
    code, report, _ = run(lab_dirs)
    assert code == 0
    assert any("EXP-9101" in n and "run_minutes" in n and "0.001" in n for n in report["notes"])
