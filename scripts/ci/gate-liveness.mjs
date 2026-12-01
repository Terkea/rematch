#!/usr/bin/env node
// Gate liveness (ADR 0121, gates G4, G5 and G6): checks that the gates exist, report, and are
// honest about their error rates.
//
// Offline (every pull request and push, in ci.yml's `gate-liveness` job):
//   1. each required check of .github/settings/rulesets/main.json is the check name of exactly
//      one workflow job, and that workflow triggers on every pull request (no paths,
//      paths-ignore or branches-ignore filter; types, if listed, include opened, synchronize
//      and reopened), so the check always reports;
//   2. no workflow runs only on pull requests unless each of its checks is required;
//   3. docs/ci/gates.json gives every required check (or each of its parts) an error rate:
//      `exact` (a deterministic pass/fail), `proven` (a math.md result proving its false-alarm
//      rate), `waived` until an experiment decides (or a date), or `blocking`: unproven but
//      kept blocking by the maintainer's choice, with the experiment that will measure it
//      (`measured_by`). An unproven part, a missing entry, a missing proof, an expired waiver or
//      a blocking part whose experiment is decided fails; a live waiver or blocking part warns;
//   4. docs/ci/flaky.json is valid (scripts/ci/flaky.mjs).
// --main-red (pull requests): while an issue labelled main-red is open, every pull request fails
// unless it is labelled fix-main (PR_LABELS, comma-separated).
// --online (weekly, gate-liveness.yml): the head commit of every pull request merged in the last
// 7 days passed every required check, and bench.yml, lab.yml and lean.yml each had a successful
// scheduled run in the last 8 days (a workflow that never had a scheduled run only warns).
//
// --waived <check> prints the parts of <check> whose waiver is live, comma-separated: a gate runs
// them but only warns on them (bench.yml passes the list to `cli bench run --waive`). An expired
// waiver drops out, so the part fails again without anyone editing the gate.
//
// Run: node scripts/ci/gate-liveness.mjs [--main-red] [--online] [--waived CHECK].
// Tests: node scripts/ci/test-ci.mjs.
import { existsSync, readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { FLAKY, flakyProblems } from "./flaky.mjs";
import { DAY_MS, ghApi, loadWorkflows, RULESET, repoName, requiredChecks } from "./lib.mjs";

export const GATES = "docs/ci/gates.json";
export const SCHEDULED = ["bench.yml", "lab.yml", "lean.yml"];
const FILTERS = ["paths", "paths-ignore", "branches-ignore"];
const NEEDED_TYPES = ["opened", "synchronize", "reopened"];

/** Rules 1 and 2. */
export function structureProblems({ required, workflows }) {
  const out = [];
  const req = new Set(required);
  for (const r of required) {
    const jobs = workflows.flatMap((w) =>
      w.jobs.filter((j) => j.check === r).map((j) => ({ w, j })),
    );
    if (jobs.length === 0) {
      out.push(`required check \`${r}\`: no job in .github/workflows reports it`);
      continue;
    }
    if (jobs.length > 1) {
      out.push(
        `required check \`${r}\` is reported by more than one job: ${jobs.map(({ w, j }) => `${w.file}:${j.id}`).join(", ")}; give each a unique name`,
      );
    }
    for (const { w } of jobs) {
      const pr = w.on.pull_request;
      if (!pr) {
        out.push(
          `required check \`${r}\` (${w.file}) never runs on pull_request, so it never reports on a PR`,
        );
        continue;
      }
      const filters = FILTERS.filter((f) => pr.keys.has(f));
      if (filters.length) {
        out.push(
          `required check \`${r}\` (${w.file}) has a pull_request ${filters.join(" and ")} filter, so it does not report on every PR; decide in a first step instead (scripts/ci/paths-changed.mjs)`,
        );
      }
      if (pr.types) {
        const missing = NEEDED_TYPES.filter((t) => !pr.types.includes(t));
        if (missing.length)
          out.push(`required check \`${r}\` (${w.file}) does not run on ${missing.join(", ")}`);
      }
    }
  }
  for (const w of workflows) {
    const events = Object.keys(w.on).filter((e) => e !== "workflow_dispatch");
    if (events.length !== 1 || events[0] !== "pull_request") continue;
    for (const j of w.jobs) {
      if (!req.has(j.check)) {
        out.push(
          `${w.file} runs only on pull requests, but \`${j.check}\` is not a required check: require it or run it on main too`,
        );
      }
    }
  }
  return out;
}

const KINDS = ["exact", "proven", "waived", "blocking", "unproven", "parts"];

/** A waiver that has not expired: its experiment has no decision and its date (if any) is ahead. */
export function waiverIsLive(g, { exists, today }) {
  return (
    g?.kind === "waived" &&
    /^EXP-\d{4}$/.test(g.until ?? "") &&
    !exists(`lab/experiments/${g.until}/decision.md`) &&
    !(g.expires && g.expires < today)
  );
}

/** The parts of `check` whose waiver is live, sorted ([] for a check without parts). */
export function liveWaivers({ gates, check, exists, today }) {
  const g = gates?.checks?.[check];
  if (g?.kind !== "parts") return [];
  return Object.entries(g.parts ?? {})
    .filter(([, sub]) => waiverIsLive(sub, { exists, today }))
    .map(([p]) => p)
    .sort();
}

/** Rule 3. Returns { problems, warnings }. */
export function gatesProblems({ required, gates, exists, read, today }) {
  const problems = [];
  const warnings = [];
  if (gates?.schema !== "gates-v1" || typeof gates.checks !== "object") {
    return { problems: [`${GATES}: schema is not "gates-v1"`], warnings };
  }
  const one = (name, g) => {
    if (
      g?.required_since !== undefined &&
      !/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(\.\d+)?(Z|[+-]\d{2}:\d{2})$/.test(g.required_since)
    )
      problems.push(`${GATES}: ${name}'s required_since must be an ISO time with its zone`);
    if (!g || !KINDS.includes(g.kind))
      return problems.push(`${GATES}: ${name} has no kind (${KINDS.join(", ")})`);
    if (g.kind === "exact") {
      if (!g.why) problems.push(`${GATES}: ${name} is exact but says not why`);
    } else if (g.kind === "proven") {
      const m = /^([^#]+\/math\.md)#(Result \d+)$/.exec(g.proof ?? "");
      if (!m) return problems.push(`${GATES}: ${name}'s proof must be <path>/math.md#Result N`);
      const text = read(m[1]);
      if (text === null) return problems.push(`${GATES}: ${name}'s proof ${m[1]} does not exist`);
      if (!new RegExp(`\\*\\*${m[2]}[ .(]`).test(text))
        problems.push(`${GATES}: ${name}'s proof: ${m[1]} has no ${m[2]}`);
    } else if (g.kind === "waived") {
      if (!/^EXP-\d{4}$/.test(g.until ?? ""))
        return problems.push(`${GATES}: ${name}'s waiver needs until: EXP-NNNN`);
      if (!g.why) problems.push(`${GATES}: ${name}'s waiver says not why`);
      if (exists(`lab/experiments/${g.until}/decision.md`)) {
        problems.push(
          `${GATES}: ${name}'s waiver expired: ${g.until} is decided; prove the gate, make it report-only or drop it`,
        );
      } else if (g.expires && g.expires < today) {
        problems.push(`${GATES}: ${name}'s waiver expired on ${g.expires}`);
      } else {
        warnings.push(
          `${name} is waived until ${g.until} decides${g.expires ? ` (at the latest ${g.expires})` : ""}: ${g.why}`,
        );
      }
    } else if (g.kind === "blocking") {
      // Blocking by the maintainer's choice, its false-alarm rate not yet proven (ADR 0121, G6,
      // 2026-12-01): it fails pull requests like any gate, and names the experiment that will
      // measure it, so it cannot be forgotten. It is not a waiver: --waived never lists it.
      if (!/^EXP-\d{4}$/.test(g.measured_by ?? "")) {
        return problems.push(
          `${GATES}: ${name} blocks unproven but names no experiment that will measure it (measured_by: EXP-NNNN)`,
        );
      }
      if (!g.why) problems.push(`${GATES}: ${name} blocks unproven but says not why`);
      if (exists(`lab/experiments/${g.measured_by}/decision.md`)) {
        problems.push(
          `${GATES}: ${name}: ${g.measured_by} is decided: prove the gate, waive it or drop it`,
        );
      } else {
        warnings.push(
          `${name} blocks with an unproven false-alarm rate until ${g.measured_by} measures it: ${g.why}`,
        );
      }
    } else if (g.kind === "unproven") {
      problems.push(
        `${GATES}: ${name} is unproven: its false-alarm rate is unknown, so it cannot be required without a waiver`,
      );
    } else if (g.kind === "parts") {
      const parts = Object.entries(g.parts ?? {});
      if (parts.length === 0) problems.push(`${GATES}: ${name} has kind parts but no parts`);
      for (const [p, sub] of parts) {
        if (sub?.kind === "parts") problems.push(`${GATES}: ${name}.${p}: parts do not nest`);
        else one(`${name}.${p}`, sub);
      }
    }
  };
  for (const r of required) {
    if (!(r in gates.checks))
      problems.push(
        `required check \`${r}\` is required but ${GATES} has no entry for its error rate`,
      );
    else one(r, gates.checks[r]);
  }
  for (const name of Object.keys(gates.checks)) {
    if (!required.includes(name)) warnings.push(`${GATES}: ${name} is not a required check`);
  }
  return { problems, warnings };
}

/** G5: an open main-red issue fails every pull request but a fix-main one. */
export function mainRedProblems({ openIssues, prLabels }) {
  if (openIssues.length === 0 || prLabels.includes("fix-main")) return [];
  return openIssues.map(
    (i) =>
      `main is red (#${i.number} ${i.title}): fix main first, or label this pull request fix-main if it is the fix`,
  );
}

/**
 * The online rules over fetched data. mergedPrs: [{ number, head, mergedAt, checks: Map }].
 * requiredSince: { check: ISO time } from docs/ci/gates.json; a pull request merged before a
 * check became required did not owe it (the ruleset gained lab, bench, lean, claims and
 * gate-liveness in #140, and #85, #141 and #142, merged before, turned main red for a week).
 */
export function onlineProblems({ required, mergedPrs, scheduled, now, requiredSince = {} }) {
  const problems = [];
  const warnings = [];
  for (const pr of mergedPrs) {
    for (const r of required) {
      const since = requiredSince[r];
      if (since && pr.mergedAt && Date.parse(pr.mergedAt) < Date.parse(since)) continue;
      const c = pr.checks.get(r);
      if (c !== "success") {
        problems.push(
          `#${pr.number} merged with \`${r}\` ${c ?? "never reported"} on its head ${pr.head.slice(0, 12)}`,
        );
      }
    }
  }
  const since = new Date(now - 8 * DAY_MS).toISOString().slice(0, 10);
  for (const [file, runs] of Object.entries(scheduled)) {
    if (runs.length === 0) {
      warnings.push(`${file} has never had a scheduled run (report-only until its first one)`);
      continue;
    }
    const ok = runs.some(
      (r) => r.conclusion === "success" && Date.parse(r.created_at) >= now - 8 * DAY_MS,
    );
    if (!ok) problems.push(`${file} has no successful scheduled run since ${since}`);
  }
  return { problems, warnings };
}

/** Fetches what onlineProblems needs (gh api, read-only token). */
export function fetchOnline(repo, required, now, gh = ghApi) {
  const since = now - 7 * DAY_MS;
  const pulls = gh(
    `repos/${repo}/pulls?state=closed&base=main&sort=updated&direction=desc&per_page=100`,
  );
  const mergedPrs = [];
  for (const p of pulls) {
    if (!p.merged_at || Date.parse(p.merged_at) < since) continue;
    // Release Please's PR is opened with GITHUB_TOKEN, which starts no workflow (ADR 0121).
    if (p.user?.login === "github-actions[bot]" && p.head.ref.startsWith("release-please--"))
      continue;
    const runs = gh(`repos/${repo}/commits/${p.head.sha}/check-runs?per_page=100`).check_runs;
    const checks = new Map();
    for (const r of runs.sort((a, b) => Date.parse(a.started_at) - Date.parse(b.started_at))) {
      checks.set(r.name, r.conclusion);
    }
    mergedPrs.push({ number: p.number, head: p.head.sha, mergedAt: p.merged_at, checks });
  }
  const scheduled = {};
  for (const file of SCHEDULED) {
    scheduled[file] = gh(
      `repos/${repo}/actions/workflows/${file}/runs?event=schedule&status=completed&per_page=20`,
    ).workflow_runs;
  }
  return { required, mergedPrs, scheduled, now };
}

/** Rules 1 to 4 on the repository. */
export function offline(root) {
  const read = (p) => {
    try {
      return readFileSync(join(root, p), "utf8");
    } catch {
      return null;
    }
  };
  const required = requiredChecks(JSON.parse(read(RULESET)));
  const problems = structureProblems({ required, workflows: loadWorkflows(root) });
  const raw = read(GATES);
  const today = new Date().toISOString().slice(0, 10);
  const g =
    raw === null
      ? { problems: [`${GATES} does not exist`], warnings: [] }
      : gatesProblems({
          required,
          gates: JSON.parse(raw),
          exists: (p) => existsSync(join(root, p)),
          read,
          today,
        });
  problems.push(...g.problems);
  const flaky = read(FLAKY);
  if (flaky === null) problems.push(`${FLAKY} does not exist`);
  else problems.push(...flakyProblems(JSON.parse(flaky), { required, today }));
  return { problems, warnings: g.warnings, required };
}

function main() {
  const root = join(dirname(fileURLToPath(import.meta.url)), "../..");
  const args = process.argv.slice(2);
  const w = args.indexOf("--waived");
  if (w >= 0) {
    const check = args[w + 1];
    if (!check) {
      console.error("--waived needs a check name");
      process.exit(2);
    }
    const gates = JSON.parse(readFileSync(join(root, GATES), "utf8"));
    if (!gates.checks?.[check]) {
      console.error(`${GATES} has no check ${check}`);
      process.exit(2);
    }
    const today = new Date().toISOString().slice(0, 10);
    const exists = (p) => existsSync(join(root, p));
    console.log(liveWaivers({ gates, check, exists, today }).join(","));
    return;
  }
  const { problems, warnings, required } = offline(root);
  if (args.includes("--main-red")) {
    const issues = ghApi(`repos/${repoName()}/issues?labels=main-red&state=open&per_page=20`);
    const prLabels = (process.env.PR_LABELS ?? "").split(",").filter(Boolean);
    problems.push(...mainRedProblems({ openIssues: issues, prLabels }));
  }
  if (args.includes("--online")) {
    const gates = JSON.parse(readFileSync(join(root, GATES), "utf8"));
    const requiredSince = Object.fromEntries(
      Object.entries(gates.checks ?? {})
        .filter(([, g]) => g.required_since)
        .map(([name, g]) => [name, g.required_since]),
    );
    const r = onlineProblems({
      ...fetchOnline(repoName(), required, Date.now()),
      requiredSince,
    });
    problems.push(...r.problems);
    warnings.push(...r.warnings);
  }
  for (const w of warnings) console.log(`warn ${w}`);
  for (const p of problems) console.error(p);
  console.log(
    `gate liveness: ${required.length} required checks, ${problems.length} problems, ${warnings.length} warnings`,
  );
  if (problems.length) process.exit(1);
}

if (process.argv[1] && fileURLToPath(import.meta.url) === process.argv[1]) main();
