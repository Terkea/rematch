#!/usr/bin/env node
import assert from "node:assert/strict";
// Tests for the CI gates of ADR 0121, each with a fixture that must fail: gate liveness (G4),
// the merge audit (G3), the main-red issue (G5), the error-rate registry (G6), the flake
// quarantine (G7) and the always-reporting path filter. Plus the committed workflows, ruleset,
// docs/ci/gates.json and docs/ci/flaky.json. Run: node scripts/ci/test-ci.mjs (no network).
import { execFileSync } from "node:child_process";
import { existsSync, readdirSync, readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { flakyProblems, rerunProblems } from "./flaky.mjs";
import {
  gatesProblems,
  liveWaivers,
  mainRedProblems,
  offline,
  onlineProblems,
  structureProblems,
} from "./gate-liveness.mjs";
import { loadWorkflows, parseWorkflow, requiredChecks } from "./lib.mjs";
import { mainRedAction, WATCHED } from "./main-red.mjs";
import { auditProblems } from "./merge-audit.mjs";
import { check as checkMetrics, metricsProblems } from "./metrics.mjs";
import { decide, globToRegExp } from "./paths-changed.mjs";

const root = join(dirname(fileURLToPath(import.meta.url)), "../..");
let passed = 0;
function test(name, fn) {
  fn();
  passed++;
  console.log(`ok - ${name}`);
}

const wf = (file, yaml) => ({ file, yaml, ...parseWorkflow(yaml) });
const CI = wf(
  "ci.yml",
  "name: CI\non:\n  push:\n    branches: [main]\n  pull_request:\n\njobs:\n  ts:\n    runs-on: x\n  rust:\n    runs-on: x\n",
);
const TITLE = wf(
  "pr-title.yml",
  "name: PR title\non:\n  pull_request:\n    types: [opened, edited, synchronize, reopened]\njobs:\n  pr-title:\n    runs-on: x\n",
);

test("parseWorkflow: triggers, their filters and types, and the jobs' check names", () => {
  const w = parseWorkflow(
    "name: Lab\non:\n  pull_request:\n    paths:\n      - lab/**\n    types:\n      - opened\n      - synchronize\n  # a comment\n  schedule:\n    - cron: '1 2 * * 1'\njobs:\n  lab:\n    name: lab check\n    steps: []\n  other:\n    runs-on: x\n",
  );
  assert.equal(w.name, "Lab");
  assert.deepEqual(Object.keys(w.on), ["pull_request", "schedule"]);
  assert.deepEqual([...w.on.pull_request.keys], ["paths", "types"]);
  assert.deepEqual(w.on.pull_request.types, ["opened", "synchronize"]);
  assert.deepEqual(
    w.jobs.map((j) => j.check),
    ["lab check", "other"],
  );
  assert.deepEqual(Object.keys(parseWorkflow("on: [push, pull_request]\njobs:\n").on), [
    "push",
    "pull_request",
  ]);
});

test("G4: the committed-shape fixture passes", () => {
  assert.deepEqual(
    structureProblems({ required: ["ts", "rust", "pr-title"], workflows: [CI, TITLE] }),
    [],
  );
});

test("G4: a required check two jobs report fails", () => {
  const sweep = wf(
    "sweep.yml",
    "name: Sweep\non:\n  schedule:\n    - cron: x\njobs:\n  rust:\n    runs-on: x\n",
  );
  assert.match(
    structureProblems({
      required: ["ts", "rust", "pr-title"],
      workflows: [CI, TITLE, sweep],
    }).join(),
    /`rust` is reported by more than one job: ci.yml:rust, sweep.yml:rust/,
  );
});

test("G4: a required check no job reports, or one behind a path filter, fails", () => {
  assert.match(
    structureProblems({ required: ["ts", "rust", "nope"], workflows: [CI] }).join(),
    /`nope`.*no job/,
  );
  const bench = wf(
    "bench.yml",
    "name: Benchmark\non:\n  pull_request:\n    paths:\n      - bench/**\njobs:\n  bench:\n    runs-on: x\n",
  );
  assert.match(
    structureProblems({ required: ["bench"], workflows: [bench] }).join(),
    /`bench`.*paths/,
  );
  const narrow = wf(
    "t.yml",
    "on:\n  pull_request:\n    types: [opened]\njobs:\n  t:\n    runs-on: x\n",
  );
  assert.match(structureProblems({ required: ["t"], workflows: [narrow] }).join(), /synchronize/);
  const pushOnly = wf("p.yml", "on:\n  push:\njobs:\n  p:\n    runs-on: x\n");
  assert.match(
    structureProblems({ required: ["p"], workflows: [pushOnly] }).join(),
    /pull_request/,
  );
});

test("G4: a pull_request-only workflow whose check is not required fails", () => {
  assert.match(
    structureProblems({ required: ["ts", "rust"], workflows: [CI, TITLE] }).join(),
    /pr-title.yml runs only on pull requests, but `pr-title` is not a required check/,
  );
});

const now = Date.parse("2026-11-28T12:00:00Z");
const ok = (name) => [name, "success"];

test("G4 online: every merged PR's head commit passed every required check", () => {
  const prs = [{ number: 7, head: "abc", checks: new Map([ok("ts"), ok("rust")]) }];
  const scheduled = {
    "bench.yml": [{ conclusion: "success", created_at: "2026-11-25T03:17:00Z" }],
  };
  assert.deepEqual(
    onlineProblems({ required: ["ts", "rust"], mergedPrs: prs, scheduled, now }).problems,
    [],
  );
  const missing = [{ number: 8, head: "def", checks: new Map([ok("ts"), ["rust", "failure"]]) }];
  assert.match(
    onlineProblems({
      required: ["ts", "rust"],
      mergedPrs: missing,
      scheduled,
      now,
    }).problems.join(),
    /#8 merged with `rust` failure/,
  );
});

test("G4 online: a check is owed only by pull requests merged after it became required", () => {
  const now = Date.parse("2026-11-30T12:00:00Z");
  const before = {
    number: 142,
    head: "b1bb719af143",
    mergedAt: "2026-11-28T23:40:42Z",
    checks: new Map([["ts", "success"]]),
  };
  const after = { ...before, number: 150, mergedAt: "2026-11-29T09:00:00Z" };
  const requiredSince = { lab: "2026-11-29T00:52:44Z" };
  const run = (prs) =>
    onlineProblems({ required: ["ts", "lab"], mergedPrs: prs, scheduled: {}, now, requiredSince })
      .problems;
  assert.deepEqual(run([before]), []);
  assert.deepEqual(run([after]), [
    "#150 merged with `lab` never reported on its head b1bb719af143",
  ]);
  // ts has no required_since, so every merged pull request owes it.
  const noTs = { ...before, checks: new Map() };
  assert.deepEqual(run([noTs]), ["#142 merged with `ts` never reported on its head b1bb719af143"]);
});

test("G6: a required_since must be an ISO time with its zone", () => {
  const gates = (since) => ({
    schema: "gates-v1",
    checks: { ts: { kind: "exact", why: "x", required_since: since } },
  });
  const run = (since) =>
    gatesProblems({
      required: ["ts"],
      gates: gates(since),
      exists: () => false,
      read: () => null,
      today: "2026-11-30",
    }).problems;
  assert.deepEqual(run("2026-11-29T00:52:44Z"), []);
  assert.match(run("29 Nov").join(), /ts's required_since/);
  assert.match(run("2026-11-29").join(), /ts's required_since/);
});

test("G4 online: gates.json dates the five checks the ruleset gained in #140", () => {
  const g = JSON.parse(readFileSync(join(root, "docs/ci/gates.json"), "utf8"));
  for (const c of ["lab", "bench", "lean", "claims", "gate-liveness"]) {
    assert.equal(g.checks[c].required_since, "2026-11-29T00:52:44Z", c);
  }
});

test("G4 online: a scheduled gate with no success in 8 days fails; one that never ran warns", () => {
  const stale = { "lean.yml": [{ conclusion: "success", created_at: "2026-11-15T05:17:00Z" }] };
  assert.match(
    onlineProblems({ required: [], mergedPrs: [], scheduled: stale, now }).problems.join(),
    /lean.yml has no successful scheduled run since 2026-11-20/,
  );
  const failing = { "lab.yml": [{ conclusion: "failure", created_at: "2026-11-27T04:41:00Z" }] };
  assert.match(
    onlineProblems({ required: [], mergedPrs: [], scheduled: failing, now }).problems.join(),
    /lab.yml/,
  );
  const never = onlineProblems({
    required: [],
    mergedPrs: [],
    scheduled: { "bench.yml": [] },
    now,
  });
  assert.deepEqual(never.problems, []);
  assert.match(never.warnings.join(), /bench.yml has never had a scheduled run/);
});

test("G5: an open main-red issue blocks an unrelated PR, unless it is labelled fix-main", () => {
  const open = [{ number: 40, title: "main is red" }];
  assert.match(mainRedProblems({ openIssues: open, prLabels: [] }).join(), /#40/);
  assert.deepEqual(mainRedProblems({ openIssues: open, prLabels: ["fix-main"] }), []);
  assert.deepEqual(mainRedProblems({ openIssues: [], prLabels: [] }), []);
});

test("G5: a failed run on main opens the issue, or updates it; a green main closes it", () => {
  const run = {
    workflow: "Benchmark",
    conclusion: "failure",
    url: "u1",
    sha: "abc1234",
    event: "schedule",
  };
  assert.equal(mainRedAction({ run, openIssue: null, latest: [] }).kind, "create");
  assert.equal(mainRedAction({ run, openIssue: { number: 4 }, latest: [] }).kind, "comment");
  const green = { ...run, conclusion: "success" };
  assert.equal(mainRedAction({ run: green, openIssue: null, latest: [] }).kind, "none");
  const stillRed = [
    { workflow: "CI", conclusion: "failure" },
    { workflow: "Benchmark", conclusion: "success" },
  ];
  assert.equal(
    mainRedAction({ run: green, openIssue: { number: 4 }, latest: stillRed }).kind,
    "comment",
  );
  const allGreen = [
    { workflow: "CI", conclusion: "success" },
    { workflow: "Benchmark", conclusion: "success" },
  ];
  assert.equal(
    mainRedAction({ run: green, openIssue: { number: 4 }, latest: allGreen }).kind,
    "close",
  );
  assert.equal(
    mainRedAction({ run: { ...run, conclusion: "cancelled" }, openIssue: null, latest: [] }).kind,
    "none",
  );
});

const files = {
  "lab/experiments/EXP-0001/math.md": "**Result 12 (the CI rule's law).** text\n",
  "lab/experiments/EXP-0001/decision.md": "decided\n",
};
const gctx = { exists: (p) => p in files, read: (p) => files[p] ?? null, today: "2026-11-28" };
const gates = (checks) => ({ schema: "gates-v1", checks });

test("G6: exact, proven and live waivers pass; a proof must exist", () => {
  const g = gates({
    ts: { kind: "exact", why: "a type error is a type error" },
    bench: {
      kind: "parts",
      parts: {
        recall_at_2: { kind: "proven", proof: "lab/experiments/EXP-0001/math.md#Result 12" },
        coverage: {
          kind: "waived",
          until: "EXP-0033",
          why: "the tolerance is calibrated at 0.575",
        },
      },
    },
  });
  const r = gatesProblems({ required: ["ts", "bench"], gates: g, ...gctx });
  assert.deepEqual(r.problems, []);
  assert.match(r.warnings.join(), /bench.coverage is waived until EXP-0033 decides/);
  const badProof = gates({
    ts: { kind: "proven", proof: "lab/experiments/EXP-0001/math.md#Result 99" },
  });
  assert.match(
    gatesProblems({ required: ["ts"], gates: badProof, ...gctx }).problems.join(),
    /Result 99/,
  );
});

test("G6: an unproven gate without a waiver fails, and an expired waiver fails", () => {
  const none = gatesProblems({
    required: ["ts", "rust"],
    gates: gates({ ts: { kind: "exact", why: "x" } }),
    ...gctx,
  });
  assert.match(none.problems.join(), /`rust` is required but docs\/ci\/gates.json has no entry/);
  const unproven = gates({ ts: { kind: "unproven", why: "nobody measured it" } });
  assert.match(
    gatesProblems({ required: ["ts"], gates: unproven, ...gctx }).problems.join(),
    /unproven/,
  );
  const decided = gates({ ts: { kind: "waived", until: "EXP-0001", why: "x" } });
  assert.match(
    gatesProblems({ required: ["ts"], gates: decided, ...gctx }).problems.join(),
    /waiver expired: EXP-0001 is decided/,
  );
  const dated = gates({
    ts: { kind: "waived", until: "EXP-0033", expires: "2026-11-01", why: "x" },
  });
  assert.match(
    gatesProblems({ required: ["ts"], gates: dated, ...gctx }).problems.join(),
    /expired on 2026-11-01/,
  );
});

test("G6: a blocking, unproven part names the experiment that will measure it, and warns", () => {
  const blocking = (sub) => gates({ lab: { kind: "parts", parts: { arena: sub } } });
  const ok = gatesProblems({
    required: ["lab"],
    gates: blocking({
      kind: "blocking",
      measured_by: "EXP-0037",
      why: "the owner keeps it blocking",
    }),
    ...gctx,
  });
  assert.deepEqual(ok.problems, []);
  assert.match(
    ok.warnings.join(),
    /lab.arena blocks with an unproven false-alarm rate until EXP-0037 measures it/,
  );
  // It is not a waiver: a gate that reads the live waivers still fails on it.
  assert.deepEqual(
    liveWaivers({
      gates: blocking({ kind: "blocking", measured_by: "EXP-0037", why: "x" }),
      check: "lab",
      ...gctx,
    }),
    [],
  );
  const unnamed = blocking({ kind: "blocking", why: "x" });
  assert.match(
    gatesProblems({ required: ["lab"], gates: unnamed, ...gctx }).problems.join(),
    /lab.arena blocks unproven but names no experiment that will measure it/,
  );
  const silent = blocking({ kind: "blocking", measured_by: "EXP-0037" });
  assert.match(
    gatesProblems({ required: ["lab"], gates: silent, ...gctx }).problems.join(),
    /lab.arena blocks unproven but says not why/,
  );
  const done = blocking({ kind: "blocking", measured_by: "EXP-0001", why: "x" });
  assert.match(
    gatesProblems({ required: ["lab"], gates: done, ...gctx }).problems.join(),
    /EXP-0001 is decided: prove the gate, waive it or drop it/,
  );
});

const flaky = {
  schema: "flaky-v1",
  tests: [
    { id: "charts.spec.ts > the overview renders", job: "e2e", issue: 140, expires: "2026-12-15" },
  ],
};

test("G7: the quarantine list needs an issue and an expiry in the future", () => {
  assert.deepEqual(flakyProblems(flaky, { required: ["e2e"], today: "2026-11-28" }), []);
  assert.match(flakyProblems(flaky, { required: ["e2e"], today: "2026-12-16" }).join(), /expired/);
  const bad = { schema: "flaky-v1", tests: [{ id: "x", job: "nope", expires: "2026-12-01" }] };
  assert.match(
    flakyProblems(bad, { required: ["e2e"], today: "2026-11-28" }).join(),
    /issue.*nope/s,
  );
});

test("G7: a rerun stays red unless the PR names a quarantined test of this job", () => {
  const base = { job: "e2e", event: "pull_request", flaky, today: "2026-11-28" };
  assert.deepEqual(rerunProblems({ ...base, attempt: 1, pr: null }), []);
  const label = ["flake-rerun"];
  assert.match(
    rerunProblems({ ...base, attempt: 2, pr: { labels: [], body: "" } }).join(),
    /flake-rerun/,
  );
  assert.match(
    rerunProblems({
      ...base,
      attempt: 2,
      pr: { labels: label, body: "flake-rerun: a new failing test" },
    }).join(),
    /not a quarantined test/,
  );
  assert.deepEqual(
    rerunProblems({
      ...base,
      attempt: 2,
      pr: { labels: label, body: "x\nflake-rerun: charts.spec.ts > the overview renders\n" },
    }),
    [],
  );
  assert.match(
    rerunProblems({
      ...base,
      job: "rust",
      attempt: 2,
      pr: { labels: label, body: "flake-rerun: charts.spec.ts > the overview renders" },
    }).join(),
    /not a quarantined test/,
  );
  assert.match(rerunProblems({ ...base, event: "push", attempt: 2, pr: null }).join(), /push/);
});

const pr = (over = {}) => ({
  number: 5,
  merged_at: "2026-11-28T10:00:00Z",
  merge_commit_sha: "m1",
  head: { sha: "h1", ref: "feat/x" },
  user: { login: "Terkea" },
  ...over,
});

test("G3: a commit that reached main without a pull request fails the audit", () => {
  const checks = () => new Map([ok("ts"), ok("rust")]);
  assert.deepEqual(
    auditProblems({
      commits: [{ sha: "m1", pulls: [pr()] }],
      checksFor: checks,
      required: ["ts", "rust"],
    }),
    [],
  );
  assert.match(
    auditProblems({
      commits: [{ sha: "d1", pulls: [] }],
      checksFor: checks,
      required: ["ts"],
    }).join(),
    /d1 reached main without a pull request/,
  );
  // A PR that only contains the commit (not merged as it) does not count.
  assert.match(
    auditProblems({
      commits: [{ sha: "d2", pulls: [pr()] }],
      checksFor: checks,
      required: ["ts"],
    }).join(),
    /d2 reached main without/,
  );
});

test("G3: a PR merged past a failing or missing required check fails the audit (--admin too)", () => {
  const red = () => new Map([ok("ts"), ["rust", "failure"]]);
  assert.match(
    auditProblems({
      commits: [{ sha: "m1", pulls: [pr()] }],
      checksFor: red,
      required: ["ts", "rust"],
    }).join(),
    /#5 was merged as m1 with `rust` failure/,
  );
  const none = () => new Map([ok("ts")]);
  assert.match(
    auditProblems({
      commits: [{ sha: "m1", pulls: [pr()] }],
      checksFor: none,
      required: ["ts", "rust"],
    }).join(),
    /`rust` never reported/,
  );
});

test("G3: release-please's own PR is exempt (GITHUB_TOKEN PRs start no checks), and says so", () => {
  const rel = pr({
    head: { sha: "h2", ref: "release-please--branches--main" },
    user: { login: "github-actions[bot]" },
  });
  assert.deepEqual(
    auditProblems({
      commits: [{ sha: "m1", pulls: [rel] }],
      checksFor: () => new Map(),
      required: ["ts"],
    }),
    [],
  );
  const fake = pr({ head: { sha: "h2", ref: "release-please--branches--main" } });
  assert.match(
    auditProblems({
      commits: [{ sha: "m1", pulls: [fake] }],
      checksFor: () => new Map(),
      required: ["ts"],
    }).join(),
    /never reported/,
  );
});

test("paths-changed: globs, and always running off pull requests and pushes", () => {
  assert.ok(globToRegExp("backend/crates/bench/**").test("backend/crates/bench/src/a.rs"));
  assert.ok(!globToRegExp("lab/lean/**").test("lab/leaderboard.json"));
  assert.ok(globToRegExp(".github/workflows/lab.yml").test(".github/workflows/lab.yml"));
  assert.ok(globToRegExp("apps/web/src/*.ts").test("apps/web/src/a.ts"));
  assert.ok(!globToRegExp("apps/web/src/*.ts").test("apps/web/src/x/a.ts"));
  const patterns = ["bench/**"];
  assert.equal(decide({ event: "pull_request", files: ["README.md"], patterns }).run, false);
  assert.equal(
    decide({ event: "pull_request", files: ["bench/baseline.json"], patterns }).run,
    true,
  );
  assert.equal(decide({ event: "push", files: null, patterns }).run, true);
  assert.equal(decide({ event: "schedule", files: [], patterns }).run, true);
  assert.equal(decide({ event: "workflow_dispatch", files: [], patterns }).run, true);
});

// ---- the committed files ----

test("the committed workflows, ruleset and gates.json pass the offline gate", () => {
  const r = offline(root);
  assert.deepEqual(r.problems, []);
});

test("the ruleset requires the gates of ADR 0121", () => {
  const ruleset = JSON.parse(
    readFileSync(join(root, ".github/settings/rulesets/main.json"), "utf8"),
  );
  const req = requiredChecks(ruleset);
  for (const c of ["lab", "bench", "lean", "sensitive-paths", "claims", "gate-liveness"]) {
    assert.ok(req.includes(c), c);
  }
  assert.deepEqual(
    ruleset.bypass_actors.map((a) => a.bypass_mode),
    ["pull_request"],
  );
});

test("every required job except the event-only ones runs the rerun guard (G7)", () => {
  const ruleset = JSON.parse(
    readFileSync(join(root, ".github/settings/rulesets/main.json"), "utf8"),
  );
  const req = new Set(requiredChecks(ruleset));
  // pr-title reads only the event; sensitive-paths' designed re-run is a new `labeled` run.
  const exempt = new Set(["pr-title", "sensitive-paths"]);
  for (const w of loadWorkflows(root)) {
    const lines = w.yaml.split("\n");
    for (const j of w.jobs) {
      if (!req.has(j.check) || exempt.has(j.check)) continue;
      const start = lines.findIndex((l) => l === `  ${j.id}:`);
      const end = lines.findIndex((l, i) => i > start && /^ {2}[A-Za-z0-9_-]+:\s*$/.test(l));
      const body = lines.slice(start, end < 0 ? lines.length : end).join("\n");
      assert.match(body, /node scripts\/ci\/flaky\.mjs --rerun-guard/, `${w.file}:${j.id}`);
    }
  }
  assert.ok(existsSync(join(root, "docs/ci/flaky.json")));
});

// A test that writes an executable from its own process and then execs it races every other
// test's fork: the child inherits the open fd until it execs, and the exec fails with ETXTBSY
// ("Text file busy"). Write it from a child `sh` instead (worker/tests/stack.rs, fake_engine).
function inProcessExecutables(files) {
  const bad = /Permissions::from_mode\(0o[0-7]*[1357][0-7]*\)|set_mode\(0o[0-7]*[1357][0-7]*\)/;
  return files.filter(([, text]) => bad.test(text)).map(([path]) => path);
}

test("no Rust test writes an executable from its own process (ETXTBSY)", () => {
  assert.deepEqual(
    inProcessExecutables([
      ["a.rs", "std::fs::set_permissions(&p, std::fs::Permissions::from_mode(0o755)).unwrap();"],
      ["b.rs", 'Command::new("sh").arg("printf \'%s\' \\"$1\\" > \\"$2\\" && chmod +x \\"$2\\"")'],
      ["c.rs", "std::fs::Permissions::from_mode(0o644)"],
    ]),
    ["a.rs"],
  );
  const files = [];
  const walk = (dir) => {
    for (const e of readdirSync(join(root, dir), { withFileTypes: true })) {
      const p = `${dir}/${e.name}`;
      if (e.isDirectory()) walk(p);
      else if (p.endsWith(".rs") && p.includes("/tests/"))
        files.push([p, readFileSync(join(root, p), "utf8")]);
    }
  };
  walk("backend/crates");
  assert.ok(files.length > 10, "found the Rust integration tests");
  assert.deepEqual(
    inProcessExecutables(files),
    [],
    "write the script from a child `sh` (see backend/crates/worker/tests/stack.rs, fake_engine)",
  );
});

test("G6: a waived part only warns while its waiver is live, then fails again", () => {
  const g = gates({
    bench: {
      kind: "parts",
      parts: {
        recall_at_2: { kind: "proven", proof: "lab/experiments/EXP-0001/math.md#Result 12" },
        coverage: { kind: "waived", until: "EXP-0033", why: "x" },
        top1_precision: { kind: "waived", until: "EXP-0034", why: "x", expires: "2026-12-31" },
        deterministic: { kind: "exact", why: "x" },
      },
    },
    ts: { kind: "exact", why: "x" },
  });
  const ctx = (decided, today) => ({
    exists: (p) => decided.some((id) => p === `lab/experiments/${id}/decision.md`),
    today,
  });
  assert.deepEqual(liveWaivers({ gates: g, check: "bench", ...ctx([], "2026-11-29") }), [
    "coverage",
    "top1_precision",
  ]);
  // EXP-0033 decides: coverage gates again.
  assert.deepEqual(liveWaivers({ gates: g, check: "bench", ...ctx(["EXP-0033"], "2026-11-29") }), [
    "top1_precision",
  ]);
  // The date passes: top1_precision gates again.
  assert.deepEqual(liveWaivers({ gates: g, check: "bench", ...ctx([], "2027-01-01") }), [
    "coverage",
  ]);
  assert.deepEqual(liveWaivers({ gates: g, check: "ts", ...ctx([], "2026-11-29") }), []);
});

test("bench's parts in docs/ci/gates.json are the metrics the bench gates", () => {
  const src = readFileSync(join(root, "backend/crates/bench/src/results.rs"), "utf8");
  const m = /pub const GATED: \[&str; \d+\] = \[([^\]]*)\]/.exec(src);
  assert.ok(m, "GATED not found in results.rs");
  const gated = [...m[1].matchAll(/"([a-z0-9_]+)"/g)].map((x) => x[1]).sort();
  const parts = Object.keys(
    JSON.parse(readFileSync(join(root, "docs/ci/gates.json"), "utf8")).checks.bench.parts,
  ).sort();
  assert.deepEqual(parts, gated);
  const wf = readFileSync(join(root, ".github/workflows/bench.yml"), "utf8");
  assert.match(wf, /gate-liveness\.mjs --waived bench/);
  assert.match(wf, /--waive "\$WAIVE"/);
});

test("main-red.yml watches the workflows main-red.mjs lists, the release among them (#58)", () => {
  const y = readFileSync(join(root, ".github/workflows/main-red.yml"), "utf8");
  const listed = /workflows: \[([^\]]*)\]/
    .exec(y)?.[1]
    .split(",")
    .map((w) => w.trim());
  assert.deepEqual(listed, WATCHED);
  // A failed push of a release's bench record (or any release job) turns main red.
  assert.ok(WATCHED.includes("Release"));
});

// ---- the bench-history branch (#58, ADR 0119 Amendment 2) ------------------------------------

/** A workflow's top-level `key:` block and each job's block, as text. */
function blocks(yaml) {
  const lines = yaml.replaceAll("\r\n", "\n").split("\n");
  const top = (key) => {
    const at = lines.findIndex((l) => l.startsWith(`${key}:`));
    if (at < 0) return "";
    const end = lines.findIndex((l, i) => i > at && /^\S/.test(l) && !l.startsWith("#"));
    return lines.slice(at, end < 0 ? lines.length : end).join("\n");
  };
  const jobs = {};
  const start = lines.findIndex((l) => /^jobs:\s*$/.test(l));
  let id = null;
  for (const l of lines.slice(start + 1)) {
    const m = /^ {2}([A-Za-z0-9_-]+):\s*$/.exec(l);
    if (m) {
      id = m[1];
      jobs[id] = [];
    } else if (id) jobs[id].push(l);
  }
  for (const k of Object.keys(jobs)) jobs[k] = jobs[k].join("\n");
  return { permissions: top("permissions"), jobs };
}

/** What would let a pull request push, or another job write, in bench.yml and release.yml. */
function benchHistoryProblems({ bench, release, ruleset }) {
  const out = [];
  const b = blocks(bench);
  if (/write/.test(b.permissions)) out.push("bench.yml: a top-level write permission");
  for (const [id, body] of Object.entries(b.jobs)) {
    if (id !== "history" && /:\s*write/.test(body)) out.push(`bench.yml:${id} may write`);
  }
  const h = b.jobs.history ?? "";
  if (!/permissions:\n\s+contents: write\s*\n\s+steps:/.test(h))
    out.push("bench.yml:history: its permissions must be contents: write only");
  const cond = /\n {4}if: (.*)/.exec(h)?.[1] ?? "";
  if (!cond.includes("github.ref == 'refs/heads/main'"))
    out.push("bench.yml:history: not limited to main");
  if (!cond.includes("(github.event_name == 'schedule' || inputs.history == true)"))
    out.push("bench.yml:history: not limited to the weekly run and the release call");
  if (/pull_request/.test(cond)) out.push("bench.yml:history: runs on a pull request");
  if (!/git push origin HEAD:refs\/heads\/bench-history/.test(h))
    out.push("bench.yml:history: pushes somewhere other than bench-history");
  // `set -e` is off inside an `if`, `&&` or `||`, even in a function or subshell that sets it
  // again, so a failed command there would leave the job green. The push runs in a child shell,
  // `bash -e... -c`, where errexit holds, and the job defines no shell function to call instead.
  if (!/\bif bash -e[^"\n]*-c "\$PUBLISH"/.test(h))
    out.push('bench.yml:history: the push must run as `if bash -euo pipefail -c "$PUBLISH"`');
  const script = /PUBLISH=\$\(cat <<'EOF'\n([\s\S]*?)\n\s*EOF\n/.exec(h)?.[1] ?? "";
  if (!/git push origin HEAD:refs\/heads\/bench-history/.test(script))
    out.push("bench.yml:history: the push is not in the $PUBLISH script");
  if (/^\s*(function\s+)?[A-Za-z_][\w-]*\s*\(\)/m.test(h))
    out.push("bench.yml:history: a shell function, whose set -e an if/&&/|| would switch off");
  if (!/--history-kind "\$HISTORY_KIND"/.test(bench))
    out.push(
      "bench.yml: the record's name does not say whether a weekly run or a release wrote it",
    );
  for (const m of bench.matchAll(/uses:\s*(\S+)/g)) {
    if (!m[1].startsWith("./") && !/@[0-9a-f]{40}$/.test(m[1]))
      out.push(`bench.yml: ${m[1]} is not pinned by sha`);
  }
  const r = blocks(release).jobs.bench ?? "";
  if (!/uses: \.\/\.github\/workflows\/bench\.yml/.test(r) || !/history: true/.test(r))
    out.push("release.yml: no bench job recording the release");
  const include = ruleset.conditions?.ref_name?.include ?? [];
  if (include.length !== 1 || include[0] !== "~DEFAULT_BRANCH")
    out.push(
      "the main ruleset must target the default branch only, so bench-history is outside it",
    );
  return out;
}

test("only bench.yml's history job writes, on main, weekly or on a release (#58)", () => {
  const read = (f) => readFileSync(join(root, f), "utf8").replaceAll("\r\n", "\n");
  const files = {
    bench: read(".github/workflows/bench.yml"),
    release: read(".github/workflows/release.yml"),
    ruleset: JSON.parse(read(".github/settings/rulesets/main.json")),
  };
  assert.deepEqual(benchHistoryProblems(files), []);
  // Fixtures that must fail.
  const pr = files.bench.replaceAll(
    "(github.event_name == 'schedule' || inputs.history == true)",
    "(github.event_name == 'pull_request')",
  );
  assert.match(benchHistoryProblems({ ...files, bench: pr }).join(), /weekly run/);
  const anyRef = files.bench.replaceAll("github.ref == 'refs/heads/main' && (", "(");
  assert.match(benchHistoryProblems({ ...files, bench: anyRef }).join(), /not limited to main/);
  const wide = files.bench.replace(
    "permissions:\n  contents: read",
    "permissions:\n  contents: write",
  );
  assert.match(benchHistoryProblems({ ...files, bench: wide }).join(), /top-level write/);
  const tag = files.bench.replace(
    /actions\/download-artifact@[0-9a-f]{40}/,
    "actions/download-artifact@v8",
  );
  assert.match(benchHistoryProblems({ ...files, bench: tag }).join(), /not pinned/);
  const all = { ...files.ruleset, conditions: { ref_name: { include: ["~ALL"], exclude: [] } } };
  assert.match(benchHistoryProblems({ ...files, ruleset: all }).join(), /default branch only/);
  const inline = files.bench.replace('if bash -euo pipefail -c "$PUBLISH"', 'if eval "$PUBLISH"');
  assert.match(benchHistoryProblems({ ...files, bench: inline }).join(), /bash -euo pipefail/);
  const fn = files.bench.replace("for attempt in", "publish() { true; }\n          for attempt in");
  assert.match(benchHistoryProblems({ ...files, bench: fn }).join(), /a shell function/);
  const noRelease = files.release.replace("history: true", "history: false");
  assert.match(benchHistoryProblems({ ...files, release: noRelease }).join(), /release\.yml/);
});

/** Every `curl` download in a Dockerfile, as [file, line] without --retry-all-errors. */
function curlWithoutRetry(files) {
  const out = [];
  for (const [file, text] of files) {
    text.split(/\r?\n/).forEach((line, i) => {
      if (/\bcurl\s+-\S*f/.test(line) && !line.includes("--retry-all-errors"))
        out.push([file, i + 1]);
    });
  }
  return out;
}

test("every Dockerfile download retries, so a CDN blip does not turn main red (#172)", () => {
  assert.deepEqual(curlWithoutRetry([["D", "RUN curl -fsSL -o x https://e"]]), [["D", 1]]);
  assert.deepEqual(
    curlWithoutRetry([["D", "RUN curl -fsSL --retry 5 --retry-all-errors -o x https://e"]]),
    [],
  );
  const dockerfiles = execFileSync("git", ["ls-files", "*Dockerfile"], {
    cwd: root,
    encoding: "utf8",
  })
    .split("\n")
    .filter(Boolean)
    .map((f) => [f, readFileSync(join(root, f), "utf8")]);
  assert.ok(dockerfiles.length >= 5);
  assert.deepEqual(curlWithoutRetry(dockerfiles), []);
});

// ---- the metric registry: G13, G14, G15 ---------------------------------------------------------

const metricsFixture = () => ({
  registry: {
    schema: "metrics-v1",
    metrics: {
      recall_at_2: { definition: "M.md#K1", direction: "higher", sources: ["bench:recall_at_2"] },
      fa: {
        definition: "M.md#D4",
        direction: "lower",
        sources: ["leaderboard:EXP-0015:false_alarm_*"],
        pair: "det",
      },
      det: {
        definition: "M.md#D4",
        direction: "higher",
        sources: ["leaderboard:EXP-0015:detection_*"],
        pair: "fa",
      },
      target: {
        definition: "M.md#A13",
        direction: "a step down once shown",
        sources: [],
        user_facing_target: { test: "t/x.property.test.ts" },
      },
    },
  },
  gated: ["recall_at_2"],
  read: (p) => (p === "M.md" ? "K1 ... D4 ... A13" : null),
  exists: (p) => p === "t/x.property.test.ts",
  leaderboard: {
    specs: { "EXP-0015": [{ name: "false_alarm_60" }, { name: "detection_200" }] },
    records: [
      {
        experiment: "EXP-0015",
        algorithm_id: "a",
        comparison: { false_alarm_60: {}, detection_200: {} },
      },
    ],
  },
});

test("G15: a registry that covers GATED, with definitions that resolve, passes", () => {
  assert.deepEqual(metricsProblems(metricsFixture()).problems, []);
});

test("G15: a gated metric with no registry entry, or a definition that does not resolve, fails", () => {
  const f = metricsFixture();
  f.gated.push("coverage");
  f.registry.metrics.recall_at_2.definition = "M.md#K9";
  const msgs = metricsProblems(f).problems.join("\n");
  assert.match(msgs, /bench gates coverage, but no metric/);
  assert.match(msgs, /recall_at_2's definition: M\.md has no "K9"/);
});

test("G15: a pair that does not name its partner back fails", () => {
  const f = metricsFixture();
  f.registry.metrics.det.pair = "recall_at_2";
  assert.match(metricsProblems(f).problems.join(), /fa's pair det does not name fa back/);
});

test("G13: an experiment or record that reports one half of a pair alone fails", () => {
  const f = metricsFixture();
  f.leaderboard.records[0].comparison = { false_alarm_60: {} };
  assert.match(metricsProblems(f).problems.join(), /EXP-0015's record of a has fa without det/);
  const g = metricsFixture();
  g.leaderboard.specs["EXP-0015"] = [{ name: "false_alarm_60" }];
  assert.match(metricsProblems(g).problems.join(), /EXP-0015 reports fa without det/);
});

test("G14: a user-facing target needs an existing *.property.test.ts", () => {
  const f = metricsFixture();
  f.exists = () => false;
  assert.match(
    metricsProblems(f).problems.join(),
    /property test t\/x\.property\.test\.ts does not exist/,
  );
  const g = metricsFixture();
  g.registry.metrics.target.user_facing_target.test = "t/x.test.ts";
  assert.match(metricsProblems(g).problems.join(), /needs a \*\.property\.test\.ts/);
});

test("G13, G14, G15: docs/ci/metrics.json passes on this repository", () => {
  assert.deepEqual(checkMetrics(root).problems, []);
});

console.log(`${passed} passed`);
