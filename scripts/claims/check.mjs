#!/usr/bin/env node
// The claims gate (ADR 0121): every number in the lab's and the algorithm's prose has a checked
// source. Covered files: lab/findings.md; lab/experiments/*/{summary,plain,decision}.md and
// section 11 of each preregistration.md; docs/progress.md; algorithm/CHANGELOG.md; the README
// between the how-it-works markers; lab/pending/*.md. Each has a sidecar `<file>.claims.json`:
//
//   { "schema": "claims-v1", "claims": [ { "quote", "value", "source", "rounding", "note"? } ] }
//
// `quote` occurs verbatim in the file (in its covered region); `value` is the number the quote
// states; `source` is one of
//   json:<path from the repo root>#<JSON pointer>
//     a segment [field=value,…] picks the one array element with those fields, for files whose
//     records move (lab/leaderboard.json): json:lab/leaderboard.json#/records/[experiment=EXP-0015,
//     algorithm_id=algo-6.0.0+f40a2b27677a]/metrics/detection_200/value
//   expr:<arithmetic over {json:...} refs: + - * / ( ) abs min max>     (parsed, never eval'd)
//   math_check:<EXP-NNNN>:<check name>   a `PASS  <name>` line of a committed math_check.out
//   literal:<number>                     only with a `note` naming the evidence, either
//     <file>@"<anchor text>" at the start of the note: the one line of the file that contains the
//     anchor text shows the number (no line or several lines fail). It survives edits elsewhere
//     in the file, so prefer it; `\"` and `\\` in the anchor escape as in a JSON string, and
//     prose may follow the closing quote: .github/settings/roadmap-issues.json@"Epic: what 1.0
//     means" (the epic's title)
//     <file>:<line> anywhere in the note: that line shows the number. It breaks when lines are
//     added or removed above it.
// and `rounding` is an absolute tolerance (0.001), "Ndp", "Nsf" or "exact".
//
// It fails when a quote is missing, a value does not match its source within the rounding, or a
// number in the covered prose sits in no claimed quote (dates, versions, EXP/ADR/issue ids, sha
// prefixes, paths, section numbers, list markers, front matter, code blocks and URLs are not
// claims). Process claims: "EXP-NNNN ... filed" needs a folder or an entry in
// .github/settings/roadmap-issues.json; "required check" and "blocks a merge" must match
// .github/settings/rulesets/main.json; `#N` must exist (only with CLAIMS_ONLINE=1, via `gh api`).
//
// Files in scripts/claims/claims-baseline.json are not backfilled yet: their problems are
// warnings. Every other covered file fails on any problem.
//
// A claim whose source reads one experiment (lab/experiments/EXP-NNNN/..., math_check:EXP-NNNN)
// must sit in a sentence (else a line, else a folder) about that experiment.
//
// --recheck <base-ref> [--branch <name>] [--write-stamp]: a branch that changes a covered file
// needs recheck/<branch, / as ->.json, a stamp this checker writes (--write-stamp, only when
// every claim passes) with the sha256 of every new or changed claim and of the covered text of
// each changed file that has no sidecar yet. CI recomputes it: a claim edited after the stamp,
// or a stamp written by hand, fails. The fresh agent that rechecks the records writes it.
// --prereg EXP-NNNN: sections 0 to 10 of that pre-registration against
// preregistration.md.freeze.claims.json, no baseline (the freeze step calls it).
// --site <dist>: the built landing page and scorecard (SITE_PAGES) against site/claims/: only
// their <main>, less the elements marked data-claims="generated:<source>" (siteText).
//
// Run: node scripts/claims/check.mjs [--root DIR] [--recheck BASE [--branch NAME] [--write-stamp]]
//      [--prereg EXP-NNNN] [--site DIST].
// Its tests: node scripts/claims/test-check.mjs. No dependencies.
import { execFileSync } from "node:child_process";
import { createHash } from "node:crypto";
import { existsSync, mkdirSync, readdirSync, readFileSync, statSync, writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

export const SCHEMA = "claims-v1";
export const BASELINE = "scripts/claims/claims-baseline.json";
export const RULESET = ".github/settings/rulesets/main.json";
export const CATALOGUE = ".github/settings/roadmap-issues.json";
export const WORKFLOWS = ".github/workflows";
export const RECHECK_DIR = "recheck";
const README_START = "<!-- how-it-works:start -->";
const README_END = "<!-- how-it-works:end -->";

const COVERED = [
  /^lab\/findings\.md$/,
  /^lab\/experiments\/[^/]+\/(summary|plain|decision|preregistration)\.md$/,
  /^lab\/pending\/[^/]+\.md$/,
  /^docs\/progress\.md$/,
  /^algorithm\/CHANGELOG\.md$/,
  /^README\.md$/,
];

export const isCovered = (path) => COVERED.some((re) => re.test(path));

/** Every covered file that exists under `root`, sorted. */
export function coveredFiles(root) {
  const out = ["lab/findings.md", "docs/progress.md", "algorithm/CHANGELOG.md", "README.md"];
  const list = (dir) => {
    try {
      return readdirSync(join(root, dir), { withFileTypes: true });
    } catch {
      return [];
    }
  };
  for (const e of list("lab/experiments")) {
    if (!e.isDirectory()) continue;
    for (const f of ["summary", "plain", "decision", "preregistration"]) {
      out.push(`lab/experiments/${e.name}/${f}.md`);
    }
  }
  for (const e of list("lab/pending"))
    if (e.isFile() && e.name.endsWith(".md")) out.push(`lab/pending/${e.name}`);
  return out.filter((p) => existsSync(join(root, p))).sort();
}

/**
 * The covered part of a file, as character offsets. part "frozen" is a pre-registration's
 * sections 0 to 10 (everything before section 11), which --prereg checks at the freeze.
 */
export function region(path, text, part = "covered") {
  if (/preregistration\.md$/.test(path)) {
    const m = /^## 11\.[^\n]*$/m.exec(text);
    if (part === "frozen") return { start: 0, end: m ? m.index : text.length };
    if (!m) return { start: text.length, end: text.length };
    const after = m.index + m[0].length;
    const next = text.slice(after).search(/^## /m);
    return { start: m.index, end: next < 0 ? text.length : after + next };
  }
  if (path === "README.md") {
    const s = text.indexOf(README_START);
    const e = text.indexOf(README_END);
    if (s < 0 || e < s) return { start: text.length, end: text.length };
    return { start: s + README_START.length, end: e };
  }
  return { start: 0, end: text.length };
}

// ---- numbers in prose ----

const MONTHS =
  "January|February|March|April|May|June|July|August|September|October|November|December";
const SECTION_WORDS =
  "sections?|§|amendments?|findings?|parts?|tiers?|steps?|notes?|appendix|tables?|figures?|items?|questions?|stages?|phases?|lemmas?|theorems?|hypothes[ie]s|concerns?|deviations?|outcomes?|options?|chapters?|levels?|layers?|lanes?|rounds?|batch|waves?";
/** Spans that are not claims: masked before the numbers are read. */
const MASKS = [
  /^---\n[\s\S]*?\n---(?=\n|$)/g, // front matter (only at the start; see mask())
  /```[\s\S]*?```/g,
  /<!--[\s\S]*?-->/g,
  /\]\([^)\s]*\)/g,
  /https?:\/\/[^\s)>\]]+/g,
  /\b\d{4}-\d{2}-\d{2}(?:[T ]\d{2}:\d{2}(?::\d{2})?Z?)?\b/g,
  new RegExp(
    `\\b(?:\\d{1,2}(?:\\s*(?:-|–|to|and)\\s*\\d{1,2})?\\s+)?(?:${MONTHS})(?:\\s+\\d{1,2}(?:st|nd|rd|th)?,?)?(?:\\s+\\d{4})?\\b`,
    "g",
  ),
  /\balgo-\d+\.\d+\.\d+(?:\+[0-9a-f]+)?/g,
  /\bv?\d+\.\d+\.\d+(?:[-+][\w.]+)?\b/g,
  /\bv\d+(?:\.\d+)?\b/g,
  /\bEXP-\d+\b/g,
  /\b[A-Z]{2,}[A-Z0-9]*-\d+(?:\.\d+)*\b/g, // licence and standard ids: AGPL-3.0, ISO-8601
  /\bADR-(?:[A-Z0-9]+-)+\d+\b/g,
  /\bADRs?[- ]\d+(?:(?:,\s*|\s+and\s+|\s+or\s+|,\s+and\s+)(?:ADR[- ])?\d{4})*/g,
  /(?<![\w&])#\d+\b/g,
  /\b(?=[0-9a-f]*[a-f])(?=[0-9a-f]*\d)[0-9a-f]{7,40}\b/g,
  /[\w.*-]*(?:\/[\w.*-]+)+\/?/g, // paths (only with a letter in them; see mask())
  /\b[\w-]+(?:\.[\w-]+)*\.(?:md|json|py|rs|ts|tsx|mjs|js|csv|ya?ml|sha256|lean|toml|txt|sql|out|astro|sh|lock|png|svg)\b/g,
  /\b\w+(?:::\w+)+/g,
  new RegExp(
    `(?:\\b(?:${SECTION_WORDS})|§)\\s*\\d+(?:\\.\\d+)*[a-z]?(?:\\s*(?:,|and|or|to|-|–)\\s*\\d+(?:\\.\\d+)*[a-z]?)*`,
    "gi",
  ),
  /^[ \t]*\d+[.)](?=\s)/gm,
  /^#{1,6}[ \t]+\d+(?:\.\d+)*\.?/gm,
  // "ADRs: 0117 (the rule), 0116 (the hide)": the four-digit ids on an ADR list line.
  { re: /\bADRs?:[^\n]*/g, inner: /\b\d{4}\b/g },
];

