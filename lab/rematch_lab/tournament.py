"""Tournaments (ADR 0120, section 2): many pipeline specs against the champion on shared seeds.

A tournament only screens. It says which candidate specs are worth a pre-registered experiment;
the experiment and the arena still decide what ships (ADRs 0106, 0109).

`lab/tournaments/TRN-NNNN/` holds:

- `plan.json`: the champion's and every candidate's spec file (paths from the repository root),
  the KPIs and their senses (`min` or `max`), the primary KPI, the dev and sealed seed
  namespaces, alpha and the correction (`holm` or `bh`), the budget in CPU-hours, the measured
  cost of a stage (`cost`), the memory cap, the bootstrap's resamples and `max_candidates`;
- `analysis.py`: the benchmark, three cached stages and a score (`evaluate_main`);
- `results-dev.json` and `results-sealed.json`, written here and nowhere else.

The rules:

1. **Frozen first.** Nothing runs (but `--dry-run`) until the tag `trn-nnnn-freeze` is on a commit
   holding `plan.json` and `analysis.py` and no results, and `plan.json`, `analysis.py` and every
   spec file it names are, in the working tree, what they were at the tag.
2. **Every candidate counts.** m is every candidate name ever listed in any committed version of
   `plan.json`, plus the working copy and its `dropped` list; the correction runs over m, the
   untested ones as p = 1. A plan whose m is past `max_candidates` is refused.
3. **The dev run** runs the champion and every candidate on the dev namespace, one child process
   at a time (`experiments.run_measured`, so each run's peak memory is measured), and writes
   `results-dev.json`: each spec's KPI means, each candidate against the champion on the primary
   (the effect, a paired bootstrap p-value and the corrected verdict) and the Pareto front.
4. **The sealed set.** `--promote NAME` runs that candidate and the champion on
   `sealed:TRN-NNNN`, which no dev run may use. Each opening is appended to
   `lab/tournaments/sealed-log.json` before anything runs; a third opening of one tournament is
   refused. Each opening is tested at alpha / 2, Bonferroni over the two it may have.
5. **Cached by stage.** A spec's run has three stages: `analyse` (keyed by the spec's `facts` and
   `detectors`), `profile` (adds `prior`) and `rank` (the whole spec). A stage's key also holds
   the namespace, the sha256 of `analysis.py` and of `inputs.sha256` (when there is one) and the
   cli's own algorithm id, so specs that share the engine facts share one analysis, and profile
   and ranking variants cost seconds. The cache is `TRN-NNNN/.cache/` (git-ignored).
6. **Costed first.** The plan is costed from `cost.analyse_cpu_hours` (each analysis not cached)
   and `cost.spec_cpu_hours` (each spec), both measured, and refused when past `budget.cpu_hours`.
   It runs only in a container whose memory limit is at most `max_mem_mb` (`docker run
   --memory`), unless `--allow-uncapped`.

    python -m rematch_lab.tournament TRN-0001 --dry-run       # m, the freeze, the cost
    python -m rematch_lab.tournament TRN-0001                 # the dev run
    python -m rematch_lab.tournament TRN-0001 --promote NAME  # open the sealed set

Exit status: 0 done, 2 refused (nothing ran), 3 a run failed.
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path
from types import ModuleType
from typing import Any

from . import experiments as ex
from . import stats

LAB_ROOT = ex.LAB_ROOT
TOURNAMENTS = LAB_ROOT / "tournaments"
TRN_ID = re.compile(r"^TRN-(\d{4}|TEST)$")
SEALED_LOG = "sealed-log.json"
MAX_OPENINGS = 2
SEALED_PREFIX = "sealed:"
CACHE = ".cache"
OPENING_ENV = "REMATCH_SEALED_OPENING"
STAGES = ("analyse", "profile", "rank")
# The spec fields each stage reads, on top of the stages before it; rank reads the whole spec.
STAGE_FIELDS = {"analyse": ("facts", "detectors"), "profile": ("prior",)}
CORRECTIONS = ("holm", "bh")
PLAN_FIELDS = (
    "tournament",
    "champion",
    "candidates",
    "kpis",
    "primary",
    "namespaces",
    "alpha",
    "correction",
    "budget",
    "cost",
    "max_candidates",
    "max_mem_mb",
    "bootstrap",
)
RESULTS = ("results-dev.json", "results-sealed.json")


class Refused(RuntimeError):
    """The harness refuses to run: nothing ran."""


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def key_of(data: Any) -> str:
    return sha256(ex.canonical(data).encode("utf-8"))


def resolve(name: str) -> Path:
    """A tournament folder: a path, or an id under lab/tournaments."""
    path = Path(name)
    if path.is_dir():
        return path.resolve()
    if TRN_ID.match(name):
        return TOURNAMENTS / name
    raise Refused(f"no tournament {name}")


def git(trn: Path, *args: str, check: bool = True) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", "-C", str(trn), *args], capture_output=True, text=True, check=check
    )


def repo_root(trn: Path) -> Path:
    out = git(trn, "rev-parse", "--show-toplevel", check=False)
    if out.returncode != 0:
        raise Refused(f"{trn} is not in a git repository")
    return Path(out.stdout.strip())


# ---- the plan -----------------------------------------------------------------------------------


def load_plan(trn: Path) -> dict[str, Any]:
    path = trn / "plan.json"
    if not path.is_file():
        raise Refused(f"{trn.name}: no plan.json")
    return json.loads(path.read_text(encoding="utf-8"))


def senses(plan: dict[str, Any]) -> dict[str, str]:
    return {k["name"]: k["sense"] for k in plan["kpis"]}


def plan_problems(trn: Path, plan: dict[str, Any]) -> list[str]:
    out = [f"plan.json has no {f}" for f in PLAN_FIELDS if f not in plan]
    if out:
        return out
    tid = trn.name
    if plan["tournament"] != tid:
        out.append(f"plan.json names {plan['tournament']}, not its folder {tid}")
    if not plan["candidates"]:
        out.append("plan.json lists no candidate")
    if "champion" in plan["candidates"]:
        out.append("a candidate cannot be called champion")
    kpis = senses(plan)
    if not kpis or any(s not in stats.SENSES for s in kpis.values()):
        out.append("every KPI has a sense, min or max")
    if plan["primary"] not in kpis:
        out.append(f"the primary {plan['primary']} is not a KPI")
    ns = plan["namespaces"]
    if ns.get("sealed") != f"{SEALED_PREFIX}{tid}":
        out.append(f"the sealed namespace is {SEALED_PREFIX}{tid}")
    dev = ns.get("dev", "")
    if not dev or dev.startswith(SEALED_PREFIX):
        out.append("the dev namespace is set and is not a sealed one")
    if plan["correction"] not in CORRECTIONS:
        out.append(f"the correction is one of {', '.join(CORRECTIONS)}")
    if not 0 < plan["alpha"] < 1:
        out.append("alpha lies in (0, 1)")
    for f in ("analyse_cpu_hours", "spec_cpu_hours"):
        if not isinstance(plan["cost"].get(f), (int, float)) or plan["cost"][f] < 0:
            out.append(f"cost.{f} is the measured CPU-hours of one run of that stage")
    if not plan["budget"].get("cpu_hours", 0) > 0:
        out.append("budget.cpu_hours is above 0")
    root = repo_root(trn)
    for name, rel in spec_files(plan).items():
        if not (root / rel).is_file():
            out.append(f"{name}'s spec {rel} is missing")
    m = len(candidates_ever(trn, plan))
    if m > plan["max_candidates"]:
        out.append(
            f"{m} candidates were ever listed, past max_candidates {plan['max_candidates']}"
        )
    return out


def spec_files(plan: dict[str, Any]) -> dict[str, str]:
    """Each spec's file, the champion first."""
    return {"champion": plan["champion"], **plan["candidates"]}


