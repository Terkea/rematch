"""The lab's rules G9 to G11 (ADR 0121), run by `rematch_lab.experiments check`.

G9, one decision rule. A power simulation that decides with its own copy of section 9's rule
can disagree with the analysis, and twice one did. Within an experiment folder the rule is
defined once, in `analysis.py`. `rule_copies` reads `analysis.py`, `power.py`, `arena.py` and
`dev/*.py` (the AST, nothing is run) and flags:

- a function other than the rule whose name is `decide`, `decide_*` or `_decide*`;
- a function that re-implements the rule. The heuristic, kept simple on purpose: the rule's
  thresholds are the upper-case constants of `analysis.py` compared (`<`, `<=`, `==`, ...) in
  the rule, in the functions that call it, and in every function those reach in `analysis.py`.
  A function outside that set that compares against two or more of them is a copy. A power
  script that redefines `BOUND` and `HIDE` and compares with both is the typical one.

The rule is `analysis.py`'s module-level `decide`, else its first module-level `decide_*`, else
the first module-level function holding a "decision" or "decisions" key. A flagged function
named in `lab/gates-baseline.json` (`rule_copies`) is a warning; every other one is a problem.

G9 also checks that the simulation decides as the rule does, where an experiment takes the
optional contract `rule_equivalence.py` next to `analysis.py`:

    RULE = "decide"                     # the function of analysis.py that is the rule
    SEEDS = ("power/simulation",)       # seed names its pre-registration registers (6 or 7)
    def cases(analysis, seed: int):     # yields (label, args, kwargs, simulated decision)
    def outcome(result):                # optional: the rule's return value as a decision

For each seed name (it must appear in backticks in section 6 or 7 of the pre-registration), the
runner draws the synthetic data the simulation draws from `seed(EXP, name)`, takes the
simulation's own decision on it, and calls `analysis.RULE` on the same data. Any difference is a
problem. The runner imports `analysis.py` in a child process in the experiment folder.

G10, no loose numbers at freeze. At each `exp-nnnn-freeze` tag's commit, sections 0 to 10 of
that experiment's pre-registration pass `node scripts/claims/check.mjs --prereg EXP-NNNN` (the
checker of this checkout, on the files of the tagged commit). Tags in `freezes` of the baseline
predate the rule and warn. It runs in `experiments check` and, since a tag reaches no path
filter, on its own in the claims workflow: `python3 lab/rematch_lab/gates.py freezes`.

G11, no infeasible follow-ups. A `## Next` item of a `decision.md` that names a new experiment
(an EXP-NNNN with no folder in lab/experiments, or "a follow-up experiment") cites the
feasibility result in the parent's maths, `math.md#Result N`, and that result exists. Items
in `next` of the baseline warn. These are `[math]` problems, under REMATCH_MATH_RULE.

Tournaments (ADR 0120), run with `freezes`: origin is the record. For every tournament with
results committed, the `freeze_commit` its results and openings record is the commit of its tag
`trn-nnnn-freeze`, and no commit that added results (on any branch) comes before that tag. No
tournament has more than two openings of its sealed set, counted over every version of
`lab/tournaments/sealed-log.json` and every `results-sealed.json` in the history. Every entry of
a tournament's pushed dev log (`TRN-NNNN/dev-log.json`), in all history, names one and the same
`freeze_commit`, the tag's commit now: a tag moved and force-pushed contradicts its own record.

This module imports nothing from the lab package at load time, so the claims job can run it
with a bare Python.
"""

from __future__ import annotations

import ast
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from collections.abc import Iterable
from pathlib import Path
from typing import Any

LAB_ROOT = Path(__file__).resolve().parent.parent
REPO = LAB_ROOT.parent
EXPERIMENTS = LAB_ROOT / "experiments"
BASELINE = LAB_ROOT / "gates-baseline.json"
BASELINE_SCHEMA = "lab-gates-baseline-v1"

# ---- G9: one decision rule --------------------------------------------------------------------

#: A decision rule's name: decide, decide_tag, _decide, _decide_np.
#: A decision rule's name. `decide_size`/`decide_sizing` is the registered sizing rule (which
#: design to run), a different rule from the outcome decision, so it is not a copy of it.
RULE_NAME = re.compile(r"^_?decide(?!_siz)(_\w+)?$")
CONSTANT = re.compile(r"^[A-Z][A-Z0-9_]*$")
#: Where a copy of the rule can sit, from the experiment folder.
RULE_FILES = ("analysis.py", "power.py", "arena.py")
EQUIVALENCE = "rule_equivalence.py"
EQUIVALENCE_TIMEOUT = 600
#: At least this many of the rule's thresholds make a function a copy.
SHARED_THRESHOLDS = 2


