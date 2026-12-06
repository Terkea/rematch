import {
  existsSync,
  mkdtempSync,
  readdirSync,
  readFileSync,
  statSync,
  writeFileSync,
} from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { describe, expect, it } from "vitest";
import { siteText } from "../../scripts/claims/check.mjs";
import {
  arenaVersions,
  buildScorecard,
  changeReading,
  charts,
  decisionsFromChangelog,
  fmt,
  fmtInterval,
  loadBenchHistory,
  scorecardData,
  scorecardPage,
  shortVersion,
  sparkline,
  specFloor,
  statusFor,
  validateHistory,
  verdictText,
  wilson,
  writeScorecard,
} from "../scripts/kpi-charts.mjs";
import { cleanContext, figureAlt, figureLabels, loadExperiments } from "../scripts/lab-lib.mjs";

const HERE = dirname(fileURLToPath(import.meta.url));
const ROOT = join(HERE, "..", "..");
const read = (p: string) => readFileSync(join(ROOT, p), "utf8");
const board = JSON.parse(read("lab/leaderboard.json"));
const champion = JSON.parse(read("algorithm/manifest.json")).id as string;
const changelog = read("algorithm/CHANGELOG.md");
const baseline = JSON.parse(read("bench/baseline.json"));
const FIXTURE = join(HERE, "fixtures", "bench-history.json");

type Row = {
  id: string;
  tier: string;
  status: string;
  value: number | null;
  interval: [number, number] | null;
  basis?: string;
};
// The scorecard's tests describe the board as it stood at algo-6.0.0 (its D4 miss, its 5.0.0 to
// 6.0.0 sentences, the bench fixture's versions), so they pin that version as the champion: a
// later version on the board must not rewrite them. The current manifest's champion is held to
// its own release records by "has the champion on the leaderboard for every live experiment".
const PINNED = "algo-6.0.0+f40a2b27677a";
const live = () => buildScorecard(board, null, { champion: PINNED, changelog, baseline });
const withFixture = () =>
  buildScorecard(board, loadBenchHistory(FIXTURE), { champion: PINNED, changelog, baseline });
const row = (m: { rows: Row[] }, id: string) => m.rows.find((r) => r.id === id) as Row;
/** The page without its claims markers' spans, for the tests that read its words. */
const unmark = (html: string) =>
  html
    .replace(/<span data-claims="generated:[^"]+">([^<]*)<\/span>/g, "$1")
    .replace(/ data-claims="generated:[^"]+"/g, "");

// A colour written into the markup instead of a token: a hex colour, rgb() or a fill/stroke value.
// An issue link's text ("#107") is not a colour.
const RAW_COLOUR = /(?<![>\w/])#(?:[0-9a-f]{3}){1,2}\b|rgba?\(|(?:fill|stroke|color)="(?!url)/i;

describe("numbers", () => {
  it("gives Wilson's 80% interval", () => {
    const [lo, hi] = wilson(19, 30) as [number, number];
    expect(lo).toBeCloseTo(0.5164, 3);
    expect(hi).toBeCloseTo(0.7364, 3);
    expect(wilson(0, 0)).toBeNull();
    // Six of six still starts below 0.80: six players cannot show a type is found.
    expect((wilson(6, 6) as number[])[0]).toBeLessThan(0.8);
    // The flaw chart's caption: "its interval starts at 0.78".
    expect(fmtInterval(wilson(6, 6))).toBe("[0.78, 1.00]");
  });
  it("rounds an interval outward and writes a real minus", () => {
    expect(fmtInterval([0.5164, 0.7364])).toBe("[0.51, 0.74]");
    expect(fmt(-0.363333)).toBe("−0.363");
    expect(fmt(Number.NaN)).toBe("—");
    expect(fmtInterval(null)).toBeNull();
  });
  it("says meets or misses only when the whole interval does", () => {
    expect(statusFor([0.81, 0.9], { kind: "min", value: 0.8 })).toBe("meets");
    expect(statusFor([0.5, 0.74], { kind: "min", value: 0.8 })).toBe("misses");
    expect(statusFor([0.78, 0.9], { kind: "min", value: 0.8 })).toBe("unclear");
    expect(statusFor([0.09, 0.13], { kind: "max", value: 0.1 })).toBe("unclear");
    expect(statusFor([0.8165, 0.8535], { kind: "band", band: [0.75, 0.85] })).toBe("unclear");
    expect(statusFor(null, { kind: "min", value: 0.8 })).toBe("unmeasured");
  });
});