/** The text with every non-claim span replaced by spaces (same length, newlines kept). */
export function mask(text) {
  const chars = text.split("");
  const blank = (from, len) => {
    for (let k = from; k < from + len; k++) if (chars[k] !== "\n") chars[k] = " ";
  };
  MASKS.forEach((entry, i) => {
    const re = entry.re ?? entry;
    for (const m of text.matchAll(re)) {
      if (i === 0 && m.index !== 0) continue;
      if (re.source.startsWith("[\\w.*-]*(?:\\/") && !/[A-Za-z]/.test(m[0])) continue;
      if (entry.inner) {
        for (const n of m[0].matchAll(entry.inner)) blank(m.index + n.index, n[0].length);
      } else blank(m.index, m[0].length);
    }
  });
  return chars.join("");
}

const CHUNK = /(?<![\w.])\d[\d.,]*\w*/g;

/**
 * The sign written before the number at `i`: -1 for "-" or U+2212, +1 for "+", 0 for none. A
 * hyphen after a letter, digit or closing bracket ("EXP-0030", "0.01-0.03") is not a sign.
 */
function writtenSign(text, i) {
  const ch = text[i - 1];
  const before = text[i - 2];
  if (before !== undefined && /[\w.)\]%]/.test(before)) return 0;
  if (ch === "-" || ch === "−") return -1;
  return ch === "+" ? 1 : 0;
}

/** A number read without its sign matches by size; one written with a sign must agree. */
function sameNumber(chunk, v, rounding) {
  if (!withinRounding(Math.abs(chunk.value), Math.abs(v), rounding)) return false;
  return chunk.sign === 0 || v === 0 || Math.sign(v) === chunk.sign;
}
function chunks(text, offset = 0) {
  const out = [];
  for (const m of text.matchAll(CHUNK)) {
    let t = m[0];
    if (/[A-Za-z_]/.test(t)) continue; // an identifier (W1, sha256, 10th, 2dp)
    t = t.replace(/[.,]+$/, "");
    const value = Number(t.replace(/,(?=\d{3}(?:\D|$))/g, ""));
    out.push({
      index: offset + m.index,
      text: t,
      value: Number.isFinite(value) ? value : Number.NaN,
      sign: writtenSign(text, m.index),
    });
  }
  return out;
}

/** Numeric tokens of the prose in `reg`, after the allowlist. */
export function numericTokens(text, reg) {
  return chunks(mask(text).slice(reg.start, reg.end), reg.start);
}

/** Numbers in a quote, with their written signs, for the "the value is in its quote" check. */
const quoteNumbers = (quote) => chunks(quote);

function lineIndex(text) {
  const starts = [0];
  for (let i = 0; i < text.length; i++) if (text[i] === "\n") starts.push(i + 1);
  return (idx) => {
    let lo = 0;
    let hi = starts.length - 1;
    while (lo < hi) {
      const mid = (lo + hi + 1) >> 1;
      if (starts[mid] <= idx) lo = mid;
      else hi = mid - 1;
    }
    return lo + 1;
  };
}

// ---- sources ----

export function withinRounding(value, source, rounding) {
  const eps = 1e-9 * Math.max(1, Math.abs(source));
  if (rounding === "exact") return Math.abs(value - source) <= eps;
  if (typeof rounding === "number") return Math.abs(value - source) <= rounding + eps;
  let m = /^(\d+)dp$/.exec(rounding);
  if (m) return Math.abs(value - source) <= 0.5 * 10 ** -Number(m[1]) + eps;
  m = /^(\d+)sf$/.exec(rounding);
  if (m) {
    if (source === 0) return value === 0;
    const mag = Math.floor(Math.log10(Math.abs(source)));
    return Math.abs(value - source) <= 0.5 * 10 ** (mag - Number(m[1]) + 1) + eps;
  }
  throw new Error(`unknown rounding ${JSON.stringify(rounding)}`);
}
const validRounding = (r) =>
  r === "exact" ||
  (typeof r === "number" && r > 0) ||
  (typeof r === "string" && /^\d+(dp|sf)$/.test(r));

function safePath(p) {
  if (!p || p.startsWith("/") || /^[A-Za-z]:/.test(p) || p.split("/").includes("..")) {
    throw new Error(`source path ${JSON.stringify(p)} must be inside the repository`);
  }
  return p;
}

/**
 * The line a literal's note cites: `<file>@"<anchor>"` at the start of the note (the one line of
 * the file that contains the anchor text; `\"` and `\\` escape as in a JSON string), else the
 * first `<file>:<line>` in it.
 */
