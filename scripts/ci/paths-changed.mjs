#!/usr/bin/env node
// Whether a path-scoped gate needs to do its real work (ADR 0121). A required check must report
// on every pull request, so bench.yml, lab.yml and lean.yml trigger on all of them and this is
// their first step: it writes run=true or run=false to $GITHUB_OUTPUT, and every later step is
// `if: steps.scope.outputs.run == 'true'`, so an unrelated PR passes in seconds.
//
// A pull request compares its base with its merge commit; a push compares `before` with HEAD.
// Anything else (schedule, workflow_dispatch, workflow_call), or a base it cannot read, runs.
//
// Run: node scripts/ci/paths-changed.mjs --event E --base SHA -- <glob>...
// Tests: node scripts/ci/test-ci.mjs.
import { execFileSync } from "node:child_process";
import { appendFileSync } from "node:fs";
import { fileURLToPath } from "node:url";

/** A glob (`**` any depth, `*` within a segment) as an anchored RegExp. */
export function globToRegExp(glob) {
  let re = "";
  for (let i = 0; i < glob.length; i++) {
    const c = glob[i];
    if (c === "*" && glob[i + 1] === "*") {
      re += ".*";
      i++;
      if (glob[i + 1] === "/") i++;
    } else if (c === "*") re += "[^/]*";
    else re += c.replace(/[.+?^${}()|[\]\\]/g, "\\$&");
  }
  return new RegExp(`^${re}$`);
}

/** files: the changed paths, or null when they could not be read. */
export function decide({ event, files, patterns }) {
  if (event !== "pull_request" && event !== "push")
    return { run: true, why: `a ${event} run always runs` };
  if (files === null) return { run: true, why: "the base commit could not be read, so it runs" };
  const res = patterns.map(globToRegExp);
  const hit = files.find((f) => res.some((r) => r.test(f)));
  return hit
    ? { run: true, why: `${hit} changed` }
    : { run: false, why: "no path this gate checks changed" };
}

function changedFiles(base) {
  if (!base || /^0+$/.test(base)) return null;
  const git = (args) =>
    execFileSync("git", args, { encoding: "utf8", stdio: ["ignore", "pipe", "ignore"] });
  try {
    git(["cat-file", "-e", `${base}^{commit}`]);
  } catch {
    try {
      git(["fetch", "--no-tags", "--depth=1", "origin", base]);
    } catch {
      return null;
    }
  }
  try {
    return git(["diff", "--name-only", base, "HEAD"]).split("\n").filter(Boolean);
  } catch {
    return null;
  }
}

function main() {
  const args = process.argv.slice(2);
  const sep = args.indexOf("--");
  const opt = (n) => {
    const i = args.indexOf(n);
    return i >= 0 && (sep < 0 || i < sep) ? args[i + 1] : undefined;
  };
  const event = opt("--event") ?? "";
  const patterns = sep >= 0 ? args.slice(sep + 1) : [];
  const d = decide({
    event,
    files: event === "pull_request" || event === "push" ? changedFiles(opt("--base")) : [],
    patterns,
  });
  console.log(`run=${d.run}: ${d.why}`);
  if (process.env.GITHUB_OUTPUT) appendFileSync(process.env.GITHUB_OUTPUT, `run=${d.run}\n`);
}

if (process.argv[1] && fileURLToPath(import.meta.url) === process.argv[1]) main();
