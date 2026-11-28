#!/usr/bin/env node
// The post-merge audit (ADR 0121, gate G3), ci.yml's `merge-audit` job on every push to main:
// each commit the push brought must be the merge commit of a pull request whose head commit
// passed every required check of .github/settings/rulesets/main.json. A direct push, or an
// admin merge past a red or missing check, fails it, which turns `ci` on main red and opens the
// main-red issue (G5). The one exemption is Release Please's own PR: it is opened with
// GITHUB_TOKEN, which starts no workflow, so no check can ever report on it.
//
// Run (in CI): BEFORE=<sha> AFTER=<sha> node scripts/ci/merge-audit.mjs. Tests: scripts/ci/test-ci.mjs.
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { ghApi, RULESET, repoName, requiredChecks } from "./lib.mjs";

const isReleasePlease = (pr) =>
  pr.user?.login === "github-actions[bot]" && pr.head.ref.startsWith("release-please--");

/** commits: [{ sha, pulls }]; checksFor(headSha) -> Map(check name -> latest conclusion). */
export function auditProblems({ commits, checksFor, required }) {
  const out = [];
  for (const { sha, pulls } of commits) {
    const pr = pulls.find((p) => p.merged_at && p.merge_commit_sha === sha);
    if (!pr) {
      out.push(
        `${sha.slice(0, 12)} reached main without a pull request (a direct push): every change goes through a PR (ADR 0121)`,
      );
      continue;
    }
    if (isReleasePlease(pr)) continue;
    const checks = checksFor(pr.head.sha);
    for (const r of required) {
      const c = checks.get(r);
      if (c === undefined)
        out.push(
          `#${pr.number} was merged as ${sha.slice(0, 12)} but \`${r}\` never reported on its head`,
        );
      else if (c !== "success")
        out.push(`#${pr.number} was merged as ${sha.slice(0, 12)} with \`${r}\` ${c}`);
    }
  }
  return out;
}

function main() {
  const root = join(dirname(fileURLToPath(import.meta.url)), "../..");
  const repo = repoName();
  const required = requiredChecks(JSON.parse(readFileSync(join(root, RULESET), "utf8")));
  const before = process.env.BEFORE ?? "";
  const after = process.env.AFTER;
  let shas = [after];
  if (before && !/^0+$/.test(before)) {
    shas = ghApi(`repos/${repo}/compare/${before}...${after}`).commits.map((c) => c.sha);
  }
  const commits = shas.map((sha) => ({ sha, pulls: ghApi(`repos/${repo}/commits/${sha}/pulls`) }));
  const checksFor = (head) => {
    const runs = ghApi(`repos/${repo}/commits/${head}/check-runs?per_page=100`).check_runs;
    const m = new Map();
    for (const r of runs.sort((a, b) => Date.parse(a.started_at) - Date.parse(b.started_at)))
      m.set(r.name, r.conclusion);
    return m;
  };
  const problems = auditProblems({ commits, checksFor, required });
  for (const p of problems) console.error(`::error title=Merge audit::${p}`);
  console.log(`merge audit: ${commits.length} commits, ${problems.length} problems`);
  if (problems.length) process.exit(1);
}

if (process.argv[1] && fileURLToPath(import.meta.url) === process.argv[1]) main();
