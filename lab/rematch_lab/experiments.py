"""Experiments under lab/experiments/EXP-NNNN/ (ADR 0106, docs/experiments/TEMPLATE.md).

Each experiment's `analysis.py` is one entry point: `python analysis.py --out DIR` writes
`DIR/results.json` (with the `algorithm_id` it ran on) and any figures under `DIR/figures/`, and
nothing else. `check` enforces what CI needs:

1. Registered first: in git, `preregistration.md` and `analysis.py` were added in a commit
   strictly before the one that added `results.json` (with `--history`, which CI passes).
2. Frozen: once results exist, sections 0 to 10 of the pre-registration are the text they had in
   the commit that added the results, and `analysis.py` has the sha256 that section 10 states.
3. Checked inputs: every line of `inputs.sha256` (`<hex>  <path from the experiment folder>`)
   matches its file. An external input (`<hex>  external:<path in the data directory>`) is a
   large public file kept out of git in the data directory (`$REMATCH_DATA_DIR`, by default the
   checkout's git-ignored `data/`), such as a pinned snapshot of the Lichess puzzle database. When
   it is present it must match; when it is absent, as in CI, the check says so and does not rerun
   the experiment, since its answer cannot be reproduced without its data.
4. Deterministic: two runs give byte-identical `results.json`. Only an experiment whose
   `results.json` is committed is rerun; without one the check says "not rerun: no results
   committed", since running `analysis.py` would start the experiment itself. For one whose results
   ran on the current algorithm (`algorithm_id`), the rerun also equals the committed file. Once
   the algorithm moves on, a decided experiment stays live (ADR 0109): `rematch_lab.arena`
   re-runs it on its schedule against the champion, so this check does not rerun it twice more;
   its rules 1 to 3 and 5 are still checked here.
6. Live or retired (ADR 0109): a decided experiment's `summary.md` says `live: true` with a
   `rerun` of per-pr, weekly or release, its measured `run_cpu_hours`, `run_minutes` and `run_peak_mem_mb` (G17), and an
   `arena.py` with its comparison rule; or `live: false` with the reason in `retired`.
5. Worth running (ADR 0107): section 0 of the pre-registration is a value case with every field
   of the template, and once results exist, `results.json` records its compute budget against
   the actual (`compute`), with no unit past the registered cap (150% unless section 0 says
   more). EXP-0001 and EXP-0002 were registered before the gate and are exempt.
6. Closed unrun (the kill rule, ADR 0107): an experiment with a `decision.md` and no
   `results.json` was closed before it ran. Its value case and inputs are still checked; it is
   never run.
7. The maths (ADR 0118, the `[math]` problems): `math.md` has the six headings of
   docs/experiments/MATH-TEMPLATE.md (`MATH_SECTIONS`), with sections 1 to 4 filled once the
   experiment is frozen (its `exp-nnnn-freeze` tag), running or has results, and all six once it
   has a `decision.md`; and `math_check.py`, run in the experiment folder, exits 0.
   It must also be able to fail (ADR 0121, G8): `math_check.mutants.json` next to it holds at
   least three mutants, each breaking one formula, and every one must be killed
   (`rematch_lab.mutants`). They run for every experiment, or with `--mutants-base REF` only for
   those with a file changed since the merge base with REF (all of them when the runner
   changed). With no ids, `check` also runs algorithm/math_check.py and its mutants.
   `REMATCH_MATH_RULE=fail` (the default since every experiment was backfilled, 2026-11-28) makes them problems; `REMATCH_MATH_RULE=warn` prints them as
   warnings, for local drafting only.
8. The rules G9 to G11 of ADR 0121 (`rematch_lab.gates`). G9: the decision rule is defined
   once, in `analysis.py`, and a power simulation calls it (a copy in `analysis.py`,
   `power.py`, `arena.py` or `dev/*.py` is a `[sim]` problem); with a `rule_equivalence.py`,
   the simulation's decisions on its registered seeds equal the rule's. G10: at each
   `exp-nnnn-freeze` tag, sections 0 to 10 pass `scripts/claims/check.mjs --prereg` (run with no
   ids, `[freeze]`). G11: a `## Next` item that names a new experiment cites its feasibility as
   `math.md#Result N` (`[math]`, under REMATCH_MATH_RULE). Items in `lab/gates-baseline.json`
   predate the rules and print as warnings.

    python -m rematch_lab.experiments check [--history] [--mutants-base REF] [EXP-0001 ...]
    python -m rematch_lab.experiments hash EXP-0001    # print analysis.py's sha256
"""

from __future__ import annotations

import argparse
import collections
import hashlib
import json
import os
import re
import signal
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path
from typing import Any

from . import gates
from . import mutants as mutation