def read_spec(trn: Path, rel: str) -> tuple[dict[str, Any], str]:
    raw = (repo_root(trn) / rel).read_bytes()
    return json.loads(raw), sha256(raw)


def candidates_ever(trn: Path, plan: dict[str, Any] | None = None) -> list[str]:
    """Every candidate name in any committed version of plan.json, the working copy and its
    `dropped` list: the m of the correction (ADR 0120)."""
    names: set[str] = set()
    plans = [plan] if plan is not None else []
    log = git(trn, "log", "--format=%H", "--", "plan.json", check=False)
    for commit in log.stdout.split() if log.returncode == 0 else []:
        shown = git(trn, "show", f"{commit}:./plan.json", check=False)
        if shown.returncode == 0:
            try:
                plans.append(json.loads(shown.stdout))
            except json.JSONDecodeError:
                continue
    for p in plans:
        names |= set(p.get("candidates", {}))
        names |= set(p.get("dropped", []))
    names.discard("champion")
    return sorted(names)


def freeze_tag(trn: Path) -> str:
    return f"{trn.name.lower()}-freeze"


def frozen_problems(trn: Path, plan: dict[str, Any]) -> list[str]:
    """Empty when the plan is frozen before any result (rule 1), as `frozen_before_results` does
    for an experiment."""
    tag = freeze_tag(trn)
    found = git(trn, "rev-parse", "--verify", "-q", f"{tag}^{{commit}}", check=False)
    if found.returncode != 0:
        return [f"{trn.name}: the plan is not frozen (no tag {tag}); commit plan.json and "
                f"analysis.py and tag the commit {tag} before any run"]
    commit = found.stdout.strip()
    listed = git(trn, "ls-tree", "-r", "--name-only", commit, "--", ".").stdout.split()
    names = {line.rsplit("/", 1)[-1] for line in listed}
    out = []
    if not {"plan.json", "analysis.py"} <= names:
        out.append(f"{tag} does not hold plan.json and analysis.py")
    if names & set(RESULTS):
        out.append(f"{tag} already holds results; the plan was not frozen before them")
    root = repo_root(trn)
    paths = [str(trn / "plan.json"), str(trn / "analysis.py")]
    paths += [str(root / rel) for rel in spec_files(plan).values()]
    diff = git(trn, "diff", "--name-only", commit, "--", *paths, check=False)
    changed = [line for line in diff.stdout.splitlines() if line.strip()]
    untracked = git(trn, "ls-files", "--others", "--", *paths, check=False).stdout.split()
    if changed or untracked or diff.returncode != 0:
        out.append(
            f"changed since {tag}: {', '.join(changed + untracked) or 'unknown'}; a frozen plan "
            "does not change (start a new tournament)"
        )
    return out