describe("versions and decisions", () => {
  it("keeps the versions the arena re-ran, oldest first, without lab-only ones", () => {
    const v = arenaVersions(board).map(shortVersion);
    expect(v).toHaveLength(7);
    expect(v.at(-1)).toBe(shortVersion(champion));
    expect(v).not.toContain("5.0.1");
  });
  it("ends the window at the champion, so a later version never pushes its history out", () => {
    const v = arenaVersions(board, 7, PINNED).map(shortVersion);
    expect(v.at(-1)).toBe("6.0.0");
    expect(v).toContain("5.0.0");
    expect(v.some((x) => x.startsWith("7.") || x.startsWith("8."))).toBe(false);
  });
  it("reads which experiment each version shipped from the changelog", () => {
    const d = decisionsFromChangelog(changelog);
    expect(d).toMatchObject({
      "2.0.0": "EXP-0006",
      "3.0.0": "EXP-0007",
      "4.0.0": "EXP-0008",
      "5.0.0": "EXP-0015",
      "6.0.0": "EXP-0030",
    });
    expect(d["4.0.1"]).toBeUndefined();
  });
});

describe("the bench history", () => {
  it("reads a record with the run's provenance (bench/run-record.example.json, ADR 0119 Amendment 1)", () => {
    const record = JSON.parse(read("bench/run-record.example.json"));
    expect(record.schema).toBe("run-record-v1");
    expect(validateHistory({ schema: "bench-history-v1", runs: [record] })).toEqual([]);
  });

  it("accepts the committed fixture and rejects a bad record", () => {
    expect(validateHistory(JSON.parse(readFileSync(FIXTURE, "utf8")))).toEqual([]);
    const bad = {
      schema: "bench-history-v1",
      runs: [
        {
          schema: "run-record-v1",
          date: "x",
          algorithm_id: "v",
          tier: "t",
          metrics: { a: { value: "1", interval: [2, 1] } },
        },
      ],
    };
    const errs = validateHistory(bad);
    expect(errs.join(" ")).toMatch(/date/);
    expect(errs.join(" ")).toMatch(/interval/);
    expect(errs.join(" ")).toMatch(/level/);
    const p = join(mkdtempSync(join(tmpdir(), "bh-")), "h.json");
    writeFileSync(p, JSON.stringify(bad));
    expect(() => loadBenchHistory(p)).toThrow(/runs\[0\]/);
    expect(loadBenchHistory(join(tmpdir(), "no-such-history.json"))).toBeNull();
  });
});

