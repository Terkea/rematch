#!/usr/bin/env node
// The main-red issue (ADR 0121, gate G5), run by main-red.yml on workflow_run: a failed run of a
// watched workflow on main, scheduled runs included, opens an issue labelled main-red, or
// comments on the open one; a successful run comments, and closes the issue once the latest
// main run of every watched workflow succeeded. While it is open, gate-liveness --main-red fails
// every pull request not labelled fix-main.
//
// Run (in CI): RUN_JSON=<the workflow_run payload> node scripts/ci/main-red.mjs.
// Tests: node scripts/ci/test-ci.mjs.
import { execFileSync } from "node:child_process";
import { fileURLToPath } from "node:url";
import { ghApi, repoName } from "./lib.mjs";

/** The workflows main-red.yml listens to (their `name:`). */
export const WATCHED = [
  "CI",
  "Claims",
  "Lab",
  "Benchmark",
  "Lean",
  "Gate liveness",
  "Settings drift",
  "Release",
];
const RED = new Set(["failure", "timed_out", "startup_failure"]);

/**
 * run: { workflow, conclusion, url, sha, event }; openIssue: { number } | null; latest: the
 * latest completed main run of each watched workflow, [{ workflow, conclusion }].
 */
export function mainRedAction({ run, openIssue, latest }) {
  const line = `${run.workflow} ${run.conclusion} on main at ${run.sha.slice(0, 12)} (${run.event}): ${run.url}`;
  if (RED.has(run.conclusion)) {
    if (openIssue) return { kind: "comment", number: openIssue.number, body: line };
    return {
      kind: "create",
      title: "main is red",
      body: `${line}\n\nWhile this issue is open, gate-liveness fails every pull request that is not labelled \`fix-main\` (ADR 0121). It closes itself when the latest main run of every watched workflow is green.`,
    };
  }
  if (run.conclusion !== "success" || !openIssue) return { kind: "none" };
  const red = latest.filter((l) => l.conclusion !== "success").map((l) => l.workflow);
  if (red.length)
    return {
      kind: "comment",
      number: openIssue.number,
      body: `${line}\n\nStill red: ${red.join(", ")}.`,
    };
  return {
    kind: "close",
    number: openIssue.number,
    body: `${line}\n\nEvery watched workflow is green on main.`,
  };
}

function main() {
  const repo = repoName();
  const w = JSON.parse(process.env.RUN_JSON);
  const run = {
    workflow: w.name,
    conclusion: w.conclusion,
    url: w.html_url,
    sha: w.head_sha,
    event: w.event,
  };
  const open = ghApi(`repos/${repo}/issues?labels=main-red&state=open&per_page=5`)[0] ?? null;
  const runs = ghApi(
    `repos/${repo}/actions/runs?branch=main&status=completed&per_page=100`,
  ).workflow_runs;
  const latest = [];
  for (const name of WATCHED) {
    const r = runs.find((x) => x.name === name && x.event !== "pull_request");
    if (r) latest.push({ workflow: name, conclusion: r.conclusion });
  }
  const a = mainRedAction({ run, openIssue: open, latest });
  const gh = (...args) => execFileSync("gh", args, { stdio: "inherit" });
  if (a.kind === "create")
    gh("issue", "create", "-R", repo, "--title", a.title, "--body", a.body, "--label", "main-red");
  if (a.kind === "comment") gh("issue", "comment", String(a.number), "-R", repo, "--body", a.body);
  if (a.kind === "close") gh("issue", "close", String(a.number), "-R", repo, "--comment", a.body);
  console.log(`main-red: ${a.kind}`);
}

if (process.argv[1] && fileURLToPath(import.meta.url) === process.argv[1]) main();