def load_baseline(path: Path | None = None) -> dict[str, Any]:
    """lab/gates-baseline.json: the items that predate G9 to G11 and warn."""
    path = path or BASELINE
    if not path.is_file():
        return {"rule_copies": [], "freezes": [], "next": [], "peak_memory": []}
    data = json.loads(path.read_text(encoding="utf-8"))
    if data.get("schema") != BASELINE_SCHEMA:
        raise SystemExit(f'{path}: "schema" is not "{BASELINE_SCHEMA}"')
    for key in ("rule_copies", "freezes", "next", "peak_memory"):
        for item in data.get(key, []):
            if not str(item.get("reason", "")).strip():
                raise SystemExit(f"{path}: every {key} entry gives its reason")
    return data


def rule_files(exp: Path) -> list[Path]:
    found = [exp / n for n in RULE_FILES if (exp / n).is_file()]
    return found + sorted((exp / "dev").glob("*.py"))


def functions(tree: ast.AST) -> list[tuple[str, ast.FunctionDef | ast.AsyncFunctionDef, bool]]:
    """Every function of a module: (dotted name, node, at module level)."""
    out = []

    def walk(node: ast.AST, prefix: str, top: bool) -> None:
        for child in ast.iter_child_nodes(node):
            if isinstance(child, ast.FunctionDef | ast.AsyncFunctionDef):
                out.append((prefix + child.name, child, top))
                walk(child, f"{prefix}{child.name}.", False)
            elif isinstance(child, ast.ClassDef):
                walk(child, f"{prefix}{child.name}.", False)
            else:
                walk(child, prefix, top)

    walk(tree, "", True)
    return out


def module_constants(tree: ast.Module) -> set[str]:
    """The upper-case names a module assigns at its top level."""
    names = set()
    for node in tree.body:
        targets = node.targets if isinstance(node, ast.Assign) else [getattr(node, "target", None)]
        for t in targets:
            for sub in ast.walk(t) if t is not None else ():
                if isinstance(sub, ast.Name) and CONSTANT.match(sub.id):
                    names.add(sub.id)
    return names


def compared(fn: ast.AST) -> set[str]:
    """The upper-case names (or attributes, `a.TOLERANCE`) inside a comparison in `fn`."""
    names = set()
    for node in ast.walk(fn):
        if isinstance(node, ast.Compare):
            for sub in ast.walk(node):
                if isinstance(sub, ast.Name) and CONSTANT.match(sub.id):
                    names.add(sub.id)
                elif isinstance(sub, ast.Attribute) and CONSTANT.match(sub.attr):
                    names.add(sub.attr)
    return names


def called(fn: ast.AST) -> set[str]:
    return {
        n.func.id for n in ast.walk(fn) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)
    }


def find_rule(top: dict[str, ast.AST]) -> str | None:
    """The rule among `analysis.py`'s module-level functions (see the module docstring)."""
    if "decide" in top:
        return "decide"
    named = [n for n in top if RULE_NAME.match(n)]
    if named:
        return named[0]
    for name, fn in top.items():
        for node in ast.walk(fn):
            if isinstance(node, ast.Constant) and node.value in ("decision", "decisions"):
                return name
    return None


def rule_path(top: dict[str, ast.AST], rule: str) -> set[str]:
    """The rule, its callers, and everything they reach within analysis.py."""
    todo = [rule, *(n for n, fn in top.items() if rule in called(fn))]
    seen: set[str] = set()
    while todo:
        name = todo.pop()
        if name in seen:
            continue
        seen.add(name)
        todo += [c for c in called(top[name]) if c in top]
    return seen