describe("the scorecard from the real leaderboard", () => {
  const m = live();
  const page = unmark(scorecardPage(m));
  it("has a row for every KPI of the tree", () => {
    for (const id of [
      "north-star",
      "ns-2",
      "transfer",
      "d1a",
      "d1b",
      "d2",
      "d3",
      "d4",
      "d5",
      "d6",
      "d7",
      "determinism",
      "motif-precision",
      "peer-coverage",
    ]) {
      expect(row(m, id), id).toBeTruthy();
    }
  });
  it("keeps the gaps on the page as unmeasured rows that link their experiment or issue", () => {
    const unmeasured = m.rows.filter((r) => r.tier === "unmeasured").map((r) => r.id);
    expect(unmeasured).toEqual(["north-star", "ns-2", "transfer", "d3", "d5", "d7"]);
    const rows = page.match(/<li class="sc-row sc-unmeasured"[\s\S]*?<\/li>/g) ?? [];
    expect(rows).toHaveLength(6);
    for (const r of rows) {
      expect(r).toContain("Unmeasured");
      expect(r).toMatch(/docs\/experiments\/exp-\d{4}\/|issues\/\d+/);
      expect(r).not.toMatch(/sc-num/);
    }
  });
  it("states n and the interval on every measured rate", () => {
    const d1b = row(m, "d1b");
    expect(d1b.value).toBeCloseTo(19 / 30, 6);
    expect(d1b.basis).toContain("19 of 30");
    expect(d1b.status).toBe("misses");
    expect(page).toContain('0.633</span><span class="sc-sub">[0.51, 0.74], 80%</span>');
    for (const r of m.rows.filter((r) => r.tier !== "unmeasured" && r.interval)) {
      expect(r.basis, r.id).toBeTruthy();
    }
  });
  it("labels an older metric as such", () => {
    expect(page).toContain("Shown as pooled recall at 2");
    expect(page).toContain("mean games to a detection is 42");
    expect(row(m, "d6").status).toBe("unjudged");
  });
  it("calls D4 a miss: detection fell at the version that cut the false alarms", () => {
    const d4 = row(m, "d4");
    expect(d4.status).toBe("misses");
    expect(page).toContain("0.887 to 0.523");
    expect(page).toContain("EXP-0015");
    expect(page).toContain("EXP-0030");
  });
  it("leads D1a with what the intervals show, not the point estimates", () => {
    // Six players a type: no type is clearly at 0.80, three are at it by point estimate alone.
    expect(row(m, "d1a").value).toBe(0);
    expect(row(m, "d1a").status).toBe("misses");
    expect(page).toContain("3 of 5 at or above 0.80 by point estimate alone");
  });
  it("never calls a change whose interval excludes 0 no clear difference", () => {
    // EXP-0015's 200-point guard passes on its floor, but the versions' interval separates.
    expect(page).toContain(
      "Detection of a 200-point fall: 6.0.0 is lower than 5.0.0 (the paired change −0.130, 80% interval [−0.15, −0.11], which excludes 0). The arena's guard passed only because it checks a floor of 0.5, which 6.0.0 clears (0.978 to 0.848).",
    );
    expect(page).not.toContain("6.0.0 is no clear difference from 5.0.0 (the paired change −0.130");
  });
  it("derives every verdict's words from its interval, for every comparison on the board", () => {
    const records = board.records.filter(
      (r: { algorithm_id: string; against: string | null }) =>
        r.algorithm_id === PINNED && r.against && r.against !== PINNED,
    );
    expect(records.length).toBeGreaterThan(0);
    for (const r of records) {
      for (const [name, c] of Object.entries(
        r.comparison as Record<string, { interval: [number, number] | null }>,
      )) {
        const text = verdictText(m, r.experiment, name, name) as string;
        const reading = changeReading(c);
        if (reading === "higher" || reading === "lower") {
          expect(text, `${r.experiment} ${name}`).not.toContain("no clear difference");
          expect(text, `${r.experiment} ${name}`).toContain(`is ${reading} than`);
        } else if (reading === "no clear difference") {
          expect(text, `${r.experiment} ${name}`).toContain("no clear difference");
        }
      }
    }
  });
  it("reads a rule's 'no clear difference' by the interval when the two disagree", () => {
    // A hand-written verdict that contradicts its own interval: the interval wins.
    const fake = structuredClone(board);
    const rec = fake.records.find(
      (r: { experiment: string; algorithm_id: string }) =>
        r.experiment === "EXP-0001" && r.algorithm_id === champion,
    );
    rec.comparison.recall_at_2 = {
      effect: 0.1,
      interval: [0.02, 0.18],
      level: 0.8,
      verdict: "no clear difference",
    };
    const fm = buildScorecard(fake, null, { champion, changelog, baseline });
    expect(verdictText(fm, "EXP-0001", "recall_at_2", "Recall")).toMatch(
      /is higher than .* which excludes 0/,
    );
    rec.comparison.recall_at_2 = {
      effect: -0.2,
      interval: [-0.3, 0.1],
      level: 0.8,
      verdict: "worse",
    };
    expect(verdictText(fm, "EXP-0001", "recall_at_2", "Recall")).toContain("no clear difference");
  });
  it("never writes 'no clear difference' beside an interval that excludes 0, anywhere on the page", () => {
    for (const p of [page, unmark(scorecardPage(withFixture()))]) {
      const sentences = p.replace(/<[^>]+>/g, " ").split(/(?<=[.;])\s+/);
      for (const s of sentences.filter((x) => /no clear difference/.test(x))) {
        for (const iv of s.matchAll(/\[(−?\d+\.\d+), (−?\d+\.\d+)\]/g)) {
          const lo = Number((iv[1] ?? "").replace("−", "-"));
          const hi = Number((iv[2] ?? "").replace("−", "-"));
          expect(lo <= 0 && hi >= 0, s).toBe(true);
        }
      }
    }
  });
  it("draws both halves of the trajectory trade-off in the D4 row", () => {
    const d4 = page.match(/<li class="sc-row sc-synthetic" id="kpi-d4"[\s\S]*?<\/li>/)?.[0] ?? "";
    expect(d4).toContain("false alarms");
    expect(d4).toContain("100-point falls caught");
  });
  it("writes no overclaim, no NaN and no raw colour", () => {
    expect(page).not.toMatch(/NaN|undefined|Infinity|\bimproved\b/);
    expect(page).not.toMatch(RAW_COLOUR);
    expect(page).toContain("no clear difference");
  });
  it("draws every chart wide and narrow, with a title and a categorical version axis", () => {
    const c = charts(m) as Record<string, { wide: string; narrow: string }>;
    expect(Object.keys(c)).toEqual([
      "chart-recall",
      "chart-flaws",
      "chart-calibration",
      "chart-trajectory",
      "chart-motifs",
      "chart-depth",
    ]);
    for (const [id, svg] of Object.entries(c)) {
      for (const s of [svg.wide, svg.narrow]) {
        expect(s, id).toMatch(/^<svg [^>]*role="img"/);
        expect(s, id).toContain("<title");
        expect(s, id).not.toMatch(RAW_COLOUR);
      }
      // A version's tick, or its name in a group of versions with the same point ("6.0.0, 7.0.0").
      expect(svg.wide, id).toMatch(/>(?:[\d.]+, )*6\.0\.0(?:, [\d.]+)*</);
    }
    // The trade-off scatter: an arrow from the old rule to the new one, both intervals as crosses.
    expect(c["chart-trajectory"]?.wide).toContain("marker-end");
    expect(c["chart-trajectory"]?.wide).toMatch(
      /told “falling” 0\.110 \[0\.09, 0\.13\] of 700; caught 0\.523 \[0\.49, 0\.55\] of 600/,
    );
    // A version an experiment did not run on shows a dash, never a zero: a version in the window
    // without an EXP-0008 record, from the board, or from a copy without one when every version
    // in the window has one.
    const has = (b: typeof board, v: string) =>
      b.records.some(
        (r: { experiment: string; algorithm_id: string }) =>
          r.experiment === "EXP-0008" && r.algorithm_id === v,
      );
    const window = arenaVersions(board, 7, PINNED);
    let depthBoard = board;
    if (window.every((v: string) => has(board, v))) {
      const drop = window[Math.floor(window.length / 2)] as string;
      depthBoard = structuredClone(board);
      depthBoard.records = depthBoard.records.filter(
        (r: { experiment: string; algorithm_id: string }) =>
          !(r.experiment === "EXP-0008" && r.algorithm_id === drop),
      );
    }
    const missing = window.filter((v: string) => !has(depthBoard, v));
    expect(missing.length).toBeGreaterThan(0);
    const depth = (
      charts(buildScorecard(depthBoard, null, { champion: PINNED, changelog, baseline })) as Record<
        string,
        { wide: string }
      >
    )["chart-depth"]?.wide;
    for (const v of window) {
      const title = `<title>${shortVersion(v)}: not run on this version</title>`;
      if (missing.includes(v)) expect(depth).toContain(title);
      else expect(depth).not.toContain(title);
    }
    // The rules mark the shipped decisions.
    expect(c["chart-recall"]?.wide).toContain("6.0.0 shipped EXP-0030");
  });
  it("draws a sparkline that reads its range, and says when there is too little", () => {
    expect(sparkline("x", [{ value: 0.1 }, null, { value: 0.2 }])).toContain(
      "2 of 3 versions measured",
    );
    expect(sparkline("x", [{ value: 0.1 }])).toContain("Fewer than two");
  });
  it("writes the SVGs and the data JSON", () => {
    const dir = mkdtempSync(join(tmpdir(), "sc-"));
    writeScorecard(dir, m);
    expect(readdirSync(join(dir, "scorecard"))).toContain("chart-trajectory.svg");
    const data = JSON.parse(readFileSync(join(dir, "scorecard.json"), "utf8"));
    expect(data.champion).toBe(PINNED);
    expect(data.rows.find((r: Row) => r.id === "d2").interval).toHaveLength(2);
    expect(scorecardData(m).fixture).toBe(false);
  });
});