LAB_ROOT = Path(__file__).resolve().parent.parent
EXPERIMENTS = LAB_ROOT / "experiments"
#: algorithm/MATH.md's math_check.py, in the checkout (ADR 0118); absent in the lab image alone.
ALGORITHM = LAB_ROOT.parent / "algorithm"
EXP_ID = re.compile(r"^EXP-\d{4}$")
SECTION = re.compile(r"^## (\d+)\.", re.MULTILINE)
HASH_LINE = re.compile(r"^- Analysis code sha256:\s*`([0-9a-f]{64})`\s*$", re.MULTILINE)
# The value case of section 0 (ADR 0107), field by field, in the template's order.
VALUE_FIELDS = (
    "- Decision it informs:",
    "- If the result is ",
    "- Expected cost:",
    "- Value score:",
    "- Cheaper alternative?",
    "- Compute budget:",
)
VALUE_SCORE = re.compile(r"impact ([1-3]) × uncertainty ([1-3]) ÷ cost ([1-3]) = ([0-9]+(?:\.[0-9]+)?)")
BUDGET_CAP = re.compile(r"^- Compute budget:.*\bcap (\d+)%", re.MULTILINE)
DEFAULT_CAP = 1.5
# How often a live experiment is re-run against the champion (ADR 0109), cheapest first.
RERUNS = ("per-pr", "weekly", "release")
FRONT_MATTER = re.compile(r"^---\n(.*?)\n---\n", re.DOTALL)
# Registered before the value gate existed.
VALUE_GATE_EXEMPT = frozenset({"EXP-0001", "EXP-0002"})


def canonical(data: Any) -> str:
    """The results format: sorted keys, two-space indent, a final newline, NaN refused."""
    return json.dumps(data, sort_keys=True, indent=2, ensure_ascii=False, allow_nan=False) + "\n"


def write_results(out_dir: str | Path, data: Any) -> Path:
    """Writes `results.json` in the canonical format; experiments call this."""
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    path = out / "results.json"
    path.write_text(canonical(data), encoding="utf-8")
    return path


class BudgetExceeded(RuntimeError):
    """A run spent more than its registered cap of a unit; it is a failed result."""


class Budget:
    """The compute budget of section 0, in units the run counts deterministically.

    budget = Budget({"games": 3840, "profile_calls": 50000})  # cap 150% unless registered
    budget.spend("games", 120)  # raises BudgetExceeded past the cap
    write_results(out, {..., "compute": budget.record()})
    """

    def __init__(self, budget: dict[str, float], cap: float = DEFAULT_CAP) -> None:
        if not budget or any(v <= 0 for v in budget.values()) or cap < 1:
            raise ValueError("a budget needs positive units and a cap of at least 1")
        self.budget = dict(budget)
        self.cap = cap
        self.actual = {unit: 0 for unit in budget}

    def spend(self, unit: str, amount: float = 1) -> None:
        if unit not in self.budget:
            raise KeyError(f"{unit} is not a budgeted unit")
        self.actual[unit] += amount
        if self.actual[unit] > self.cap * self.budget[unit]:
            raise BudgetExceeded(
                f"{unit}: spent {self.actual[unit]:g} of a budget of {self.budget[unit]:g} "
                f"(cap {self.cap:.0%}); the run stops here"
            )

    def record(self) -> dict[str, Any]:
        return {"budget": self.budget, "actual": self.actual, "cap": self.cap}


def seed(exp_id: str, name: str) -> int:
    """A stable 32-bit seed for one named random step (every name is listed in section 7)."""
    digest = hashlib.sha256(f"{exp_id}/{name}".encode()).digest()
    return int.from_bytes(digest[:4], "big")


EXTERNAL = "external:"


def data_dir() -> Path:
    """Where external inputs live: `$REMATCH_DATA_DIR`, or the checkout's git-ignored `data/`."""
    return Path(os.environ.get("REMATCH_DATA_DIR") or LAB_ROOT.parent / "data")


def external_input(rel: str) -> Path:
    """The path of an external input, `rel` inside the data directory; experiments call this."""
    return data_dir() / rel


def experiments(only: list[str] | None = None) -> list[Path]:
    if not EXPERIMENTS.is_dir():
        return []
    dirs = sorted(p for p in EXPERIMENTS.iterdir() if p.is_dir() and EXP_ID.match(p.name))
    if only:
        missing = set(only) - {d.name for d in dirs}
        if missing:
            raise SystemExit(f"no such experiment: {', '.join(sorted(missing))}")
        dirs = [d for d in dirs if d.name in only]
    return dirs


def analysis_hash(exp: Path) -> str:
    return hashlib.sha256((exp / "analysis.py").read_bytes()).hexdigest()


def sections(text: str) -> dict[int, str]:
    """The numbered `## N.` sections of a pre-registration, by number."""
    marks = list(SECTION.finditer(text))
    return {
        int(m.group(1)): text[m.start() : marks[i + 1].start() if i + 1 < len(marks) else None]
        for i, m in enumerate(marks)
    }


