#!/usr/bin/env node
// Tests for scripts/claims/check.mjs (ADR 0121) on in-memory fixtures and the fixture
// repositories in scripts/claims/fixtures, plus the committed records with the committed
// baseline. Run: node scripts/claims/test-check.mjs (no dependencies, no network).
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import {
  changedClaims,
  checkFile,
  evalExpr,
  existingIssues,
  htmlText,
  isCovered,
  issueRefs,
  numericTokens,
  recheckPath,
  region,
  resolveSource,
  run,
  siteChangedClaims,
  siteText,
  stampOf,
  stampProblems,
  withinRounding,
} from "./check.mjs";

const here = dirname(fileURLToPath(import.meta.url));
const root = join(here, "../..");
let passed = 0;
function test(name, fn) {
  fn();
  passed++;
  console.log(`ok - ${name}`);
}

/** An in-memory repository: path -> text. */
function ctxOf(files = {}, extra = {}) {
  return {
    read: (p) => (p in files ? files[p] : null),
    exists: (p) => p in files || Object.keys(files).some((f) => f.startsWith(`${p}/`)),
    isFile: (p) => p in files,
    required: new Set(extra.required ?? []),
    checkNames: new Set(extra.checkNames ?? extra.required ?? []),
    catalogue: new Set(extra.catalogue ?? []),
  };
}
const tokens = (text) => numericTokens(text, { start: 0, end: text.length }).map((t) => t.text);
const sidecar = (claims) => ({ schema: "claims-v1", claims });
const results = { "lab/experiments/EXP-0001/results.json": '{"rates":{"hit":0.4123,"n":3840}}' };

test("covered files", () => {
  for (const p of [
    "lab/findings.md",
    "lab/experiments/EXP-0001/summary.md",
    "lab/experiments/EXP-0001/plain.md",
    "lab/experiments/EXP-0001/decision.md",
    "lab/experiments/EXP-0001/preregistration.md",
    "docs/progress.md",
    "algorithm/CHANGELOG.md",
    "README.md",
    "lab/pending/EXP-0029-plain.md",
  ]) {
    assert.ok(isCovered(p), p);
  }
  for (const p of ["lab/experiments/EXP-0001/math.md", "docs/evaluation.md", "lab/README.md"]) {
    assert.ok(!isCovered(p), p);
  }
});

test("numbers in prose are tokens, with thousands separators and percentages", () => {
  assert.deepEqual(tokens("It hit 9 of 15 (0.60), 3,840 games and 41% of players; 4/60."), [
    "9",
    "15",
    "0.60",
    "3,840",
    "41",
    "4",
    "60",
  ]);
  assert.deepEqual(
    numericTokens("3,840", { start: 0, end: 5 }).map((t) => t.value),
    [3840],
  );
});

test("the allowlist: dates, versions, ids, shas, paths, section numbers, list markers", () => {
  const text = [
    "## 11. Deviations",
    "- ADRs: 0117 (the rule), 0116 (the hide it lifts).",
    "On 2026-11-28 and 28 November 2026 (November 2026), algo-6.0.0+f40a2b27677a and v0.3 and 1.2.3.",
    "EXP-0001, AGPL-3.0, ADR 0118, ADRs 0104 and 0105, ADR-R2-12, #125 and commit 74d00bbf.",
    "See `lab/experiments/EXP-0001/math.md`, bench/baseline.json, syzygy-345.sha256 and `profile::x2::y`.",
    "Section 11, sections 0 to 10, §4, Amendment 1, Finding 2, Tier 1 and W1, M4 and sha256.",
    "1. A list item",
    "  2) another",
    "[link](https://example.com/a/123) and <!-- 99 --> and",
    "```",
    "let x = 42;",
    "```",
  ].join("\n");
  assert.deepEqual(tokens(text), []);
});

test("front matter is metadata, not prose", () => {
  assert.deepEqual(tokens("---\nissue: 110\nrun_minutes: 2\n---\n\nIt took 7 runs."), ["7"]);
});