describe("the trajectory sentence names the version that made the change", () => {
  it("keeps the trade-off sentence when the change has left the chart's window", () => {
    // The live page's champion is the newest version; the change that cut the false alarms
    // (6.0.0) stays explained however many versions follow it.
    const newest = arenaVersions(board).at(-1) as string;
    const page = unmark(
      scorecardPage(buildScorecard(board, null, { champion: newest, changelog, baseline })),
    );
    expect(page).toMatch(/The rule that shipped in 6\.0\.0, decided by .*EXP-0030/);
    expect(page).toContain("excludes 0: this is a real loss of detection");
  });
  it("credits the first version with the new rate, not the newest one", () => {
    const page = unmark(
      scorecardPage(
        buildScorecard(board, null, { champion: "algo-7.0.0+0339e880f3bd", changelog, baseline }),
      ),
    );
    // 6.0.0 cut the false alarms (EXP-0030); 7.0.0 only changed the weekly focus.
    expect(page).toMatch(/The rule that shipped in 6\.0\.0, decided by .*EXP-0030/);
    expect(page).not.toContain("The rule that shipped in 7.0.0");
  });
});

describe("the scorecard from the bench fixture", () => {
  const m = withFixture();
  const page = unmark(scorecardPage(m));
  it("fills the bench rows, labelled as a fixture and never as a measurement", () => {
    expect(row(m, "d3").tier).toBe("fixture");
    expect(row(m, "d3").status).toBe("unclear");
    expect(row(m, "d5").value).toBe(41);
    expect(row(m, "d7").status).toBe("unclear");
    expect(page).toContain("come from a test fixture. They are not measurements.");
    expect(page).toContain("Macro recall at 2".replace("Macro", "macro"));
    expect(page).toContain("chart-cost");
  });
  it("still keeps the real-player rows unmeasured", () => {
    expect(m.rows.filter((r) => r.tier === "unmeasured").map((r) => r.id)).toEqual([
      "north-star",
      "ns-2",
      "transfer",
    ]);
  });
  it("writes no NaN and no raw colour", () => {
    expect(page).not.toMatch(/NaN|undefined|Infinity/);
    expect(page).not.toMatch(RAW_COLOUR);
  });
});