def rule_copies(exp: Path) -> tuple[str | None, list[dict[str, str]]]:
    """The rule's name and every other function that defines a decision rule (G9 a)."""
    files = rule_files(exp)
    trees = {p: ast.parse(p.read_text(encoding="utf-8"), filename=str(p)) for p in files}
    analysis = trees.get(exp / "analysis.py")
    rule, path, thresholds = None, set(), set()
    if analysis is not None:
        top = {n: fn for n, fn, at_top in functions(analysis) if at_top}
        rule = find_rule(top)
        if rule is not None:
            path = rule_path(top, rule)
            constants = module_constants(analysis)
            thresholds = set().union(*(compared(top[n]) for n in path)) & constants
    found = []
    for file, tree in trees.items():
        rel = file.relative_to(exp).as_posix()
        for name, fn, at_top in functions(tree):
            if rel == "analysis.py" and at_top and name in path:
                continue
            short = name.rsplit(".", 1)[-1]
            if RULE_NAME.match(short):
                why = f"is named like a decision rule; the rule is analysis.{rule or 'decide'}"
                found.append({"file": rel, "function": name, "why": why})
                continue
            shared = sorted(compared(fn) & thresholds)
            if len(shared) >= SHARED_THRESHOLDS:
                why = f"compares against the rule's thresholds {', '.join(shared)}"
                found.append({"file": rel, "function": name, "why": why})
    return rule, found


def baselined(entries: Iterable[dict[str, Any]], **key: str) -> dict[str, Any] | None:
    return next((e for e in entries if all(e.get(k) == v for k, v in key.items())), None)


def rule_copy_problems(
    exp: Path, baseline: dict[str, Any] | None = None
) -> tuple[list[str], list[str]]:
    """G9 (a): (problems, warnings)."""
    baseline = load_baseline() if baseline is None else baseline
    rule, found = rule_copies(exp)
    problems, warnings = [], []
    for f in found:
        msg = (
            f"{exp.name}: [sim] {f['file']}:{f['function']} {f['why']}; "
            "the power simulation calls the analysis's rule (ADR 0121, G9)"
        )
        entry = baselined(
            baseline.get("rule_copies", []),
            experiment=exp.name,
            file=f["file"],
            function=f["function"],
        )
        if entry is None:
            problems.append(msg)
        else:
            warnings.append(f"{msg} [baselined: {entry['reason']}]")
    return problems, warnings


def registered_seed_names(prereg: str) -> set[str]:
    """The backticked names in sections 6 and 7 of a pre-registration."""
    marks = list(re.finditer(r"^## (\d+)\.", prereg, re.MULTILINE))
    names = set()
    for i, m in enumerate(marks):
        if int(m.group(1)) in (6, 7):
            end = marks[i + 1].start() if i + 1 < len(marks) else len(prereg)
            names |= set(re.findall(r"`([^`\s]+)`", prereg[m.start() : end]))
    return names


def equivalence_problems(exp: Path) -> list[str]:
    """G9 (b): with a rule_equivalence.py, the simulation's decisions equal the rule's."""
    if not (exp / EQUIVALENCE).is_file():
        return []
    env = {
        **os.environ,
        "PYTHONPATH": str(LAB_ROOT),
        "PYTHONHASHSEED": "0",
        "MPLBACKEND": "Agg",
    }
    try:
        done = subprocess.run(
            [sys.executable, "-P", "-m", "rematch_lab.gates", "equivalence", str(exp)],
            cwd=exp,
            env=env,
            capture_output=True,
            text=True,
            timeout=EQUIVALENCE_TIMEOUT,
            check=False,
        )
    except subprocess.TimeoutExpired:
        return [f"{exp.name}: [sim] {EQUIVALENCE} ran past {EQUIVALENCE_TIMEOUT} s"]
    if done.returncode != 0:
        tail = " | ".join((done.stderr or done.stdout).strip().splitlines()[-3:])
        return [f"{exp.name}: [sim] {EQUIVALENCE} exited {done.returncode}: {tail}"]
    report = json.loads(done.stdout.strip().splitlines()[-1])
    print(f"{exp.name}: {report['cases']} simulated decisions compared with analysis.{report['rule']}")
    problems = [f"{exp.name}: [sim] {p}" for p in report["problems"]]
    if report["mismatches"]:
        first = report["mismatches"][0]
        problems.append(
            f"{exp.name}: [sim] the simulation decides differently from analysis."
            f"{report['rule']} on {report['mismatched']} of {report['cases']} synthetic cases "
            f"(first: {first['label']}: simulated {first['simulated']!r}, the rule "
            f"{first['rule']!r}) (ADR 0121, G9)"
        )
    return problems