test("region: section 11 of a pre-registration, the README's how-it-works, else all", () => {
  const prereg =
    "# EXP\n\n## 10. Code\n\n5 files\n\n## 11. Deviations\n\n0.71 here\n\n## 12. Later\n\n9";
  const r = region("lab/experiments/EXP-0001/preregistration.md", prereg);
  assert.equal(prereg.slice(r.start, r.end).trim(), "## 11. Deviations\n\n0.71 here");
  const none = region("lab/experiments/EXP-0001/preregistration.md", "# EXP\n\n5 files\n");
  assert.equal(none.start, none.end);
  const readme = "x 1\n<!-- how-it-works:start -->\ny 2\n<!-- how-it-works:end -->\nz 3";
  const rr = region("README.md", readme);
  assert.equal(readme.slice(rr.start, rr.end).trim(), "y 2");
  assert.deepEqual(region("lab/findings.md", "abc"), { start: 0, end: 3 });
});

test("rounding: an absolute tolerance, decimal places, significant figures, exact", () => {
  assert.ok(withinRounding(0.41, 0.4123, "2dp"));
  assert.ok(!withinRounding(0.42, 0.4123, "2dp"));
  assert.ok(withinRounding(0.7, 0.704, 0.005));
  assert.ok(!withinRounding(0.71, 0.704, 0.005));
  assert.ok(withinRounding(3800, 3840, "2sf"));
  assert.ok(!withinRounding(3900, 3840, "2sf"));
  assert.ok(withinRounding(3840, 3840, "exact"));
  assert.ok(!withinRounding(3841, 3840, "exact"));
  assert.ok(withinRounding(44, 0.443 * 100, "0dp"));
});

test("expr: arithmetic over json refs, with precedence, and nothing else", () => {
  const ctx = ctxOf(results);
  const ref = "{json:lab/experiments/EXP-0001/results.json#/rates/hit}";
  assert.equal(evalExpr(`${ref} * 100`, ctx), 41.23);
  assert.equal(evalExpr("1 + 2 * 3", ctx), 7);
  assert.equal(evalExpr("(1 + 2) * 3", ctx), 9);
  assert.equal(evalExpr("-2 + abs(-3) + max(1, 4) - min(2, 5)", ctx), 3);
  assert.equal(evalExpr("1 / 4", ctx), 0.25);
  assert.throws(() => evalExpr("1 / 0", ctx), /finite/);
  assert.throws(() => evalExpr("process.exit(1)", ctx), /unexpected|unknown/);
  assert.throws(() => evalExpr("1 +", ctx), /unexpected/);
});

test("sources: a json pointer selects an array element by its fields", () => {
  const board = {
    records: [
      { experiment: "EXP-0015", algorithm_id: "algo-6.0.0+aa", metrics: { d: { value: 0.848 } } },
      { experiment: "EXP-0015", algorithm_id: "algo-7.0.0+bb", metrics: { d: { value: 0.9 } } },
      { experiment: "EXP-0002", algorithm_id: "algo-6.0.0+aa", metrics: { d: { value: 0.1 } } },
    ],
  };
  const ctx = ctxOf({ "lab/leaderboard.json": JSON.stringify(board) });
  const at = (p) => resolveSource({ source: `json:lab/leaderboard.json#${p}` }, ctx).values[0];
  // Stable when records are inserted or reordered: the fields pick the record, not its index.
  assert.equal(
    at("/records/[experiment=EXP-0015,algorithm_id=algo-6.0.0+aa]/metrics/d/value"),
    0.848,
  );
  assert.equal(at("/records/[algorithm_id=algo-7.0.0+bb]/metrics/d/value"), 0.9);
  // None or several matches is an error, never a guess.
  assert.throws(() => at("/records/[experiment=EXP-0009]/metrics/d/value"), /no element/);
  assert.throws(() => at("/records/[experiment=EXP-0015]/metrics/d/value"), /2 elements/);
  assert.throws(() => at("/records/[experiment]/metrics/d/value"), /selector/);
});