# ---- the stages ---------------------------------------------------------------------------------


def inputs_hash(trn: Path) -> str | None:
    path = trn / "inputs.sha256"
    return sha256(path.read_bytes()) if path.is_file() else None


def stage_keys(trn: Path, spec: dict[str, Any], namespace: str, build: str) -> dict[str, str]:
    """Each stage's cache key: what that stage reads of the spec, on top of its parent's key."""
    parent = key_of(
        {
            "namespace": namespace,
            "analysis_sha256": ex.analysis_hash(trn),
            "inputs_sha256": inputs_hash(trn),
            "build": build,
        }
    )
    keys = {}
    for stage in STAGES:
        fields = STAGE_FIELDS.get(stage)
        part = spec if fields is None else {f: spec.get(f) for f in fields}
        parent = key_of({"stage": stage, "parent": parent, "spec": part})
        keys[stage] = parent
    return keys


def cache_file(cache: Path, stage: str, key: str) -> Path:
    return cache / f"{stage}-{key}.json"


def build_id() -> str:
    """The cli's own algorithm id (`cli algo show --json`): its facts are what an analysis read."""
    from . import bridge

    return str(bridge.algorithm()["id"])


@dataclass
class Context:
    """What a stage sees: the spec, the namespace and the seeds drawn from it."""

    trn: Path
    tournament: str
    spec: dict[str, Any]
    spec_name: str
    namespace: str

    def seed(self, name: str) -> int:
        return ex.seed(self.namespace, name)