def run_equivalence(exp: Path) -> dict[str, Any]:
    """The child process of `equivalence_problems`, in the experiment folder."""
    import importlib.util

    from rematch_lab.experiments import seed

    sys.path.insert(0, str(exp))

    def load(name: str, file: Path) -> Any:
        spec = importlib.util.spec_from_file_location(name, file)
        module = importlib.util.module_from_spec(spec)
        sys.modules[name] = module
        spec.loader.exec_module(module)
        return module

    analysis = load("analysis", exp / "analysis.py")
    contract = load("rule_equivalence", exp / EQUIVALENCE)
    rule_name = getattr(contract, "RULE", "decide")
    rule = getattr(analysis, rule_name)
    outcome = getattr(contract, "outcome", lambda r: r)
    registered = registered_seed_names((exp / "preregistration.md").read_text(encoding="utf-8"))
    problems, mismatches, cases = [], [], 0
    seeds = tuple(getattr(contract, "SEEDS", ()))
    if not seeds:
        problems.append(f"{EQUIVALENCE} names no SEEDS")
    for name in seeds:
        if name not in registered:
            problems.append(f"{EQUIVALENCE}: seed {name!r} is not in section 6 or 7")
            continue
        for label, args, kwargs, simulated in contract.cases(analysis, seed(exp.name, name)):
            cases += 1
            got = outcome(rule(*args, **kwargs))
            if got != simulated:
                mismatches.append({"label": f"{name} {label}", "simulated": simulated, "rule": got})
    if seeds and not cases:
        problems.append(f"{EQUIVALENCE} gave no cases")
    return {
        "rule": rule_name,
        "cases": cases,
        "mismatched": len(mismatches),
        "mismatches": mismatches[:5],
        "problems": problems,
    }


# ---- G10: no loose numbers at freeze ----------------------------------------------------------

FREEZE_TAG = re.compile(r"^exp-(\d{4})-freeze$")
CHECKER = REPO / "scripts" / "claims" / "check.mjs"
#: What the claims checker reads besides the pre-registration and its sidecar.
CHECKER_CONTEXT = (".github/settings/rulesets/main.json", ".github/settings/roadmap-issues.json")
SOURCE_REFS = (
    re.compile(r"json:([^#\s{}]+)#"),
    re.compile(r"math_check:(EXP-\d{4}):"),
)
# A literal's evidence: its note starts `<file>:<line>` or `<file>@"<anchor>"` (check.mjs).
NOTE_EVIDENCE = re.compile(r'^\s*([^\s:@"]+)(?::\d+|@")')
FREEZE_TIMEOUT = 120


def _git(*args: str, cwd: Path = REPO, text: bool = True) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["git", "-C", str(cwd), *args], capture_output=True, text=text, check=False
    )


def freeze_tags(repo: Path = REPO) -> list[tuple[str, str]]:
    """(tag, EXP-NNNN) of every freeze tag, sorted."""
    done = _git("tag", "-l", "exp-*-freeze", cwd=repo)
    if done.returncode != 0:
        print(f"freeze tags not read: git cannot read {repo} ({done.stderr.strip()[:120]})")
    out = []
    for tag in sorted(done.stdout.split()) if done.returncode == 0 else []:
        m = FREEZE_TAG.match(tag)
        if m:
            out.append((tag, f"EXP-{m.group(1)}"))
    return out


def _show(repo: Path, rev: str, path: str) -> bytes | None:
    done = _git("show", f"{rev}:{path}", cwd=repo, text=False)
    return done.stdout if done.returncode == 0 else None


def materialise(repo: Path, rev: str, exp: str, root: Path) -> None:
    """The files the claims checker reads for `--prereg exp`, as they are at `rev`."""
    folder = f"lab/experiments/{exp}"
    sidecar = _show(repo, rev, f"{folder}/preregistration.md.freeze.claims.json")
    paths = {f"{folder}/preregistration.md", *CHECKER_CONTEXT}
    if sidecar is not None:
        paths.add(f"{folder}/preregistration.md.freeze.claims.json")
        text = sidecar.decode("utf-8", "replace")
        paths |= set(SOURCE_REFS[0].findall(text))
        paths |= {f"lab/experiments/{e}/math_check.out" for e in SOURCE_REFS[1].findall(text)}
        try:
            claims = json.loads(text).get("claims", [])
        except (ValueError, AttributeError):
            claims = []
        for claim in claims if isinstance(claims, list) else []:
            note = claim.get("note") if isinstance(claim, dict) else None
            m = NOTE_EVIDENCE.match(note) if isinstance(note, str) else None
            if m:
                paths.add(m.group(1))
    listed = _git("ls-tree", "-r", "--name-only", rev, "--", ".github/workflows", cwd=repo)
    paths |= set(listed.stdout.split()) if listed.returncode == 0 else set()
    for p in sorted(paths):
        data = _show(repo, rev, p)
        if data is not None:
            dest = root / p
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(data)


