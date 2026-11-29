// Shared helpers of the CI gates (ADR 0121): a reader for the parts of a workflow file the gates
// need (its triggers and its jobs' check names), the ruleset's required checks, and `gh api`.
// No dependencies: the workflows run these before any install.
import { execFileSync } from "node:child_process";
import { readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";

export const WORKFLOWS = ".github/workflows";
export const RULESET = ".github/settings/rulesets/main.json";

/**
 * The triggers and jobs of a workflow. on: { <event>: { keys: Set, types: string[] | null } };
 * jobs: [{ id, check }], where check is the job's name (else its id), the check run's name.
 */
export function parseWorkflow(yaml) {
  const lines = yaml.replaceAll("\r\n", "\n").split("\n");
  const name = /^name:\s*(.+?)\s*$/m.exec(yaml)?.[1]?.replace(/^(["'])(.*)\1$/, "$2") ?? null;
  const on = {};
  const at = lines.findIndex((l) => /^(on|"on"):/.test(l));
  if (at >= 0) {
    const inline = lines[at].replace(/^(on|"on"):\s*/, "").replace(/\s+#.*$/, "");
    if (inline) {
      for (const e of inline.replace(/^\[|\]$/g, "").split(",")) {
        if (e.trim()) on[e.trim()] = { keys: new Set(), types: null };
      }
    } else {
      let current = null;
      let inTypes = false;
      for (const line of lines.slice(at + 1)) {
        if (/^\S/.test(line) && !line.startsWith("#")) break;
        if (/^\s*(#|$)/.test(line)) continue;
        const ev = /^ {2}([\w-]+):\s*(.*)$/.exec(line);
        if (ev) {
          current = { keys: new Set(), types: null };
          on[ev[1]] = current;
          inTypes = false;
          continue;
        }
        const key = /^ {4}([\w-]+):\s*(.*)$/.exec(line);
        if (key && current) {
          current.keys.add(key[1]);
          inTypes = key[1] === "types";
          if (inTypes && key[2].startsWith("[")) {
            current.types = key[2]
              .replace(/^\[|\]$/g, "")
              .split(",")
              .map((s) => s.trim())
              .filter(Boolean);
            inTypes = false;
          } else if (inTypes) current.types = [];
          continue;
        }
        const item = /^ {6}-\s*(\S+)/.exec(line);
        if (item && current && inTypes) current.types.push(item[1]);
      }
    }
  }
  const jobs = [];
  const start = lines.findIndex((l) => /^jobs:\s*$/.test(l));
  if (start >= 0) {
    let job = null;
    for (const line of lines.slice(start + 1)) {
      if (/^\S/.test(line) && !line.startsWith("#")) break;
      const id = /^ {2}([A-Za-z0-9_-]+):\s*$/.exec(line);
      if (id) {
        job = { id: id[1], check: id[1] };
        jobs.push(job);
        continue;
      }
      const n = /^ {4}name:\s*(.+?)\s*$/.exec(line);
      if (job && n) job.check = n[1].replace(/^(["'])(.*)\1$/, "$2");
    }
  }
  return { name, on, jobs };
}

/** Every workflow under root, parsed: [{ file, yaml, ...parseWorkflow }]. */
export function loadWorkflows(root) {
  const dir = join(root, WORKFLOWS);
  return readdirSync(dir)
    .filter((f) => /\.ya?ml$/.test(f))
    .sort()
    .map((file) => {
      const yaml = readFileSync(join(dir, file), "utf8").replaceAll("\r\n", "\n");
      return { file, yaml, ...parseWorkflow(yaml) };
    });
}

/** The required status check names of a ruleset object. */
export function requiredChecks(ruleset) {
  const rule = ruleset.rules.find((r) => r.type === "required_status_checks");
  return (rule?.parameters?.required_status_checks ?? []).map((c) => c.context);
}

/** `gh api <path>` parsed as JSON (GH_TOKEN from the environment). */
export function ghApi(path, extra = []) {
  return JSON.parse(
    execFileSync("gh", ["api", path, ...extra], { encoding: "utf8", maxBuffer: 64 << 20 }),
  );
}

/** owner/repo from GITHUB_REPOSITORY. */
export function repoName() {
  const r = process.env.GITHUB_REPOSITORY;
  if (!r) throw new Error("GITHUB_REPOSITORY is not set");
  return r;
}

export const DAY_MS = 24 * 60 * 60 * 1000;