function literalEvidence(note, ctx) {
  const an = /^([\w./-]+)@("(?:[^"\\]|\\.)*")/.exec(note);
  if (an) {
    const path = safePath(an[1]);
    const anchor = JSON.parse(an[2]);
    const where = `${path}@${an[2]}`;
    if (anchor === "") throw new Error(`the literal's anchor in ${path} is empty`);
    const raw = ctx.read(path);
    if (raw === null) throw new Error(`the literal's evidence ${path} does not exist`);
    const hits = raw.split(/\r?\n/).filter((l) => l.includes(anchor));
    if (hits.length !== 1) {
      throw new Error(`${where} matches ${hits.length} lines (it must match exactly one)`);
    }
    return { line: hits[0], where };
  }
  const ev = /([\w./-]+):(\d+)/.exec(note);
  if (!ev) {
    throw new Error(
      'a literal source needs a note naming its evidence as file:line or file@"anchor text"',
    );
  }
  const raw = ctx.read(safePath(ev[1]));
  if (raw === null) throw new Error(`the literal's evidence ${ev[1]} does not exist`);
  return { line: raw.split(/\r?\n/)[Number(ev[2]) - 1], where: `${ev[1]}:${ev[2]}` };
}

function jsonRef(ref, ctx) {
  const m = /^json:([^#]+)#(.*)$/.exec(ref);
  if (!m) throw new Error(`malformed json source ${JSON.stringify(ref)} (json:<path>#<pointer>)`);
  const path = safePath(m[1]);
  const raw = ctx.read(path);
  if (raw === null) throw new Error(`${path} does not exist`);
  let v;
  try {
    v = JSON.parse(raw);
  } catch {
    throw new Error(`${path} is not JSON`);
  }
  if (m[2] !== "") {
    if (!m[2].startsWith("/")) throw new Error(`pointer ${JSON.stringify(m[2])} must start with /`);
    for (const seg of m[2].slice(1).split("/")) {
      const key = seg.replaceAll("~1", "/").replaceAll("~0", "~");
      // `[field=value,…]` picks the one element of an array whose fields equal those values, so
      // a source stays put when records are inserted or reordered (lab/leaderboard.json's are).
      if (key.startsWith("[") && key.endsWith("]")) {
        const want = key
          .slice(1, -1)
          .split(",")
          .map((p) => p.split("="));
        if (want.some((p) => p.length !== 2 || p[0] === "")) {
          throw new Error(`${path}: selector ${key} is not [field=value,…]`);
        }
        if (!Array.isArray(v)) throw new Error(`${path}: selector ${key} is not on an array`);
        const hits = v.filter(
          (e) => e && typeof e === "object" && want.every(([f, val]) => String(e[f]) === val),
        );
        if (hits.length !== 1) {
          throw new Error(
            `${path}: ${hits.length === 0 ? "no element" : `${hits.length} elements`} match ${key} in ${m[2]}`,
          );
        }
        v = hits[0];
        continue;
      }
      if (v === null || typeof v !== "object" || !Object.hasOwn(v, key)) {
        throw new Error(`${path} has no value at ${m[2]}`);
      }
      v = v[key];
    }
  }
  if (typeof v !== "number")
    throw new Error(`${path}#${m[2]} is ${JSON.stringify(v)}, not a number`);
  return v;
}

/** A recursive-descent parser for + - * / ( ), abs/min/max and {json:...} refs. */
export function evalExpr(src, ctx) {
  let i = 0;
  const ws = () => {
    while (i < src.length && /\s/.test(src[i])) i++;
  };
  const fail = (what) => {
    throw new Error(`expr: unexpected ${what} at ${i} in ${JSON.stringify(src)}`);
  };
  const expr = () => {
    let v = term();
    for (ws(); src[i] === "+" || src[i] === "-"; ws()) {
      const op = src[i++];
      const r = term();
      v = op === "+" ? v + r : v - r;
    }
    return v;
  };
  const term = () => {
    let v = unary();
    for (ws(); src[i] === "*" || src[i] === "/"; ws()) {
      const op = src[i++];
      const r = unary();
      v = op === "*" ? v * r : v / r;
    }
    return v;
  };
  const unary = () => {
    ws();
    if (src[i] === "-") {
      i++;
      return -unary();
    }
    return primary();
  };
  const primary = () => {
    ws();
    if (i >= src.length) fail("end");
    const num = /^\d+(?:\.\d+)?(?:e[-+]?\d+)?/i.exec(src.slice(i));
    if (num) {
      i += num[0].length;
      return Number(num[0]);
    }
    if (src[i] === "(") {
      i++;
      const v = expr();
      ws();
      if (src[i] !== ")") fail(src[i] ?? "end");
      i++;
      return v;
    }
    if (src[i] === "{") {
      const close = src.indexOf("}", i);
      if (close < 0) fail("{ without }");
      const v = jsonRef(src.slice(i + 1, close).trim(), ctx);
      i = close + 1;
      return v;
    }
    const id = /^[a-z]+/i.exec(src.slice(i));
    if (id) {
      if (!["abs", "min", "max"].includes(id[0])) throw new Error(`expr: unknown name ${id[0]}`);
      i += id[0].length;
      ws();
      if (src[i] !== "(") fail(src[i] ?? "end");
      i++;
      const args = [expr()];
      for (ws(); src[i] === ","; ws()) {
        i++;
        args.push(expr());
      }
      if (src[i] !== ")") fail(src[i] ?? "end");
      i++;
      if (id[0] === "abs") {
        if (args.length !== 1) fail("abs arity");
        return Math.abs(args[0]);
      }
      return Math[id[0]](...args);
    }
    return fail(JSON.stringify(src[i]));
  };
  const v = expr();
  ws();
  if (i < src.length) fail(JSON.stringify(src[i]));
  if (!Number.isFinite(v)) throw new Error(`expr: ${JSON.stringify(src)} is not finite`);
  return v;
}

/** The value(s) a claim's source holds: { kind, values }. Throws with the reason otherwise. */
export function resolveSource(claim, ctx) {
  const s = claim.source;
  if (s.startsWith("json:")) return { kind: "json", values: [jsonRef(s, ctx)] };
  if (s.startsWith("expr:")) return { kind: "expr", values: [evalExpr(s.slice(5), ctx)] };
  if (s.startsWith("math_check:")) {
    const m = /^math_check:(EXP-\d{4}):(.+)$/.exec(s);
    if (!m) throw new Error(`malformed source ${JSON.stringify(s)} (math_check:EXP-NNNN:<check>)`);
    const out = `lab/experiments/${m[1]}/math_check.out`;
    const raw = ctx.read(out);
    if (raw === null) throw new Error(`${out} is not committed (commit math_check.py's output)`);
    const line = raw
      .split(/\r?\n/)
      .find((l) => l.startsWith("PASS") && l.replace(/^PASS\s+/, "").startsWith(m[2]));
    if (!line) throw new Error(`${out} has no PASS line for ${JSON.stringify(m[2])}`);
    const rest = line.replace(/^PASS\s+/, "").slice(m[2].length);
    return {
      kind: "math_check",
      values: chunks(rest).map((c) => (c.sign < 0 ? -c.value : c.value)),
    };
  }
  if (s.startsWith("literal:")) {
    const v = Number(s.slice(8));
    if (!Number.isFinite(v))
      throw new Error(`literal ${JSON.stringify(s.slice(8))} is not a number`);
    const { line, where } = literalEvidence(claim.note ?? "", ctx);
    // An ISO timestamp's T joins the date to the hour; split it so a log line's hour is a number.
    const shown = line?.replace(/(\d)T(\d)/g, "$1 $2");
    if (shown === undefined || !chunks(shown).some((c) => sameNumber(c, v, "exact"))) {
      throw new Error(`${where} does not show ${s.slice(8)}`);
    }
    return { kind: "literal", values: [v] };
  }
  throw new Error(`unknown source ${JSON.stringify(s)} (json:, expr:, math_check: or literal:)`);
}

// ---- process claims ----

/** Sentences of the region (split at table cells and sentence ends), with offsets. */
function sentences(text, reg) {
  const masked = maskCode(text);
  const out = [];
  const re = /[^|\n]+/g;
  const body = masked.slice(reg.start, reg.end);
  for (const m of body.matchAll(re)) {
    let start = 0;
    for (const s of m[0].split(/(?<=[.!?])\s+(?=[A-Z*`"([])/)) {
      const at = m[0].indexOf(s, start);
      out.push({ text: s, index: reg.start + m.index + at });
      start = at + s.length;
    }
  }
  return out;
}
function maskCode(text) {
  return text.replace(/```[\s\S]*?```|<!--[\s\S]*?-->/g, (s) => s.replace(/[^\n]/g, " "));
}

const NEG_FILED =
  /\b(?:not|n't|never|to be|will be|would be|yet to be|before it is|once)\s+(?:\w+\s+){0,2}?filed\b|\bunfiled\b/i;
const PROCESS =
  /\brequired (?:status )?checks?\b|\bblocks? (?:a |the |any )?(?:merge|pull request|PR)s?\b|\bgates? (?:a |the |every )?merge/i;
const NEG = /\b(?:not|never|no longer|advisory)\b|n't\b/i;

function processProblems(text, reg, ctx, at) {
  const problems = [];
  for (const s of sentences(text, reg)) {
    if (/\bfiled\b/i.test(s.text) && !NEG_FILED.test(s.text)) {
      for (const [id] of s.text.matchAll(/\bEXP-\d{4}\b/g)) {
        if (!ctx.exists(`lab/experiments/${id}`) && !ctx.catalogue.has(id)) {
          problems.push({
            line: at(s.index),
            msg: `says ${id} is filed, but it has no folder in lab/experiments and no entry in ${CATALOGUE}`,
          });
        }
      }
    }
    if (PROCESS.test(s.text)) {
      const names = new Set();
      for (const [, n] of s.text.matchAll(/`([^`]+)`/g)) if (ctx.checkNames.has(n)) names.add(n);
      for (const n of ctx.checkNames) {
        if (
          new RegExp(
            `(?<![\\w\`/.-])${n.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")}(?![\\w\`/-])`,
          ).test(s.text)
        ) {
          names.add(n);
        }
      }
      const neg = NEG.test(s.text);
      if (names.size === 0) {
        problems.push({
          line: at(s.index),
          msg: `a process claim ("required check" or "blocks a merge") that names no check, so ${RULESET} cannot confirm it`,
        });
      }
      for (const n of names) {
        if (neg && ctx.required.has(n)) {
          problems.push({
            line: at(s.index),
            msg: `says \`${n}\` is not required, but ${RULESET} requires it`,
          });
        }
        if (!neg && !ctx.required.has(n)) {
          problems.push({
            line: at(s.index),
            msg: `says \`${n}\` is a required check or blocks a merge, but ${RULESET} does not require it`,
          });
        }
      }
    }
  }
  return problems;
}

/** `#N` issue and pull request references in the region (for the online check). */
export function issueRefs(text, reg) {
  const t = maskCode(text).slice(reg.start, reg.end);
  return [...t.matchAll(/(?<![\w&/#])#(\d+)\b/g)].map((m) => ({
    index: reg.start + m.index,
    n: Number(m[1]),
  }));
}

// ---- one file ----

const CLAIM_KEYS = ["quote", "value", "source", "rounding", "note"];

function sidecarProblems(sidecar) {
  if (sidecar === null || typeof sidecar !== "object") return ["the sidecar is not a JSON object"];
  if (sidecar.schema !== SCHEMA)
    return [`the sidecar's schema is ${JSON.stringify(sidecar.schema)}, not "${SCHEMA}"`];
  if (!Array.isArray(sidecar.claims)) return ["the sidecar has no claims array"];
  const out = [];
  for (const k of Object.keys(sidecar))
    if (!["schema", "claims", "file"].includes(k)) out.push(`unknown field ${k}`);
  sidecar.claims.forEach((c, i) => {
    const at = `claims[${i}]`;
    if (c === null || typeof c !== "object") {
      out.push(`${at} is not an object`);
      return;
    }
    for (const k of Object.keys(c))
      if (!CLAIM_KEYS.includes(k)) out.push(`${at}: unknown field ${k}`);
    if (typeof c.quote !== "string" || c.quote === "")
      out.push(`${at}: quote must be a non-empty string`);
    if (typeof c.value !== "number") out.push(`${at}: value must be a number`);
    if (typeof c.source !== "string") out.push(`${at}: source must be a string`);
    if (!validRounding(c.rounding))
      out.push(`${at}: rounding must be a tolerance, "Ndp", "Nsf" or "exact"`);
    if (c.note !== undefined && typeof c.note !== "string")
      out.push(`${at}: note must be a string`);
  });
  return out;
}

/** Occurrences of `quote` inside the region, as [start, end) offsets. */
function occurrences(text, reg, quote) {
  const out = [];
  for (
    let i = text.indexOf(quote, reg.start);
    i >= 0 && i + quote.length <= reg.end;
    i = text.indexOf(quote, i + 1)
  ) {
    out.push([i, i + quote.length]);
  }
  return out;
}

const EXP_ID = /\bEXP-\d{4}\b/g;
/** The experiments a source reads: lab/experiments/EXP-NNNN/ paths and math_check ids. */
export const sourceExperiments = (source) =>
  new Set(
    [...source.matchAll(/(?:lab\/experiments\/|math_check:)(EXP-\d{4})\b/g)].map((m) => m[1]),
  );

/**
 * A claim cited to another experiment's source: the experiments its sentence names (else its
 * line, a findings row; else the folder the file is in) must include one its source reads.
 * Returns the problem, or null.
 */
function wrongExperiment(path, text, reg, index, claim) {
  const from = sourceExperiments(claim.source);
  if (from.size === 0) return null;
  const sentence = sentences(text, reg).find(
    (s) => s.index <= index && index < s.index + s.text.length,
  );
  let ctxIds = new Set(
    [...(sentence?.text ?? "").matchAll(EXP_ID), ...claim.quote.matchAll(EXP_ID)].map((m) => m[0]),
  );
  if (ctxIds.size === 0) {
    const ls = text.lastIndexOf("\n", index - 1) + 1;
    const le = text.indexOf("\n", index);
    ctxIds = new Set(
      [...text.slice(ls, le < 0 ? text.length : le).matchAll(EXP_ID)].map((m) => m[0]),
    );
  }
  // A record in an experiment's folder may always cite that experiment.
  const folder = /^lab\/experiments\/(EXP-\d{4})\//.exec(path);
  if (folder) ctxIds.add(folder[1]);
  if (ctxIds.size === 0 || [...from].some((e) => ctxIds.has(e))) return null;
  return `the quote ${JSON.stringify(claim.quote)} is about ${[...ctxIds].join(", ")}, but its source reads ${[...from].join(", ")}`;
}

/** Checks one covered file against its sidecar (or null). { problems, counts, issues }. */
export function checkFile(path, text, sidecar, ctx, part = "covered") {
  text = text.replaceAll("\r\n", "\n");
  const reg = region(path, text, part);
  const at = lineIndex(text);
  const problems = [];
  const counts = { claims: 0, literal: 0, math_check: 0 };
  const covered = [];
  if (sidecar !== null) {
    const bad = sidecarProblems(sidecar);
    if (bad.length)
      return {
        problems: bad.map((msg) => ({ line: 0, msg: `${path}.claims.json: ${msg}` })),
        counts,
        issues: [],
      };
    sidecar.claims.forEach((c, i) => {
      counts.claims++;
      const occ = occurrences(text, reg, c.quote);
      const line = occ.length ? at(occ[0][0]) : 0;
      if (!occ.length) {
        problems.push({
          line,
          msg: `claims[${i}]: the quote ${JSON.stringify(c.quote)} is not in the file's covered text`,
        });
      }
      covered.push(...occ);
      const nums = quoteNumbers(c.quote);
      const sameSize = nums.filter((n) =>
        withinRounding(Math.abs(n.value), Math.abs(c.value), "exact"),
      );
      if (nums.length && !sameSize.length) {
        problems.push({
          line,
          msg: `claims[${i}]: the value ${c.value} is not a number in the quote ${JSON.stringify(c.quote)}`,
        });
      } else if (sameSize.length && !sameSize.some((n) => sameNumber(n, c.value, "exact"))) {
        problems.push({
          line,
          msg: `claims[${i}]: the quote's sign does not match the value ${c.value} in ${JSON.stringify(c.quote)}`,
        });
      }
      if (occ.length) {
        const wrong = wrongExperiment(path, text, reg, occ[0][0], c);
        if (wrong) problems.push({ line, msg: `claims[${i}]: ${wrong}` });
      }
      try {
        const r = resolveSource(c, ctx);
        if (r.kind in counts) counts[r.kind]++;
        if (!r.values.some((v) => withinRounding(c.value, v, c.rounding))) {
          problems.push({
            line,
            msg: `claims[${i}]: ${c.value} does not match ${c.source} = ${r.values.join(" or ")} (rounding ${c.rounding})`,
          });
        }
      } catch (e) {
        problems.push({ line, msg: `claims[${i}]: ${e.message}` });
      }
    });
  }
  for (const t of numericTokens(text, reg)) {
    const end = t.index + t.text.length;
    if (!covered.some(([s, e]) => s <= t.index && end <= e)) {
      problems.push({ line: at(t.index), msg: `the number ${t.text} is in no claimed quote` });
    }
  }
  problems.push(...processProblems(text, reg, ctx, at));
  const issues = issueRefs(text, reg).map((r) => ({ line: at(r.index), n: r.n }));
  problems.sort((a, b) => a.line - b.line);
  return { problems, counts, issues };
}

// ---- the recheck stamp ----

/** The stamp a branch commits: recheck/<branch, / as ->.json. */
export const recheckPath = (branch) => `${RECHECK_DIR}/${branch.replaceAll("/", "-")}.json`;
export const STAMP_SCHEMA = "recheck-v1";

const claimKey = (c) => JSON.stringify([c.quote, c.value, c.source, c.rounding]);
const sha256 = (s) => createHash("sha256").update(s).digest("hex");

/**
 * What a branch changed that a recheck must cover. changes: [{ path, text, addedLines:
 * Set<line>, headClaims, baseClaims, backfilled }] for each covered file the branch changed.
 * Returns { claims, files }: every head claim that is new, edited or on an added line, and, for
 * each touched file without a backfilled sidecar, the sha256 of its covered text.
 */
export function changedClaims(changes) {
  const claims = [];
  const files = [];
  for (const ch of changes) {
    const text = ch.text.replaceAll("\r\n", "\n");
    const reg = region(ch.path, text);
    const at = lineIndex(text);
    const regLines = new Set();
    if (reg.end > reg.start) for (let l = at(reg.start); l <= at(reg.end - 1); l++) regLines.add(l);
    const touched = [...ch.addedLines].some((l) => regLines.has(l));
    const base = new Set(ch.baseClaims.map(claimKey));
    let changed = 0;
    for (const c of ch.headClaims) {
      const onAdded = occurrences(text, reg, c.quote).some(([s, e]) => {
        for (let l = at(s); l <= at(Math.max(s, e - 1)); l++) if (ch.addedLines.has(l)) return true;
        return false;
      });
      if (!base.has(claimKey(c)) || onAdded) {
        claims.push({
          path: ch.path,
          quote: c.quote,
          value: c.value,
          source: c.source,
          rounding: c.rounding,
        });
        changed++;
      }
    }
    if (!ch.backfilled && (touched || changed)) {
      files.push({ path: ch.path, text_sha256: sha256(text.slice(reg.start, reg.end)) });
    }
  }
  return { claims, files };
}

/**
 * The new or edited claims of the site sidecars a branch changed (site/claims/<page>.claims.json),
 * keyed by page as site:<page>. The built page is not in git, so every claim not in the base
 * sidecar counts, and a recheck must cover them like a covered file's.
 */
export function siteChangedClaims(changedPaths, readBase, readHead) {
  const parse = (raw) => {
    try {
      return JSON.parse(raw)?.claims ?? [];
    } catch {
      return [];
    }
  };
  const out = [];
  for (const page of SITE_PAGES) {
    const path = siteSidecar(page);
    if (!changedPaths.includes(path)) continue;
    const base = new Set(parse(readBase(path)).map(claimKey));
    for (const c of parse(readHead(path))) {
      if (base.has(claimKey(c))) continue;
      out.push({
        path: `site:${page}`,
        quote: c.quote,
        value: c.value,
        source: c.source,
        rounding: c.rounding,
      });
    }
  }
  return out;
}

/** The stamp for what changed: its hash covers every claim and file entry. */
export function stampOf(changed) {
  const body = { claims: changed.claims, files: changed.files };
  return { schema: STAMP_SCHEMA, hash: sha256(JSON.stringify(body)), ...body };
}

/** Problems (strings) with a committed stamp (text or null) against what the branch changed. */
export function stampProblems(changed, stampText, stampPath = "the recheck stamp") {
  if (changed.claims.length === 0 && changed.files.length === 0) return [];
  const want = stampOf(changed);
  const fix = `run \`node scripts/claims/check.mjs --recheck <base> --write-stamp\` after the recheck and commit ${stampPath} (ADR 0121)`;
  if (stampText === null) {
    const paths = [...new Set([...want.claims, ...want.files].map((c) => c.path))];
    return [
      `${stampPath}: no recheck stamp, but the branch changes claims in ${paths.join(", ")}: ${fix}`,
    ];
  }
  let stamp;
  try {
    stamp = JSON.parse(stampText);
  } catch {
    return [`${stampPath} is not JSON`];
  }
  if (stamp?.schema !== STAMP_SCHEMA) return [`${stampPath}: schema is not "${STAMP_SCHEMA}"`];
  if (stamp.hash !== want.hash) {
    const had = new Set((stamp.claims ?? []).map((c) => JSON.stringify(c)));
    const hadFiles = new Set((stamp.files ?? []).map((f) => JSON.stringify(f)));
    const missing = [
      ...want.claims
        .filter((c) => !had.has(JSON.stringify(c)))
        .map((c) => `${c.path}: ${JSON.stringify(c.quote)} (${c.source})`),
      ...want.files
        .filter((f) => !hadFiles.has(JSON.stringify(f)))
        .map((f) => `${f.path} (its text changed)`),
    ];
    return [
      `${stampPath}: the stamp does not match the branch's claims${missing.length ? `; not covered: ${missing.join("; ")}` : ""}. Re-${fix.slice(0, 1).toLowerCase()}${fix.slice(1)}`,
    ];
  }
  return [];
}

// ---- the repository ----

function git(root, args) {
  return execFileSync("git", args, { cwd: root, encoding: "utf8", maxBuffer: 64 << 20 });
}

function addedLines(root, base, path) {
  const out = git(root, ["diff", "-U0", "--no-color", base, "HEAD", "--", path]);
  const lines = new Set();
  for (const m of out.matchAll(/^@@ -\d+(?:,\d+)? \+(\d+)(?:,(\d+))? @@/gm)) {
    const start = Number(m[1]);
    const n = m[2] === undefined ? 1 : Number(m[2]);
    for (let l = start; l < start + n; l++) lines.add(l);
  }
  return lines;
}

function workflowCheckNames(root) {
  const names = new Set();
  let files = [];
  try {
    files = readdirSync(join(root, WORKFLOWS)).filter((f) => /\.ya?ml$/.test(f));
  } catch {
    return names;
  }
  for (const f of files) {
    const lines = readFileSync(join(root, WORKFLOWS, f), "utf8")
      .replaceAll("\r\n", "\n")
      .split("\n");
    const start = lines.findIndex((l) => /^jobs:\s*$/.test(l));
    if (start < 0) continue;
    let id = null;
    for (const line of lines.slice(start + 1)) {
      if (/^\S/.test(line) && !line.startsWith("#")) break;
      const job = /^ {2}([A-Za-z0-9_-]+):\s*$/.exec(line);
      if (job) {
        id = job[1];
        names.add(id);
        continue;
      }
      const name = /^ {4}name:\s*(.+?)\s*$/.exec(line);
      if (id && name && !name[1].includes("${{"))
        names.add(name[1].replace(/^(["'])(.*)\1$/, "$2"));
    }
  }
  return names;
}

function repoContext(root) {
  const read = (p) => {
    try {
      return readFileSync(join(root, p), "utf8");
    } catch {
      return null;
    }
  };
  const required = new Set();
  const ruleset = read(RULESET);
  if (ruleset) {
    const rule = JSON.parse(ruleset).rules.find((r) => r.type === "required_status_checks");
    for (const c of rule?.parameters?.required_status_checks ?? []) required.add(c.context);
  }
  const catalogue = new Set();
  const cat = read(CATALOGUE);
  if (cat)
    for (const i of JSON.parse(cat)) {
      const m = /^(EXP-\d{4})\b/.exec(i.title ?? "");
      if (m) catalogue.add(m[1]);
    }
  const checkNames = workflowCheckNames(root);
  for (const r of required) checkNames.add(r);
  const isFile = (p) => {
    try {
      return statSync(join(root, p)).isFile();
    } catch {
      return false;
    }
  };
  return {
    read,
    exists: (p) => existsSync(join(root, p)),
    isFile,
    required,
    checkNames,
    catalogue,
  };
}

/**
 * Which of `numbers` are issues or pull requests of `repo`: one GraphQL query per 100 numbers
 * (one per run in practice), so the gate never meets the REST rate limit.
 */
export function existingIssues(repo, numbers, gh = ghGraphql) {
  const [owner, name] = repo.split("/");
  const found = new Set();
  for (let i = 0; i < numbers.length; i += 100) {
    const batch = numbers.slice(i, i + 100);
    const fields = batch
      .map((n) => `i${n}: issueOrPullRequest(number: ${n}) { __typename }`)
      .join(" ");
    const query = `query { repository(owner: ${JSON.stringify(owner)}, name: ${JSON.stringify(name)}) { ${fields} } }`;
    const data = gh(query);
    for (const n of batch) if (data?.repository?.[`i${n}`]) found.add(n);
  }
  return found;
}

function ghGraphql(query) {
  let out;
  try {
    out = execFileSync("gh", ["api", "graphql", "-f", `query=${query}`], {
      encoding: "utf8",
      stdio: "pipe",
    });
  } catch (e) {
    // A missing number is a NOT_FOUND error beside the data of the others; gh exits 1.
    out = e.stdout;
    if (!out) throw new Error(`gh api graphql failed: ${e.stderr}`);
  }
  return JSON.parse(out).data;
}

// ---- the built site (the landing page and the scorecard) ----

/** The built pages the gate covers, under the site's dist directory. */
export const SITE_PAGES = ["index.html", "docs/scorecard/index.html"];
/** A page's sidecar: site/claims/<page>.claims.json. Its baseline entry is site:<page>. */
export const siteSidecar = (page) => `site/claims/${page}.claims.json`;

const ENTITIES = {
  amp: "&",
  lt: "<",
  gt: ">",
  quot: '"',
  apos: "'",
  nbsp: " ",
  minus: "−",
  ndash: "–",
  mdash: "—",
  times: "×",
};

/** The visible text of a built page: no scripts, styles or SVG charts, one block per line. */
export function htmlText(html) {
  return html
    .replace(/<(script|style|svg|template)\b[\s\S]*?<\/\1>/gi, " ")
    .replace(/<!--[\s\S]*?-->/g, " ")
    .replace(
      /<\/?(p|div|li|tr|h[1-6]|section|article|header|footer|table|ul|ol|br|figure|figcaption|details|summary|dl|dt|dd)\b[^>]*>/gi,
      "\n",
    )
    .replace(/<\/?t[dh]\b[^>]*>/gi, " | ")
    .replace(/<[^>]+>/g, "")
    .replace(/&(#x[0-9a-f]+|#\d+|\w+);/gi, (m, e) =>
      e[0] === "#"
        ? String.fromCodePoint(
            e[1] === "x" || e[1] === "X" ? Number.parseInt(e.slice(2), 16) : Number(e.slice(1)),
          )
        : (ENTITIES[e.toLowerCase()] ?? m),
    )
    .split("\n")
    .map((l) => l.replace(/[ \t]+/g, " ").trim())
    .filter(Boolean)
    .join("\n");
}

const VOID_TAGS = new Set(
  "area base br col embed hr img input link meta source track wbr".split(" "),
);

/**
 * The index just past the element whose opening tag starts at `start` (its tag is `name`), or -1
 * when it is never closed.
 */
function elementEnd(html, start, name) {
  const open = html.indexOf(">", start) + 1;
  if (VOID_TAGS.has(name) || html[open - 2] === "/") return open;
  const tag = new RegExp(`<(/?)${name}(?![\\w-])[^>]*?(/?)>`, "gi");
  tag.lastIndex = open;
  let depth = 1;
  for (let m = tag.exec(html); m; m = tag.exec(html)) {
    if (m[1]) depth--;
    else if (!m[2]) depth++;
    if (depth === 0) return m.index + m[0].length;
  }
  return -1;
}

/**
 * A marker's source: a plain relative path of letters, digits, "_", "-" and ".", with no ".."
 * anywhere and no "." segment, so no backslash, escape, drive or absolute path gets through.
 */
const PLAIN_PATH = /^[\w.-]+(\/[\w.-]+)*$/;

/** What is wrong with a data-claims value, or null. */
function markerProblem(value, ctx) {
  const gen = /^generated:(.*)$/.exec(value);
  if (!gen) return `data-claims="${value}" is not generated:<source>`;
  const source = gen[1];
  if (!PLAIN_PATH.test(source) || source.includes("..") || source.split("/").includes("."))
    return `data-claims="generated:${source}" is not a plain repository path`;
  if (!ctx.isFile(source))
    return `data-claims="generated:${source}" names no file in the repository`;
  return null;
}

const MARKED = /<([a-z][\w-]*)(?![\w-])[^>]*?\sdata-claims\s*=\s*(["'])(.*?)\2[^>]*>/gi;

/**
 * The text the site check reads from a built page: its one <main> element (the docs sidebar and
 * the footer are navigation), less every element marked data-claims="generated:<source>" with
 * its descendants. Those numbers are rendered from committed data, checked where it lives, and
 * the generator's own tests pin the rendering; `<source>` must name a file in the repository, so
 * a marker is never a free pass. Every marker is checked, nested ones too. Returns
 * { text, problems }.
 */
export function siteText(html, ctx) {
  const page = html.replace(/<!--[\s\S]*?-->/g, " ");
  const mains = [...page.matchAll(/<main(?![\w-])[^>]*>/gi)];
  if (!mains.length)
    return { text: "", problems: ["no <main> element: the site check reads only <main>"] };
  const problems = [];
  if (mains.length > 1) problems.push(`${mains.length} <main> elements: a page has exactly one`);
  const main = mains[0];
  const mainEnd = elementEnd(page, main.index, "main");
  if (mainEnd < 0) problems.push("<main> is never closed");
  let body = page
    .slice(main.index + main[0].length, mainEnd < 0 ? page.length : mainEnd)
    .replace(/<\/main>\s*$/i, "");
  for (const m of body.matchAll(MARKED)) {
    const bad = markerProblem(m[3], ctx);
    if (bad) problems.push(bad);
  }
  const marked = new RegExp(MARKED.source, "gi");
  let from = 0;
  for (;;) {
    marked.lastIndex = from;
    const m = marked.exec(body);
    if (!m) break;
    if (!m[3].startsWith("generated:")) {
      from = m.index + m[0].length;
      continue;
    }
    const end = elementEnd(body, m.index, m[1].toLowerCase());
    if (end < 0) {
      problems.push(`<${m[1]} data-claims="${m[3]}"> is never closed`);
      body = body.slice(0, m.index);
      break;
    }
    body = body.slice(0, m.index) + body.slice(end);
    from = m.index;
  }
  return { text: htmlText(body), problems };
}

function runSite({ ctx, dist, quiet }) {
  const baselineRaw = ctx.read(BASELINE);
  const baseline = new Set(baselineRaw ? JSON.parse(baselineRaw).files : []);
  const failures = [];
  const warnings = [];
  for (const page of SITE_PAGES) {
    let html;
    try {
      html = readFileSync(join(dist, page), "utf8");
    } catch {
      failures.push(`${dist}/${page}: missing (build the site first)`);
      continue;
    }
    const key = `site:${page}`;
    const raw = ctx.read(siteSidecar(page));
    let sidecar = null;
    try {
      sidecar = raw === null ? null : JSON.parse(raw);
    } catch (e) {
      failures.push(`${siteSidecar(page)} is not JSON: ${e.message}`);
      continue;
    }
    const checked = siteText(html, ctx);
    const { problems } = checkFile(key, checked.text, sidecar, ctx);
    const lines = [
      ...checked.problems.map((p) => `${key}: ${p}`),
      ...problems.map((p) => `${key} (text line ${p.line}): ${p.msg}`),
    ];
    if (baseline.has(key)) {
      if (lines.length)
        warnings.push(
          `warn ${key}: ${lines.length} problems (not backfilled yet); first: ${lines[0]}`,
        );
    } else failures.push(...lines);
  }
  const summary = `claims --site: ${SITE_PAGES.length} pages, ${failures.length} failures, ${warnings.length} baseline pages with warnings`;
  if (!quiet) {
    for (const w of warnings) console.log(w);
    for (const f of failures) console.error(f);
    console.log(summary);
  }
  return { failures, warnings, summary };
}

function ghRepo(root) {
  if (process.env.GITHUB_REPOSITORY) return process.env.GITHUB_REPOSITORY;
  const url = git(root, ["remote", "get-url", "origin"]).trim();
  const m = /github\.com[/:]([^/]+\/[^/.]+)/.exec(url);
  if (!m) throw new Error(`cannot tell the GitHub repository from ${url}`);
  return m[1];
}

/** Runs the gate. Returns { failures, warnings, summary } (strings). */
export function run({
  root,
  online = false,
  recheck = null,
  branch = null,
  writeStamp = false,
  site = null,
  quiet = false,
}) {
  const ctx = repoContext(root);
  if (site) return runSite({ ctx, dist: site, quiet });
  const baselineRaw = ctx.read(BASELINE);
  const baseline = new Set(baselineRaw ? JSON.parse(baselineRaw).files : []);
  const failures = [];
  const warnings = [];
  const totals = { files: 0, claims: 0, literal: 0, math_check: 0, warnFiles: 0, warnProblems: 0 };
  const issueSeen = new Map();
  const files = coveredFiles(root);
  for (const b of baseline)
    if (!b.startsWith("site:") && !files.includes(b))
      warnings.push(`${BASELINE}: ${b} is not a covered file; remove it`);
  for (const path of files) {
    totals.files++;
    const text = ctx.read(path);
    const sideRaw = ctx.read(`${path}.claims.json`);
    let sidecar = null;
    let problems;
    let counts = { claims: 0, literal: 0, math_check: 0 };
    let issues = [];
    if (sideRaw !== null) {
      try {
        sidecar = JSON.parse(sideRaw);
      } catch (e) {
        problems = [{ line: 0, msg: `${path}.claims.json is not JSON: ${e.message}` }];
      }
    }
    if (!problems) ({ problems, counts, issues } = checkFile(path, text, sidecar, ctx));
    for (const k of ["claims", "literal", "math_check"]) totals[k] += counts[k];
    for (const i of issues)
      if (!issueSeen.has(i.n)) issueSeen.set(i.n, { path, line: i.line, warn: baseline.has(path) });
    const lines = problems.map((p) => `${path}:${p.line}: ${p.msg}`);
    if (baseline.has(path)) {
      if (problems.length) {
        totals.warnFiles++;
        totals.warnProblems += problems.length;
        warnings.push(
          `warn ${path}: ${problems.length} problem${problems.length === 1 ? "" : "s"} (not backfilled yet; ${BASELINE}); first: ${lines[0]}`,
        );
      } else if (sidecar !== null) {
        warnings.push(`${path} passes with its sidecar: remove it from ${BASELINE}`);
      }
    } else {
      failures.push(...lines);
    }
  }
  // Sidecars of files the gate does not cover are a mistake.
  for (const dir of [
    "",
    "lab",
    "lab/pending",
    "docs",
    "algorithm",
    ...files.map((f) => dirname(f)),
  ]) {
    let entries = [];
    try {
      entries = readdirSync(join(root, dir));
    } catch {}
    for (const e of entries) {
      if (!e.endsWith(".md.claims.json")) continue;
      const md = (dir && dir !== "." ? `${dir}/` : "") + e.slice(0, -".claims.json".length);
      if (!files.includes(md))
        failures.push(`${md}.claims.json: a sidecar for ${md}, which is not a covered file`);
    }
  }
  if (online && issueSeen.size) {
    const repo = ghRepo(root);
    const found = existingIssues(repo, [...issueSeen.keys()]);
    for (const [n, where] of issueSeen) {
      if (found.has(n)) continue;
      const msg = `${where.path}:${where.line}: #${n} is not an issue or pull request of ${repo}`;
      (where.warn ? warnings : failures).push(where.warn ? `warn ${msg}` : msg);
    }
  }
  if (recheck) {
    const head = branch ?? git(root, ["rev-parse", "--abbrev-ref", "HEAD"]).trim();
    let base = recheck;
    try {
      base = git(root, ["merge-base", recheck, "HEAD"]).trim();
    } catch {}
    const changed = new Set(
      git(root, ["diff", "--name-only", base, "HEAD"]).split("\n").filter(Boolean),
    );
    const changes = [];
    for (const path of files) {
      if (!changed.has(path) && !changed.has(`${path}.claims.json`)) continue;
      const parse = (raw) => {
        try {
          return JSON.parse(raw)?.claims ?? [];
        } catch {
          return [];
        }
      };
      let baseRaw = null;
      try {
        baseRaw = git(root, ["show", `${base}:${path}.claims.json`]);
      } catch {}
      const headRaw = ctx.read(`${path}.claims.json`);
      changes.push({
        path,
        text: ctx.read(path),
        addedLines: changed.has(path) ? addedLines(root, base, path) : new Set(),
        headClaims: headRaw ? parse(headRaw) : [],
        baseClaims: baseRaw ? parse(baseRaw) : [],
        backfilled: headRaw !== null && !baseline.has(path),
      });
    }
    const stampPath = recheckPath(head);
    const changedSet = changedClaims(changes);
    changedSet.claims.push(
      ...siteChangedClaims(
        [...changed],
        (p) => {
          try {
            return git(root, ["show", `${base}:${p}`]);
          } catch {
            return null;
          }
        },
        (p) => ctx.read(p),
      ),
    );
    if (writeStamp) {
      if (failures.length) {
        failures.push(`${stampPath}: not written, the claims above fail`);
      } else if (changedSet.claims.length || changedSet.files.length) {
        mkdirSync(join(root, RECHECK_DIR), { recursive: true });
        writeFileSync(join(root, stampPath), `${JSON.stringify(stampOf(changedSet), null, 2)}\n`);
        warnings.push(
          `wrote ${stampPath}: ${changedSet.claims.length} claims, ${changedSet.files.length} files`,
        );
      }
    } else {
      failures.push(...stampProblems(changedSet, ctx.read(stampPath), stampPath));
    }
  }
  const summary =
    `claims: ${totals.files} covered files, ${totals.claims} claims (${totals.literal} literal, ` +
    `${totals.math_check} math_check), ${failures.length} failures; ${totals.warnFiles} baseline files ` +
    `with ${totals.warnProblems} warnings${online ? "" : "; #N references not checked (CLAIMS_ONLINE unset)"}`;
  if (!quiet) {
    for (const w of warnings) console.log(w);
    for (const f of failures) console.error(f);
    console.log(summary);
  }
  return { failures, warnings, summary };
}

/** The sidecar of a pre-registration's frozen sections 0 to 10 (checked by --prereg). */
export const freezeSidecar = (exp) =>
  `lab/experiments/${exp}/preregistration.md.freeze.claims.json`;

/**
 * --prereg EXP-NNNN: sections 0 to 10 of the experiment's pre-registration against
 * preregistration.md.freeze.claims.json, with no baseline. The freeze step calls it, and a
 * failure stops the freeze.
 */
export function runPrereg({ root, exp, quiet = false }) {
  if (!/^EXP-\d{4}$/.test(exp ?? "")) throw new Error(`--prereg takes EXP-NNNN, not ${exp}`);
  const ctx = repoContext(root);
  const path = `lab/experiments/${exp}/preregistration.md`;
  const text = ctx.read(path);
  const failures = [];
  if (text === null) failures.push(`${path} does not exist`);
  else {
    const raw = ctx.read(freezeSidecar(exp));
    let sidecar = null;
    try {
      sidecar = raw === null ? null : JSON.parse(raw);
    } catch (e) {
      failures.push(`${freezeSidecar(exp)} is not JSON: ${e.message}`);
    }
    if (!failures.length) {
      const r = checkFile(path, text, sidecar, ctx, "frozen");
      failures.push(...r.problems.map((p) => `${path}:${p.line}: ${p.msg}`));
    }
  }
  const summary = `claims --prereg ${exp}: ${failures.length} failures`;
  if (!quiet) {
    for (const f of failures) console.error(f);
    console.log(summary);
  }
  return { failures, summary };
}

function main() {
  const args = process.argv.slice(2);
  const opt = (name) => {
    const i = args.indexOf(name);
    return i >= 0 ? args[i + 1] : undefined;
  };
  const here = dirname(fileURLToPath(import.meta.url));
  const root = opt("--root") ?? join(here, "../..");
  if (args.includes("--prereg")) {
    if (runPrereg({ root, exp: opt("--prereg") }).failures.length) process.exit(1);
    return;
  }
  const r = run({
    root,
    online: process.env.CLAIMS_ONLINE === "1",
    recheck: opt("--recheck") ?? null,
    branch: opt("--branch") ?? null,
    writeStamp: args.includes("--write-stamp"),
    site: opt("--site") ?? null,
  });
  if (r.failures.length) process.exit(1);
}

if (process.argv[1] && fileURLToPath(import.meta.url) === process.argv[1]) main();
