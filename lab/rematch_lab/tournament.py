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

1. **Frozen first.** Nothing runs (but `--dry-run`), through the harness or `analysis.py` by
   hand, until the tag `trn-nnnn-freeze` is on a commit holding `plan.json` and `analysis.py` and
   no results; no commit that ever added results (on any branch) comes before it; `plan.json`,
   `analysis.py`, every spec file and every `inputs` file are, in the working tree, what they were
   at the tag; every result already written names the tag's commit (`freeze_commit`); and the
   tag is on origin at that same commit (origin is the record; an unreachable origin refuses).
   `gates.py freezes` checks the committed results the same way in CI.
2. **Every candidate counts.** m is every candidate name ever listed in any committed version of
   `plan.json` on any branch, followed through renames, plus the working copy and its `dropped`
   list; the correction runs over m, the untested ones as p = 1. A plan whose m is past
   `max_candidates` is refused, and so is a dev or sealed namespace that any other tournament's
   plan (in the working tree or the history) has used.
3. **The dev run** runs the champion and every candidate on the dev namespace, one child process
   at a time (`experiments.run_measured`, so each run's peak memory is measured), and writes
   `results-dev.json`: each spec's KPI means, each candidate against the champion on the primary
   (the effect, a paired bootstrap p-value and the corrected verdict) and the Pareto front.
4. **The sealed set.** `--promote NAME` runs that candidate and the champion on
   `sealed:TRN-NNNN`, which no dev run may use. Under a lock (`sealed-log.json.lock`, created
   with O_EXCL), each opening is appended to `lab/tournaments/sealed-log.json` before anything
   runs. The openings are counted from that file, every version of it in the git history (all
   branches) and every `results-sealed.json` of the tournament, now or in the history, so a
   deleted or reverted log resets nothing; a third opening is refused. Each spec's run gets a
   one-time token bound to the tournament, the opening, the namespace and the spec's sha256, and
   spends it before it runs, with the library and the cli build the opening logged. The opening
   is committed to the log and runs only once origin has it; `gates.py freezes` fails a
   tournament with more than two openings in the history. Each opening is tested at alpha / 2, Bonferroni over the two.
5. **Cached by stage.** A spec's run has three stages, each keyed by what it reads:
   `analyse` by every spec field the harness does not know to be read only later (`name`,
   `prior`, `flag` and `excess` are read after the analysis; today no other field exists, since
   `PipelineSpec` refuses unknown ones, and any field it gains joins this key until it is listed
   as later), `profile` by those plus `prior`, `flag` and `excess` (the estimates read all three,
   `flag_family` and the excess rule included), and `rank` by the whole spec. The analysis stage
   sees only its own part of the spec (`Context.spec`), so it cannot depend on anything else:
   it runs the champion's analysis (no `pipeline` in the request). Every key also holds the
   namespace, the sha256 of `analysis.py`, of `inputs.sha256` (when there is one), of every file
   the plan lists in `inputs`, of the lab's own library (`rematch_lab/*.py`), and the cli's
   algorithm id. Specs share one analysis; the cache is `TRN-NNNN/.cache/` (git-ignored). A
   cached profile carries the algorithm id of the spec that computed it; the rank stamps each
   spec's own.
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
import secrets
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path
from types import ModuleType
from typing import Any

from . import experiments as ex
from . import gates, ns2, stats

LAB_ROOT = ex.LAB_ROOT
LIBRARY = Path(__file__).resolve().parent
TOURNAMENTS = LAB_ROOT / "tournaments"
TRN_ID = re.compile(r"^TRN-(\d{4}|TEST)$")
SEALED_LOG = "sealed-log.json"
MAX_OPENINGS = 2
SEALED_PREFIX = "sealed:"
CACHE = ".cache"
OPENING_ENV = "REMATCH_SEALED_OPENING"
LOCK = "sealed-log.json.lock"
DEV_LOG = gates.DEV_LOG
DEV_LOCK = "dev-log.json.lock"
TOKENS = ".openings"
TOKEN = re.compile(r"^[0-9a-f]{32}$")
STAGES = ("analyse", "profile", "rank")
# The PipelineSpec fields read only after the analysis (ADR 0120): the profile reads the prior,
# the flagging rule (flag_family) and the excess rule; the name only stamps the algorithm id.
# Every other field is the analysis's (rule 5).
PROFILE_FIELDS = ("prior", "flag", "excess")
AFTER_ANALYSIS = ("name", *PROFILE_FIELDS)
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
# KPIs the harness computes itself from a spec's analysis and ranking, for a plan that names them
# and a `score` that leaves them out: name -> (sense, hook(facts, ranked, units) -> one value a
# unit). `ns2` is T2's (lab/benchmarks/ns2/DESIGN.md): the analysis returns `ns2-facts-v1`.
KPI_HOOKS = {
    ns2.KPI: (ns2.SENSE, ns2.kpi),
    ns2.COVERAGE_KPI: ("max", ns2.coverage_kpi),
}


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
    out += hook_problems(plan)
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
    for rel in plan.get("inputs", []):
        if not (root / rel).is_file():
            out.append(f"the input {rel} is missing")
    for ns, others in namespace_clashes(trn, plan).items():
        out.append(
            f"the namespace {ns} was used by {', '.join(sorted(others))}; a tournament draws "
            "fresh seeds"
        )
    m = len(candidates_ever(trn, plan))
    if m > plan["max_candidates"]:
        out.append(
            f"{m} candidates were ever listed, past max_candidates {plan['max_candidates']}"
        )
    return out


def hook_problems(plan: dict[str, Any]) -> list[str]:
    """A KPI the harness computes (`KPI_HOOKS`) keeps its own sense."""
    return [
        f"the KPI {name} is the harness's, and its sense is {KPI_HOOKS[name][0]}"
        for name, sense in senses(plan).items()
        if name in KPI_HOOKS and sense != KPI_HOOKS[name][0]
    ]


def hooked_kpis(
    plan: dict[str, Any], scored: dict[str, Any], facts: Any, ranked: Any
) -> dict[str, list[float]]:
    """The score's KPIs, plus each hooked KPI the plan names and the score left out, computed
    on the score's units in their order. Every KPI of the plan then has a value a unit."""
    kpis = dict(scored["kpis"])
    units = list(scored["units"])
    for name in senses(plan):
        if name not in kpis and name in KPI_HOOKS:
            kpis[name] = KPI_HOOKS[name][1](facts, ranked, units)
    missing = [name for name in senses(plan) if name not in kpis]
    if missing:
        raise SystemExit(f"the score gives no values for the plan's KPIs {', '.join(missing)}")
    return kpis


def spec_files(plan: dict[str, Any]) -> dict[str, str]:
    """Each spec's file, the champion first."""
    return {"champion": plan["champion"], **plan["candidates"]}


def read_spec(trn: Path, rel: str) -> tuple[dict[str, Any], str]:
    raw = (repo_root(trn) / rel).read_bytes()
    return json.loads(raw), sha256(raw)


def history(cwd: Path, path: str, *, follow: bool) -> list[tuple[str, str]]:
    """(commit, path from the repository root) of every commit on any branch that touched `path`
    (relative to `cwd`; a glob is allowed), followed through renames with `follow`."""
    args = ["log", "--all", "--format=%x00%H", "--name-only"]
    if follow:
        args.append("--follow")
    out = git(cwd, *args, "--", path, check=False)
    found = []
    for chunk in out.stdout.split("\x00") if out.returncode == 0 else []:
        lines = [line.strip() for line in chunk.splitlines() if line.strip()]
        if len(lines) >= 2:
            found += [(lines[0], name) for name in lines[1:]]
    return found


def shown_json(cwd: Path, commit: str, path: str) -> Any:
    shown = git(cwd, "show", f"{commit}:{path}", check=False)
    if shown.returncode != 0:
        return None
    try:
        return json.loads(shown.stdout)
    except json.JSONDecodeError:
        return None


def plans_in_history(trn: Path) -> list[dict[str, Any]]:
    """Every version of this tournament's plan.json: on any branch, through renames."""
    plans = []
    for commit, path in history(trn, "plan.json", follow=True):
        plan = shown_json(trn, commit, path)
        if isinstance(plan, dict):
            plans.append(plan)
    return plans


def candidates_ever(trn: Path, plan: dict[str, Any] | None = None) -> list[str]:
    """Every candidate name in any committed version of plan.json (any branch, through renames),
    the working copy and its `dropped` list: the m of the correction (ADR 0120)."""
    names: set[str] = set()
    for p in ([plan] if plan is not None else []) + plans_in_history(trn):
        names |= set(p.get("candidates", {}))
        names |= set(p.get("dropped", []))
    names.discard("champion")
    return sorted(names)


def namespace_clashes(trn: Path, plan: dict[str, Any]) -> dict[str, set[str]]:
    """This plan's namespaces that another tournament's plan has used: any plan.json under the
    tournaments folder, now or in any commit on any branch."""
    mine = {v for v in plan.get("namespaces", {}).values() if v}
    others: list[dict[str, Any]] = []
    root = trn.parent
    for path in sorted(root.glob("*/plan.json")):
        try:
            others.append(json.loads(path.read_text(encoding="utf-8")))
        except (OSError, json.JSONDecodeError):
            continue
    for commit, path in history(root, "*/plan.json", follow=False):
        other = shown_json(root, commit, path)
        if isinstance(other, dict):
            others.append(other)
    out: dict[str, set[str]] = {}
    for other in others:
        tid = other.get("tournament")
        if tid == trn.name or not isinstance(other.get("namespaces"), dict):
            continue
        for ns in mine & set(other["namespaces"].values()):
            out.setdefault(ns, set()).add(str(tid))
    return out


def freeze_tag(trn: Path) -> str:
    return f"{trn.name.lower()}-freeze"


def tag_commit(trn: Path) -> str | None:
    found = git(trn, "rev-parse", "--verify", "-q", f"{freeze_tag(trn)}^{{commit}}", check=False)
    return found.stdout.strip() if found.returncode == 0 else None


def recorded_freezes(trn: Path) -> set[str]:
    """The freeze commits that results already written name: results-dev.json, the openings."""
    out = set()
    path = trn / "results-dev.json"
    if path.is_file():
        try:
            out.add(json.loads(path.read_text(encoding="utf-8")).get("freeze_commit"))
        except json.JSONDecodeError:
            out.add("unreadable results-dev.json")
    out |= {e.get("freeze_commit") for e in all_openings(trn)}
    out |= {e.get("freeze_commit") for e in dev_entries(trn)}
    log = trn / DEV_LOG
    if log.is_file():
        out |= {e.get("freeze_commit") for e in json.loads(log.read_text(encoding="utf-8"))}
    return out


def dev_entries(trn: Path) -> list[dict[str, Any]]:
    """Every dev-log entry of this tournament in any commit on any branch (origin's, fetched)."""
    return gates.dev_log_entries(trn.parent).get(trn.name, [])


def frozen_problems(trn: Path, plan: dict[str, Any]) -> list[str]:
    """Empty when the plan is frozen before any result (rule 1), as `frozen_before_results` and
    `history_problems` do for an experiment."""
    tag = freeze_tag(trn)
    commit = tag_commit(trn)
    if commit is None:
        return [f"{trn.name}: the plan is not frozen (no tag {tag}); commit plan.json and "
                f"analysis.py and tag the commit {tag} before any run"]
    listed = git(trn, "ls-tree", "-r", "--name-only", commit, "--", ".").stdout.split()
    names = {line.rsplit("/", 1)[-1] for line in listed}
    out = []
    if not {"plan.json", "analysis.py"} <= names:
        out.append(f"{tag} does not hold plan.json and analysis.py")
    if names & set(RESULTS):
        out.append(f"{tag} already holds results; the plan was not frozen before them")
    # No commit that added results, on any branch, may come before the freeze.
    out += gates.results_before_freeze(trn, commit)
    moved = recorded_freezes(trn) - {commit}
    if moved:
        out.append(
            f"{tag} is on {commit[:12]}, but results were written under "
            f"{', '.join(sorted(str(m)[:12] for m in moved))}: the freeze tag moved after results"
        )
    root = repo_root(trn)
    paths = [str(trn / "plan.json"), str(trn / "analysis.py")]
    paths += [str(root / rel) for rel in spec_files(plan).values()]
    paths += [str(root / rel) for rel in plan.get("inputs", [])]
    diff = git(trn, "diff", "--name-only", commit, "--", *paths, check=False)
    changed = [line for line in diff.stdout.splitlines() if line.strip()]
    untracked = git(trn, "ls-files", "--others", "--", *paths, check=False).stdout.split()
    if changed or untracked or diff.returncode != 0:
        out.append(
            f"changed since {tag}: {', '.join(changed + untracked) or 'unknown'}; a frozen plan "
            "does not change (start a new tournament)"
        )
    return out


def fetch_origin(trn: Path) -> None:
    done = git(trn, "fetch", "-q", "--tags", "origin", check=False)
    if done.returncode != 0:
        raise Refused(f"origin is unreachable ({done.stderr.strip()[:160]}); origin is the record")


def origin_problems(trn: Path) -> list[str]:
    """Origin is the record (as experiments' pushed freeze tags are): the freeze tag is on origin,
    at the commit it is on here."""
    tag = freeze_tag(trn)
    done = git(trn, "ls-remote", "--tags", "origin", f"refs/tags/{tag}", f"refs/tags/{tag}^{{}}",
               check=False)
    if done.returncode != 0:
        return [f"origin is unreachable ({done.stderr.strip()[:160]}); origin is the record"]
    refs = dict(reversed(line.split("\t", 1)) for line in done.stdout.splitlines() if "\t" in line)
    remote = refs.get(f"refs/tags/{tag}^{{}}") or refs.get(f"refs/tags/{tag}")
    local = tag_commit(trn)
    if remote is None:
        return [f"{tag} is not on origin; push it (git push origin {tag}) before any run"]
    if remote != local:
        return [f"{tag} is on {str(local)[:12]} here but on {remote[:12]} on origin: the freeze "
                "moved; origin's is the record"]
    return []


# ---- the stages ---------------------------------------------------------------------------------


def inputs_hash(trn: Path) -> str | None:
    path = trn / "inputs.sha256"
    return sha256(path.read_bytes()) if path.is_file() else None


def library_sha256() -> str:
    """The lab's own code (`rematch_lab/*.py`): the bridge and the harness feed every stage."""
    files = sorted(LIBRARY.glob("*.py"))
    return key_of({f.name: sha256(f.read_bytes()) for f in files})


def plan_inputs(trn: Path, plan: dict[str, Any]) -> dict[str, str | None]:
    """Each data file the plan lists in `inputs` (from the repository root) and its sha256."""
    root = repo_root(trn)
    return {
        rel: sha256((root / rel).read_bytes()) if (root / rel).is_file() else None
        for rel in plan.get("inputs", [])
    }


def analyse_part(spec: dict[str, Any]) -> dict[str, Any]:
    """The part of a spec the analysis may read: every field not known to be read later."""
    return {k: v for k, v in spec.items() if k not in AFTER_ANALYSIS}


def stage_view(spec: dict[str, Any], stage: str) -> dict[str, Any]:
    if stage == "analyse":
        return analyse_part(spec)
    if stage == "profile":
        return {**analyse_part(spec), **{f: spec.get(f) for f in PROFILE_FIELDS}}
    return spec


def stage_keys(
    trn: Path, plan: dict[str, Any], spec: dict[str, Any], namespace: str, build: str
) -> dict[str, str]:
    """Each stage's cache key: what that stage reads of the spec, on top of its parent's key."""
    parent = key_of(
        {
            "namespace": namespace,
            "analysis_sha256": ex.analysis_hash(trn),
            "inputs_sha256": inputs_hash(trn),
            "inputs": plan_inputs(trn, plan),
            "library": library_sha256(),
            "build": build,
        }
    )
    keys = {}
    for stage in STAGES:
        parent = key_of({"stage": stage, "parent": parent, "spec": stage_view(spec, stage)})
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
    """What a stage sees: its view of the spec (the analysis sees only `analyse_part`), the
    namespace and the seeds drawn from it, and the plan's input files."""

    trn: Path
    tournament: str
    spec: dict[str, Any]
    spec_name: str
    namespace: str
    inputs: tuple[str, ...] = ()

    def seed(self, name: str) -> int:
        return ex.seed(self.namespace, name)

    def input(self, rel: str) -> Path:
        """A data file the plan lists in `inputs` (so it is in every key and frozen)."""
        if rel not in self.inputs:
            raise SystemExit(f"{rel} is not in the plan's inputs")
        return repo_root(self.trn) / rel


def issue_token(trn: Path, entry: dict[str, Any], spec_sha: str) -> str:
    """A one-time token for one spec's run of one logged opening (rule 4)."""
    folder = trn / TOKENS
    folder.mkdir(parents=True, exist_ok=True)
    token = secrets.token_hex(16)
    fd = os.open(folder / f"{token}.json", os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(ex.canonical({
            "tournament": trn.name,
            "opening": entry["opening"],
            "namespace": entry["namespace"],
            "spec_sha256": spec_sha,
        }))
    return token


def check_opening(
    trn: Path, namespace: str, spec_sha: str, token: str | None, build: str | None = None
) -> None:
    """A run on the sealed namespace spends a token issued for this tournament, opening,
    namespace and spec, whose opening is logged (rule 4), with the lab library and the cli build
    the opening logged. A token is good for one run."""
    if token is None:
        if namespace.startswith(SEALED_PREFIX):
            raise Refused(f"{namespace} is sealed: only --promote opens it, and logs the opening")
        return
    path = trn / TOKENS / f"{token}.json"
    if not TOKEN.match(token) or not path.is_file():
        raise Refused("the sealed set's token is unknown or spent: only --promote opens it")
    grant = json.loads(path.read_text(encoding="utf-8"))
    if (grant["tournament"], grant["namespace"], grant["spec_sha256"]) != (
        trn.name, namespace, spec_sha
    ):
        raise Refused("the sealed set's token is for another tournament, namespace or spec")
    logged = [
        e for e in all_openings(trn)
        if e["opening"] == grant["opening"] and e["namespace"] == namespace
        and spec_sha in (e["spec_sha256"], e["champion_sha256"])
    ]
    if not logged:
        raise Refused("the sealed set's token names no logged opening")
    if logged[0].get("library_sha256") != library_sha256() or logged[0].get("build") != build:
        raise Refused(
            "the sealed set runs only with the lab library and the cli its opening logged"
        )
    try:
        path.unlink()
    except FileNotFoundError as e:
        raise Refused("the sealed set's token was spent by another run") from e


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
    args = ap.parse_args(argv)
    trn = Path(module.__file__).resolve().parent
    try:
        plan = load_plan(trn)
        problems = plan_problems(trn, plan) + frozen_problems(trn, plan)
        problems = problems or origin_problems(trn)
        if problems:
            raise Refused("; ".join(problems))
        if args.spec not in spec_files(plan).values():
            raise Refused(f"{args.spec} is not a spec of the plan")
        spec, spec_sha = read_spec(trn, args.spec)
        build = build_id()  # from the cli itself, never a flag
        check_opening(trn, args.namespace, spec_sha, os.environ.get(OPENING_ENV) or None, build)
    except Refused as e:
        print(f"refused: {e}", file=sys.stderr)
        return 2
    keys = stage_keys(trn, plan, spec, args.namespace, build)
    cache = Path(args.cache)
    cache.mkdir(parents=True, exist_ok=True)
    inputs = tuple(plan.get("inputs", []))
    done: dict[str, Any] = {}
    cached: dict[str, bool] = {}
    for stage in STAGES:
        path = cache_file(cache, stage, keys[stage])
        if path.is_file():
            done[stage] = json.loads(path.read_text(encoding="utf-8"))
            cached[stage] = True
            continue
        fn = getattr(module, stage)
        # The analysis sees only its part; the profile needs a whole spec for the cli, and its
        # key leaves out only the name, which stamps the algorithm id and nothing else.
        view = analyse_part(spec) if stage == "analyse" else spec
        ctx = Context(trn, trn.name, view, args.name, args.namespace, inputs)
        done[stage] = fn(ctx) if stage == "analyse" else fn(ctx, done[STAGES[STAGES.index(stage) - 1]])
        cached[stage] = False
        tmp = path.with_suffix(f".{os.getpid()}.tmp")
        tmp.write_text(ex.canonical(done[stage]), encoding="utf-8")
        tmp.replace(path)
    ctx = Context(trn, trn.name, spec, args.name, args.namespace, inputs)
    scored = module.score(ctx, done["analyse"], done["rank"])
    units = list(scored["units"])
    kpis = hooked_kpis(plan, scored, done["analyse"], done["rank"])
    for name, values in kpis.items():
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
            "kpis": kpis,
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
             "--cache", str(cache)]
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
    env: Any = None,
    allow_uncapped: bool = False,
    max_cpu_hours: float | None = None,
) -> tuple[dict[str, dict[str, Any]], list[dict[str, Any]], float]:
    """Costs, then runs `names` one at a time on `namespace`: each one's results, the runs (peak
    memory and stages) and the planned CPU-hours. Refused before anything runs when past budget
    or without a memory cap."""
    keys = {}
    for name in names:
        spec, _ = read_spec(trn, spec_files(plan)[name])
        keys[name] = stage_keys(trn, plan, spec, namespace, build)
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
    for name in names:
        fresh = not cache_file(cache, "analyse", keys[name]["analyse"]).is_file()
        share = plan["cost"]["spec_cpu_hours"] + (plan["cost"]["analyse_cpu_hours"] if fresh else 0)
        run_env = env(name) if callable(env) else (env or {})
        out, peak = run_spec(trn, plan, name, namespace, cache, build, run_env, share)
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


