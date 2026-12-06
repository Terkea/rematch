#!/usr/bin/env node
// Tests for scripts/algorithm/check.mjs (ADR 0105) on fixture manifests, plus the committed
// manifest and changelog. Run: node scripts/algorithm/test-check.mjs (no dependencies).
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import {
  bumpOf,
  CHANGELOG,
  canonical,
  changelogVersions,
  check,
  engineParams,
  idOf,
  knownRecords,
  MANIFEST,
  MATH,
  MEASURED,
  manifestFields,
  mathVersions,
  measuredProblems,
  missingMath,
  proseProblems,
  readmeSection,
  requiredBump,
  TOUCH_MAP,
} from "./check.mjs";

const root = join(dirname(fileURLToPath(import.meta.url)), "../..");
// ADR 0120's pipeline check, imported on its own so it merges apart from the other guards.
const { CHAMPION_PIPELINE, PIPELINE_LAYER, pipelineProblems } = await import("./check.mjs");
let passed = 0;
function test(name, fn) {
  fn();
  passed++;
  console.log(`ok - ${name}`);
}

function manifest(version, patch = {}) {
  const components = {
    facts: { engine_protocol: "sf19-n300k-v1", engine_nodes: 300000, source_digest: { a: "1" } },
    profile: { detector_version: "tl-v1", source_digest: { b: "2" } },
    recommendation: { ranking_version: "rank-v1", rank_min_excess_per_game: 0.02 },
    language: { prompt_sets: { report: "r1" }, models: ["claude-sonnet-5-5"] },
  };
  for (const [path, value] of Object.entries(patch)) {
    const keys = path.split(".");
    let o = components;
    for (const k of keys.slice(0, -1)) o = o[k];
    o[keys.at(-1)] = value;
  }
  const m = { version, components };
  return { ...m, id: idOf(m) };
}
const entry = (m) => `# Changelog\n\n## ${m.id}\n\nText.\n`;

test("canonical JSON sorts keys and drops whitespace, as the Rust side does", () => {
  assert.equal(canonical({ b: 1, a: { z: "x", y: [1, 2] } }), '{"a":{"y":[1,2],"z":"x"},"b":1}');
  // The pinned id of algo::tests (backend/crates/algo/src/lib.rs).
  assert.equal(
    idOf({ version: "1.0.0", components: { b: 1, a: { z: "x", y: [1, 2] } } }),
    "algo-1.0.0+d34c96e0b472",
  );
});

test("semver bumps", () => {
  assert.equal(bumpOf("1.0.0", "1.0.0"), "none");
  assert.equal(bumpOf("1.0.0", "1.0.1"), "patch");
  assert.equal(bumpOf("1.0.3", "1.1.0"), "minor");
  assert.equal(bumpOf("1.2.3", "2.0.0"), "major");
  assert.equal(bumpOf("1.2.3", "2.1.0"), "malformed");
  assert.equal(bumpOf("2.0.0", "1.9.9"), "down");
});

test("the bump a change needs", () => {
  const base = manifest("1.0.0");
  assert.equal(requiredBump(base, manifest("1.0.0"), false), "none");
  assert.equal(
    requiredBump(base, manifest("1.0.0", { "facts.source_digest": { a: "9" } }), false),
    "patch",
  );
  assert.equal(
    requiredBump(base, manifest("1.0.0", { "language.prompt_sets": { report: "r2" } }), false),
    "minor",
  );
  assert.equal(
    requiredBump(base, manifest("1.0.0", { "facts.engine_nodes": 500000 }), false),
    "major",
  );
  assert.equal(
    requiredBump(
      base,
      manifest("1.0.0", { "recommendation.rank_min_excess_per_game": 0.03 }),
      false,
    ),
    "major",
  );
  assert.equal(
    requiredBump(base, manifest("1.0.0", { "facts.source_digest": { a: "9" } }), true),
    "major",
  );
});