def check_opening(trn: Path, namespace: str, spec_sha: str) -> None:
    """A run on the sealed namespace needs an opening logged for this spec (rule 4)."""
    if not namespace.startswith(SEALED_PREFIX):
        return
    token = os.environ.get(OPENING_ENV, "")
    for entry in load_log(trn.parent / SEALED_LOG):
        if entry["tournament"] != trn.name or f"{trn.name}#{entry['opening']}" != token:
            continue
        if spec_sha in (entry["spec_sha256"], entry["champion_sha256"]):
            return
    raise Refused(f"{namespace} is sealed: only --promote opens it, and logs the opening")


def evaluate_main(module: ModuleType, argv: list[str] | None = None) -> int:
    """The entry point of a tournament's analysis.py: one spec on one namespace, each stage from
    the cache when its key is there. `module` defines `analyse(ctx)`, `profile(ctx, facts)`,
    `rank(ctx, profiles)` (each returning JSON) and `score(ctx, facts, ranked)`, which returns
    `{"units": [...], "kpis": {name: [one value a unit]}, "algorithm_id": ...}`."""
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--spec", required=True, help="the spec file, from the repository root")
    ap.add_argument("--name", required=True)
    ap.add_argument("--namespace", required=True)
    ap.add_argument("--cache", required=True)
    ap.add_argument("--build")
    args = ap.parse_args(argv)
    trn = Path(module.__file__).resolve().parent
    spec, spec_sha = read_spec(trn, args.spec)
    check_opening(trn, args.namespace, spec_sha)
    build = args.build or build_id()
    keys = stage_keys(trn, spec, args.namespace, build)
    cache = Path(args.cache)
    cache.mkdir(parents=True, exist_ok=True)
    ctx = Context(trn, trn.name, spec, args.name, args.namespace)
    done: dict[str, Any] = {}
    cached: dict[str, bool] = {}
    for stage in STAGES:
        path = cache_file(cache, stage, keys[stage])
        if path.is_file():
            done[stage] = json.loads(path.read_text(encoding="utf-8"))
            cached[stage] = True
            continue
        fn = getattr(module, stage)
        done[stage] = fn(ctx) if stage == "analyse" else fn(ctx, done[STAGES[STAGES.index(stage) - 1]])
        cached[stage] = False
        tmp = path.with_suffix(f".{os.getpid()}.tmp")
        tmp.write_text(ex.canonical(done[stage]), encoding="utf-8")
        tmp.replace(path)
    scored = module.score(ctx, done["analyse"], done["rank"])
    units = list(scored["units"])
    for name, values in scored["kpis"].items():
        if len(values) != len(units):
            raise SystemExit(f"{name}: {len(values)} values for {len(units)} units")
    ex.write_results(
        args.out,
        {
            "tournament": trn.name,
            "spec": args.name,
            "spec_sha256": spec_sha,
            "namespace": args.namespace,
            "build": build,
            "algorithm_id": scored.get("algorithm_id"),
            "units": units,
            "kpis": scored["kpis"],
            "stages": {s: {"key": keys[s], "cached": cached[s]} for s in STAGES},
        },
    )
    return 0


# ---- the runs -----------------------------------------------------------------------------------


def container_memory_mb() -> float | None:
    """This container's memory limit in MB (cgroup v2, then v1), or None when there is none."""
    for path in ("/sys/fs/cgroup/memory.max", "/sys/fs/cgroup/memory/memory.limit_in_bytes"):
        try:
            text = Path(path).read_text(encoding="ascii").strip()
        except OSError:
            continue
        if text == "max" or not text.isdigit() or int(text) >= 1 << 60:
            return None
        return int(text) / (1024 * 1024)
    return None