def all_openings(trn: Path) -> list[dict[str, Any]]:
    """Every opening of this tournament's sealed set, from the log and every results-sealed.json,
    in the working tree and every commit on any branch, origin's included once fetched: a
    deleted or reverted file forgets none (rule 4, `gates.tournament_openings`)."""
    return gates.tournament_openings(trn.parent).get(trn.name, [])


def openings(trn: Path) -> list[dict[str, Any]]:
    return all_openings(trn)


def sealed_openings(trn: Path) -> list[dict[str, Any]]:
    """The openings that have run: in results-sealed.json here or in any commit on any branch."""
    path = trn / "results-sealed.json"
    docs = [json.loads(path.read_text(encoding="utf-8"))] if path.is_file() else []
    for commit, rel in gates.path_versions(trn, "results-sealed.json"):
        docs.append(gates.shown_json(trn, commit, rel))
    return [o for d in docs if isinstance(d, dict) for o in d.get("openings", [])]


def same_opening(a: dict[str, Any], b: dict[str, Any]) -> bool:
    return all(a.get(k) == b.get(k) for k in gates.OPENING_KEY)


def commit_file(cwd: Path, name: str, message: str) -> None:
    """Commits `name` (that file only, relative to `cwd`) when it differs from HEAD."""
    clean = git(cwd, "diff", "--quiet", "HEAD", "--", name, check=False).returncode == 0
    tracked = git(cwd, "ls-files", "--error-unmatch", name, check=False).returncode == 0
    if clean and tracked:
        return
    git(cwd, "add", "--", name)
    done = git(cwd, "commit", "-q", "-m", message, "--", name, check=False)
    if done.returncode != 0:
        raise Refused(f"{name} could not be committed: {done.stderr.strip()[:200]}")