def frozen_part(text: str) -> str:
    """Sections 0 to 10: what may not change once results exist."""
    s = sections(text)
    return "".join(s.get(n, "") for n in range(0, 11))


def stated_hash(text: str) -> str | None:
    """The analysis sha256 of section 10 (a hash anywhere else does not count)."""
    m = HASH_LINE.search(sections(text).get(10, ""))
    return m.group(1) if m else None


def registered_cap(text: str) -> float:
    """The budget cap of section 0 as a factor: 1.5 unless a higher one is registered."""
    m = BUDGET_CAP.search(sections(text).get(0, ""))
    return max(DEFAULT_CAP, int(m.group(1)) / 100) if m else DEFAULT_CAP


def value_case_problems(exp: Path, text: str) -> list[str]:
    """Section 0 has every field, in order, and its value score's arithmetic holds."""
    if exp.name in VALUE_GATE_EXEMPT:
        return []
    value = sections(text).get(0)
    if value is None:
        return [f"{exp.name}: no section 0 (the value case) in the pre-registration"]
    problems = []
    at = 0
    for field in VALUE_FIELDS:
        found = value.find(f"\n{field}", at)
        if found < 0:
            name = field[2:].strip()
            problems.append(f'{exp.name}: the value case has no "{name}" (or it is out of order)')
        else:
            at = found + 1
    score = VALUE_SCORE.search(value)
    if score is None:
        problems.append(f"{exp.name}: the value score is not impact × uncertainty ÷ cost = S")
    else:
        impact, uncertainty, cost = (int(score.group(i)) for i in (1, 2, 3))
        if abs(float(score.group(4)) - impact * uncertainty / cost) > 0.05:
            problems.append(f"{exp.name}: the value score is {impact * uncertainty / cost:g}")
    return problems


def compute_problems(exp: Path, text: str, results: dict[str, Any]) -> list[str]:
    """results.json records the budget against the actual, with no unit past the cap."""
    if exp.name in VALUE_GATE_EXEMPT:
        return []
    compute = results.get("compute")
    if not isinstance(compute, dict) or not {"budget", "actual"} <= compute.keys():
        return [f"{exp.name}: results.json has no compute budget and actual (`compute`)"]
    cap = registered_cap(text)
    problems = []
    for unit, spent in compute["actual"].items():
        if unit not in compute["budget"]:
            problems.append(f"{exp.name}: compute unit {unit} has no budget")
        elif spent > cap * compute["budget"][unit]:
            problems.append(f"{exp.name}: {unit} spent {spent:g}, past the cap of {cap:.0%}")
    return problems


def front_matter(text: str) -> dict[str, str]:
    """The flat `key: value` front matter of a summary.md (quotes stripped)."""
    m = FRONT_MATTER.match(text.replace("\r\n", "\n"))
    if not m:
        return {}
    meta = {}
    for line in m.group(1).splitlines():
        key, sep, value = line.partition(":")
        if sep and re.fullmatch(r"[a-z_]+", key.strip()):
            v = value.strip()
            if len(v) >= 2 and v[0] == v[-1] and v[0] in "\"'":
                v = v[1:-1]
            meta[key.strip()] = v
    return meta


def summary_meta(exp: Path) -> dict[str, str]:
    path = exp / "summary.md"
    return front_matter(path.read_text(encoding="utf-8")) if path.is_file() else {}


def _positive(value: str | None) -> bool:
    try:
        return value is not None and float(value) > 0
    except ValueError:
        return False


def metadata_problems(exp: Path) -> list[str]:
    """Rule 6: a decided experiment is live with a schedule and a rule, or retired with a reason."""
    meta = summary_meta(exp)
    if meta.get("status") != "decided":
        return []
    live = meta.get("live")
    if live == "false":
        if not meta.get("retired"):
            return [f"{exp.name}: live: false needs the reason in `retired`"]
        return []
    if live != "true":
        return [f"{exp.name}: a decided experiment says `live: true` or `live: false` in summary.md"]
    problems = []
    if meta.get("rerun") not in RERUNS:
        problems.append(f"{exp.name}: `rerun` is one of {', '.join(RERUNS)}")
    for key in ("run_cpu_hours", "run_minutes"):
        if not _positive(meta.get(key)):
            problems.append(f"{exp.name}: `{key}` is the measured cost of one run, above 0")
    if not (exp / "arena.py").is_file():
        problems.append(f"{exp.name}: a live experiment has an arena.py with its comparison rule")
    return problems


def current_algorithm_id() -> str:
    from .bridge import call_raw

    out = call_raw(["lab", "profile"], '{"schema_version": "lab-v1", "players": []}')
    return json.loads(out)["algorithm_id"]


# The peak memory a run may use above what its summary declares (ADR 0121, G17).
PEAK_SLACK = 1.10
# The lines of a run's stderr kept for its failure message.
STDERR_TAIL = 20


def run_once(exp: Path, out: Path) -> bytes:
    return run_measured(exp, out)[0]