def plan_cost(
    plan: dict[str, Any], keys: dict[str, dict[str, str]], cache: Path
) -> tuple[float, int]:
    """The plan's CPU-hours (rule 6) and the number of analyses it must run."""
    analyses = {k["analyse"] for k in keys.values()}
    todo = [k for k in sorted(analyses) if not cache_file(cache, "analyse", k).is_file()]
    hours = len(todo) * plan["cost"]["analyse_cpu_hours"] + len(keys) * plan["cost"]["spec_cpu_hours"]
    return round(hours, 6), len(todo)


def run_spec(
    trn: Path,
    plan: dict[str, Any],
    name: str,
    namespace: str,
    cache: Path,
    build: str,
    env: dict[str, str],
    hours: float,
) -> tuple[dict[str, Any], float | None]:
    """One spec's run in its own process (`run_measured`): its results and peak memory."""
    slowdown = float(os.environ.get("ARENA_SLOWDOWN", "1"))
    timeout = max(120.0, hours * 3600 * ex.DEFAULT_CAP * slowdown)
    flags = ["--spec", spec_files(plan)[name], "--name", name, "--namespace", namespace,
             "--cache", str(cache), "--build", build]
    with tempfile.TemporaryDirectory() as out:
        try:
            raw, peak = ex.run_measured(trn, Path(out), flags, env, timeout)
        except subprocess.TimeoutExpired as e:
            raise RuntimeError(f"{name}: stopped at {timeout / 60:.0f} minutes") from e
        except subprocess.CalledProcessError as e:
            tail = (e.stderr or "").strip().splitlines()
            raise RuntimeError(f"{name}: exited with {e.returncode}: {tail[-1] if tail else ''}") from e
    return json.loads(raw), peak


def run_all(
    trn: Path,
    plan: dict[str, Any],
    names: list[str],
    namespace: str,
    cache: Path,
    build: str,
    *,
    env: dict[str, str] | None = None,
    allow_uncapped: bool = False,
    max_cpu_hours: float | None = None,
) -> tuple[dict[str, dict[str, Any]], list[dict[str, Any]], float]:
    """Costs, then runs `names` one at a time on `namespace`: each one's results, the runs (peak
    memory and stages) and the planned CPU-hours. Refused before anything runs when past budget
    or without a memory cap."""
    keys = {}
    for name in names:
        spec, _ = read_spec(trn, spec_files(plan)[name])
        keys[name] = stage_keys(trn, spec, namespace, build)
    hours, analyses = plan_cost(plan, keys, cache)
    budget = plan["budget"]["cpu_hours"]
    if max_cpu_hours is not None:
        budget = min(budget, max_cpu_hours)
    if hours > budget:
        raise Refused(f"the plan needs {hours:g} CPU-hours, past its budget of {budget:g}; "
                      "nothing ran")
    limit = container_memory_mb()
    if not allow_uncapped and (limit is None or limit > plan["max_mem_mb"]):
        raise Refused(
            f"run it in a container capped at {plan['max_mem_mb']} MB (docker run "
            f"--memory={plan['max_mem_mb']}m); this one's limit is "
            f"{'none' if limit is None else f'{limit:.0f} MB'}"
        )
    results: dict[str, dict[str, Any]] = {}
    runs: list[dict[str, Any]] = []
    left = analyses
    for name in names:
        fresh = not cache_file(cache, "analyse", keys[name]["analyse"]).is_file()
        share = plan["cost"]["spec_cpu_hours"] + (plan["cost"]["analyse_cpu_hours"] if fresh else 0)
        left -= int(fresh)
        out, peak = run_spec(trn, plan, name, namespace, cache, build, env or {}, share)
        results[name] = out
        runs.append(
            {
                "spec": name,
                "peak_mem_mb": None if peak is None else round(peak, 1),
                "stages": {s: ("cached" if v["cached"] else "ran") for s, v in out["stages"].items()},
            }
        )
        if peak is not None and peak > plan["max_mem_mb"] * ex.PEAK_SLACK:
            runs[-1]["note"] = f"peaked past max_mem_mb {plan['max_mem_mb']}"
    return results, runs, hours