describe("experiment figures", () => {
  it("names what a figure plots from the analysis's labels, a loop's values included", () => {
    const py = [
      "def fig(x):",
      '    for ax, side in zip(axes, ("falling", "rising"), strict=True):',
      '        ax.set_xlabel("rated games")',
      "        ax.set_title(f'constant strength told \"{side}\"')",
      '    axes[0].set_ylabel("share of players")',
      '    fig.savefig(fig_dir / "false-alarms.png", dpi=120)',
    ].join("\n");
    const labels = figureLabels(py, "false-alarms.png");
    expect(figureAlt("EXP-0030", "false-alarms.png", labels, "")).toBe(
      'EXP-0030 figure: Share of players against rated games, panels: constant strength told "falling"; constant strength told "rising".',
    );
  });
  it("falls back to the sentence that names the figure, without its path", () => {
    expect(
      cleanContext(
        "Figure: figures/contrasts.png (the exact contrasts, from results.json);",
        "contrasts.png",
      ),
    ).toBe("The exact contrasts, from results.json");
    expect(
      cleanContext(
        "Results: results.json (commit d9474b6e), the figure in figures/x.png;",
        "x.png",
      ),
    ).toBe("");
  });
  it("gives every real figure alt text", () => {
    const figs = loadExperiments(join(ROOT, "lab")).flatMap((e) => e.figures);
    expect(figs.length).toBeGreaterThanOrEqual(10);
    for (const f of figs) expect(f.alt.length, f.file).toBeGreaterThan(30);
  });
});

