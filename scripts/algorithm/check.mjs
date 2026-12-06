#!/usr/bin/env node
// The algorithm version guard (ADRs 0104 and 0105). Compares algorithm/manifest.json with the
// base's (ALGO_BASE, default origin/main) and fails when:
//   1. the manifest's id does not match its content (it was edited by hand);
//   2. a component changed and the version was not bumped as the policy says: major when layer 1
//      to 3 output can change (any facts, profile or recommendation field other than a source
//      digest, or new replay goldens), minor when only the language layer changed, patch when
//      only a source digest changed and the replay goldens did not;
//   3. algorithm/CHANGELOG.md has no `## <id>` heading for the manifest's id;
//   4. algorithm/MATH.md has no `## algo-X.Y.Z` section for a version in the changelog, so no
//      version ships without its maths (ADR 0118);
//   5. algorithm/pipelines/champion.json is not the manifest's `components.pipeline` (ADR 0120).
// That the manifest matches the code is the Rust test's job (backend/crates/algo/tests).
// Run: node scripts/algorithm/check.mjs. Its tests: node scripts/algorithm/test-check.mjs.
// No dependencies.
import { execFileSync } from "node:child_process";
import { createHash } from "node:crypto";
import { existsSync, readdirSync, readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

export const MANIFEST = "algorithm/manifest.json";
export const CHANGELOG = "algorithm/CHANGELOG.md";
export const MATH = "algorithm/MATH.md";
export const GOLDENS = "backend/fixtures/replay";
/** The layers whose output the replay goldens hold. */
export const OUTPUT_LAYERS = ["facts", "profile", "recommendation"];

/** Canonical JSON: sorted keys, no whitespace (the same bytes as the Rust `algo::canonical`). */
export function canonical(v) {
  if (Array.isArray(v)) return `[${v.map(canonical).join(",")}]`;
  if (v !== null && typeof v === "object") {
    const keys = Object.keys(v).sort();
    return `{${keys.map((k) => `${JSON.stringify(k)}:${canonical(v[k])}`).join(",")}}`;
  }
  return JSON.stringify(v);
}

/** `algo-<version>+<first 12 hex of sha256(canonical {version, components})>`. */
export function idOf(m) {
  const hash = createHash("sha256")
    .update(canonical({ version: m.version, components: m.components }))
    .digest("hex");
  return `algo-${m.version}+${hash.slice(0, 12)}`;
}

/** Every leaf path that differs between a and b. */
export function changedPaths(a, b, path = "") {
  const isObj = (x) => x !== null && typeof x === "object" && !Array.isArray(x);
  if (isObj(a) && isObj(b)) {
    const keys = [...new Set([...Object.keys(a), ...Object.keys(b)])].sort();
    return keys.flatMap((k) => changedPaths(a[k], b[k], path ? `${path}.${k}` : k));
  }
  return canonical(a ?? null) === canonical(b ?? null) ? [] : [path];
}

const RANK = { none: 0, patch: 1, minor: 2, major: 3 };

/** The smallest bump the change needs: "none", "patch", "minor" or "major". */
export function requiredBump(base, head, goldensChanged) {
  if (goldensChanged) return "major";
  const paths = changedPaths(base.components, head.components);
  let need = "none";
  for (const p of paths) {
    const [layer, field] = p.split(".");
    // The pipeline spec (ADR 0120) names stages whose output the replay goldens prove. Its first
    // embedding only describes what already ran (patch, with the goldens byte-identical); any
    // later change to the champion's spec can change the output (major).
    if (layer === PIPELINE_LAYER) {
      const level = base.components?.[PIPELINE_LAYER] === undefined ? "patch" : "major";
      if (RANK[level] > RANK[need]) need = level;
      continue;
    }
    const level = OUTPUT_LAYERS.includes(layer)
      ? field === "source_digest"
        ? "patch"
        : "major"
      : layer === "language"
        ? "minor"
        : "major";
    if (RANK[level] > RANK[need]) need = level;
  }
  return need;
}

function parse(v) {
  const m = /^(\d+)\.(\d+)\.(\d+)$/.exec(v ?? "");
  if (!m) throw new Error(`not a version: ${v}`);
  return m.slice(1).map(Number);
}

/** The bump from a to b: "none", "patch", "minor", "major", or "down" for a step back. */
export function bumpOf(a, b) {
  const [x, y] = [parse(a), parse(b)];
  for (let i = 0; i < 3; i++) {
    if (y[i] > x[i]) {
      const rest = y.slice(i + 1).every((n) => n === 0);
      if (!rest && i < 2) return "malformed";
      return ["major", "minor", "patch"][i];
    }
    if (y[i] < x[i]) return "down";
  }
  return "none";
}

/** The versions of the changelog's `## algo-X.Y.Z+<hash>` entries, in file order. */
export function changelogVersions(changelog) {
  return changelog
    .split(/\r?\n/)
    .map((l) => /^## algo-(\d+\.\d+\.\d+)\+[0-9a-f]+\s*$/.exec(l)?.[1])
    .filter((v) => v !== undefined);
}

/** The versions MATH.md has a `## algo-X.Y.Z` section for (a `+<hash>` suffix is allowed). */
export function mathVersions(math) {
  return math
    .split(/\r?\n/)
    .map((l) => /^## algo-(\d+\.\d+\.\d+)(?:\+[0-9a-f]+)?\s*$/.exec(l)?.[1])
    .filter((v) => v !== undefined);
}

/** One line per changelog version without a MATH.md section (or one line: no MATH.md). */
export function missingMath(changelog, math) {
  if (math === null) return [`${MATH} does not exist`];
  const have = new Set(mathVersions(math));
  return changelogVersions(changelog)
    .filter((v) => !have.has(v))
    .map((v) => `${MATH} has no \`## algo-${v}\` section (the maths of that version)`);
}

/**
 * Every problem, as readable lines (empty: the check passes). `math` is MATH.md's text, or null
 * when the file is missing; left undefined, the maths is not checked.
 */
export function check({ base, head, changelog, goldensChanged, math }) {
  const errors = [];
  if (math !== undefined) errors.push(...missingMath(changelog, math));
  const id = idOf(head);
  if (head.id !== id)
    errors.push(
      `${MANIFEST}: its id ${head.id} does not match its content (${id}); regenerate it with \`cargo run -p cli -- algo manifest --write\``,
    );
  if (!changelog.split(/\r?\n/).includes(`## ${head.id}`)) {
    errors.push(`${CHANGELOG} has no \`## ${head.id}\` entry`);
  }
  if (!base) return errors;
  const need = requiredBump(base, head, goldensChanged);
  const got = bumpOf(base.version, head.version);
  if (got === "down" || got === "malformed") {
    errors.push(`version ${base.version} -> ${head.version} is not a forward semver bump`);
  } else if (RANK[got] < RANK[need]) {
    const why = goldensChanged
      ? "the replay goldens changed"
      : changedPaths(base.components, head.components).join(", ");
    errors.push(
      `the algorithm changed (${why}) and needs at least a ${need} bump, but the version went ${base.version} -> ${head.version}`,
    );
  }
  return errors;
}

// ---- The champion's pipeline spec (ADR 0120) ---------------------------------------------------

export const PIPELINE_LAYER = "pipeline";
export const CHAMPION_PIPELINE = "algorithm/pipelines/champion.json";

/**
 * The champion's spec file must be the manifest's `components.pipeline` (both written by
 * `cli algo manifest --write`). `champion` is the file's parsed JSON, or null when it is missing.
 */
export function pipelineProblems({ head, champion }) {
  const embedded = head.components?.[PIPELINE_LAYER];
  if (embedded === undefined) return [];
  if (champion === null) {
    return [
      `${CHAMPION_PIPELINE} is missing; write it with \`cargo run -p cli -- algo manifest --write\``,
    ];
  }
  if (canonical(champion) !== canonical(embedded)) {
    return [
      `${CHAMPION_PIPELINE} is not the manifest's components.pipeline; rewrite both with \`cargo run -p cli -- algo manifest --write\``,
    ];
  }
  return [];
}

// ---- G12: the README's prose moves with the algorithm (ADR 0121) ------------------------------

export const TOUCH_MAP = "algorithm/touch-map.json";

/** The manifest's fields, as `<layer>.<field>`. */
export function manifestFields(manifest) {
  return Object.entries(manifest.components ?? {}).flatMap(([layer, v]) =>
    Object.keys(v ?? {}).map((f) => `${layer}.${f}`),
  );
}

/**
 * The text of a README section: a `<summary>title</summary>` up to its `</details>`, or a
 * `#…# title` heading up to the next heading of its level or above, a `<summary>` or `</details>`.
 * Null when the title is not there.
 */
export function readmeSection(text, title) {
  const lines = text.split(/\r?\n/);
  const i = lines.findIndex(
    (l) =>
      l.trim() === `<summary>${title}</summary>` ||
      new RegExp(`^#{2,6} ${escapeRe(title)}\\s*$`).test(l),
  );
  if (i < 0) return null;
  const level = /^(#+) /.exec(lines[i])?.[1].length ?? 0;
  let j = i + 1;
  for (; j < lines.length; j++) {
    const l = lines[j];
    if (level === 0 ? l.trim() === "</details>" : /^<\/?(details|summary)/.test(l.trim())) break;
    const h = /^(#+) /.exec(l);
    if (level > 0 && h && h[1].length <= level) break;
  }
  return lines.slice(i, j).join("\n");
}

function escapeRe(s) {
  return s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
}

/** The CHANGELOG entry of an id: from its heading to the next `## `. */
function entryOf(changelog, id) {
  const lines = changelog.split(/\r?\n/);
  const i = lines.indexOf(`## ${id}`);
  if (i < 0) return "";
  const j = lines.findIndex((l, k) => k > i && l.startsWith("## "));
  return lines.slice(i, j < 0 ? lines.length : j).join("\n");
}

/** G12's problems: a changed field whose prose did not move and whose entry gives no reason. */
export function proseProblems({ base, head, touchMap, readmeBase, readmeHead, changelog }) {
  const problems = [];
  const map = touchMap?.fields ?? {};
  for (const f of manifestFields(head)) {
    if (!(f in map)) problems.push(`${TOUCH_MAP} has no entry for the manifest field ${f}`);
  }
  if (!base) return problems;
  const fields = [
    ...new Set(
      changedPaths(base.components, head.components).map((p) => p.split(".").slice(0, 2).join(".")),
    ),
  ].filter((f) => !f.endsWith(".source_digest") && (map[f]?.length ?? 0) > 0);
  if (fields.length === 0) return problems;
  const untouched = [];
  for (const f of fields) {
    let moved = false;
    for (const title of map[f]) {
      const now = readmeSection(readmeHead, title);
      if (now === null) {
        problems.push(`README.md has no section "${title}" (${TOUCH_MAP}, ${f})`);
        continue;
      }
      if (now !== readmeSection(readmeBase ?? "", title)) moved = true;
    }
    if (!moved) untouched.push(f);
  }
  if (
    untouched.length > 0 &&
    !/^- Prose: unchanged, because \S/m.test(entryOf(changelog, head.id))
  ) {
    problems.push(
      `the algorithm changed ${untouched.join(", ")}, but README.md's ${[...new Set(untouched.flatMap((f) => map[f]))].map((t) => `"${t}"`).join(", ")} did not; update the prose, or say why not in the ${head.id} entry with a line "- Prose: unchanged, because <reason>"`,
    );
  }
  return problems;
}

// The engine-parameter guard (ADR 0120). Every numeric fact in the manifest (engine nodes,
// enrichment probes, options, Maia's clamp; `*_version` fields are labels, not parameters) has an
// entry in algorithm/measured.json with its value and exactly one status:
//   measured_by: a decided experiment that measured this value;
//   fixed_by:    an ADR that fixed it for a reason other than accuracy (determinism, a model's range);
//   unmeasured:  open debt, with the reason and what would measure it. An unmeasured value can't
//                change: change it only by measuring it.
export const MEASURED = "algorithm/measured.json";

/**
 * The numeric parameters by dotted path: the engine facts and the pipeline spec's (ADR 0120).
 * `*_version` fields are labels; a spec's names and switches are not numbers.
 */
export function engineParams(manifest) {
  const out = {};
  const walk = (o, path) => {
    for (const [k, v] of Object.entries(o)) {
      const p = `${path}.${k}`;
      if (typeof v === "number" && !k.endsWith("_version")) out[p] = v;
      else if (v && typeof v === "object" && !Array.isArray(v)) walk(v, p);
    }
  };
  walk(manifest.components?.facts ?? {}, "facts");
  walk(manifest.components?.pipeline ?? {}, "pipeline");
  return out;
}

/** The decided experiments and the ADR ids on disk, for `measuredProblems`. */
export function knownRecords(root) {
  const experiments = {};
  const dir = join(root, "lab/experiments");
  for (const id of readdirSync(dir)) {
    const summary = join(dir, id, "summary.md");
    if (!/^EXP-\d{4}$/.test(id) || !existsSync(summary)) continue;
    const status = /^status:\s*(\S+)/m.exec(readFileSync(summary, "utf8"))?.[1];
    experiments[id] = status ?? "unknown";
  }
  const adrs = readdirSync(join(root, "docs/decisions"))
    .map((f) => /^(\d{4}|ADR-[A-Z0-9]+-[A-Z0-9-]*?\d+)-/.exec(f)?.[1])
    .filter(Boolean);
  return { experiments, adrs };
}

export function measuredProblems({ head, base, registry, experiments, adrs }) {
  const problems = [];
  const params = engineParams(head);
  const before = base ? engineParams(base) : {};
  const entries = registry?.parameters ?? {};
  for (const [path, value] of Object.entries(params)) {
    const e = entries[path];
    if (!e) {
      problems.push(
        `${path} has no entry in ${MEASURED}: name the experiment that measured it, the ADR that fixed it, or mark it unmeasured`,
      );
      continue;
    }
    if (e.value !== value) {
      problems.push(
        `${path} is ${value} but ${MEASURED} records ${e.value}: a changed engine parameter needs its entry updated, with what measured the new value`,
      );
    }
    const statuses = ["measured_by", "fixed_by", "unmeasured"].filter((s) => s in e);
    if (statuses.length !== 1) {
      problems.push(`${path}: give exactly one of measured_by, fixed_by or unmeasured`);
      continue;
    }
    if ("measured_by" in e && experiments[e.measured_by] !== "decided") {
      problems.push(`${path}: ${e.measured_by} is not a decided experiment`);
    }
    if ("fixed_by" in e) {
      const id = /^ADR\s+(\d{4})$/.exec(e.fixed_by)?.[1] ?? e.fixed_by;
      if (!adrs.includes(id)) problems.push(`${path}: ${e.fixed_by} does not exist`);
    }
    if ("unmeasured" in e && !String(e.unmeasured).trim()) {
      problems.push(`${path}: unmeasured needs a reason and what would measure it`);
    }
    if ("unmeasured" in e && path in before && before[path] !== value) {
      problems.push(
        `${path} changed from ${before[path]} to ${value} while unmeasured: measure it before changing it`,
      );
    }
  }
  for (const path of Object.keys(entries)) {
    if (!(path in params)) problems.push(`${path} is not in the manifest: remove its entry`);
  }
  return problems;
}

function git(args, root) {
  return execFileSync("git", args, {
    cwd: root,
    encoding: "utf8",
    stdio: ["ignore", "pipe", "pipe"],
  });
}

function main() {
  const root = join(dirname(fileURLToPath(import.meta.url)), "../..");
  const head = JSON.parse(readFileSync(join(root, MANIFEST), "utf8"));
  const changelog = readFileSync(join(root, CHANGELOG), "utf8");
  const mathPath = join(root, MATH);
  const math = existsSync(mathPath) ? readFileSync(mathPath, "utf8") : null;
  const ref = process.env.ALGO_BASE ?? "origin/main";
  let base = null;
  let goldensChanged = false;
  try {
    base = JSON.parse(git(["show", `${ref}:${MANIFEST}`], root));
    goldensChanged = git(["diff", "--name-only", ref, "--", GOLDENS], root).trim() !== "";
  } catch {
    console.log(`algorithm check: no manifest at ${ref}; checking the manifest on its own`);
  }
  const errors = check({ base, head, changelog, goldensChanged, math });
  const championPath = join(root, CHAMPION_PIPELINE);
  errors.push(
    ...pipelineProblems({
      head,
      champion: existsSync(championPath) ? JSON.parse(readFileSync(championPath, "utf8")) : null,
    }),
  );
  let readmeBase = null;
  try {
    readmeBase = git(["show", `${ref}:README.md`], root);
  } catch {
    // No base README: every mapped section counts as new.
  }
  errors.push(
    ...proseProblems({
      base,
      head,
      touchMap: JSON.parse(readFileSync(join(root, TOUCH_MAP), "utf8")),
      readmeBase,
      readmeHead: readFileSync(join(root, "README.md"), "utf8"),
      changelog,
    }),
  );
  const registry = JSON.parse(readFileSync(join(root, MEASURED), "utf8"));
  errors.push(...measuredProblems({ head, base, registry, ...knownRecords(root) }));
  if (errors.length > 0) {
    for (const e of errors) console.error(`algorithm check: ${e}`);
    process.exit(1);
  }
  const debt = Object.entries(registry.parameters).filter(([, e]) => "unmeasured" in e);
  if (debt.length > 0) {
    console.log(
      `algorithm check: ${debt.length} engine parameter(s) unmeasured: ${debt.map(([p, e]) => `${p}=${e.value}`).join(", ")}`,
    );
  }
  console.log(`algorithm check: ${head.id} ok${base ? ` (base ${base.id})` : ""}`);
}

if (process.argv[1] && fileURLToPath(import.meta.url) === process.argv[1]) main();