def paired(results: dict[str, dict[str, Any]]) -> None:
    units = results["champion"]["units"]
    for name, r in results.items():
        if r["units"] != units:
            raise SystemExit(f"{name} did not run the champion's units in their order")


def mean(xs: list[float]) -> float:
    return sum(xs) / len(xs) if xs else 0.0


def summarise(results: dict[str, dict[str, Any]], plan: dict[str, Any]) -> dict[str, Any]:
    return {
        name: {
            "spec_sha256": r["spec_sha256"],
            "algorithm_id": r["algorithm_id"],
            "units": len(r["units"]),
            "kpis": {k: round(mean(r["kpis"][k]), 6) for k in senses(plan)},
        }
        for name, r in results.items()
    }


def compare(
    results: dict[str, dict[str, Any]],
    plan: dict[str, Any],
    names: list[str],
    *,
    stage: str,
    alpha: float,
    m: int,
) -> dict[str, Any]:
    """Each candidate against the champion on the primary: the mean paired effect, its bootstrap
    p-value and the corrected verdict over m. A candidate passes when it is rejected and better."""
    primary = plan["primary"]
    sense = senses(plan)[primary]
    champ = results["champion"]["kpis"][primary]
    rows = []
    for name in names:
        cand = results[name]["kpis"][primary]
        effect = mean(cand) - mean(champ)
        p = stats.paired_bootstrap_p(
            cand, champ, seed=ex.seed(plan["tournament"], f"{stage}/bootstrap/{name}"),
            n=int(plan["bootstrap"]["n"]),
        )
        rows.append((name, effect, p))
    correct = stats.holm if plan["correction"] == "holm" else stats.bh
    rejected = correct([p for _, _, p in rows], alpha, m)
    out = {}
    for (name, effect, p), rej in zip(rows, rejected, strict=True):
        better = effect > 0 if sense == "max" else effect < 0
        out[name] = {
            "effect": round(effect, 6),
            "p": round(p, 6),
            "rejected": rej,
            "direction": "none" if effect == 0 else ("better" if better else "worse"),
            "passes": rej and better and effect != 0,
        }
    return out


def pareto(summary: dict[str, Any], plan: dict[str, Any]) -> list[str]:
    names = list(summary)
    front = stats.pareto_front([summary[n]["kpis"] for n in names], senses(plan))
    return [names[i] for i in front]


# ---- the sealed log ------------------------------------------------------------------------------


def load_log(path: Path) -> list[dict[str, Any]]:
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else []


def openings(trn: Path) -> list[dict[str, Any]]:
    return [e for e in load_log(trn.parent / SEALED_LOG) if e["tournament"] == trn.name]


# ---- the commands -------------------------------------------------------------------------------


def preflight(trn: Path, *, need_frozen: bool) -> dict[str, Any]:
    plan = load_plan(trn)
    problems = plan_problems(trn, plan)
    if need_frozen:
        problems += frozen_problems(trn, plan)
    if problems:
        raise Refused("; ".join(problems))
    return plan