def freeze_claims_problems(
    repo: Path = REPO,
    baseline: dict[str, Any] | None = None,
    only: Iterable[str] | None = None,
    checker: Path = CHECKER,
) -> tuple[list[str], list[str]]:
    """G10: (problems, warnings) for every freeze tag (or those of the experiments `only`)."""
    baseline = load_baseline() if baseline is None else baseline
    tags = [(t, e) for t, e in freeze_tags(repo) if only is None or e in set(only)]
    if not tags:
        return [], []
    node = shutil.which("node")
    if node is None or not checker.is_file():
        print(f"freeze claims not checked: no node or no {checker.name} here")
        return [], []
    problems, warnings = [], []
    for tag, exp in tags:
        with tempfile.TemporaryDirectory() as tmp:
            materialise(repo, tag, exp, Path(tmp))
            done = subprocess.run(
                [node, str(checker), "--root", tmp, "--prereg", exp],
                capture_output=True,
                text=True,
                timeout=FREEZE_TIMEOUT,
                check=False,
            )
        if done.returncode == 0:
            continue
        lines = [ln for ln in done.stderr.strip().splitlines() if ln.strip()]
        first = lines[0] if lines else done.stdout.strip()
        msg = (
            f"{exp}: [freeze] at {tag}, sections 0 to 10 of the pre-registration fail "
            f"`check.mjs --prereg {exp}` ({len(lines)} problem(s); first: {first}) "
            "(ADR 0121, G10)"
        )
        entry = baselined(baseline.get("freezes", []), tag=tag)
        if entry is None:
            problems.append(msg)
        else:
            warnings.append(f"{msg} [baselined: {entry['reason']}]")
    return problems, warnings


# ---- Tournaments (ADR 0120): the freeze and the sealed set, as committed ---------------------

TOURNAMENT = re.compile(r"^TRN-(\d{4}|TEST)$")
TRN_RESULTS = ("results-dev.json", "results-sealed.json")
SEALED_LOG = "sealed-log.json"
DEV_LOG = "dev-log.json"
MAX_OPENINGS = 2
#: What makes two logged openings the same opening.
OPENING_KEY = ("tournament", "opening", "candidate", "spec_sha256", "namespace", "date")


def path_versions(cwd: Path, path: str, refs: tuple[str, ...] = ("--all",)) -> list[tuple[str, str]]:
    """(commit, path from the repository root) of every commit in `refs` that touched `path`
    (relative to `cwd`; a glob is allowed)."""
    done = _git("log", *refs, "--format=%x00%H", "--name-only", "--", path, cwd=cwd)
    found = []
    for chunk in done.stdout.split("\x00") if done.returncode == 0 else []:
        lines = [line.strip() for line in chunk.splitlines() if line.strip()]
        found += [(lines[0], name) for name in lines[1:]]
    return found


def shown_json(cwd: Path, commit: str, path: str) -> Any:
    data = _show(cwd, commit, path)
    if data is None:
        return None
    try:
        return json.loads(data)
    except (json.JSONDecodeError, UnicodeDecodeError):
        return None


