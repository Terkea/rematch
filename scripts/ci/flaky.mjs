#!/usr/bin/env node
// The flake quarantine (ADR 0121, gate G7). docs/ci/flaky.json lists each known flaky test:
//   { "schema": "flaky-v1", "tests": [ { "id", "job", "issue", "expires" } ] }
// with the required job it runs in, the issue that tracks its fix, and a date after which the
// entry fails (fix it or extend it on purpose).
//
// --rerun-guard, the first step of every required job after checkout: a re-run attempt
// (GITHUB_RUN_ATTEMPT > 1) fails, so re-running until green cannot hide a failure, unless the
// pull request has the label flake-rerun and its body has a line `flake-rerun: <id>` naming a
// quarantined test of this job (CHECK_NAME). Re-runs of pushes and schedules always fail: push
// a fix instead.
//
// Run: node scripts/ci/flaky.mjs [--rerun-guard]. Tests: node scripts/ci/test-ci.mjs.
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { ghApi, RULESET, repoName, requiredChecks } from "./lib.mjs";

export const FLAKY = "docs/ci/flaky.json";

export function flakyProblems(flaky, { required, today }) {
  if (flaky?.schema !== "flaky-v1" || !Array.isArray(flaky.tests))
    return [`${FLAKY}: schema is not "flaky-v1"`];
  const out = [];
  flaky.tests.forEach((t, i) => {
    const at = `${FLAKY}: tests[${i}] (${t?.id ?? "no id"})`;
    if (typeof t?.id !== "string" || !t.id) out.push(`${at}: id must be the test's name`);
    if (!Number.isInteger(t?.issue))
      out.push(`${at}: issue must be the number of the issue tracking the fix`);
    if (!required.includes(t?.job))
      out.push(`${at}: job ${JSON.stringify(t?.job)} is not a required check`);
    if (!/^\d{4}-\d{2}-\d{2}$/.test(t?.expires ?? ""))
      out.push(`${at}: expires must be YYYY-MM-DD`);
    else if (t.expires < today) out.push(`${at}: the quarantine expired on ${t.expires}`);
  });
  return out;
}

/** Problems with a re-run attempt. pr: { labels: string[], body } or null. */
export function rerunProblems({ attempt, job, event, pr, flaky, today }) {
  if (attempt <= 1) return [];
  if (event !== "pull_request" || !pr) {
    return [
      `attempt ${attempt} of a ${event} run: a re-run cannot turn a failure green (ADR 0121); push a fix instead`,
    ];
  }
  if (!pr.labels.includes("flake-rerun")) {
    return [
      `attempt ${attempt}: a re-run needs the label flake-rerun and a body line "flake-rerun: <test>" naming a test quarantined in ${FLAKY}`,
    ];
  }
  const named = [...(pr.body ?? "").matchAll(/^flake-rerun:\s*(.+?)\s*$/gm)].map((m) => m[1]);
  const live = new Set(
    flaky.tests.filter((t) => t.job === job && t.expires >= today).map((t) => t.id),
  );
  const ok = named.filter((n) => live.has(n));
  if (ok.length === 0) {
    return [
      `attempt ${attempt}: ${named.length ? named.map((n) => JSON.stringify(n)).join(", ") : "the body names no test"}: not a quarantined test of \`${job}\` in ${FLAKY}`,
    ];
  }
  return [];
}

function main() {
  const root = join(dirname(fileURLToPath(import.meta.url)), "../..");
  const today = new Date().toISOString().slice(0, 10);
  const flaky = JSON.parse(readFileSync(join(root, FLAKY), "utf8"));
  const required = requiredChecks(JSON.parse(readFileSync(join(root, RULESET), "utf8")));
  const problems = flakyProblems(flaky, { required, today });
  if (process.argv.includes("--rerun-guard")) {
    const attempt = Number(process.env.GITHUB_RUN_ATTEMPT ?? "1");
    const event = process.env.GITHUB_EVENT_NAME ?? "";
    let pr = null;
    if (attempt > 1 && event === "pull_request") {
      const ev = JSON.parse(readFileSync(process.env.GITHUB_EVENT_PATH, "utf8"));
      // The live PR, not the event's copy: the label and the body are added before the re-run.
      const live = ghApi(`repos/${repoName()}/pulls/${ev.pull_request.number}`);
      pr = { labels: live.labels.map((l) => l.name), body: live.body ?? "" };
    }
    problems.push(
      ...rerunProblems({ attempt, job: process.env.CHECK_NAME, event, pr, flaky, today }),
    );
  }
  for (const p of problems) console.error(p);
  if (problems.length) process.exit(1);
  console.log(`flaky: ${flaky.tests.length} quarantined tests, no problem`);
}

if (process.argv[1] && fileURLToPath(import.meta.url) === process.argv[1]) main();