def dev(trn: Path, args: argparse.Namespace) -> dict[str, Any]:
    plan = preflight(trn, need_frozen=not args.dry_run)
    cache = args.cache or trn / CACHE
    build = args.build or build_id()
    names = list(spec_files(plan))
    ever = candidates_ever(trn, plan)
    report: dict[str, Any] = {"tournament": trn.name, "stage": "dev", "m": len(ever)}
    if args.dry_run:
        keys = {}
        for name in names:
            spec, _ = read_spec(trn, spec_files(plan)[name])
            keys[name] = stage_keys(trn, spec, plan["namespaces"]["dev"], build)
        hours, analyses = plan_cost(plan, keys, cache)
        frozen = frozen_problems(trn, plan)
        return {**report, "cpu_hours": hours, "analyses": analyses, "frozen": not frozen,
                "problems": frozen, "candidates_ever": ever}
    results, runs, hours = run_all(
        trn, plan, names, plan["namespaces"]["dev"], cache, build,
        allow_uncapped=args.allow_uncapped, max_cpu_hours=args.max_cpu_hours,
    )
    paired(results)
    summary = summarise(results, plan)
    comparisons = compare(results, plan, names[1:], stage="dev", alpha=plan["alpha"], m=len(ever))
    out = {
        "tournament": trn.name,
        "stage": "dev",
        "namespace": plan["namespaces"]["dev"],
        "plan_sha256": sha256((trn / "plan.json").read_bytes()),
        "analysis_sha256": ex.analysis_hash(trn),
        "build": build,
        "m": len(ever),
        "candidates_ever": ever,
        "correction": plan["correction"],
        "alpha": plan["alpha"],
        "primary": plan["primary"],
        "senses": senses(plan),
        "specs": summary,
        "comparisons": comparisons,
        "pareto": pareto(summary, plan),
        "screened_in": sorted(n for n, c in comparisons.items() if c["passes"]),
    }
    (trn / "results-dev.json").write_text(ex.canonical(out), encoding="utf-8")
    return {**report, "cpu_hours": hours, "runs": runs, "results": out}


def promote(trn: Path, args: argparse.Namespace) -> dict[str, Any]:
    plan = preflight(trn, need_frozen=True)
    name = args.promote
    if name not in plan["candidates"]:
        raise Refused(f"{name} is not a candidate of {trn.name}")
    dev_path = trn / "results-dev.json"
    if not dev_path.is_file():
        raise Refused(f"{trn.name}: no results-dev.json; the dev run chooses what to promote")
    dev_results = json.loads(dev_path.read_text(encoding="utf-8"))
    if dev_results.get("plan_sha256") != sha256((trn / "plan.json").read_bytes()):
        raise Refused(f"{trn.name}: results-dev.json is not of this plan")
    log_path = trn.parent / SEALED_LOG
    log = load_log(log_path)
    done = [e for e in log if e["tournament"] == trn.name]
    if len(done) >= MAX_OPENINGS:
        raise Refused(f"{trn.name}'s sealed set was opened {len(done)} times, its most")
    namespace = plan["namespaces"]["sealed"]
    build = args.build or build_id()
    cache = args.cache or trn / CACHE
    _, spec_sha = read_spec(trn, plan["candidates"][name])
    _, champ_sha = read_spec(trn, plan["champion"])
    entry = {
        "tournament": trn.name,
        "opening": len(done) + 1,
        "candidate": name,
        "spec_sha256": spec_sha,
        "champion_sha256": champ_sha,
        "namespace": namespace,
        "plan_sha256": dev_results["plan_sha256"],
        "date": args.date,
    }
    # The budget and the memory cap are checked before the opening is logged, so a refused plan
    # spends no opening; once logged, an opening counts whatever the run does.
    keys = {}
    for n in ("champion", name):
        spec, _ = read_spec(trn, spec_files(plan)[n])
        keys[n] = stage_keys(trn, spec, namespace, build)
    hours, _ = plan_cost(plan, keys, cache)
    if hours > plan["budget"]["cpu_hours"]:
        raise Refused(f"the opening needs {hours:g} CPU-hours, past the budget; nothing ran")
    limit = container_memory_mb()
    if not args.allow_uncapped and (limit is None or limit > plan["max_mem_mb"]):
        raise Refused(f"run it in a container capped at {plan['max_mem_mb']} MB")
    log_path.parent.mkdir(parents=True, exist_ok=True)
    log_path.write_text(ex.canonical([*log, entry]), encoding="utf-8")
    env = {OPENING_ENV: f"{trn.name}#{entry['opening']}"}
    results, runs, hours = run_all(
        trn, plan, ["champion", name], namespace, cache, build, env=env,
        allow_uncapped=args.allow_uncapped,
    )
    paired(results)
    summary = summarise(results, plan)
    alpha = plan["alpha"] / MAX_OPENINGS
    comparison = compare(results, plan, [name], stage=f"sealed/{entry['opening']}", alpha=alpha, m=1)
    sealed_path = trn / "results-sealed.json"
    sealed = (
        json.loads(sealed_path.read_text(encoding="utf-8"))
        if sealed_path.is_file()
        else {"tournament": trn.name, "openings": []}
    )
    sealed["openings"].append(
        {
            **entry,
            "alpha": alpha,
            "primary": plan["primary"],
            "specs": summary,
            "comparison": comparison[name],
            "passes": comparison[name]["passes"],
        }
    )
    sealed_path.write_text(ex.canonical(sealed), encoding="utf-8")
    return {"tournament": trn.name, "stage": "sealed", "opening": entry["opening"],
            "cpu_hours": hours, "runs": runs, "results": sealed["openings"][-1]}


