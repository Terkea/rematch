// The metric registry (ADR 0121): docs/ci/metrics.json.
//
// G15: every metric the bench gates (results.rs GATED) is registered, every definition resolves to
// text in its file, and every pair is mutual.
// G13: a paired metric is never reported alone. For every pair with leaderboard sources, an
// experiment whose specs name one half names the other, and so does each of its records.
// G14: a target shown to players names a seeded property test that exists.
//
// Run: node scripts/ci/metrics.mjs (also run by scripts/ci/test-ci.mjs).

import { existsSync, readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

export const METRICS = "docs/ci/metrics.json";
const DIRECTIONS = ["higher", "lower", "closer to 0.8", "exact", "a step down once shown"];

/** The names in results.rs's `GATED`. */
export function gatedNames(src) {
  const m = /pub const GATED: \[&str; \d+\] = \[([^\]]*)\]/.exec(src);
  if (!m) throw new Error("GATED not found in results.rs");
  return [...m[1].matchAll(/"([a-z0-9_]+)"/g)].map((x) => x[1]);
}

/** Whether a leaderboard source pattern (`EXP-NNNN:name`, `*` suffix) matches. */
function matches(pattern, exp, name) {
  const [e, n] = pattern.split(":");
  if (e !== exp) return false;
  return n.endsWith("*") ? name.startsWith(n.slice(0, -1)) : name === n;
}

/** The metric names of one half of a pair in a list of names, for one experiment. */
function half(metric, exp, names) {
  const pats = metric.sources
    .filter((s) => s.startsWith("leaderboard:"))
    .map((s) => s.slice("leaderboard:".length));
  return names.filter((n) => pats.some((p) => matches(p, exp, n)));
}

/** { problems } for the registry against GATED, the files and the leaderboard. */
export function metricsProblems({ registry, gated, read, exists, leaderboard }) {
  const problems = [];
  if (registry?.schema !== "metrics-v1" || typeof registry.metrics !== "object") {
    return { problems: [`${METRICS}: schema is not "metrics-v1"`] };
  }
  const metrics = registry.metrics;
  const benchSources = new Set();
  for (const [name, m] of Object.entries(metrics)) {
    if (!DIRECTIONS.includes(m.direction))
      problems.push(`${METRICS}: ${name}'s direction must be one of ${DIRECTIONS.join(", ")}`);
    const hash = (m.definition ?? "").indexOf("#");
    if (hash <= 0) {
      problems.push(`${METRICS}: ${name}'s definition must be <file>#<text>`);
    } else {
      const file = m.definition.slice(0, hash);
      const text = m.definition.slice(hash + 1);
      const body = read(file);
      if (body === null) problems.push(`${METRICS}: ${name}'s definition ${file} does not exist`);
      else if (!body.includes(text))
        problems.push(`${METRICS}: ${name}'s definition: ${file} has no "${text}"`);
    }
    if (!Array.isArray(m.sources)) problems.push(`${METRICS}: ${name} has no sources list`);
    for (const s of m.sources ?? []) {
      if (s.startsWith("bench:")) benchSources.add(s.slice("bench:".length));
      else if (!/^leaderboard:EXP-\d{4}:[a-z0-9_:]+\*?$/.test(s))
        problems.push(
          `${METRICS}: ${name}'s source ${s} is not bench:<name> or leaderboard:EXP-NNNN:<name>`,
        );
    }
    if (m.pair !== undefined) {
      const other = metrics[m.pair];
      if (!other) problems.push(`${METRICS}: ${name}'s pair ${m.pair} is not registered`);
      else if (other.pair !== name)
        problems.push(`${METRICS}: ${name}'s pair ${m.pair} does not name ${name} back`);
    }
    if (m.user_facing_target !== undefined) {
      const test = m.user_facing_target?.test ?? "";
      if (!/\.property\.test\.tsx?$/.test(test))
        problems.push(`${METRICS}: ${name}'s user-facing target needs a *.property.test.ts`);
      else if (!exists(test))
        problems.push(`${METRICS}: ${name}'s property test ${test} does not exist`);
    }
  }
  for (const g of gated) {
    if (!benchSources.has(g))
      problems.push(`the bench gates ${g}, but no metric in ${METRICS} has the source bench:${g}`);
  }
  // G13: both halves of a pair, in the specs and in every record.
  for (const [name, m] of Object.entries(metrics)) {
    if (!m.pair || !metrics[m.pair] || name > m.pair) continue;
    const other = metrics[m.pair];
    for (const [exp, specs] of Object.entries(leaderboard?.specs ?? {})) {
      const names = specs.map((s) => s.name);
      const a = half(m, exp, names);
      const b = half(other, exp, names);
      if (a.length === 0 && b.length === 0) continue;
      if (a.length === 0 || b.length === 0) {
        const [has, lacks] = a.length ? [name, m.pair] : [m.pair, name];
        problems.push(
          `lab/leaderboard.json: ${exp} reports ${has} without ${lacks}; a pair is reported together (G13)`,
        );
        continue;
      }
      for (const r of leaderboard.records ?? []) {
        if (r.experiment !== exp) continue;
        const got = Object.keys(r.comparison ?? r.metrics ?? {});
        const ra = half(m, exp, got);
        const rb = half(other, exp, got);
        if (ra.length > 0 !== rb.length > 0) {
          problems.push(
            `lab/leaderboard.json: ${exp}'s record of ${r.algorithm_id} has ${ra.length ? name : m.pair} without ${ra.length ? m.pair : name} (G13)`,
          );
        }
      }
    }
  }
  return { problems };
}

/** The checks on this repository. */
export function check(root) {
  const read = (p) => (existsSync(join(root, p)) ? readFileSync(join(root, p), "utf8") : null);
  return metricsProblems({
    registry: JSON.parse(read(METRICS)),
    gated: gatedNames(read("backend/crates/bench/src/results.rs")),
    read,
    exists: (p) => existsSync(join(root, p)),
    leaderboard: JSON.parse(read("lab/leaderboard.json")),
  });
}

if (process.argv[1] && fileURLToPath(import.meta.url) === process.argv[1]) {
  const { problems } = check(join(dirname(fileURLToPath(import.meta.url)), "../.."));
  for (const p of problems) console.error(p);
  console.log(`metrics: ${problems.length} problems`);
  if (problems.length) process.exit(1);
}