def tournament_openings(
    tournaments: Path, refs: tuple[str, ...] = ("--all",), *, working: bool = True
) -> dict[str, list[dict[str, Any]]]:
    """Every opening of every tournament's sealed set, by tournament: from the sealed log and
    every `results-sealed.json`, in every commit of `refs` and (with `working`) the working tree.
    A deleted or reverted file forgets none."""
    found: list[Any] = []
    if not tournaments.is_dir():
        return {}
    log = tournaments / SEALED_LOG
    if working and log.is_file():
        try:
            found += json.loads(log.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            pass
    for commit, path in path_versions(tournaments, SEALED_LOG, refs):
        shown = shown_json(tournaments, commit, path)
        found += shown if isinstance(shown, list) else []
    docs: list[Any] = []
    if working:
        for path in sorted(tournaments.glob("*/results-sealed.json")):
            try:
                docs.append(json.loads(path.read_text(encoding="utf-8")))
            except json.JSONDecodeError:
                continue
    for commit, path in path_versions(tournaments, "*/results-sealed.json", refs):
        docs.append(shown_json(tournaments, commit, path))
    for doc in docs:
        if isinstance(doc, dict):
            found += doc.get("openings", [])
    out: dict[str, dict[tuple[Any, ...], dict[str, Any]]] = {}
    for e in found:
        if isinstance(e, dict) and isinstance(e.get("tournament"), str):
            key = tuple(e.get(k) for k in OPENING_KEY)
            out.setdefault(e["tournament"], {}).setdefault(key, e)
    return {
        t: sorted(es.values(), key=lambda e: (e.get("opening") or 0, str(e.get("date"))))
        for t, es in out.items()
    }


def dev_log_entries(tournaments: Path) -> dict[str, list[dict[str, Any]]]:
    """Every entry of every tournament's dev log (`TRN-NNNN/dev-log.json`) in any commit on any
    branch, by tournament: the pushed record of the freeze each dev run ran under."""
    out: dict[str, list[dict[str, Any]]] = {}
    if not tournaments.is_dir():
        return out
    for commit, path in path_versions(tournaments, f"*/{DEV_LOG}"):
        shown = shown_json(tournaments, commit, path)
        for e in shown if isinstance(shown, list) else []:
            if isinstance(e, dict) and isinstance(e.get("tournament"), str):
                out.setdefault(e["tournament"], []).append(e)
    return out


def results_before_freeze(trn: Path, commit: str) -> list[str]:
    """Each commit, on any branch, that added a tournament's results before its freeze commit:
    an ancestor of it (or it), or one made earlier."""
    tag_time = int(_git("show", "-s", "--format=%ct", commit, cwd=trn).stdout.strip() or 0)
    out = []
    for result in TRN_RESULTS:
        added = _git("log", "--all", "--diff-filter=A", "--format=%H %ct", "--", result, cwd=trn)
        for line in filter(None, (a.strip() for a in added.stdout.splitlines())):
            sha, when = line.split()
            before = _git("merge-base", "--is-ancestor", sha, commit, cwd=trn).returncode == 0
            if before or int(when) < tag_time:
                out.append(
                    f"{result} was committed in {sha[:12]}, before the freeze at "
                    f"{commit[:12]}; a plan is frozen before any result"
                )
    return out


def tournament_problems(repo: Path = REPO) -> list[str]:
    """The tournaments' freezes and sealed sets, as committed (ADR 0120)."""
    tournaments = repo / "lab" / "tournaments"
    if not tournaments.is_dir():
        return []
    problems = []
    openings = tournament_openings(tournaments, working=False)
    devs = dev_log_entries(tournaments)
    folders = {p.name for p in tournaments.iterdir() if p.is_dir() and TOURNAMENT.match(p.name)}
    for tid in sorted(folders | set(devs)):
        trn = tournaments / tid
        committed = _git("ls-files", "--", *TRN_RESULTS, cwd=trn).stdout.split() if trn.is_dir() else []
        if not committed and tid not in devs:
            continue
        tag = f"{tid.lower()}-freeze"
        found = _git("rev-parse", "--verify", "-q", f"{tag}^{{commit}}", cwd=repo)
        if found.returncode != 0:
            problems.append(f"{tid}: results or a dev-log are committed but there is no tag {tag}")
            continue
        commit = found.stdout.strip()
        # The pushed dev log is the record of the freeze: one commit, the tag's, in all history.
        logged = sorted({str(e.get("freeze_commit")) for e in devs.get(tid, [])})
        if len(logged) > 1:
            problems.append(
                f"{tid}: its dev-log names {len(logged)} freeze commits in the history "
                f"({', '.join(c[:12] for c in logged)}): the freeze moved"
            )
        elif logged and logged[0] != commit:
            problems.append(
                f"{tid}: its dev-log names the freeze {logged[0][:12]}, but {tag} is on "
                f"{commit[:12]}: the freeze moved"
            )
        if committed and not logged:
            problems.append(f"{tid}: results are committed but no dev-log entry records a run")
        if not committed:
            continue
        problems += [f"{tid}: {p}" for p in results_before_freeze(trn, commit)]
        recorded = []
        dev = shown_json(trn, "HEAD", "./results-dev.json")
        if isinstance(dev, dict):
            recorded.append(dev.get("freeze_commit"))
        recorded += [e.get("freeze_commit") for e in openings.get(tid, [])]
        moved = sorted({str(r) for r in recorded if r != commit})
        if moved:
            problems.append(
                f"{tid}: results were written under the freeze {', '.join(moved)}, but "
                f"{tag} is on {commit[:12]}: the freeze moved"
            )
    for tid, entries in sorted(openings.items()):
        if len(entries) > MAX_OPENINGS:
            problems.append(
                f"{tid}: {len(entries)} openings of its sealed set in the history, past "
                f"{MAX_OPENINGS}"
            )
    return problems


# ---- G11: no infeasible follow-ups ------------------------------------------------------------

NEXT = re.compile(r"^## Next[^\n]*\n(.*?)(?=^## |\Z)", re.MULTILINE | re.DOTALL)
ITEM = re.compile(r"^\d+\.\s", re.MULTILINE)
EXP_REF = re.compile(r"\bEXP-\d{4}\b")
FOLLOW_UP = re.compile(r"\bfollow-up experiment\b", re.IGNORECASE)
FEASIBILITY = re.compile(r"math\.md#Result (\d+)\b")


def next_items(decision: str) -> list[str]:
    """The numbered items of a decision.md's `## Next`."""
    m = NEXT.search(decision.replace("\r\n", "\n"))
    if not m:
        return []
    body = m.group(1)
    starts = [s.start() for s in ITEM.finditer(body)]
    return [body[s : starts[i + 1] if i + 1 < len(starts) else None].strip() for i, s in enumerate(starts)]


def math_results(math_md: str) -> set[int]:
    """The numbers of the `**Result N` statements of a math.md."""
    return {int(n) for n in re.findall(r"^\*\*Result (\d+)\b", math_md, re.MULTILINE)}


def new_experiments(item: str, experiments_dir: Path) -> list[str]:
    """What an item names that is a new experiment: EXP ids with no folder, or "follow-up"."""
    names = sorted({e for e in EXP_REF.findall(item) if not (experiments_dir / e).is_dir()})
    if FOLLOW_UP.search(item):
        names.append("follow-up")
    return names


def feasibility_problems(
    exp: Path, baseline: dict[str, Any] | None = None, experiments_dir: Path | None = None
) -> tuple[list[str], list[str]]:
    """G11: (problems, warnings) for the `## Next` items of `exp`'s decision.md."""
    decision = exp / "decision.md"
    if not decision.is_file():
        return [], []
    baseline = load_baseline() if baseline is None else baseline
    experiments_dir = experiments_dir or exp.parent
    md = exp / "math.md"
    results = math_results(md.read_text(encoding="utf-8")) if md.is_file() else set()
    problems, warnings = [], []
    for i, item in enumerate(next_items(decision.read_text(encoding="utf-8")), start=1):
        names = new_experiments(item, experiments_dir)
        if not names:
            continue
        cited = [int(n) for n in FEASIBILITY.findall(item)]
        if cited and all(n in results for n in cited):
            continue
        if cited:
            missing = ", ".join(f"Result {n}" for n in cited if n not in results)
            why = f"cites {missing}, which math.md does not state"
        else:
            why = "cites no feasibility result (`math.md#Result N`)"
        for name in names:
            what = "a follow-up experiment" if name == "follow-up" else f"{name}, a new experiment"
            msg = f"{exp.name}: [math] decision.md Next item {i} names {what} and {why} (ADR 0121, G11)"
            entry = baselined(baseline.get("next", []), experiment=exp.name, names=name)
            if entry is None:
                problems.append(msg)
            else:
                warnings.append(f"{msg} [baselined: {entry['reason']}]")
    return problems, warnings


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if args[:1] == ["equivalence"] and len(args) == 2:
        print(json.dumps(run_equivalence(Path(args[1]).resolve())))
        return 0
    if args[:1] == ["freezes"]:
        problems, warnings = freeze_claims_problems(only=args[1:] or None)
        trn = tournament_problems() if not args[1:] else []
        problems += trn
        for w in warnings:
            print(f"warning: {w}")
        for p in problems:
            print(p, file=sys.stderr)
        print(
            f"checked {len(freeze_tags())} freeze tag(s) and the tournaments, "
            f"{len(problems)} problem(s)"
        )
        return 1 if problems else 0
    print("usage: gates.py freezes [EXP-NNNN ...] | gates.py equivalence DIR", file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