def render(report: dict[str, Any]) -> str:
    lines = [f"## Tournament {report['tournament']} ({report['stage']})", ""]
    if "m" in report:
        lines.append(f"- m, every candidate ever listed: {report['m']}")
    if "cpu_hours" in report:
        lines.append(f"- planned CPU-hours: {report['cpu_hours']:g}")
    for p in report.get("problems", []):
        lines.append(f"- Problem: {p}")
    for r in report.get("runs", []):
        stages = ", ".join(f"{s} {v}" for s, v in r["stages"].items())
        peak = "not recorded" if r["peak_mem_mb"] is None else f"{r['peak_mem_mb']:g} MB"
        lines.append(f"- {r['spec']}: {stages}; peak {peak}{'; ' + r['note'] if 'note' in r else ''}")
    res = report.get("results")
    if res and "comparisons" in res:
        lines += ["", "| Candidate | Effect | p | Rejected | Passes |", "|---|---|---|---|---|"]
        for n, c in res["comparisons"].items():
            lines.append(f"| {n} | {c['effect']:+.4f} | {c['p']:.4f} | {c['rejected']} | {c['passes']} |")
        lines += ["", f"Pareto front: {', '.join(res['pareto'])}"]
    elif res:
        c = res["comparison"]
        lines.append(f"- sealed opening {res['opening']}: effect {c['effect']:+.4f}, p {c['p']:.4f} "
                     f"at alpha {res['alpha']:g}, passes: {res['passes']}")
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m rematch_lab.tournament")
    ap.add_argument("tournament", help="TRN-NNNN, or a tournament folder")
    ap.add_argument("--dry-run", action="store_true", help="m, the freeze and the cost; run nothing")
    ap.add_argument("--promote", metavar="CANDIDATE", help="open the sealed set for this candidate")
    ap.add_argument("--cache", type=Path, help="the stage cache (default TRN-NNNN/.cache)")
    ap.add_argument("--build", help="the cli's algorithm id (default: cli algo show --json)")
    ap.add_argument("--max-cpu-hours", type=float, help="a budget below the plan's")
    ap.add_argument("--allow-uncapped", action="store_true", help="run without a memory cap")
    ap.add_argument("--date", default=dt.datetime.now(dt.UTC).date().isoformat())
    ap.add_argument("--json", type=Path, help="write the report as JSON")
    args = ap.parse_args(argv)
    try:
        trn = resolve(args.tournament)
        report = promote(trn, args) if args.promote else dev(trn, args)
    except Refused as e:
        print(f"refused: {e}", file=sys.stderr)
        return 2
    except RuntimeError as e:
        print(f"a run failed: {e}", file=sys.stderr)
        return 3
    print(render(report))
    if args.json:
        args.json.write_text(ex.canonical(report), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
