"""Mutation tests of the maths checks (ADR 0121, G8): each math_check.py must be able to fail.

A check that is constant-true, or that recomputes a number with the same mistake as the text,
passes forever. So next to each `math_check.py` sits `math_check.mutants.json`:

    {"schema": "math-mutants-v1",
     "mutants": [{"id": "...", "why": "...", "find": "...", "replace": "...",
                  "must_fail": ["<check name>", ...]}]}

Each mutant breaks one formula or constant: `find` occurs exactly once in math_check.py and is
replaced by `replace`. The mutated source is written to a dot-file in the same folder (so
`HERE = Path(__file__).parent` still resolves; `.math_check.mutant-*.py` is git-ignored and
always deleted) and run as `rematch_lab.experiments.run_math_check` runs the original. The mutant
is killed when the script exits non-zero and prints `FAIL` for every check named in `must_fail`.
A check name is one printed `PASS  <name>` (or `ok   <name>`, algorithm/math_check.py) by the
unmutated script; a line `<name>: <detail>` names `<name>` too.

A mutant that survives, a `find` that matches 0 or more than 1 time, an unknown check name, a
mutant that times out, or a sidecar with fewer than MIN_MUTANTS mutants is a problem.

A run killed by a signal (a negative exit code: the kernel's OOM killer when parallel mutants
share a container's memory cap) is neither a kill nor a survival, since its output stops
wherever the signal fell: judging it would make the verdict depend on timing. Such a mutant is
run again, alone, after the parallel pool; if that run is killed by a signal too, it is a
problem of its own.

    python -m rematch_lab.mutants lab/experiments/EXP-0001 ../algorithm   # run them by hand
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path

LAB_ROOT = Path(__file__).resolve().parent.parent
SCHEMA = "math-mutants-v1"
SIDECAR = "math_check.mutants.json"
SCRIPT = "math_check.py"
MIN_MUTANTS = 3
#: The temporary mutated script: a dot-file next to math_check.py (see .gitignore).
TEMP_PREFIX = ".math_check.mutant-"
#: The same limit as an unmutated run (rematch_lab.experiments.MATH_CHECK_TIMEOUT).
TIMEOUT = 1800
#: A check line: `PASS  name[: detail]` or `FAIL  name[: detail]` (the experiments), `ok   name`
#: or `FAIL name: detail` (algorithm/math_check.py).
LINE = re.compile(r"^(PASS|ok|FAIL)\s+(\S.*?)\s*$")


@dataclass(frozen=True)
class Run:
    """One run of a script: its exit code (None when it ran past the timeout) and output."""

    returncode: int | None
    stdout: str
    stderr: str


def run_script(folder: Path, script: str, timeout: float = TIMEOUT) -> Run:
    """Runs `script` in `folder` as the math rule does: `-P`, the lab on PYTHONPATH, a fixed
    hash seed, the Agg backend."""
    env = {**os.environ, "PYTHONPATH": str(LAB_ROOT), "PYTHONHASHSEED": "0", "MPLBACKEND": "Agg"}
    try:
        done = subprocess.run(
            [sys.executable, "-P", script],
            cwd=folder,
            env=env,
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
    except subprocess.TimeoutExpired as e:
        return Run(None, _text(e.stdout), _text(e.stderr))
    return Run(done.returncode, done.stdout or "", done.stderr or "")


def _text(b: bytes | str | None) -> str:
    if b is None:
        return ""
    return b if isinstance(b, str) else b.decode("utf-8", "replace")


def check_lines(out: str) -> list[tuple[str, str]]:
    """Each check line of `out` as (PASS or FAIL, the rest of the line)."""
    found = []
    for line in out.splitlines():
        m = LINE.match(line)
        if m:
            found.append(("FAIL" if m.group(1) == "FAIL" else "PASS", m.group(2)))
    return found


def names(rest: str, name: str) -> bool:
    """The line's text `rest` is the check `name`, with or without a `: detail`."""
    return rest == name or rest.startswith(name + ":")


def statuses(out: str, name: str) -> set[str]:
    """PASS and/or FAIL: the statuses `out` prints for the check `name`."""
    return {status for status, rest in check_lines(out) if names(rest, name)}


def load(folder: Path) -> tuple[list[dict], list[str]]:
    """The sidecar's mutants and the problems with its form."""
    path = folder / SIDECAR
    if not path.is_file():
        return [], [f"no {SIDECAR} (at least {MIN_MUTANTS} mutants; ADR 0121, G8)"]
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        return [], [f"{SIDECAR} is not JSON: {e}"]
    if not isinstance(data, dict) or data.get("schema") != SCHEMA:
        return [], [f'{SIDECAR}: "schema" is not "{SCHEMA}"']
    mutants = data.get("mutants")
    if not isinstance(mutants, list):
        return [], [f'{SIDECAR}: "mutants" is not a list']
    problems = []
    if len(mutants) < MIN_MUTANTS:
        problems.append(f"{SIDECAR} has {len(mutants)} mutant(s); at least {MIN_MUTANTS}")
    seen: set[str] = set()
    good = []
    for i, m in enumerate(mutants):
        label = m.get("id") if isinstance(m, dict) and isinstance(m.get("id"), str) else f"#{i}"
        bad = _form_problems(m)
        if not bad and m["id"] in seen:
            bad = ["its id is used twice"]
        if bad:
            problems += [f"mutant {label}: {b}" for b in bad]
            continue
        seen.add(m["id"])
        good.append(m)
    return good, problems