def commit_log(trn: Path, entry: dict[str, Any]) -> None:
    commit_file(trn.parent, SEALED_LOG, f"chore(lab): open {trn.name}'s sealed set, opening "
                f"{entry['opening']} ({entry['candidate']})")


def log_dev_run(trn: Path, build: str, date: str) -> None:
    """The dev-run ledger (origin is the record): a dev run under this freeze, library and build
    is in `TRN-NNNN/dev-log.json` on origin before it runs. The first run of each commits its
    entry and stops until the operator pushes it."""
    freeze = tag_commit(trn)
    want = {"freeze_commit": freeze, "library_sha256": library_sha256(), "build": build}

    def same(e: dict[str, Any]) -> bool:
        return all(e.get(k) == v for k, v in want.items())

    with Lock(trn / DEV_LOCK):
        fetch_origin(trn)
        for commit, path in gates.path_versions(trn, DEV_LOG, ("--remotes=origin",)):
            shown = gates.shown_json(trn, commit, path)
            if isinstance(shown, list) and any(same(e) for e in shown if isinstance(e, dict)):
                return
        path = trn / DEV_LOG
        log = load_log(path)
        if not any(same(e) for e in log):
            runs = max([e.get("run", 0) for e in log + dev_entries(trn)] or [0])
            log.append({"tournament": trn.name, "run": runs + 1, **want, "date": date})
            path.write_text(ex.canonical(log), encoding="utf-8")
        commit_file(trn, DEV_LOG, f"chore(lab): log a dev run of {trn.name}")
    raise Refused(
        f"the dev run is logged in {trn.name}/{DEV_LOG} and committed; push it to origin, then "
        "run again (origin is the record of the freeze every dev run ran under)"
    )