# How often a run's process tree is sampled for its memory, in seconds.
TREE_SAMPLE_SECONDS = 0.2


def _vm_hwm_kib(pid: int) -> int | None:
    """A process's VmHWM (the high-water mark of its resident memory) in KiB, or None."""
    try:
        with open(f"/proc/{pid}/status", encoding="ascii", errors="replace") as f:
            for line in f:
                if line.startswith("VmHWM:"):
                    return int(line.split()[1])
    except (OSError, ValueError):
        return None
    return None


def _session_pids(sid: int) -> list[int]:
    """The processes of session `sid`: a run started in its own session, with every descendant
    that did not start one of its own (Linux /proc; empty elsewhere)."""
    pids = []
    try:
        names = os.listdir("/proc")
    except OSError:
        return []
    for name in names:
        if not name.isdigit():
            continue
        try:
            with open(f"/proc/{name}/stat", encoding="ascii", errors="replace") as f:
                stat = f.read()
        except OSError:
            continue
        # The fields after the command name, which is in parentheses and may hold spaces.
        fields = stat[stat.rfind(")") + 2 :].split()
        if len(fields) > 3 and fields[3] == str(sid):
            pids.append(int(name))
    return pids


class TreePeak:
    """The peak memory of a run's whole process tree: at each sample, the sum of the VmHWM of
    every process alive in the run's session, and the largest such sum. It counts `cli` and
    Stockfish, which the analysis's own VmHWM does not, and never adds up processes that did
    not coexist (EXP-0009 runs `cli` thousands of times). Each process's high-water mark may
    predate the sample, so the sum is an upper bound on what those processes held at once,
    which a budget wants; a child that lives less than a sample interval can be missed."""

    def __init__(self, sid: int) -> None:
        self.sid = sid
        self.max_total = 0
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, daemon=True)

    def sample(self) -> None:
        total = 0
        for pid in _session_pids(self.sid):
            total += _vm_hwm_kib(pid) or 0
        self.max_total = max(self.max_total, total)

    def _run(self) -> None:
        while not self._stop.is_set():
            self.sample()
            self._stop.wait(TREE_SAMPLE_SECONDS)

    def start(self) -> None:
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        self._thread.join()

    def total_kib(self, root_final: int | None) -> int | None:
        """The largest sum, or the analysis's own at-exit VmHWM (sitecustomize) when that is
        higher; None when neither was recorded."""
        best = max(self.max_total, root_final or 0)
        return best or None


def _kill_tree(proc: subprocess.Popen[str]) -> None:
    """SIGKILL the run's whole process group (it was started in its own session)."""
    try:
        os.killpg(proc.pid, signal.SIGKILL)
    except (ProcessLookupError, PermissionError, AttributeError):
        proc.kill()


def run_measured(
    exp: Path,
    out: Path,
    args: list[str] | None = None,
    env: dict[str, str] | None = None,
    timeout: float | None = None,
) -> tuple[bytes, float | None]:
    """One run of analysis.py in its own process and session: its results.json and the run's
    peak memory in MB, or None when it was not recorded. The peak is the whole process tree's
    (TreePeak: the analysis and its `cli` and Stockfish children), with the analysis's own VmHWM
    at exit (the lab's `sitecustomize.py`) as its floor; a child's `ru_maxrss` would carry this
    process's high-water mark. `args` go after `--out` and `env` over the environment. A failed
    run raises CalledProcessError (a negative returncode is the signal that killed it), and a
    run past `timeout` seconds has its whole process group killed and raises TimeoutExpired."""
    with tempfile.TemporaryDirectory() as tmp:
        peak_file = Path(tmp) / "peak_kib"
        full_env = {
            **os.environ,
            **(env or {}),
            "PYTHONPATH": str(LAB_ROOT),
            "PYTHONHASHSEED": "0",
            "MPLBACKEND": "Agg",
            "REMATCH_PEAK_FILE": str(peak_file),
        }
        cmd = [sys.executable, "-P", str(exp / "analysis.py"), "--out", str(out), *(args or [])]
        # stderr is passed through as it comes and its last lines kept, so a failure can say why.
        tail: collections.deque[str] = collections.deque(maxlen=STDERR_TAIL)
        with subprocess.Popen(
            cmd,
            cwd=exp,
            env=full_env,
            stderr=subprocess.PIPE,
            text=True,
            errors="replace",
            start_new_session=True,
        ) as proc:
            tree = TreePeak(proc.pid)
            tree.start()

            def pump() -> None:
                assert proc.stderr is not None
                for line in proc.stderr:
                    sys.stderr.write(line)
                    tail.append(line)

            reader = threading.Thread(target=pump, daemon=True)
            reader.start()
            try:
                proc.wait(timeout=timeout)
            except subprocess.TimeoutExpired:
                _kill_tree(proc)
                proc.wait()
                tree.stop()
                reader.join()
                raise
            # The analysis is done; whatever it left behind in its group goes with it.
            _kill_tree(proc)
            tree.stop()
            reader.join()
        if proc.returncode:
            raise subprocess.CalledProcessError(proc.returncode, cmd, stderr="".join(tail))
        # The file is the last Python process's to exit; with Python children that may not be
        # the analysis, so it only ever raises the root's figure (an upper bound either way).
        root = int(peak_file.read_text(encoding="ascii")) if peak_file.is_file() else None
        total = tree.total_kib(root)
        peak = total / 1024 if total is not None else None
    return (out / "results.json").read_bytes(), peak