describe("experiment links", () => {
  it("links only experiments that have a page, so the link check stays green", async () => {
    const lib = await import("../scripts/kpi-charts.mjs");
    const root = join(dirname(fileURLToPath(import.meta.url)), "..", "..");
    const pages = readdirSync(join(root, "lab", "experiments")).filter((d) =>
      /^EXP-\d{4}$/.test(d),
    );
    lib.setExperimentPages(pages);
    const board = JSON.parse(readFileSync(join(root, "lab", "leaderboard.json"), "utf8"));
    const model = lib.buildScorecard(board, null, {
      champion: board.records.at(-1)?.algorithm_id ?? "",
      changelog: readFileSync(join(root, "algorithm", "CHANGELOG.md"), "utf8"),
      baseline: JSON.parse(readFileSync(join(root, "bench", "baseline.json"), "utf8")),
    });
    const out = mkdtempSync(join(tmpdir(), "sc-links-"));
    const html = lib.writeScorecard(out, model);
    const linked = [...html.matchAll(/\/docs\/experiments\/(exp-\d{4})\//g)].map((m) =>
      (m[1] ?? "").toUpperCase(),
    );
    expect(linked.length).toBeGreaterThan(0);
    for (const id of linked) expect(pages).toContain(id);
  });
});

describe("the motif guard's floor", () => {
  type MotifRow = Row & { floor: number | null; target: string; context: string };
  const motif = (b: unknown) =>
    buildScorecard(b, null, { champion, changelog, baseline }).rows.find(
      (r: Row) => r.id === "motif-precision",
    ) as MotifRow;
  it("reads the floor from the leaderboard spec, not from the weakest tag", () => {
    expect(specFloor(board, "EXP-0007", "precision_smotheredMate")).toBe(0.8);
    const r = motif(board);
    expect(r.floor).toBe(0.8);
    expect(r.target).toBe("Every trusted tag at or above 0.80");
    expect(unmark(r.context)).toContain(
      "floor 0.80; weakest trusted tag's lower bound 0.95 (smotheredMate",
    );
  });
  it("follows the spec when the spec's floor changes", () => {
    const b = structuredClone(board);
    for (const s of b.specs["EXP-0007"]) {
      if (s.role === "guard") s.better = "higher; a trusted tag stays at or above 0.97";
    }
    const r = motif(b);
    expect(r.floor).toBe(0.97);
    expect(r.target).toBe("Every trusted tag at or above 0.97");
    expect(unmark(r.context)).toContain("floor 0.97;");
    expect((r as unknown as { question: string }).question).toContain("at least 97% of the time");
    const page = unmark(scorecardPage(buildScorecard(b, null, { champion, changelog, baseline })));
    expect(page).toContain("A trusted tag must stay at or above 0.97 precision");
    expect(r.status).toBe(statusFor(r.interval, { kind: "min", value: 0.97 }));
  });
  it("judges nothing when the spec states no floor", () => {
    const b = structuredClone(board);
    for (const s of b.specs["EXP-0007"]) if (s.role === "guard") s.better = "higher";
    const r = motif(b);
    expect(r.floor).toBeNull();
    expect(r.status).toBe("unjudged");
  });
});

describe("the claims markers (ADR 0121)", () => {
  // The site's claims gate reads the page less every element marked
  // data-claims="generated:<source>": those numbers are checked in the data they come from, and
  // these tests pin the rendering to it.
  const m = live();
  const page = scorecardPage(m);
  const LB = 'data-claims="generated:lab/leaderboard.json"';
  it("marks the measured value, pinned to the leaderboard", () => {
    expect(page).toContain(
      `<p class="sc-value"><span class="sc-num" ${LB}>0.633</span><span class="sc-sub" ${LB}>[0.51, 0.74], 80%</span>`,
    );
    expect(page).not.toMatch(/<p class="sc-value"[^>]*data-claims/);
    expect(page).toContain(`<span ${LB}>19 of 30</span> simulated players, 80 games each`);
    expect(page).toContain(`<span ${LB}>700</span> constant-strength and <span ${LB}>600</span>`);
  });
  it("leaves a written-in threshold checked: only the numbers from the data are marked", () => {
    expect(page).toContain('<span class="sc-context">types clearly at or above 0.80</span>');
    expect(page).toContain(
      `<span class="sc-sub"><span ${LB}>3</span> no clear difference from 0.80, <span ${LB}>2</span> wholly below; <span ${LB}>3 of 5</span> at or above 0.80 by point estimate alone</span>`,
    );
    expect(page).toContain(
      `floor <span ${LB}>0.80</span>; weakest trusted tag's lower bound <span ${LB}>0.95</span> (smotheredMate, estimate <span ${LB}>1.000</span>, of <span ${LB}>9</span> trusted tags)`,
    );
  });
  it("marks the body of every table, never its hand-written header", () => {
    // The recall table has a row for exactly the versions in the window, oldest first.
    const window = arenaVersions(board, 7, PINNED).map(shortVersion);
    expect(page).toContain(
      `<tbody ${LB}><tr><th scope="row">${window[0]}</th><td>0.633 [0.51, 0.74]</td><td>19 of 30</td></tr>`,
    );
    const recall = page.match(/<tbody [^>]*><tr><th scope="row">[\s\S]*?<\/tbody>/)?.[0] ?? "";
    expect([...recall.matchAll(/<th scope="row">([^<]*)<\/th>/g)].map((x) => x[1])).toEqual(window);
    expect(page).toContain('<th scope="col">100-point fall caught</th>');
    expect(page).not.toMatch(/<(thead|table|details)[^>]*data-claims/);
  });
  it("marks a verdict after its hand-written label", () => {
    expect(page).toContain(
      `Detection of a 200-point fall: <span ${LB}>6.0.0 is lower than 5.0.0 (the paired change −0.130, 80% interval [−0.15, −0.11], which excludes 0)`,
    );
  });
  it("marks the smoke bench's numbers with bench/baseline.json", () => {
    const B = 'data-claims="generated:bench/baseline.json"';
    expect(page).toContain(
      `mean games to a detection is <span ${B}>${baseline.metrics.mean_games_to_detection}</span>`,
    );
    expect(page).toContain(
      `<p class="sc-value"><span class="sc-num" ${B}>${fmt(baseline.metrics.top2_agreement)}</span>`,
    );
  });
  it("names only files that exist, and leaves no leaderboard number in the checked text", () => {
    const sources = [...page.matchAll(/data-claims="generated:([^"]+)"/g)].map((x) => x[1]);
    expect(sources.length).toBeGreaterThan(20);
    for (const s of new Set(sources)) expect(existsSync(join(ROOT, s as string)), s).toBe(true);
    const { text, problems } = siteText(`<main>${page}</main>`, {
      exists: (p: string) => existsSync(join(ROOT, p)),
      isFile: (p: string) => existsSync(join(ROOT, p)) && statSync(join(ROOT, p)).isFile(),
    });
    expect(problems).toEqual([]);
    for (const n of ["0.633", "19 of 30", "0.835", "0.797", "0.887", "0.523", "9 of 15"])
      expect(text, n).not.toContain(n);
  });
  it("marks the bench history's rows with their file", () => {
    const fx = scorecardPage(withFixture());
    expect(fx).toContain('data-claims="generated:site/test/fixtures/bench-history.json"');
  });
});

describe("D3 from EXP-0013's clean players (the current champion)", () => {
  // The pinned tests above stand at algo-6.0.0, before EXP-0013; D3 is measured from the champion's
  // own record, so this reads the current manifest's champion and pins the row to that record.
  const m = buildScorecard(board, null, { champion, changelog, baseline });
  const rec = board.records
    .filter(
      (r: { experiment: string; algorithm_id: string }) =>
        r.experiment === "EXP-0013" && r.algorithm_id === champion,
    )
    .at(-1);
  const LB = 'data-claims="generated:lab/leaderboard.json"';
  it("reads the 30-game share and its 80% interval from the record, and shows 60 games", () => {
    expect(rec).toBeTruthy();
    const [k, n] = rec.measures["30"];
    const [k60, n60] = rec.measures["60"];
    const d3 = row(m, "d3");
    expect(d3.tier).toBe("synthetic");
    expect(d3.value).toBeCloseTo(k / n, 9);
    expect(d3.interval).toEqual(wilson(k, n));
    expect(d3.status).toBe(
      statusFor(wilson(k, n) as [number, number] | null, { kind: "max", value: 0.05 }),
    );
    const page = scorecardPage(m);
    expect(page).toContain(`<span class="sc-num" ${LB}>${fmt(k / n)}</span>`);
    expect(page).toContain(`<span ${LB}>${k} of ${n}</span> simulated clean players at 30 games`);
    expect(page).toContain(
      `at 60 games <span ${LB}>${fmt(k60 / n60)} ${fmtInterval(wilson(k60, n60))}</span>`,
    );
    expect(m.rows.filter((r: Row) => r.tier === "unmeasured").map((r: Row) => r.id)).not.toContain(
      "d3",
    );
  });
});