def _form_problems(m: object) -> list[str]:
    if not isinstance(m, dict):
        return ["is not an object"]
    bad = []
    for key in ("id", "why", "find", "replace"):
        if not isinstance(m.get(key), str) or (key != "replace" and not m[key].strip()):
            bad.append(f'"{key}" is not a non-empty string')
    must = m.get("must_fail")
    if not isinstance(must, list) or not must or not all(isinstance(n, str) and n for n in must):
        bad.append('"must_fail" is not a non-empty list of check names')
    if not bad and m["find"] == m["replace"]:
        bad.append('"replace" equals "find"')
    return bad


def signalled(run: Run) -> bool:
    """The run was killed by a signal (POSIX: a negative exit code), so its output is cut short
    at an arbitrary point and says nothing about the mutant."""
    return run.returncode is not None and run.returncode < 0


def mutant_run(folder: Path, source: str, m: dict, timeout: float = TIMEOUT) -> Run:
    """Runs one mutant (its `find` already checked to occur once) from a temporary dot-file."""
    mutated = source.replace(m["find"], m["replace"], 1)
    fd, name = tempfile.mkstemp(prefix=TEMP_PREFIX, suffix=".py", dir=folder)
    path = Path(name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as f:
            f.write(mutated)
        return run_script(folder, path.name, timeout)
    finally:
        path.unlink(missing_ok=True)


def judge(m: dict, run: Run, timeout: float) -> list[str]:
    """The problems with one mutant's run; empty when the mutant is killed."""
    if run.returncode is None:
        return [f"mutant {m['id']} ran past {timeout} s"]
    if signalled(run):
        return [f"mutant {m['id']} was killed by signal {-run.returncode} (out of memory?), "
                "so its output proves nothing"]
    if run.returncode == 0:
        return [f"mutant {m['id']} survived: the script exits 0 ({m['why']})"]
    missed = [n for n in m["must_fail"] if "FAIL" not in statuses(run.stdout, n)]
    if missed:
        tail = " | ".join((run.stderr or "").strip().splitlines()[-2:])
        crash = f"; stderr: {tail}" if tail else ""
        return [f"mutant {m['id']} survived in {', '.join(missed)}: no FAIL line{crash}"]
    return []


def mutant_problems(
    folder: Path,
    baseline: str,
    *,
    timeout: float = TIMEOUT,
    workers: int | None = None,
) -> list[str]:
    """The problems with the mutants of `folder/math_check.py`; `baseline` is the unmutated
    script's stdout (it exited 0), which names the checks."""
    mutants, problems = load(folder)
    source = (folder / SCRIPT).read_text(encoding="utf-8")
    passed = {rest for status, rest in check_lines(baseline) if status == "PASS"}
    runnable = []
    for m in mutants:
        count = source.count(m["find"])
        bad = []
        if count != 1:
            bad.append(f'its "find" occurs {count} times in {SCRIPT}; exactly once')
        for n in m["must_fail"]:
            if not any(names(rest, n) for rest in passed):
                bad.append(f'"{n}" is no PASS line of the unmutated {SCRIPT}')
        if bad:
            problems += [f"mutant {m['id']}: {b}" for b in bad]
        else:
            runnable.append(m)
    if workers is None:
        workers = max(1, min(4, os.cpu_count() or 1))
    with ThreadPoolExecutor(max_workers=workers) as pool:
        runs = list(pool.map(lambda m: mutant_run(folder, source, m, timeout), runnable))
    for m, run in zip(runnable, runs, strict=True):
        if signalled(run):
            # Killed by a signal, most likely for memory its parallel siblings held: run it
            # again alone, so the verdict never depends on which run the kernel picked.
            run = mutant_run(folder, source, m, timeout)
        problems += judge(m, run, timeout)
    return problems


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m rematch_lab.mutants")
    parser.add_argument("folders", nargs="+", type=Path, help="folders holding a math_check.py")
    args = parser.parse_args(argv)
    total = 0
    for folder in args.folders:
        folder = folder.resolve()
        start = time.monotonic()
        base = run_script(folder, SCRIPT)
        took = time.monotonic() - start
        if base.returncode != 0:
            print(f"{folder.name}: the unmutated {SCRIPT} exits {base.returncode}", file=sys.stderr)
            total += 1
            continue
        start = time.monotonic()
        problems = mutant_problems(folder, base.stdout)
        mutated = time.monotonic() - start
        for p in problems:
            print(f"{folder.name}: [math] {p}", file=sys.stderr)
        n = len(load(folder)[0])
        print(f"{folder.name}: {n} mutant(s), {len(problems)} problem(s); "
              f"unmutated {took:.1f} s, mutants {mutated:.1f} s")
        total += len(problems)
    return 1 if total else 0


if __name__ == "__main__":
    raise SystemExit(main())