def peak_memory_problems(exp: Path, measured_mb: float | None = None) -> list[str]:
    """G17 (ADR 0121): a live experiment declares its peak memory (`run_peak_mem_mb`), and a
    rerun that measures more than PEAK_SLACK times it fails. Baselined experiments warn."""
    meta = summary_meta(exp)
    if meta.get("status") != "decided" or meta.get("live") != "true":
        return []
    declared = meta.get("run_peak_mem_mb")
    if not _positive(declared):
        entry = gates.baselined(gates.load_baseline().get("peak_memory", []), experiment=exp.name)
        msg = f"{exp.name}: `run_peak_mem_mb` is the measured peak memory of one run, above 0"
        if entry:
            warn([f"{msg} (baselined: {entry['reason']})"])
            return []
        return [msg]
    if measured_mb is not None and measured_mb > float(declared) * PEAK_SLACK:
        return [
            f"{exp.name}: a run peaked at {measured_mb:.0f} MB, past the {float(declared):g} MB "
            f"its summary declares (more than {PEAK_SLACK:g} times); measure it and update "
            "run_peak_mem_mb"
        ]
    return []


def git(exp: Path, *args: str) -> str:
    return subprocess.run(
        ["git", "-C", str(exp), *args], capture_output=True, text=True, check=True
    ).stdout.strip()


def first_added(exp: Path, name: str) -> str | None:
    """The commit that first added `exp/name`, or None if git never saw it."""
    log = git(exp, "log", "--diff-filter=A", "--format=%H", "--", name)
    return log.splitlines()[-1] if log else None


def frozen_before_results(exp: Path) -> bool:
    """The freeze tag (`exp-NNNN-freeze`) is on a commit holding the pre-registration and the
    analysis but no results.json. A squash merge puts the registration and the results in one
    commit on main (EXP-0029, #149); the tag keeps the proof that one came before the other."""
    tag = f"{exp.name.lower()}-freeze"
    found = subprocess.run(
        ["git", "-C", str(exp), "rev-parse", "--verify", "-q", f"{tag}^{{commit}}"],
        capture_output=True,
        text=True,
        check=False,
    )
    if found.returncode != 0:
        return False
    # ls-tree paths are relative to the folder git runs in, which is the experiment's.
    listed = git(exp, "ls-tree", "-r", "--name-only", found.stdout.strip(), "--", ".")
    names = {line.rsplit("/", 1)[-1] for line in listed.splitlines()}
    return {"preregistration.md", "analysis.py"} <= names and "results.json" not in names


def history_problems(exp: Path) -> list[str]:
    """Rule 1 and the frozen sections, from git."""
    added = first_added(exp, "results.json")
    if added is None:
        return [f"{exp.name}: results.json is not committed"]
    problems = []
    tagged = frozen_before_results(exp)
    for name in ("preregistration.md", "analysis.py"):
        if tagged:
            continue
        reg = first_added(exp, name)
        if reg is None or reg == added:
            problems.append(f"{exp.name}: {name} was not committed before results.json")
            continue
        ancestor = subprocess.run(
            ["git", "-C", str(exp), "merge-base", "--is-ancestor", reg, added], check=False
        )
        if ancestor.returncode != 0:
            problems.append(f"{exp.name}: {name} was not committed before results.json")
    rel = git(exp, "rev-parse", "--show-prefix")
    then = git(exp, "show", f"{added}:{rel}preregistration.md")
    now = (exp / "preregistration.md").read_text(encoding="utf-8")
    if frozen_part(then) != frozen_part(now):
        problems.append(
            f"{exp.name}: sections 0 to 10 of the pre-registration changed after the results "
            "were committed; write a deviation in section 11 or register a new experiment"
        )
    return problems


def input_lines(exp: Path) -> list[tuple[str, str]]:
    """`(sha256, path)` for each line of `inputs.sha256`; an external path keeps its prefix."""
    manifest = exp / "inputs.sha256"
    if not manifest.exists():
        return []
    out = []
    for line in manifest.read_text(encoding="utf-8").splitlines():
        if not line.strip() or line.startswith("#"):
            continue
        want, _, rel = line.partition("  ")
        out.append((want.strip(), rel.strip()))
    return out