test("sources: json pointers, expr, literal with evidence, math_check output", () => {
  const ctx = ctxOf({
    ...results,
    "docs/x.md": "line one\nthe tolerance is 0.05 here\n",
    "lab/experiments/EXP-0001/math_check.out":
      "PASS  coverage tolerance: 0.067 (4/60)\nFAIL  other: 1\n",
  });
  assert.deepEqual(
    resolveSource({ source: "json:lab/experiments/EXP-0001/results.json#/rates/n" }, ctx),
    {
      kind: "json",
      values: [3840],
    },
  );
  assert.throws(
    () => resolveSource({ source: "json:lab/experiments/EXP-0001/results.json#/rates/nope" }, ctx),
    /no value/,
  );
  assert.throws(() => resolveSource({ source: "json:../secret.json#/a" }, ctx), /repository/);
  assert.equal(resolveSource({ source: "literal:0.05", note: "docs/x.md:2" }, ctx).kind, "literal");
  assert.throws(() => resolveSource({ source: "literal:0.05" }, ctx), /note/);
  // A log line's ISO timestamp: the hour after the T is a number of its own.
  const logCtx = ctxOf({ "run/log.txt": "2026-11-28T14:19:15.555759 done RC -9\n" });
  assert.equal(
    resolveSource({ source: "literal:14", note: "run/log.txt:1" }, logCtx).kind,
    "literal",
  );
  assert.equal(
    resolveSource({ source: "literal:19", note: "run/log.txt:1" }, logCtx).kind,
    "literal",
  );
  assert.throws(
    () => resolveSource({ source: "literal:13", note: "run/log.txt:1" }, logCtx),
    /does not show/,
  );
  assert.throws(
    () => resolveSource({ source: "literal:0.05", note: "docs/x.md:1" }, ctx),
    /does not show/,
  );
  assert.deepEqual(
    resolveSource({ source: "math_check:EXP-0001:coverage tolerance" }, ctx).values,
    [0.067, 4, 60],
  );
  assert.throws(() => resolveSource({ source: "math_check:EXP-0001:other" }, ctx), /PASS/);
  assert.throws(() => resolveSource({ source: "math_check:EXP-0002:x" }, ctx), /math_check\.out/);
  assert.throws(() => resolveSource({ source: "web:foo" }, ctx), /unknown source/);
});

test("literal evidence by anchor: the one line holding the anchor text shows the number", () => {
  const code =
    'function changeReading(lo, hi) {\n  if (lo > 0) return "higher";\n  if (hi < 0) return "lower";\n}\n';
  const ctx = ctxOf({
    "site/k.mjs": code,
    "docs/r.json":
      '{\n  "title": "Epic: what 1.0 means",\n  "b": "about 22 CPU-seconds a game"\n}\n',
    "docs/twice.md": "the limit is 3\nthe limit is 4\n",
  });
  const lit = (v, note) => resolveSource({ source: `literal:${v}`, note }, ctx);
  assert.equal(lit(1, 'docs/r.json@"Epic: what 1.0 means" (the epic title)').kind, "literal");
  assert.equal(lit(22, 'docs/r.json@"about 22 CPU-seconds"').kind, "literal");
  // An anchor may hold a quote, escaped as in a JSON string.
  assert.equal(
    lit(0, 'site/k.mjs@"if (hi < 0) return \\"lower\\";" (below 0 reads lower)').kind,
    "literal",
  );
  // The number must be on the anchored line.
  assert.throws(
    () => lit(2, 'docs/r.json@"Epic: what 1.0 means"'),
    /docs\/r\.json@"Epic: what 1\.0 means" does not show 2/,
  );
  // Exactly one line must match: zero or several fail, naming the count.
  assert.throws(() => lit(1, 'docs/r.json@"Epic: what 2.0 means"'), /matches 0 lines/);
  assert.throws(() => lit(3, 'docs/twice.md@"the limit is"'), /matches 2 lines/);
  assert.throws(() => lit(1, 'docs/none.md@"x"'), /does not exist/);
  assert.throws(() => lit(1, '../secret.md@"Epic"'), /repository/);
  assert.throws(() => lit(1, 'docs/r.json@""'), /empty/);
  // It survives lines inserted above it, where file:line moves.
  const moved = ctxOf({
    "docs/r.json": `{\n  "x": 7,\n  "y": 8,\n${ctx.read("docs/r.json").slice(2)}`,
  });
  assert.equal(
    resolveSource({ source: "literal:1", note: 'docs/r.json@"Epic: what 1.0 means"' }, moved).kind,
    "literal",
  );
  assert.throws(
    () => resolveSource({ source: "literal:1", note: "docs/r.json:2" }, moved),
    /does not show/,
  );
  // file:line still works, and an @ later in the prose is not an anchor.
  assert.equal(lit(1, 'docs/r.json:2 (see also x@"y")').kind, "literal");
});