test("the pipeline spec: its first embedding is a patch, any later change a major (ADR 0120)", () => {
  const spec = { name: "champion", flag: { rule: "per_key", level: 0.8, min_excess: 0.02 } };
  const base = manifest("1.0.0");
  const added = manifest("1.0.1", { [PIPELINE_LAYER]: spec });
  assert.equal(requiredBump(base, added, false), "patch");
  // The replay goldens still decide: an embedding that moved them is a major.
  assert.equal(requiredBump(base, added, true), "major");
  const changed = manifest("1.0.1", {
    [PIPELINE_LAYER]: { ...spec, flag: { ...spec.flag, level: 0.9 } },
  });
  assert.equal(requiredBump(added, changed, false), "major");
  const renamed = manifest("1.0.1", { [PIPELINE_LAYER]: { ...spec, name: "other" } });
  assert.equal(requiredBump(added, renamed, false), "major");
  assert.deepEqual(
    check({ base, head: added, changelog: entry(added), goldensChanged: false }),
    [],
  );
});

test("the champion's spec file must be the manifest's components.pipeline (ADR 0120)", () => {
  const spec = { name: "champion", prior: { prior_games: 2 }, excess: { rule: "per_type_epl" } };
  const head = manifest("1.0.1", { [PIPELINE_LAYER]: spec });
  assert.deepEqual(pipelineProblems({ head, champion: spec }), []);
  // Key order and whitespace do not matter; values do.
  const reordered = JSON.parse(
    '{"excess":{"rule":"per_type_epl"},"prior":{"prior_games":2},"name":"champion"}',
  );
  assert.deepEqual(pipelineProblems({ head, champion: reordered }), []);
  assert.match(
    pipelineProblems({ head, champion: { ...spec, prior: { prior_games: 3 } } }).join(),
    /is not the manifest's components\.pipeline/,
  );
  assert.match(pipelineProblems({ head, champion: null }).join(), /is missing/);
  // A manifest from before the spec needs no file.
  assert.deepEqual(pipelineProblems({ head: manifest("1.0.0"), champion: null }), []);
  // The committed pair.
  const committed = JSON.parse(readFileSync(join(root, MANIFEST), "utf8"));
  const champion = JSON.parse(readFileSync(join(root, CHAMPION_PIPELINE), "utf8"));
  assert.deepEqual(pipelineProblems({ head: committed, champion }), []);
});

test("an unchanged manifest with its changelog entry passes", () => {
  const m = manifest("1.0.0");
  assert.deepEqual(check({ base: m, head: m, changelog: entry(m), goldensChanged: false }), []);
});

test("a changed threshold without a version bump fails", () => {
  const base = manifest("1.0.0");
  const head = manifest("1.0.0", { "recommendation.rank_min_excess_per_game": 0.03 });
  const errors = check({ base, head, changelog: entry(head), goldensChanged: false });
  assert.equal(errors.length, 1);
  assert.match(errors[0], /needs at least a major bump/);
  assert.match(errors[0], /recommendation\.rank_min_excess_per_game/);
});

test("a minor bump is too small for a facts change, a major one is enough", () => {
  const base = manifest("1.0.0");
  const minor = manifest("1.1.0", { "facts.engine_nodes": 500000 });
  assert.equal(
    check({ base, head: minor, changelog: entry(minor), goldensChanged: false }).length,
    1,
  );
  const major = manifest("2.0.0", { "facts.engine_nodes": 500000 });
  assert.deepEqual(
    check({ base, head: major, changelog: entry(major), goldensChanged: false }),
    [],
  );
});

test("a prompt change takes a minor bump; a digest-only change a patch, unless goldens moved", () => {
  const base = manifest("1.0.0");
  const prompt = manifest("1.1.0", { "language.prompt_sets": { report: "r2" } });
  assert.deepEqual(
    check({ base, head: prompt, changelog: entry(prompt), goldensChanged: false }),
    [],
  );
  const refactor = manifest("1.0.1", { "profile.source_digest": { b: "3" } });
  assert.deepEqual(
    check({ base, head: refactor, changelog: entry(refactor), goldensChanged: false }),
    [],
  );
  assert.match(
    check({ base, head: refactor, changelog: entry(refactor), goldensChanged: true })[0],
    /replay goldens changed/,
  );
});