def on_origin(trn: Path, entry: dict[str, Any]) -> bool:
    """The opening is in some version of the sealed log on origin's branches (fetched)."""
    for commit, path in gates.path_versions(trn.parent, SEALED_LOG, ("--remotes=origin",)):
        shown = gates.shown_json(trn.parent, commit, path)
        if isinstance(shown, list) and any(same_opening(e, entry) for e in shown):
            return True
    return False


class Lock:
    """The sealed log's lock: a file created with O_EXCL, so two promotes never both open."""

    def __init__(self, path: Path) -> None:
        self.path = path

    def __enter__(self) -> Lock:
        try:
            fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError as e:
            raise Refused(
                f"{self.path} exists: another promote is running (remove it only if none is)"
            ) from e
        with os.fdopen(fd, "w", encoding="ascii") as f:
            f.write(f"{os.getpid()}\n")
        return self

    def __exit__(self, *_: Any) -> None:
        self.path.unlink(missing_ok=True)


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
    build = build_id()
    names = list(spec_files(plan))
    ever = candidates_ever(trn, plan)
    report: dict[str, Any] = {"tournament": trn.name, "stage": "dev", "m": len(ever)}
    if args.dry_run:
        keys = {}
        for name in names:
            spec, _ = read_spec(trn, spec_files(plan)[name])
            keys[name] = stage_keys(trn, plan, spec, plan["namespaces"]["dev"], build)
        hours, analyses = plan_cost(plan, keys, cache)
        frozen = frozen_problems(trn, plan)
        return {**report, "cpu_hours": hours, "analyses": analyses, "frozen": not frozen,
                "problems": frozen, "candidates_ever": ever}
    problems = origin_problems(trn)
    if problems:
        raise Refused("; ".join(problems))
    log_dev_run(trn, build, args.date)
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
        "freeze_commit": tag_commit(trn),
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
    namespace = plan["namespaces"]["sealed"]
    build = build_id()
    cache = args.cache or trn / CACHE
    shas = {n: read_spec(trn, spec_files(plan)[n])[1] for n in ("champion", name)}
    # The budget and the memory cap are checked before the opening is logged, so a refused plan
    # spends no opening; once logged, an opening counts whatever the run does.
    keys = {}
    for n in ("champion", name):
        spec, _ = read_spec(trn, spec_files(plan)[n])
        keys[n] = stage_keys(trn, plan, spec, namespace, build)
    hours, _ = plan_cost(plan, keys, cache)
    if hours > plan["budget"]["cpu_hours"]:
        raise Refused(f"the opening needs {hours:g} CPU-hours, past the budget; nothing ran")
    limit = container_memory_mb()
    if not args.allow_uncapped and (limit is None or limit > plan["max_mem_mb"]):
        raise Refused(f"run it in a container capped at {plan['max_mem_mb']} MB")
    problems = origin_problems(trn)
    if problems:
        raise Refused("; ".join(problems))
    log_path = trn.parent / SEALED_LOG
    log_path.parent.mkdir(parents=True, exist_ok=True)
    # One promote at a time holds the log, from counting the openings to writing the results.
    with Lock(trn.parent / LOCK):
        fetch_origin(trn)
        done = all_openings(trn)
        # Run: in results-sealed.json here or in any commit, so deleting it reruns nothing.
        ran = {o["opening"] for o in sealed_openings(trn)}
        pending = [e for e in done if e["candidate"] == name and e["opening"] not in ran]
        if pending:
            # Logged before (here or in another checkout) and not yet run: the same opening.
            entry = pending[0]
        else:
            if len(done) >= MAX_OPENINGS:
                raise Refused(f"{trn.name}'s sealed set was opened {len(done)} times, its most")
            entry = {
                "tournament": trn.name,
                "opening": len(done) + 1,
                "candidate": name,
                "spec_sha256": shas[name],
                "champion_sha256": shas["champion"],
                "namespace": namespace,
                "plan_sha256": dev_results["plan_sha256"],
                "freeze_commit": tag_commit(trn),
                "library_sha256": library_sha256(),
                "build": build,
                "date": args.date,
            }
        if not any(same_opening(e, entry) for e in load_log(log_path)):
            log_path.write_text(ex.canonical([*load_log(log_path), entry]), encoding="utf-8")
        commit_log(trn, entry)
        fetch_origin(trn)
        if not on_origin(trn, entry):
            raise Refused(
                f"opening {entry['opening']} of {trn.name} is committed to {SEALED_LOG}; push it "
                "to origin, then run --promote again (origin is the record of every opening)"
            )
        tokens = {n: issue_token(trn, entry, shas[n]) for n in ("champion", name)}
        try:
            results, runs, hours = run_all(
                trn, plan, ["champion", name], namespace, cache, build,
                env=lambda n: {OPENING_ENV: tokens[n]}, allow_uncapped=args.allow_uncapped,
            )
        finally:
            for token in tokens.values():
                (trn / TOKENS / f"{token}.json").unlink(missing_ok=True)
        paired(results)
        summary = summarise(results, plan)
        alpha = plan["alpha"] / MAX_OPENINGS
        comparison = compare(
            results, plan, [name], stage=f"sealed/{entry['opening']}", alpha=alpha, m=1
        )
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