const FINDINGS = "lab/findings.md";
const text = "| 2026-11-28 | EXP-0001 | It hit 0.41 of 3,840 games. |\n";
const good = sidecar([
  {
    quote: "0.41 of 3,840 games",
    value: 0.41,
    source: "json:lab/experiments/EXP-0001/results.json#/rates/hit",
    rounding: "2dp",
  },
  {
    quote: "0.41 of 3,840 games",
    value: 3840,
    source: "json:lab/experiments/EXP-0001/results.json#/rates/n",
    rounding: "exact",
  },
]);

test("a file whose numbers all match their sources passes", () => {
  const r = checkFile(FINDINGS, text, good, ctxOf(results));
  assert.deepEqual(r.problems, []);
  assert.equal(r.counts.claims, 2);
});

test("a wrong number fails, with its line", () => {
  const bad = structuredClone(good);
  bad.claims[0].value = 0.43;
  const wrong = text.replace("0.41", "0.43");
  bad.claims[0].quote = "0.43 of 3,840 games";
  bad.claims[1].quote = "0.43 of 3,840 games";
  const r = checkFile(FINDINGS, wrong, bad, ctxOf(results));
  assert.equal(r.problems.length, 1);
  assert.equal(r.problems[0].line, 1);
  assert.match(r.problems[0].msg, /0\.43 does not match.*0\.4123/);
});

test("an unclaimed number fails, and a file with numbers but no sidecar fails", () => {
  const r = checkFile(FINDINGS, `${text}Then 7 more.\n`, good, ctxOf(results));
  assert.deepEqual(
    r.problems.map((p) => [p.line, p.msg]),
    [[2, "the number 7 is in no claimed quote"]],
  );
  const none = checkFile(FINDINGS, text, null, ctxOf(results));
  assert.equal(none.problems.length, 2);
});

test("a quote that is not in the file, or whose value is not in the quote, fails", () => {
  const s = structuredClone(good);
  s.claims[0].quote = "0.41 of 3,841 games";
  assert.match(checkFile(FINDINGS, text, s, ctxOf(results)).problems[0].msg, /not in the file/);
  const t = structuredClone(good);
  t.claims[0].value = 0.4;
  t.claims[0].rounding = 0.1;
  assert.match(
    checkFile(FINDINGS, text, t, ctxOf(results))
      .problems.map((p) => p.msg)
      .join(),
    /0\.4 is not a number in the quote/,
  );
});

