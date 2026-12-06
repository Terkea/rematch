"""Champion and challenger (ADR 0109): every live experiment, re-run on the same registered seeds
and inputs for two algorithm versions, compared by the experiment's own rule.

The champion is the production algorithm (by default the manifest on main); the challenger is
the working tree's manifest or a built `cli`. For each live experiment in the scope:

1. Each side's record comes from the leaderboard (`lab/leaderboard.json`), or from the committed
   `results.json` when it ran on that version with the registered seeds, or from one run of the
   frozen `analysis.py` with `--algorithm <id>` and that version's `cli` as `$REMATCH_CLI`. A
   record is reused only with the same seed namespace, the same `analysis.py` and the same
   `inputs.sha256`, so both sides always ran the same experiment on the same players.
2. The plan (the runs the caches cannot answer) is costed from each experiment's measured
   `run_cpu_hours` and refused before anything runs when it is past `--max-cpu-hours`; a run is
   stopped at 150% of its measured `run_minutes` (times `$ARENA_SLOWDOWN` for a slower machine).
   Each experiment's own `Budget` still caps what it counts (ADR 0107).
3. `arena.py` in the experiment folder measures each side and compares them: per primary and
   guarded metric, the effect, its interval and a verdict (better, worse, no clear difference).
   A worse primary or guard fails the run unless `lab/overrides.json` overrides it with an ADR.
4. An experiment whose external input (ADR 0106 Amendment 1) is not on this machine is never
   run: its entry says "not run: external input missing" and names the file, and
   `--require-external` makes that a problem. With `--verify`, a committed record of the
   challenger is compared but reported as not re-run.
5. An experiment's `SOURCE_PATHS` (code outside the manifest that both sides must share) may not
   differ between the champion and the challenger, except for a file whose exact content
   `lab/source-reviews.json` lists for that experiment with an ADR that found its measured path
   unchanged (ADR 0109 Amendment 1).
6. Each run is its own child process (`experiments.run_measured`), so its peak memory is measured
   (G17, in the JSON's `runs` and the summary) and one run's crash, OOM kill or timeout fails that
   experiment ("run failed", a problem) while the others still run. `--jobs N` runs up to N at
   once; with `--mem-budget-mb` a run starts only when its declared peak (`run_peak_mem_mb`
   times PEAK_SLACK) fits beside the runs in progress, and one without a declared peak, or past
   the whole budget, runs alone. The records, the verdicts and the report are the same for any N.

    python -m rematch_lab.arena --scope per-pr --dry-run           # the plan and what is cached
    python -m rematch_lab.arena --scope release --write            # run, then record
    python -m rematch_lab.arena --verify --require-records          # what the pull request job does

Exit status: 0 no regression, 1 a clear regression, 2 the plan was refused, 3 a record is
missing, a re-run differs from its committed record, a source change is unreviewed, or (with
`--require-external`) an external input is missing.
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import importlib.util
import json
import os
import re
import signal
import subprocess
import tempfile
import time
from collections.abc import Callable
from concurrent.futures import FIRST_COMPLETED, Future, ThreadPoolExecutor, wait
from dataclasses import dataclass
from pathlib import Path
from types import ModuleType
from typing import Any

from . import experiments as ex
from .stats import BETTER, NO_CLEAR, WORSE

LAB_ROOT = ex.LAB_ROOT
REPO_ROOT = LAB_ROOT.parent
LEADERBOARD = LAB_ROOT / "leaderboard.json"
OVERRIDES = LAB_ROOT / "overrides.json"
SOURCE_REVIEWS = LAB_ROOT / "source-reviews.json"
SCHEMA = "leaderboard-v1"
# A scope runs its own experiments and every cheaper one.
SCOPES = {
    "per-pr": ("per-pr",),
    "weekly": ("per-pr", "weekly"),
    "release": ("per-pr", "weekly", "release"),
}
# The CPU-hours one arena run may plan, unless --max-cpu-hours says otherwise.
MAX_CPU_HOURS = {"per-pr": 1.0, "weekly": 4.0, "release": 8.0}
RUN_CAP = ex.DEFAULT_CAP
OVERRIDDEN = "overridden"
GATING = ("primary", "guard")
NOT_RUN = "not run"
NOT_RUN_EXTERNAL = "not run: external input missing"
RUN_FAILED = "run failed"
# The fields that identify a record's content; a re-run must reproduce them exactly.
CONTENT = (
    "experiment",
    "algorithm_id",
    "seed_namespace",
    "analysis_sha256",
    "inputs_sha256",
    "results_sha256",
    "measures",
    "metrics",
)


@dataclass(frozen=True)
class Live:
    exp: Path
    id: str
    rerun: str
    cpu_hours: float
    minutes: float
    # The declared peak memory of one run in MB (`run_peak_mem_mb`, G17), when the summary has it.
    peak_mem_mb: float | None = None
    # The registered seed namespace: the experiment id, or the one its `namespace.txt` names
    # when it was drawn after a freeze (EXP-0030, from a public beacon).
    namespace: str = ""

    def __post_init__(self) -> None:
        if not self.namespace:
            object.__setattr__(self, "namespace", registered_namespace(self.exp))


def registered_namespace(exp: Path) -> str:
    """The experiment's registered seed namespace (`namespace.txt` when present, checked by its
    `inputs.sha256`), or its id."""
    path = exp / "namespace.txt"
    return path.read_text(encoding="utf-8").strip() if path.is_file() else exp.name


def live_experiments(scope: str, only: list[str] | None = None) -> list[Live]:
    """The decided, live experiments that the scope re-runs."""
    out = []
    for exp in ex.experiments(only):
        meta = ex.summary_meta(exp)
        if meta.get("status") != "decided" or meta.get("live") != "true":
            continue
        if meta.get("rerun") not in SCOPES[scope]:
            continue
        out.append(
            Live(
                exp=exp,
                id=exp.name,
                rerun=meta["rerun"],
                cpu_hours=float(meta["run_cpu_hours"]),
                minutes=float(meta["run_minutes"]),
                peak_mem_mb=(
                    float(meta["run_peak_mem_mb"])
                    if ex._positive(meta.get("run_peak_mem_mb"))
                    else None
                ),
            )
        )
    return out


def budget_problems(
    lives: list[Live] | None = None, caps: dict[str, float] | None = None
) -> list[str]:
    """G16 (ADR 0121): the live experiments' `run_cpu_hours` must fit each scope's budget.

    The arena refuses a plan past its budget only when it runs, so an experiment that goes live
    and takes a scope past its cap would stop every run of that scope. `experiments check`
    calls this, so the summary that goes live fails instead. A scope re-runs its own
    experiments and every cheaper one (SCOPES)."""
    lives = live_experiments("release") if lives is None else lives
    caps = MAX_CPU_HOURS if caps is None else caps
    out = []
    for scope, reruns in SCOPES.items():
        sel = [live for live in lives if live.rerun in reruns]
        total = round(sum(live.cpu_hours for live in sel), 6)
        if total > caps[scope]:
            parts = ", ".join(f"{live.id} {live.cpu_hours:g}" for live in sel)
            out.append(
                f"[budget] the {scope} arena re-runs {total:g} CPU-hours of live experiments, "
                f"past its budget of {caps[scope]:g}, so every {scope} run would be refused "
                f"({parts}); retire one (live: false) or make it cheaper"
            )
    return out


def load_rule(exp: Path) -> ModuleType:
    """The experiment's comparison rule, `exp/arena.py`."""
    path = exp / "arena.py"
    spec = importlib.util.spec_from_file_location(f"arena_rule_{exp.name.replace('-', '_')}", path)
    if spec is None or spec.loader is None:
        raise SystemExit(f"{exp.name}: no arena.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def inputs_sha256(exp: Path) -> str | None:
    path = exp / "inputs.sha256"
    return sha256(path.read_bytes()) if path.is_file() else None


def seed_namespace(results: dict[str, Any]) -> str | None:
    for value in results.values():
        if isinstance(value, dict) and isinstance(value.get("seed_namespace"), str):
            return value["seed_namespace"]
    return None


def record_namespace(rule: ModuleType, results: dict[str, Any]) -> str | None:
    """The seed namespace the results record or, for an analysis frozen before the arena that
    draws nothing at run time (EXP-0007 reads its committed sample), the rule's `SEED_NAMESPACE`."""
    return seed_namespace(results) or getattr(rule, "SEED_NAMESPACE", None)


def make_record(live: Live, raw: bytes) -> dict[str, Any]:
    results = json.loads(raw)
    rule = load_rule(live.exp)
    measures = rule.measure(results)
    return {
        "experiment": live.id,
        "algorithm_id": results["algorithm_id"],
        "seed_namespace": record_namespace(rule, results),
        "analysis_sha256": ex.analysis_hash(live.exp),
        "inputs_sha256": inputs_sha256(live.exp),
        "rule_sha256": sha256((live.exp / "arena.py").read_bytes()),
        "results_sha256": sha256(raw),
        "measures": measures,
        "metrics": rule.metrics(measures),
    }


def same_record(a: dict[str, Any] | None, b: dict[str, Any] | None) -> bool:
    if a is None or b is None:
        return False
    return all(ex.canonical(a.get(k)) == ex.canonical(b.get(k)) for k in CONTENT)


def git_show(ref: str, path: str) -> bytes | None:
    """A file at a git ref, or None when the ref or the file is not there."""
    shown = subprocess.run(
        ["git", "-C", str(REPO_ROOT), "show", f"{ref}:{path}"], capture_output=True, check=False
    )
    return shown.stdout if shown.returncode == 0 else None


def committed_record(
    live: Live, algorithm_id: str, ref: str | None = None
) -> dict[str, Any] | None:
    """The committed results.json (at `ref`, or in the working tree) as a record, when it ran on
    this version with the registered seeds."""
    if ref is not None:
        raw = git_show(ref, f"lab/experiments/{live.id}/results.json")
        if raw is None:
            return None
    else:
        path = live.exp / "results.json"
        if not path.is_file():
            return None
        raw = path.read_bytes()
    results = json.loads(raw)
    namespace = record_namespace(load_rule(live.exp), results)
    if results.get("algorithm_id") != algorithm_id or namespace != live.namespace:
        return None
    return make_record(live, raw)


# A leaderboard record's fields (leaderboard-v1). `spec_id` is optional: a record of one pipeline
# spec run under a version (ADR 0120) names it; the arena's own records never carry one.
RECORD_REQUIRED = {
    "experiment": str,
    "algorithm_id": str,
    "seed_namespace": (str, type(None)),
    "analysis_sha256": str,
    "inputs_sha256": (str, type(None)),
    "results_sha256": str,
    "measures": dict,
    "metrics": dict,
    "date": str,
    "against": (str, type(None)),
    "comparison": (dict, type(None)),
    "verdict": (str, type(None)),
}
RECORD_OPTIONAL = {"rule_sha256": str, "spec_id": str}
SPEC_ID = re.compile(r"^[a-z0-9][a-z0-9._-]*@[0-9a-f]{12}$")


def spec_id(name: str, spec_sha256: str) -> str:
    """A pipeline spec's id on the leaderboard: its name and the start of its file's sha256."""
    out = f"{name}@{spec_sha256[:12]}"
    if not SPEC_ID.match(out):
        raise ValueError(f"{out!r} is not a spec id (name@sha256[:12])")
    return out


def record_problems(record: dict[str, Any]) -> list[str]:
    """What makes `record` not a leaderboard-v1 record: a missing or mistyped field, an unknown
    one, or a `spec_id` that is not `name@sha256[:12]`."""
    out = []
    for field, kind in RECORD_REQUIRED.items():
        if field not in record:
            out.append(f"no {field}")
        elif not isinstance(record[field], kind):
            out.append(f"{field} has the wrong type")
    for field, kind in RECORD_OPTIONAL.items():
        if field in record and not isinstance(record[field], kind):
            out.append(f"{field} has the wrong type")
    extra = set(record) - set(RECORD_REQUIRED) - set(RECORD_OPTIONAL)
    if extra:
        out.append(f"unknown field(s) {', '.join(sorted(extra))}")
    sid = record.get("spec_id")
    if isinstance(sid, str) and not SPEC_ID.match(sid):
        out.append(f"spec_id {sid!r} is not name@sha256[:12]")
    return out


def parse_board(text: str | bytes | None, where: str) -> dict[str, Any]:
    if text is None:
        return {"schema": SCHEMA, "specs": {}, "records": []}
    board = json.loads(text)
    if board.get("schema") != SCHEMA:
        raise SystemExit(f"{where}: schema is not {SCHEMA}")
    return board


def load_board(path: Path) -> dict[str, Any]:
    return parse_board(path.read_text(encoding="utf-8") if path.is_file() else None, str(path))


def find_record(board: dict[str, Any], live: Live, algorithm_id: str) -> dict[str, Any] | None:
    """The newest record of this version on this experiment, on the registered seeds and the
    current analysis, inputs and comparison rule."""
    analysis, inputs = ex.analysis_hash(live.exp), inputs_sha256(live.exp)
    rule = sha256((live.exp / "arena.py").read_bytes())
    found = [
        r
        for r in board["records"]
        if r["experiment"] == live.id
        and r["algorithm_id"] == algorithm_id
        and r["seed_namespace"] == live.namespace
        and r["analysis_sha256"] == analysis
        and r["inputs_sha256"] == inputs
        and r.get("rule_sha256") == rule
        # A record of a pipeline spec (ADR 0120) is that spec's, never the version's own.
        and r.get("spec_id") is None
    ]
    return found[-1] if found else None


def record_key(r: dict[str, Any]) -> tuple[Any, ...]:
    return (r["experiment"], r["algorithm_id"], r["seed_namespace"], r["against"], r.get("spec_id"))


def upsert(board: dict[str, Any], record: dict[str, Any]) -> None:
    """One record per experiment, version, champion it was compared with and pipeline spec (none
    for the version's own); a re-run replaces."""
    key = record_key(record)
    board["records"] = [r for r in board["records"] if record_key(r) != key] + [record]
    board["records"].sort(key=lambda r: (r["experiment"], r["date"], r["algorithm_id"]))


def load_overrides(path: Path) -> list[dict[str, Any]]:
    if not path.is_file():
        return []
    return json.loads(path.read_text(encoding="utf-8"))


def override_for(
    overrides: list[dict[str, Any]], algorithm_id: str, exp_id: str, metric: str
) -> dict[str, Any] | None:
    """An override counts only with a reason and an ADR (`decisions/NNNN-*.md`) that exists and
    names the version, the experiment and every metric it overrides."""
    for o in overrides:
        if o.get("algorithm_id") != algorithm_id or o.get("experiment") != exp_id:
            continue
        if metric not in o.get("metrics", []):
            continue
        adr = Path(o.get("adr", ""))
        if not adr.is_absolute():
            adr = REPO_ROOT / adr
        if not o.get("reason") or adr.parent.name != "decisions" or not adr.is_file():
            continue
        if not re.fullmatch(r"\d{4}-[a-z0-9-]+\.md", adr.name):
            continue
        text = adr.read_text(encoding="utf-8")
        if all(word in text for word in (algorithm_id, exp_id, *o["metrics"])):
            return o
    return None


def load_source_reviews(path: Path) -> list[dict[str, Any]]:
    if not path.is_file():
        return []
    return json.loads(path.read_text(encoding="utf-8"))


def git_blob(path: str) -> str | None:
    """The git blob sha of the working tree's `path` (what `git hash-object` gives), or None."""
    if not (REPO_ROOT / path).is_file():
        return None
    out = subprocess.run(
        ["git", "-C", str(REPO_ROOT), "hash-object", "--", path],
        capture_output=True,
        text=True,
        check=False,
    )
    return out.stdout.strip() if out.returncode == 0 else None


def reviewed(reviews: list[dict[str, Any]], exp_id: str, path: str) -> dict[str, Any] | None:
    """A review counts only for this experiment and this exact content of the file, with a
    reason and an ADR (`decisions/NNNN-*.md`) that exists and names the experiment and the file.
    A deleted file is never reviewed."""
    blob = git_blob(path)
    if blob is None:
        return None
    for r in reviews:
        if r.get("experiment") != exp_id or r.get("path") != path or r.get("blob") != blob:
            continue
        adr = Path(r.get("adr", ""))
        if not adr.is_absolute():
            adr = REPO_ROOT / adr
        if not r.get("reason") or adr.parent.name != "decisions" or not adr.is_file():
            continue
        if not re.fullmatch(r"\d{4}-[a-z0-9-]+\.md", adr.name):
            continue
        text = adr.read_text(encoding="utf-8")
        if exp_id in text and path in text:
            return r
    return None


def budget_peak(live: Live) -> float | None:
    """The memory one run of the experiment may take: its declared peak times PEAK_SLACK (the
    most G17 lets a run use), or None when it declares none."""
    return live.peak_mem_mb * ex.PEAK_SLACK if live.peak_mem_mb is not None else None


class RunFailed(RuntimeError):
    """A run that crashed, was killed or ran out of time: its experiment fails, the rest run."""


def describe_failure(live: Live, algorithm_id: str, e: subprocess.CalledProcessError) -> str:
    where = f"{live.id} on {algorithm_id}"
    if e.returncode < 0:
        try:
            name = signal.Signals(-e.returncode).name
        except ValueError:
            name = f"signal {-e.returncode}"
        if name == "SIGKILL":
            declared = (
                f"its summary declares {live.peak_mem_mb:g} MB"
                if live.peak_mem_mb is not None
                else "its summary declares no peak (run_peak_mem_mb)"
            )
            return (
                f"{where}: the run was killed by SIGKILL, most likely out of memory (the "
                f"container's limit or the kernel's OOM killer); {declared}"
            )
        return f"{where}: the run was killed by {name}"
    said = [line.strip() for line in (e.stderr or "").splitlines() if line.strip()]
    last = f": {said[-1]}" if said else ""
    return f"{where}: the run exited with status {e.returncode}{last}"


def run_side(
    live: Live, algorithm_id: str, cli: str | None, jobs: int = 1
) -> tuple[dict[str, Any], float | None]:
    """One run of the frozen analysis on the registered seeds, with that version's cli, in its
    own process: the record and the run's measured peak memory in MB (or None). A crash, an OOM
    kill or a run past its time raises RunFailed. The time limit is 150% of the measured
    `run_minutes`, times `$ARENA_SLOWDOWN` and times `jobs`, the runs sharing the machine."""
    env = {"REMATCH_CLI": cli} if cli else {}
    slowdown = float(os.environ.get("ARENA_SLOWDOWN", "1"))
    share = max(1, jobs)
    timeout = live.minutes * 60 * RUN_CAP * slowdown * share
    # An analysis frozen before the arena (EXP-0007) takes no --algorithm; it records the cli's
    # algorithm_id, which is checked below either way.
    takes_flag = getattr(load_rule(live.exp), "ALGORITHM_FLAG", True)
    flag = ["--algorithm", algorithm_id] if takes_flag else []
    with tempfile.TemporaryDirectory() as out:
        try:
            raw, peak = ex.run_measured(live.exp, Path(out), flag, env, timeout)
        except subprocess.TimeoutExpired as e:
            raise RunFailed(
                f"{live.id} on {algorithm_id}: stopped at {timeout / 60:.0f} minutes, 150% of its "
                f"measured {live.minutes:g} (ARENA_SLOWDOWN {slowdown:g}, --jobs {share})"
            ) from e
        except subprocess.CalledProcessError as e:
            raise RunFailed(describe_failure(live, algorithm_id, e)) from e
        except FileNotFoundError as e:
            raise RunFailed(f"{live.id} on {algorithm_id}: the run wrote no results.json") from e
    record = make_record(live, raw)
    if record["seed_namespace"] != live.namespace:
        raise SystemExit(f"{live.id}: the run did not use the registered seeds")
    if record["algorithm_id"] != algorithm_id:
        raise SystemExit(f"{live.id}: the run was on {record['algorithm_id']}, not {algorithm_id}")
    return record, peak


def run_plan(
    items: list[Any],
    runner: Callable[[Any], Any],
    *,
    jobs: int = 1,
    budget_mb: float | None = None,
    peak: Callable[[Any], float | None] = lambda _: None,
) -> list[Any]:
    """`runner` on each item, up to `jobs` at once, started in plan order; the results in plan
    order. With `budget_mb`, an item starts only when its `peak` fits beside the items in
    progress; an item with no peak, or one past the whole budget, runs alone. An exception
    from `runner` is raised once the items in progress have finished."""
    jobs = max(1, jobs)
    results: list[Any] = [None] * len(items)
    if jobs == 1:
        return [runner(item) for item in items]
    running: dict[Future[Any], tuple[int, float | None]] = {}

    def fits(i: int) -> bool:
        if len(running) >= jobs:
            return False
        if budget_mb is None or not running:
            return True
        need = peak(items[i])
        if need is None or need > budget_mb:
            return False  # alone
        if any(p is None or p > budget_mb for _, p in running.values()):
            return False
        return sum(p or 0.0 for _, p in running.values()) + need <= budget_mb

    with ThreadPoolExecutor(max_workers=jobs) as pool:
        nxt = 0
        while nxt < len(items) or running:
            while nxt < len(items) and fits(nxt):
                running[pool.submit(runner, items[nxt])] = (nxt, peak(items[nxt]))
                nxt += 1
            done, _ = wait(running, return_when=FIRST_COMPLETED)
            for f in done:
                i, _ = running.pop(f)
                results[i] = f
    return [f.result() for f in results]


def experiment_verdict(
    live: Live, rule: ModuleType, comparison: dict[str, Any], challenger: str, overrides: list
) -> str:
    roles = {m["name"]: m["role"] for m in rule.METRICS}
    worse, overridden = False, False
    for name, c in comparison.items():
        # Only primaries and guards gate; a "report" metric is shown and decides nothing.
        if c["verdict"] != WORSE or roles.get(name) not in GATING:
            continue
        o = override_for(overrides, challenger, live.id, name)
        if o:
            c["override"] = {"adr": o["adr"], "reason": o["reason"]}
            overridden = True
        else:
            worse = True
    if worse:
        return WORSE
    if overridden:
        return OVERRIDDEN
    if any(c["verdict"] == BETTER and roles.get(n) == "primary" for n, c in comparison.items()):
        return BETTER
    return NO_CLEAR


def manifest_id(text: str) -> str:
    return json.loads(text)["id"]


def resolve_champion(args: argparse.Namespace) -> str:
    if args.champion:
        return args.champion
    for ref in [args.champion_ref] if args.champion_ref else ["origin/main", "main"]:
        shown = subprocess.run(
            ["git", "-C", str(REPO_ROOT), "show", f"{ref}:algorithm/manifest.json"],
            capture_output=True,
            text=True,
            check=False,
        )
        if shown.returncode == 0:
            return manifest_id(shown.stdout)
    raise SystemExit("no champion: pass --champion ID or a --champion-ref with a manifest")


def resolve_challenger(args: argparse.Namespace) -> str:
    if args.challenger:
        return args.challenger
    if args.challenger_cli:
        out = subprocess.run(
            [args.challenger_cli, "algo", "show", "--json"],
            capture_output=True,
            text=True,
            check=True,
        ).stdout
        return manifest_id(out)
    return manifest_id((REPO_ROOT / "algorithm" / "manifest.json").read_text(encoding="utf-8"))


def fmt_interval(iv: list[float] | None) -> str:
    return f"[{iv[0]:.3f}, {iv[1]:.3f}]" if iv else ""


def render(report: dict[str, Any]) -> str:
    lines = [
        f"## Arena: {report['challenger']} against the champion {report['champion']}",
        "",
        f"Scope `{report['scope']}`: {len(report['experiments'])} live experiment(s); "
        f"{len(report['plan'])} run(s) planned, {report['cpu_hours']:g} CPU-hours of "
        f"{report['max_cpu_hours']:g}.",
        "",
    ]
    if report["refused"]:
        lines += [f"Refused: {report['refused']}", ""]
    for p in report["problems"]:
        lines.append(f"- Problem: {p}")
    for n in report["notes"]:
        lines.append(f"- Note: {n}")
    if report["not_run"]:
        lines.append(
            f"- Not run for want of data: {', '.join(sorted(report['not_run']))}. The pinned "
            "snapshot (its URL and sha256 are in section 7 of the pre-registration) goes in the "
            "data directory (`$REMATCH_DATA_DIR`), and the arena is run where it is "
            "(docs/evaluation.md)."
        )
    for r in report.get("runs", []):
        peak = "not recorded" if r["peak_mem_mb"] is None else f"{r['peak_mem_mb']:.0f} MB"
        declared = r["declared_peak_mem_mb"]
        of = f" (declared {declared:g})" if declared is not None else ""
        lines.append(
            f"- Peak memory: {r['experiment']} on {r['algorithm_id']}: {peak}{of}, "
            f"{r['seconds']:g} s, {r['status']}"
        )
    for e in report["experiments"]:
        lines += ["", f"### {e['experiment']}: {e['verdict']}", ""]
        if not e["comparison"]:
            continue
        lines += [
            "| Metric | Role | Champion | Challenger | Effect | Interval | Verdict |",
            "|---|---|---|---|---|---|---|",
        ]
        for m in e["metric_specs"]:
            n = m["name"]
            a, b, c = e["champion_metrics"][n], e["challenger_metrics"][n], e["comparison"][n]
            verdict = c["verdict"]
            if "override" in c:
                verdict += f" (overridden, {c['override']['adr']})"
            lines.append(
                f"| {m['label']} | {m['role']} | {a['value']:.3f} {fmt_interval(a['interval'])} "
                f"| {b['value']:.3f} {fmt_interval(b['interval'])} | {c['effect']:+.3f} "
                f"| {fmt_interval(c['interval'])} ({c['level']}) | {verdict} |"
            )
    return "\n".join(lines) + "\n"


def prepare_output(path: Path) -> None:
    """Makes the output's folder and proves a file can be written there, before any run."""
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.is_dir():
        raise IsADirectoryError(f"{path} is a folder")
    probe = path.parent / f".{path.name}.arena-probe"
    probe.write_text("", encoding="utf-8")
    probe.unlink()


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m rematch_lab.arena")
    ap.add_argument("--scope", choices=list(SCOPES), default="release")
    ap.add_argument("--only", nargs="*", help="these experiments only")
    ap.add_argument("--champion", help="the champion's algorithm_id")
    ap.add_argument("--champion-ref", help="a git ref whose algorithm/manifest.json is the champion")
    ap.add_argument("--champion-cli", help="a cli of the champion, for a champion run")
    ap.add_argument(
        "--champion-board",
        type=Path,
        help="the champion's leaderboard (default: lab/leaderboard.json at --champion-ref)",
    )
    ap.add_argument("--challenger", help="the challenger's algorithm_id")
    ap.add_argument("--challenger-cli", help="a cli of the challenger (default $REMATCH_CLI)")
    ap.add_argument("--dry-run", action="store_true", help="plan and compare caches, run nothing")
    ap.add_argument("--verify", action="store_true", help="re-run the challenger, match its record")
    ap.add_argument("--require-records", action="store_true", help="the challenger is on the board")
    ap.add_argument("--write", action="store_true", help="record the results in the leaderboard")
    ap.add_argument("--leaderboard", type=Path, default=LEADERBOARD)
    ap.add_argument("--write-to", type=Path, help="write the leaderboard here instead")
    ap.add_argument("--overrides", type=Path, default=OVERRIDES)
    ap.add_argument("--source-reviews", type=Path, default=SOURCE_REVIEWS)
    ap.add_argument(
        "--require-external",
        action="store_true",
        help="an experiment not run for want of its external input is a problem",
    )
    ap.add_argument("--max-cpu-hours", type=float)
    ap.add_argument(
        "--jobs", type=int, default=1, help="runs at once, each its own process (default 1)"
    )
    ap.add_argument(
        "--mem-budget-mb",
        type=float,
        help="with --jobs: start a run only when its declared peak fits beside the others",
    )
    ap.add_argument("--date", default=dt.datetime.now(dt.UTC).date().isoformat())
    ap.add_argument("--json", type=Path, help="write the report as JSON")
    ap.add_argument("--summary", type=Path, help="append the Markdown report (a job summary)")
    args = ap.parse_args(argv)
    # A release run takes hours: an output it cannot write must stop it now, not at the end.
    outputs = [args.json, args.summary]
    if args.write and not args.dry_run:
        outputs.append(args.write_to or args.leaderboard)
    for out in outputs:
        if out is not None:
            try:
                prepare_output(out)
            except OSError as e:
                ap.error(f"cannot write {out}: {e}")

    champion = resolve_champion(args)
    challenger = resolve_challenger(args)
    max_cpu = args.max_cpu_hours if args.max_cpu_hours is not None else MAX_CPU_HOURS[args.scope]
    board = load_board(args.leaderboard)
    # The champion's records come from the champion's own commit, never from the challenger's
    # working tree, which a pull request can edit.
    if args.champion_board:
        champion_board = load_board(args.champion_board)
    elif args.champion_ref:
        champion_board = parse_board(
            git_show(args.champion_ref, "lab/leaderboard.json"), args.champion_ref
        )
    else:
        champion_board = board
    overrides = load_overrides(args.overrides)
    reviews = load_source_reviews(args.source_reviews)
    lives = live_experiments(args.scope, args.only)

    def cached(live: Live, algorithm_id: str) -> dict[str, Any] | None:
        if algorithm_id == champion and champion != challenger:
            return find_record(champion_board, live, algorithm_id) or committed_record(
                live, algorithm_id, args.champion_ref
            )
        return find_record(board, live, algorithm_id) or committed_record(live, algorithm_id)

    def drift(live: Live) -> list[str]:
        """What the two versions would not share: the experiment's own source paths (its
        synthetic players, say) and, for a champion run, the Stockfish build."""
        if not args.champion_ref or champion == challenger:
            return []
        out = []
        paths = list(getattr(load_rule(live.exp), "SOURCE_PATHS", []))
        if paths:
            diff = subprocess.run(
                ["git", "-C", str(REPO_ROOT), "diff", "--name-only", args.champion_ref, "--"]
                + paths,
                capture_output=True,
                text=True,
                check=True,
            )
            changed = [f for f in diff.stdout.splitlines() if f.strip()]
            accepted = {f: reviewed(reviews, live.id, f) for f in changed}
            unreviewed = [f for f, r in accepted.items() if r is None]
            if unreviewed:
                out.append(
                    f"{live.id}: {', '.join(unreviewed)} changed between the champion and the "
                    "challenger, so the two would not run the same players; register a new "
                    "experiment, compare on the challenger's inputs by hand, or record a review "
                    "of the change in lab/source-reviews.json with its ADR"
                )
            for f, r in accepted.items():
                if r is not None:
                    notes.append(f"{live.id}: {f} changed, accepted by its review ({r['adr']})")
        return out

    def stockfish(text: bytes | str | None) -> Any:
        if not text:
            return None
        return json.loads(text).get("components", {}).get("facts", {}).get("stockfish")

    records: dict[tuple[str, str], dict[str, Any] | None] = {}
    plan: list[dict[str, Any]] = []
    problems: list[str] = []
    notes: list[str] = []
    not_run: dict[str, str] = {}
    failed: set[str] = set()
    runs: list[dict[str, Any]] = []
    same_engine = True
    if args.champion_ref and champion != challenger:
        here = (REPO_ROOT / "algorithm" / "manifest.json").read_text(encoding="utf-8")
        same_engine = stockfish(git_show(args.champion_ref, "algorithm/manifest.json")) == (
            stockfish(here)
        )
    for live in lives:
        problems.extend(drift(live))
        absent = [a[len(ex.EXTERNAL) :] for a in ex.missing_external(live.exp)]
        sides = [champion] if champion == challenger else [champion, challenger]
        for algorithm_id in sides:
            hit = cached(live, algorithm_id)
            verifying = algorithm_id == challenger and args.verify
            if absent and (hit is None or verifying):
                # Without its data the experiment cannot run: say so, never pass it silently.
                if hit is not None:
                    notes.append(
                        f"{live.id}: {algorithm_id} not re-run, its external input is missing "
                        f"({', '.join(absent)}); compared on its committed record"
                    )
                else:
                    not_run[live.id] = f"{NOT_RUN_EXTERNAL} ({', '.join(absent)})"
                records[(live.id, algorithm_id)] = hit
                continue
            if verifying:
                hit = None
            records[(live.id, algorithm_id)] = hit
            if hit is None:
                plan.append(
                    {"experiment": live.id, "algorithm_id": algorithm_id, "cpu_hours": live.cpu_hours}
                )
        if live.id in not_run and args.require_external:
            problems.append(f"{live.id}: {not_run[live.id]}, and --require-external asks for it")
        if args.require_records and find_record(board, live, challenger) is None:
            problems.append(
                f"{live.id}: {challenger} is not on the leaderboard; run the arena with --write "
                "and commit lab/leaderboard.json"
            )
    cpu = round(sum(p["cpu_hours"] for p in plan), 6)
    report: dict[str, Any] = {
        "champion": champion,
        "challenger": challenger,
        "scope": args.scope,
        "plan": plan,
        "cpu_hours": cpu,
        "max_cpu_hours": max_cpu,
        # A champion run needs the champion's cli (--champion-cli); analysis.py refuses any other.
        "needs_champion_cli": any(
            p["algorithm_id"] == champion and champion != challenger for p in plan
        ),
        "refused": None,
        "problems": problems,
        "notes": notes,
        "not_run": not_run,
        "experiments": [],
    }
    clis = {champion: args.champion_cli, challenger: args.challenger_cli}
    if not args.dry_run:
        if not same_engine and any(p["algorithm_id"] == champion for p in plan):
            report["refused"] = (
                "the champion's Stockfish differs from this image's, so a champion run here would "
                "not be the champion; run it in the champion's own lab image"
            )
        elif cpu > max_cpu:
            report["refused"] = (
                f"the plan needs {cpu:g} CPU-hours, past the budget of {max_cpu:g}; nothing ran"
            )
    if not args.dry_run and not report["refused"]:
        by_id = {live.id: live for live in lives}

        def execute(p: dict[str, Any]) -> dict[str, Any]:
            live = by_id[p["experiment"]]
            cli = clis.get(p["algorithm_id"]) or os.environ.get("REMATCH_CLI")
            start = time.monotonic()
            try:
                record, peak = run_side(live, p["algorithm_id"], cli, args.jobs)
                error = None
            except RunFailed as e:
                record, peak, error = None, None, str(e)
            return {
                "record": record,
                "peak": peak,
                "error": error,
                "seconds": round(time.monotonic() - start, 1),
            }

        outcomes = run_plan(
            plan,
            execute,
            jobs=args.jobs,
            budget_mb=args.mem_budget_mb,
            peak=lambda p: budget_peak(by_id[p["experiment"]]),
        )
        # In plan order, whatever finished first: the records and the problems are the same
        # for any --jobs.
        for p, done in zip(plan, outcomes, strict=True):
            live = by_id[p["experiment"]]
            declared = live.peak_mem_mb
            runs.append(
                {
                    "experiment": live.id,
                    "algorithm_id": p["algorithm_id"],
                    "status": "failed" if done["error"] else "ok",
                    "peak_mem_mb": None if done["peak"] is None else round(done["peak"], 1),
                    "declared_peak_mem_mb": declared,
                    "seconds": done["seconds"],
                }
            )
            if done["error"]:
                problems.append(done["error"])
                failed.add(live.id)
                continue
            if declared is not None and done["peak"] is not None:
                if done["peak"] > declared * ex.PEAK_SLACK:
                    notes.append(
                        f"{live.id} on {p['algorithm_id']}: peaked at {done['peak']:.0f} MB, past "
                        f"the {declared:g} MB its summary declares (G17; `experiments check` "
                        "gates it)"
                    )
            if done["seconds"] > live.minutes * 60:
                notes.append(
                    f"{live.id} on {p['algorithm_id']}: the run took "
                    f"{done['seconds'] / 60:.1f} minutes, past its declared run_minutes "
                    f"{live.minutes:g} (--jobs {args.jobs}); measure it alone and update "
                    "run_minutes"
                )
            record = done["record"]
            records[(live.id, p["algorithm_id"])] = record
            if p["algorithm_id"] == challenger and args.verify:
                stored = find_record(board, live, challenger)
                if stored is not None and not same_record(stored, record):
                    problems.append(
                        f"{live.id}: the re-run of {challenger} differs from its committed record"
                    )

    for live in lives:
        rule = load_rule(live.exp)
        a, b = records.get((live.id, champion)), records.get((live.id, challenger))
        entry: dict[str, Any] = {
            "experiment": live.id,
            "rerun": live.rerun,
            "metric_specs": rule.METRICS,
            "verdict": RUN_FAILED if live.id in failed else not_run.get(live.id, NOT_RUN),
            "comparison": None,
        }
        if live.id in failed:
            # One side failed: no comparison, and the side that ran is not recorded alone.
            a = b = None
        if a is not None and b is not None and live.id not in not_run:
            comparison = rule.compare(a["measures"], b["measures"])
            entry["comparison"] = comparison
            entry["champion_metrics"] = a["metrics"]
            entry["challenger_metrics"] = b["metrics"]
            entry["verdict"] = experiment_verdict(live, rule, comparison, challenger, overrides)
            if args.write and not args.dry_run:
                board.setdefault("specs", {})[live.id] = rule.METRICS
                if champion != challenger and "date" not in a:
                    blank = {"date": args.date, "against": None, "comparison": None, "verdict": None}
                    upsert(board, {**a, **blank})
                upsert(
                    board,
                    {
                        **b,
                        "date": args.date,
                        "against": champion,
                        "comparison": comparison,
                        "verdict": entry["verdict"],
                    },
                )
        report["experiments"].append(entry)

    if runs:
        report["runs"] = runs
    if args.write and not args.dry_run and not report["refused"]:
        target = args.write_to or args.leaderboard
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(ex.canonical(board), encoding="utf-8")
    text = render(report)
    print(text)
    if args.summary:
        with args.summary.open("a", encoding="utf-8") as f:
            f.write(text)
    if args.json:
        args.json.write_text(ex.canonical(report), encoding="utf-8")
    if report["refused"]:
        return 2
    if problems:
        return 3
    return 1 if any(e["verdict"] == WORSE for e in report["experiments"]) else 0


if __name__ == "__main__":
    raise SystemExit(main())