def sha256_of(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def missing_external(exp: Path) -> list[str]:
    """The external inputs of `exp` that are not on this machine."""
    return [
        rel
        for _, rel in input_lines(exp)
        if rel.startswith(EXTERNAL) and not external_input(rel[len(EXTERNAL) :]).is_file()
    ]


def input_problems(exp: Path) -> list[str]:
    problems = []
    for want, rel in input_lines(exp):
        if rel.startswith(EXTERNAL):
            path = external_input(rel[len(EXTERNAL) :])
            if not path.is_file():
                continue  # reported by check(), which then skips the rerun
        else:
            path = (exp / rel).resolve()
        if not path.is_file():
            problems.append(f"{exp.name}: input {rel} is missing")
        elif sha256_of(path) != want:
            problems.append(f"{exp.name}: input {rel} does not match its sha256")
    return problems


def in_git(exp: Path) -> bool:
    inside = subprocess.run(
        ["git", "-C", str(exp), "rev-parse", "--is-inside-work-tree"],
        capture_output=True,
        text=True,
        check=False,
    )
    return inside.returncode == 0 and inside.stdout.strip() == "true"


def results_committed(exp: Path) -> bool:
    """`results.json` is here and, in a git checkout, tracked: a run's fresh output is not."""
    if not (exp / "results.json").is_file():
        return False
    if not in_git(exp):
        return True
    tracked = subprocess.run(
        ["git", "-C", str(exp), "ls-files", "--error-unmatch", "results.json"],
        capture_output=True,
        check=False,
    )
    return tracked.returncode == 0


# ---- the maths (ADR 0118, docs/experiments/MATH-TEMPLATE.md) --------------------------------

#: The headings of math.md, exactly as docs/experiments/MATH-TEMPLATE.md has them.
MATH_SECTIONS = (
    "## 1. Notation",
    "## 2. Model",
    "## 3. Estimators",
    "## 4. Derivations and proofs",
    "## 5. Numbers",
    "## 6. Assumptions that can fail",
)
#: Due once the experiment is frozen (its `exp-nnnn-freeze` tag) or has results.
MATH_BEFORE_RUN = (1, 2, 3, 4)
#: Due with the decision.
MATH_ALL = (1, 2, 3, 4, 5, 6)
MATH_RULES = ("warn", "fail")
MATH_CHECK_TIMEOUT = 1800
COMMENT = re.compile(r"<!--.*?-->", re.DOTALL)


def math_rule() -> str:
    """`REMATCH_MATH_RULE`: fail (the default) or warn (local drafting only)."""
    rule = os.environ.get("REMATCH_MATH_RULE", "fail").strip() or "fail"
    if rule not in MATH_RULES:
        raise SystemExit(f"REMATCH_MATH_RULE is {rule!r}; it is one of {', '.join(MATH_RULES)}")
    return rule


def freeze_tag(exp: Path) -> str:
    return f"{exp.name.lower()}-freeze"


def frozen(exp: Path) -> bool:
    """The experiment's freeze tag exists in its git repository."""
    if not in_git(exp):
        return False
    tags = subprocess.run(
        ["git", "-C", str(exp), "tag", "-l", freeze_tag(exp)],
        capture_output=True,
        text=True,
        check=False,
    )
    return tags.stdout.strip() == freeze_tag(exp)


def math_due(exp: Path) -> tuple[int, ...]:
    """The math.md sections due now: all six with a decision, 1 to 4 once frozen or run."""
    if (exp / "decision.md").is_file():
        return MATH_ALL
    running = summary_meta(exp).get("status") in ("running", "decided")
    if running or (exp / "results.json").is_file() or frozen(exp):
        return MATH_BEFORE_RUN
    return ()


def math_sections(text: str) -> dict[int, str]:
    """The body of each heading of MATH_SECTIONS found in `text`, comments removed."""
    lines = text.replace("\r\n", "\n").split("\n")
    marks = [
        (i, MATH_SECTIONS.index(line.rstrip()) + 1)
        for i, line in enumerate(lines)
        if line.rstrip() in MATH_SECTIONS
    ]
    out = {}
    for k, (start, n) in enumerate(marks):
        end = marks[k + 1][0] if k + 1 < len(marks) else len(lines)
        out[n] = COMMENT.sub("", "\n".join(lines[start + 1 : end])).strip()
    return out


def run_math_check(exp: Path) -> str | None:
    """Runs math_check.py in the experiment folder; the failure, or None when it exits 0."""
    return math_check_run(exp)[0]


def math_check_run(folder: Path) -> tuple[str | None, str]:
    """Runs math_check.py in `folder`: the failure (None when it exits 0) and its stdout."""
    done = mutation.run_script(folder, mutation.SCRIPT, MATH_CHECK_TIMEOUT)
    if done.returncode is None:
        return f"math_check.py ran past {MATH_CHECK_TIMEOUT} s", done.stdout
    if done.returncode == 0:
        return None, done.stdout
    tail = " | ".join((done.stderr or done.stdout).strip().splitlines()[-5:])
    return f"math_check.py exited {done.returncode}: {tail}", done.stdout


def math_check_problems(folder: Path, label: str, *, mutants: bool = True) -> list[str]:
    """math_check.py in `folder` exits 0 and, with `mutants`, every mutant in its
    math_check.mutants.json is killed (ADR 0121, G8)."""
    failure, out = math_check_run(folder)
    if failure:
        return [f"{label}: [math] {failure}"]
    if not mutants:
        return []
    start = time.monotonic()
    found = mutation.mutant_problems(folder, out, timeout=MATH_CHECK_TIMEOUT)
    print(f"{label}: mutants run in {time.monotonic() - start:.1f} s, {len(found)} problem(s)")
    return [f"{label}: [math] {p}" for p in found]


def math_problems(exp: Path, *, mutants: bool = True) -> list[str]:
    """The `math` problems: math.md has the six headings with the due ones filled,
    math_check.py exits 0, and (with `mutants`) its mutants are killed. A math_check.py is run
    whenever there is one."""
    due = math_due(exp)
    problems = []
    md = exp / "math.md"
    if due and not md.is_file():
        problems.append(f"{exp.name}: [math] no math.md (docs/experiments/MATH-TEMPLATE.md)")
    elif md.is_file() and due:
        found = math_sections(md.read_text(encoding="utf-8"))
        for n, heading in enumerate(MATH_SECTIONS, start=1):
            if n not in found:
                problems.append(f'{exp.name}: [math] math.md has no "{heading}"')
            elif n in due and not found[n]:
                problems.append(f'{exp.name}: [math] "{heading}" of math.md is empty')
    check_file = exp / "math_check.py"
    if not check_file.is_file():
        if due:
            problems.append(f"{exp.name}: [math] no math_check.py")
        return problems
    return problems + math_check_problems(exp, exp.name, mutants=mutants)


def algorithm_math_problems(*, mutants: bool = True) -> list[str]:
    """algorithm/math_check.py (algorithm/MATH.md, ADR 0118) exits 0 and its mutants are
    killed; nothing when the checkout is not here (the lab image alone)."""
    if not (ALGORITHM / mutation.SCRIPT).is_file():
        return []
    return math_check_problems(ALGORITHM, "algorithm", mutants=mutants)


def _git(*args: str) -> str | None:
    done = subprocess.run(
        ["git", "-C", str(LAB_ROOT), *args], capture_output=True, text=True, check=False
    )
    return done.stdout if done.returncode == 0 else None


def changed_paths(base: str) -> set[str] | None:
    """The paths, from the repository root, changed since the merge base of `base` and HEAD:
    committed, in the working tree or untracked. None when git cannot say."""
    merge_base = _git("merge-base", base, "HEAD")
    if merge_base is None:
        return None
    diff = _git("diff", "--name-only", merge_base.strip())
    untracked = _git("ls-files", "--others", "--exclude-standard", "--full-name", ":/")
    if diff is None or untracked is None:
        return None
    return {line.strip() for line in (diff + untracked).splitlines() if line.strip()}


def repo_path(path: Path) -> str:
    """`path` from the repository root, as git prints it."""
    top = (_git("rev-parse", "--show-toplevel") or "").strip()
    try:
        return path.resolve().relative_to(Path(top).resolve()).as_posix()
    except ValueError:
        return path.resolve().as_posix()


def mutants_due(folder: Path, changed: set[str] | None) -> bool:
    """Whether `folder`'s mutants run: always without a base (`changed` is None), else when a
    file under the folder, or the runner itself, changed."""
    if changed is None:
        return True
    prefix = repo_path(folder) + "/"
    runner = repo_path(Path(mutation.__file__))
    return runner in changed or any(p.startswith(prefix) for p in changed)


def check(
    exp: Path, *, history: bool = False, algorithm_id: str | None = None, mutants: bool = True
) -> list[str]:
    """The problems with one experiment; empty means it passes. `mutants` runs the mutants of
    its math_check.py (ADR 0121, G8)."""
    problems = []
    for required in ("preregistration.md", "analysis.py"):
        if not (exp / required).is_file():
            problems.append(f"{exp.name}: no {required}")
    if problems:
        return problems
    text = (exp / "preregistration.md").read_text(encoding="utf-8")
    problems += value_case_problems(exp, text)
    problems += metadata_problems(exp)
    problems += peak_memory_problems(exp)
    problems += apply_math_rule(math_problems(exp, mutants=mutants))
    problems += gate_problems(exp)
    problems += input_problems(exp)
    committed = exp / "results.json"
    if not committed.exists() and (exp / "decision.md").is_file():
        print(f"{exp.name}: closed unrun (decision.md, no results.json)")
        return problems
    moved_on = False
    if committed.exists():
        stated = stated_hash(text)
        actual = analysis_hash(exp)
        if not stated:
            problems.append(f"{exp.name}: section 10 states no analysis code sha256")
        elif stated != actual:
            problems.append(
                f"{exp.name}: analysis.py changed after its results were committed "
                f"(pre-registered {stated[:12]}, now {actual[:12]}); a change is a new experiment"
            )
        if history:
            problems += history_problems(exp)
        results = json.loads(committed.read_text(encoding="utf-8"))
        problems += compute_problems(exp, text, results)
        ran_on = results.get("algorithm_id")
        if not ran_on:
            problems.append(f"{exp.name}: results.json does not say which algorithm_id it ran on")
        elif algorithm_id is not None and ran_on != algorithm_id:
            moved_on = True
            meta = summary_meta(exp)
            if meta.get("live") == "true":
                print(
                    f"{exp.name}: ran on {ran_on}, the cli is {algorithm_id}; live, re-run against "
                    f"the champion by the arena ({meta.get('rerun')})"
                )
            else:
                print(f"{exp.name}: ran on {ran_on}, the cli is {algorithm_id}; not live")
    if moved_on:
        return problems
    if not results_committed(exp):
        # Running it here would start the experiment itself, before its results are due.
        print(f"{exp.name}: not rerun: no results committed")
        return problems
    absent = missing_external(exp)
    if absent:
        print(f"{exp.name}: not rerun, its external input is not here ({', '.join(absent)})")
        return problems
    with tempfile.TemporaryDirectory() as a, tempfile.TemporaryDirectory() as b:
        first, peak_a = run_measured(exp, Path(a))
        second, peak_b = run_measured(exp, Path(b))
    peaks = [p for p in (peak_a, peak_b) if p is not None]
    if peaks:
        peak = max(peaks)
        print(f"{exp.name}: peak memory {peak:.0f} MB")
        if _positive(summary_meta(exp).get("run_peak_mem_mb")):
            problems += peak_memory_problems(exp, peak)
    else:
        print(f"{exp.name}: peak memory not recorded (the run exited without its atexit hook)")
    if first != second:
        problems.append(f"{exp.name}: two runs gave different results.json")
    if committed.read_bytes() != first:
        problems.append(f"{exp.name}: the rerun differs from the committed results.json")
    return problems


def warn(warnings: list[str]) -> None:
    for w in warnings:
        print(f"warning: {w}")


def gate_problems(exp: Path) -> list[str]:
    """G9 (one decision rule, and the simulation decides as it does) and G11 (a new experiment
    in `## Next` cites its feasibility in math.md), ADR 0121; baselined items warn."""
    baseline = gates.load_baseline()
    problems, warnings = gates.rule_copy_problems(exp, baseline)
    problems += gates.equivalence_problems(exp)
    feasibility, later = gates.feasibility_problems(exp, baseline)
    warn(warnings + later)
    return problems + apply_math_rule(feasibility)


def freeze_problems(only: list[str] | None = None) -> list[str]:
    """G10 (ADR 0121): at each freeze tag, sections 0 to 10 pass the claims gate."""
    problems, warnings = gates.freeze_claims_problems(only=only)
    warn(warnings)
    return problems


def apply_math_rule(maths: list[str]) -> list[str]:
    """The `[math]` problems under REMATCH_MATH_RULE: returned (fail) or printed (warn)."""
    if math_rule() == "fail":
        return maths
    for p in maths:
        print(f"warning: {p} (REMATCH_MATH_RULE=warn; ADR 0118)")
    return []


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m rematch_lab.experiments")
    sub = parser.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("check", help="the registration, freeze, input and determinism rules")
    c.add_argument("--history", action="store_true", help="check the order of commits in git")
    c.add_argument(
        "--mutants-base",
        metavar="REF",
        help="run the maths mutants only where a file changed since the merge base with REF",
    )
    c.add_argument("ids", nargs="*")
    h = sub.add_parser("hash", help="print the sha256 of an experiment's analysis.py")
    h.add_argument("id")
    args = parser.parse_args(argv)
    if args.cmd == "hash":
        print(analysis_hash(experiments([args.id])[0]))
        return 0
    found = experiments(args.ids or None)
    algorithm_id = current_algorithm_id() if found else None
    changed = None
    if args.mutants_base:
        changed = changed_paths(args.mutants_base)
        if changed is None:
            print(f"no merge base with {args.mutants_base}: every experiment's mutants run")
    problems = [
        p
        for exp in found
        for p in check(
            exp,
            history=args.history,
            algorithm_id=algorithm_id,
            mutants=mutants_due(exp, changed),
        )
    ]
    if not args.ids:
        due = mutants_due(ALGORITHM, changed)
        problems += apply_math_rule(algorithm_math_problems(mutants=due))
    problems += freeze_problems(args.ids or None)
    if not args.ids:
        from .arena import budget_problems  # arena imports this module

        problems += budget_problems()
    for p in problems:
        print(p, file=sys.stderr)
    print(f"checked {len(found)} experiment(s), {len(problems)} problem(s)")
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main())