test("a signed number in a quote must carry the value's sign; an unsigned one need not", () => {
  const ctx = ctxOf({
    "lab/experiments/EXP-0001/results.json": '{"delta":{"-0.03":-0.03,"0.03":0.03}}',
  });
  const one = (line, quote, value) =>
    checkFile(
      FINDINGS,
      `| 2026-11-28 | EXP-0001 | ${line} |\n`,
      sidecar([
        {
          quote,
          value,
          source: `json:lab/experiments/EXP-0001/results.json#/delta/${value}`,
          rounding: "exact",
        },
      ]),
      ctx,
    ).problems.map((p) => p.msg);
  // Signed and matching, with either minus character.
  assert.deepEqual(one("It moved -0.03 a game.", "-0.03 a game", -0.03), []);
  assert.deepEqual(one("It moved −0.03 a game.", "−0.03 a game", -0.03), []);
  assert.deepEqual(one("It moved +0.03 a game.", "+0.03 a game", 0.03), []);
  // Unsigned: the words carry the sign.
  assert.deepEqual(one("It fell 0.03 a game.", "fell 0.03 a game", -0.03), []);
  // Signed against the wrong sign, both ways.
  for (const [line, quote, value] of [
    ["It moved -0.03 a game.", "-0.03 a game", 0.03],
    ["It moved −0.03 a game.", "−0.03 a game", 0.03],
    ["It moved +0.03 a game.", "+0.03 a game", -0.03],
  ]) {
    assert.match(one(line, quote, value).join(), /the quote's sign does not match the value/);
  }
  // A hyphen between numbers or after a word is not a sign.
  assert.deepEqual(one("It ran 0.01-0.03 a game.", "0.01-0.03 a game", 0.03), []);
});

test("a sidecar with the wrong schema or an unknown field fails", () => {
  assert.match(
    checkFile(FINDINGS, text, { schema: "claims-v0", claims: [] }, ctxOf(results)).problems[0].msg,
    /claims-v1/,
  );
  const s = structuredClone(good);
  s.claims[0].extra = 1;
  assert.match(checkFile(FINDINGS, text, s, ctxOf(results)).problems[0].msg, /extra/);
});

test("a pre-registration's quotes and numbers count only in section 11", () => {
  const p = "lab/experiments/EXP-0001/preregistration.md";
  const t = "## 10. Code\n\n5 files\n\n## 11. Deviations\n\nNone.\n";
  assert.deepEqual(checkFile(p, t, null, ctxOf()).problems, []);
  const s = sidecar([
    { quote: "5 files", value: 5, source: "literal:5", rounding: "exact", note: "x" },
  ]);
  assert.match(checkFile(p, t, s, ctxOf()).problems[0].msg, /not in the file/);
});

test("--prereg checks sections 0 to 10 of a pre-registration, not section 11", () => {
  const p = "lab/experiments/EXP-0001/preregistration.md";
  const t = "## 6. Power\n\nIt needs 3,840 games.\n\n## 11. Deviations\n\n0.71 here\n";
  const r = region(p, t, "frozen");
  assert.equal(t.slice(r.start, r.end).trim(), "## 6. Power\n\nIt needs 3,840 games.");
  const s = sidecar([
    {
      quote: "needs 3,840 games",
      value: 3840,
      source: "json:lab/experiments/EXP-0001/results.json#/rates/n",
      rounding: "exact",
    },
  ]);
  assert.deepEqual(checkFile(p, t, s, ctxOf(results), "frozen").problems, []);
  const wrong = checkFile(p, t.replace("3,840", "3,480"), s, ctxOf(results), "frozen");
  assert.match(wrong.problems.map((x) => x.msg).join(), /not in the file/);
  assert.match(checkFile(p, t, null, ctxOf(results), "frozen").problems[0].msg, /3,840/);
});

test("literal claims are counted", () => {
  const ctx = ctxOf({ "docs/x.md": "7 runs\n" });
  const s = sidecar([
    { quote: "7 more", value: 7, source: "literal:7", rounding: "exact", note: "docs/x.md:1" },
  ]);
  const r = checkFile(FINDINGS, "Then 7 more.\n", s, ctx);
  assert.deepEqual(r.problems, []);
  assert.equal(r.counts.literal, 1);
});

test("'EXP-NNNN is filed' needs a folder or a catalogue entry", () => {
  const ctx = ctxOf({ "lab/experiments/EXP-0001/summary.md": "" }, { catalogue: ["EXP-0024"] });
  const msgs = (t) => checkFile(FINDINGS, t, null, ctx).problems.map((p) => p.msg);
  assert.match(msgs("EXP-0033 is filed to recalibrate it.")[0], /EXP-0033 is filed/);
  assert.deepEqual(msgs("It is to be filed as EXP-0033."), []);
  assert.deepEqual(msgs("EXP-0033 is not filed as an issue of its own."), []);
  assert.deepEqual(msgs("Filed in the roadmap (EXP-0024), after EXP-0001."), []);
});

test("'required check' and 'blocks a merge' must match the ruleset", () => {
  const ctx = ctxOf({}, { required: ["ts", "rust"], checkNames: ["ts", "rust", "bench", "lab"] });
  const msgs = (t) => checkFile(FINDINGS, t, null, ctx).problems.map((p) => p.msg);
  assert.deepEqual(msgs("A failing `ts` blocks a merge."), []);
  assert.match(
    msgs("A false alarm in `bench` blocks a pull request.")[0],
    /`bench`.*does not require/,
  );
  assert.deepEqual(msgs("The `bench` job is not a required check."), []);
  assert.match(msgs("`rust` is not a required check.")[0], /requires it/);
  assert.match(
    msgs("A false alarm blocks a pull request until someone looks.")[0],
    /names no check/,
  );
});

test("issue references are collected for the online check", () => {
  const t = "See #13 and [#125](https://github.com/o/r/issues/125); not json#/x or &#39;.";
  assert.deepEqual(
    issueRefs(t, { start: 0, end: t.length }).map((r) => r.n),
    [13, 125],
  );
});

test("a claim cited to another experiment's source fails", () => {
  const ctx = ctxOf({
    ...results,
    "lab/experiments/EXP-0002/results.json": '{"rates":{"hit":0.4123,"n":3840}}',
  });
  const cite = (exp) =>
    sidecar([
      {
        quote: "0.41",
        value: 0.41,
        source: `json:lab/experiments/${exp}/results.json#/rates/hit`,
        rounding: "2dp",
      },
    ]);
  const row = "| 2026-11-28 | EXP-0001 | It hit 0.41. |\n";
  assert.deepEqual(checkFile(FINDINGS, row, cite("EXP-0001"), ctx).problems, []);
  assert.match(
    checkFile(FINDINGS, row, cite("EXP-0002"), ctx).problems[0].msg,
    /about EXP-0001, but its source reads EXP-0002/,
  );
  // In an experiment's folder with no id in the sentence, the folder's experiment is the context.
  const summary = "lab/experiments/EXP-0001/summary.md";
  assert.deepEqual(checkFile(summary, "It hit 0.41.\n", cite("EXP-0001"), ctx).problems, []);
  assert.match(
    checkFile(summary, "It hit 0.41.\n", cite("EXP-0002"), ctx).problems[0].msg,
    /EXP-0002/,
  );
});

test("#N lookups are one GraphQL query for every number", () => {
  const queries = [];
  const gh = (q) => {
    queries.push(q);
    return {
      repository: { i13: { __typename: "Issue" }, i125: { __typename: "PullRequest" }, i999: null },
    };
  };
  assert.deepEqual([...existingIssues("o/r", [13, 125, 999], gh)].sort(), [125, 13].sort());
  assert.equal(queries.length, 1);
  assert.match(
    queries[0],
    /repository\(owner: "o", name: "r"\).*i13: issueOrPullRequest\(number: 13\)/,
  );
});

test("the built site's visible text: no scripts, styles or charts", () => {
  const html =
    "<html><head><style>.a{width:12px}</style><script>var x=99</script></head><body><h1>Recall 0.60</h1><p>9 of 15&nbsp;players &amp; more</p><svg><text>42</text></svg><table><tr><td>W1</td><td>0.8</td></tr></table></body></html>";
  assert.equal(htmlText(html), "Recall 0.60\n9 of 15 players & more\n| W1 | | 0.8 |");
});

test("the built site's visible text: a definition's term and its description are apart", () => {
  assert.equal(
    htmlText("<dl><div><dt>Based on</dt><dd>3,600 players</dd></div></dl>"),
    "Based on\n3,600 players",
  );
});

test("the built site: only <main> is read", () => {
  const html =
    '<html><body><nav><a>0121 Claims</a></nav><main id="main"><h1>Recall 0.60</h1></main><footer>v0.9</footer></body></html>';
  assert.deepEqual(siteText(html, ctxOf()), { text: "Recall 0.60", problems: [] });
  const starlight = '<div><main data-pagefind-body class="x"><p>9 of 15</p></main></div>';
  assert.equal(siteText(starlight, ctxOf()).text, "9 of 15");
});

test("the built site: a page without <main> fails", () => {
  const r = siteText("<html><body><p>42 games</p></body></html>", ctxOf());
  assert.equal(r.text, "");
  assert.match(r.problems[0], /no <main> element/);
});

test("the built site: a generated element and its children are dropped", () => {
  const files = { "lab/leaderboard.json": "{}" };
  const html =
    '<main><p>Stockfish 19</p><div data-claims="generated:lab/leaderboard.json"><div><p>0.83</p></div><span>12 of 30</span></div><p>after 7</p></main>';
  assert.deepEqual(siteText(html, ctxOf(files)), {
    text: "Stockfish 19\nafter 7",
    problems: [],
  });
});

test("the built site: a generated marker must name a file in the repository", () => {
  const html =
    '<main><p data-claims="generated:lab/nowhere.json">0.83</p><p data-claims="hand">3</p></main>';
  const r = siteText(html, ctxOf());
  assert.equal(r.text, "3");
  assert.match(r.problems[0], /"generated:lab\/nowhere\.json" names no file/);
  assert.match(r.problems[1], /data-claims="hand" is not generated:<source>/);
});

test("the built site: a marked element that is never closed fails", () => {
  const files = { "lab/leaderboard.json": "{}" };
  const r = siteText(
    '<main><div data-claims="generated:lab/leaderboard.json"><p>0.83</p><p>after 7</p></main>',
    ctxOf(files),
  );
  assert.match(
    r.problems.join("\n"),
    /<div data-claims="generated:lab\/leaderboard\.json"> is never closed/,
  );
});

test("the built site: more than one <main> fails", () => {
  const r = siteText("<main><p>1</p></main><main><p>2</p></main>", ctxOf());
  assert.match(r.problems.join("\n"), /2 <main> elements/);
});

test("the built site: a marker inside a marked element is still checked", () => {
  const files = { "lab/leaderboard.json": "{}" };
  const html =
    '<main><div data-claims="generated:lab/leaderboard.json"><span data-claims="generated:lab/nowhere.json">3</span></div></main>';
  const r = siteText(html, ctxOf(files));
  assert.equal(r.text, "");
  assert.match(r.problems.join("\n"), /"generated:lab\/nowhere\.json" names no file/);
});

test("the built site: a marker's source is a file, never a directory", () => {
  const files = { "lab/leaderboard.json": "{}" };
  const r = siteText('<main><p data-claims="generated:lab">3</p></main>', ctxOf(files));
  assert.match(r.problems.join("\n"), /"generated:lab" names no file/);
});

test("the built site: a marker's source has no backslash and no .. in any form", () => {
  const files = { "lab/leaderboard.json": "{}", "x/../lab/leaderboard.json": "{}" };
  for (const src of [
    "x/../lab/leaderboard.json",
    "../lab/leaderboard.json",
    "lab\\leaderboard.json",
    "lab/..\\leaderboard.json",
    "lab/x..json",
    "lab/%2e%2e/leaderboard.json",
    "lab/&#46;&#46;/leaderboard.json",
    "/lab/leaderboard.json",
    "C:/lab/leaderboard.json",
  ]) {
    const r = siteText(`<main><p data-claims="generated:${src}">3</p></main>`, ctxOf(files));
    assert.match(r.problems.join("\n"), /is not a plain repository path/, src);
  }
});

const change = (over = {}) => ({
  path: FINDINGS,
  text,
  addedLines: new Set([1]),
  headClaims: good.claims,
  baseClaims: [],
  backfilled: true,
  ...over,
});

test("recheck: a site page's new or edited claims need the stamp too", () => {
  const c = (quote, value) => ({ quote, value, source: `literal:${value}`, rounding: "exact" });
  const base = { claims: [c("about 2000", 2000), c("Stockfish 19", 19)] };
  const head = { claims: [c("about 2000", 2000), c("Stockfish 18", 18), c("80% range", 80)] };
  const got = siteChangedClaims(
    ["site/claims/index.html.claims.json", "README.md"],
    (p) => (p === "site/claims/index.html.claims.json" ? JSON.stringify(base) : null),
    (p) => (p === "site/claims/index.html.claims.json" ? JSON.stringify(head) : null),
  );
  assert.deepEqual(
    got.map((x) => [x.path, x.quote]),
    [
      ["site:index.html", "Stockfish 18"],
      ["site:index.html", "80% range"],
    ],
  );
  // A new sidecar: every claim is new.
  assert.equal(
    siteChangedClaims(
      ["site/claims/index.html.claims.json"],
      () => null,
      () => JSON.stringify(head),
    ).length,
    3,
  );
});

test("recheck: the stamp's path, and what changed", () => {
  assert.equal(recheckPath("fix/recheck-corrections"), "recheck/fix-recheck-corrections.json");
  assert.equal(changedClaims([change()]).claims.length, 2);
  // An unchanged claim on an unchanged line needs no recheck.
  assert.deepEqual(changedClaims([change({ addedLines: new Set([5]), baseClaims: good.claims })]), {
    claims: [],
    files: [],
  });
  const valueChanged = change({
    addedLines: new Set(),
    baseClaims: [{ ...good.claims[0], value: 0.4 }, good.claims[1]],
  });
  assert.deepEqual(
    changedClaims([valueChanged]).claims.map((c) => c.source),
    [good.claims[0].source],
  );
  const raw = changedClaims([change({ headClaims: [], backfilled: false })]);
  assert.equal(raw.files[0].path, FINDINGS);
  assert.match(raw.files[0].text_sha256, /^[0-9a-f]{64}$/);
});

test("recheck: the stamp must match the branch's claims; an edit after stamping fails", () => {
  const changed = changedClaims([change()]);
  const stamp = JSON.stringify(stampOf(changed));
  assert.deepEqual(stampProblems(changed, stamp), []);
  assert.match(stampProblems(changed, null)[0], /no recheck stamp/);
  // The claim is edited after the stamp was written.
  const edited = structuredClone(good);
  edited.claims[1].value = 3841;
  edited.claims[1].quote = "0.41 of 3,841 games";
  const after = changedClaims([
    change({ headClaims: edited.claims, text: text.replace("3,840", "3,841") }),
  ]);
  assert.match(stampProblems(after, stamp)[0], /does not match.*3,841/);
  // A file without a sidecar: its text is stamped, so a later edit fails too.
  const rawChange = change({ headClaims: [], backfilled: false });
  const rawStamp = JSON.stringify(stampOf(changedClaims([rawChange])));
  const rawAfter = changedClaims([{ ...rawChange, text: `${text}more\n` }]);
  assert.match(stampProblems(rawAfter, rawStamp)[0], /its text changed/);
  assert.deepEqual(stampProblems({ claims: [], files: [] }, null), []);
});

// ---- the CLI on fixture repositories ----

function cli(fixture, ...extra) {
  try {
    const out = execFileSync(
      process.execPath,
      [join(here, "check.mjs"), "--root", join(here, "fixtures", fixture), ...extra],
      {
        encoding: "utf8",
        stdio: "pipe",
        env: { ...process.env, CLAIMS_ONLINE: "" },
      },
    );
    return { code: 0, out };
  } catch (e) {
    return { code: e.status, out: `${e.stdout}${e.stderr}` };
  }
}

test("the CLI passes a correct fixture and fails one with a wrong number", () => {
  const ok = cli("ok");
  assert.equal(ok.code, 0, ok.out);
  const bad = cli("wrong-number");
  assert.equal(bad.code, 1, bad.out);
  assert.match(bad.out, /lab\/findings\.md:3: .*0\.43 does not match/);
});

test("the CLI warns, not fails, for a file in the baseline", () => {
  const r = cli("baseline");
  assert.equal(r.code, 0, r.out);
  assert.match(r.out, /warn lab\/findings\.md: 1 problem/);
});

test("the CLI's --prereg fails a frozen section with a wrong number, and passes a right one", () => {
  const ok = cli("prereg", "--prereg", "EXP-0001");
  assert.equal(ok.code, 0, ok.out);
  const bad = cli("prereg", "--prereg", "EXP-0002");
  assert.equal(bad.code, 1, bad.out);
  assert.match(bad.out, /EXP-0002\/preregistration\.md:5: .*3500 does not match/);
});

test("the committed records pass with the committed baseline", () => {
  const r = run({ root, online: false, quiet: true });
  assert.deepEqual(r.failures, []);
});

console.log(`${passed} passed`);