test("a missing changelog entry and a hand-edited id fail", () => {
  const m = manifest("1.0.0");
  assert.match(
    check({ base: null, head: m, changelog: "# Changelog\n", goldensChanged: false })[0],
    /no `## algo-1\.0\.0\+/,
  );
  const edited = { ...m, components: { ...m.components, profile: { detector_version: "tl-v2" } } };
  assert.match(
    check({ base: null, head: edited, changelog: entry(m), goldensChanged: false })[0],
    /does not match its content/,
  );
});

test("a step back is refused", () => {
  const base = manifest("2.0.0");
  const head = manifest("1.0.0");
  assert.match(
    check({ base, head, changelog: entry(head), goldensChanged: false })[0],
    /not a forward/,
  );
});

test("the committed manifest and changelog pass on their own", () => {
  const head = JSON.parse(readFileSync(join(root, MANIFEST), "utf8"));
  const changelog = readFileSync(join(root, CHANGELOG), "utf8");
  assert.deepEqual(check({ base: null, head, changelog, goldensChanged: false }), []);
});

const log = "# Changelog\n\n## algo-2.0.0+383bff27f04f\n\nText.\n\n## algo-1.0.0+fd96e117c013\n";

test("the changelog's versions are read from its entry headings", () => {
  assert.deepEqual(changelogVersions(log), ["2.0.0", "1.0.0"]);
  assert.deepEqual(changelogVersions("## algo-1.0.0\n### algo-2.0.0+ab12\n"), []);
});

test("MATH.md sections are `## algo-X.Y.Z`, with or without the hash", () => {
  assert.deepEqual(mathVersions("## algo-2.0.0\n## algo-1.0.0+fd96e117c013\n# algo-3.0.0\n"), [
    "2.0.0",
    "1.0.0",
  ]);
  assert.deepEqual(mathVersions("## algo-2.0.0 and more\n### algo-1.0.0\n"), []);
});

test("a version without its maths fails; a section for every version passes", () => {
  assert.deepEqual(missingMath(log, "# Maths\n\n## algo-2.0.0\n\n## algo-1.0.0\n"), []);
  const errors = missingMath(log, "# Maths\n\n## algo-1.0.0\n");
  assert.equal(errors.length, 1);
  assert.match(errors[0], /no `## algo-2\.0\.0` section/);
  assert.match(missingMath(log, null)[0], /MATH\.md does not exist/);
});

test("check reports missing maths when it is given MATH.md", () => {
  const m = manifest("1.0.0");
  const changelog = entry(m);
  assert.deepEqual(check({ base: null, head: m, changelog, goldensChanged: false }), []);
  assert.match(
    check({ base: null, head: m, changelog, goldensChanged: false, math: "# Maths\n" })[0],
    /no `## algo-1\.0\.0` section/,
  );
  assert.match(
    check({ base: null, head: m, changelog, goldensChanged: false, math: null })[0],
    /does not exist/,
  );
  assert.deepEqual(
    check({ base: null, head: m, changelog, goldensChanged: false, math: "## algo-1.0.0\n" }),
    [],
  );
});

test("the committed MATH.md has a section for every changelog version", () => {
  const changelog = readFileSync(join(root, CHANGELOG), "utf8");
  const math = readFileSync(join(root, MATH), "utf8");
  assert.ok(changelogVersions(changelog).length >= 10);
  assert.deepEqual(missingMath(changelog, math), []);
});

// ---- G12: the prose moves with the algorithm ------------------------------------------------

const README_BASE = [
  "# Rematch",
  "<details>",
  "<summary>Engine analysis: the engine</summary>",
  "",
  "#### The protocol",
  "",
  "300,000 nodes a position.",
  "</details>",
  "",
  "### When Rematch stays quiet",
  "",
  "A floor of 0.02.",
  "",
  "### Next",
].join("\n");
const MAP = {
  fields: {
    "facts.engine_protocol": ["Engine analysis: the engine"],
    "facts.engine_nodes": ["Engine analysis: the engine"],
    "facts.source_digest": [],
    "profile.detector_version": ["When Rematch stays quiet"],
    "profile.source_digest": [],
    "recommendation.ranking_version": ["When Rematch stays quiet"],
    "recommendation.rank_min_excess_per_game": ["When Rematch stays quiet"],
    "language.prompt_sets": [],
    "language.models": [],
  },
};

test("G12: readmeSection takes a <summary> to its </details>, a heading to the next of its level", () => {
  assert.match(readmeSection(README_BASE, "Engine analysis: the engine"), /300,000 nodes/);
  const quiet = readmeSection(README_BASE, "When Rematch stays quiet");
  assert.match(quiet, /0\.02/);
  assert.doesNotMatch(quiet, /Next/);
  assert.equal(readmeSection(README_BASE, "Absent"), null);
});

test("G12: a changed field whose section did not move fails, unless the entry says why", () => {
  const base = manifest("1.0.0");
  const head = manifest("2.0.0", { "facts.engine_nodes": 1000000 });
  const run = (readmeHead, changelog) =>
    proseProblems({ base, head, touchMap: MAP, readmeBase: README_BASE, readmeHead, changelog });
  assert.match(
    run(README_BASE, entry(head)).join(),
    /changed facts\.engine_nodes, but README\.md's "Engine analysis: the engine" did not/,
  );
  assert.deepEqual(run(README_BASE.replace("300,000", "1 million"), entry(head)), []);
  const why = `# Changelog\n\n## ${head.id}\n\n- Prose: unchanged, because the README states no node count.\n`;
  assert.deepEqual(run(README_BASE, why), []);
});

test("G12: a source digest alone needs no prose; an unmapped field and a missing section fail", () => {
  const base = manifest("1.0.0");
  const digest = manifest("1.0.1", { "facts.source_digest": { a: "9" } });
  assert.deepEqual(
    proseProblems({
      base,
      head: digest,
      touchMap: MAP,
      readmeBase: README_BASE,
      readmeHead: README_BASE,
      changelog: entry(digest),
    }),
    [],
  );
  const partial = { fields: { ...MAP.fields } };
  delete partial.fields["language.models"];
  assert.match(
    proseProblems({
      base: null,
      head: base,
      touchMap: partial,
      readmeBase: null,
      readmeHead: README_BASE,
      changelog: "",
    }).join(),
    /touch-map\.json has no entry for the manifest field language\.models/,
  );
  const head = manifest("2.0.0", { "recommendation.ranking_version": "rank-v2" });
  assert.match(
    proseProblems({
      base,
      head,
      touchMap: MAP,
      readmeBase: README_BASE,
      readmeHead: "# Rematch",
      changelog: entry(head),
    }).join(),
    /README\.md has no section "When Rematch stays quiet"/,
  );
});

test("G12: the committed touch map covers every manifest field and every section exists", () => {
  const head = JSON.parse(readFileSync(join(root, MANIFEST), "utf8"));
  const map = JSON.parse(readFileSync(join(root, TOUCH_MAP), "utf8"));
  const readme = readFileSync(join(root, "README.md"), "utf8");
  assert.deepEqual(
    proseProblems({
      base: null,
      head,
      touchMap: map,
      readmeBase: null,
      readmeHead: readme,
      changelog: "",
    }),
    [],
  );
  for (const title of new Set(Object.values(map.fields).flat())) {
    assert.notEqual(readmeSection(readme, title), null, title);
  }
  for (const f of Object.keys(map.fields)) {
    assert.ok(manifestFields(head).includes(f), `${f} is not a manifest field`);
  }
});

// The engine-parameter guard (ADR 0120): every numeric fact is measured, fixed or open debt.
const facts = (patch = {}) => ({
  components: {
    facts: {
      engine_nodes: 1000000,
      enrichment: { threat_nodes: 50000, protocol: "enr-v1" },
      phase_metrics_version: 3,
      ...patch,
    },
  },
});
const registry = (patch = {}) => ({
  schema: "measured-v1",
  parameters: {
    "facts.engine_nodes": { value: 1000000, measured_by: "EXP-0008" },
    "facts.enrichment.threat_nodes": { value: 50000, unmeasured: "never swept" },
    ...patch,
  },
});
const known = { experiments: { "EXP-0008": "decided", "EXP-0099": "draft" }, adrs: ["0113"] };

test("measured: the pipeline spec's numbers are parameters too, its names and switches are not", () => {
  const m = facts();
  m.components.pipeline = {
    name: "champion",
    flag: { rule: "per_key", level: 0.8, min_excess: 0.02 },
    prior: { prior_games: 2, dispersion: true },
  };
  assert.deepEqual(engineParams(m), {
    "facts.engine_nodes": 1000000,
    "facts.enrichment.threat_nodes": 50000,
    "pipeline.flag.level": 0.8,
    "pipeline.flag.min_excess": 0.02,
    "pipeline.prior.prior_games": 2,
  });
});

test("measured: every numeric fact has an entry that matches, and versions are labels", () => {
  assert.deepEqual(engineParams(facts()), {
    "facts.engine_nodes": 1000000,
    "facts.enrichment.threat_nodes": 50000,
  });
  assert.deepEqual(
    measuredProblems({ head: facts(), base: facts(), registry: registry(), ...known }),
    [],
  );
});

test("measured: a new parameter without an entry, or a stale entry, fails", () => {
  const head = facts({ enrichment: { threat_nodes: 50000, multipv: 3 } });
  assert.match(
    measuredProblems({ head, base: facts(), registry: registry(), ...known }).join("\n"),
    /facts\.enrichment\.multipv has no entry/,
  );
  const stale = registry({ "facts.gone": { value: 1, fixed_by: "ADR 0113" } });
  assert.match(
    measuredProblems({ head: facts(), base: facts(), registry: stale, ...known }).join("\n"),
    /facts\.gone is not in the manifest/,
  );
});

test("measured: a changed value must be recorded, and an unmeasured one cannot change", () => {
  const head = facts({ enrichment: { threat_nodes: 100000, protocol: "enr-v1" } });
  assert.match(
    measuredProblems({ head, base: facts(), registry: registry(), ...known }).join("\n"),
    /threat_nodes is 100000 but algorithm\/measured\.json records 50000/,
  );
  const moved = registry({ "facts.enrichment.threat_nodes": { value: 100000, unmeasured: "x" } });
  assert.match(
    measuredProblems({ head, base: facts(), registry: moved, ...known }).join("\n"),
    /threat_nodes changed from 50000 to 100000 while unmeasured/,
  );
  const ok = registry({
    "facts.enrichment.threat_nodes": { value: 100000, measured_by: "EXP-0008" },
  });
  assert.deepEqual(measuredProblems({ head, base: facts(), registry: ok, ...known }), []);
});

test("measured: each entry has one status, naming a decided experiment or an existing ADR", () => {
  const cases = [
    [{ value: 1000000 }, /exactly one of measured_by, fixed_by or unmeasured/],
    [{ value: 1000000, measured_by: "EXP-0008", fixed_by: "ADR 0113" }, /exactly one/],
    [{ value: 1000000, measured_by: "EXP-0099" }, /EXP-0099 is not a decided experiment/],
    [{ value: 1000000, measured_by: "EXP-0100" }, /EXP-0100 is not a decided experiment/],
    [{ value: 1000000, fixed_by: "ADR 0999" }, /ADR 0999 does not exist/],
    [{ value: 1000000, unmeasured: "" }, /unmeasured needs a reason/],
  ];
  for (const [entry, want] of cases) {
    const r = registry({ "facts.engine_nodes": entry });
    assert.match(
      measuredProblems({ head: facts(), base: facts(), registry: r, ...known }).join("\n"),
      want,
    );
  }
  const fixed = registry({ "facts.engine_nodes": { value: 1000000, fixed_by: "ADR 0113" } });
  assert.deepEqual(
    measuredProblems({ head: facts(), base: facts(), registry: fixed, ...known }),
    [],
  );
});

test("measured: the committed registry covers the committed manifest", () => {
  const head = JSON.parse(readFileSync(join(root, MANIFEST), "utf8"));
  const reg = JSON.parse(readFileSync(join(root, MEASURED), "utf8"));
  assert.deepEqual(
    measuredProblems({ head, base: null, registry: reg, ...knownRecords(root) }),
    [],
  );
});

console.log(`${passed} passed`);
