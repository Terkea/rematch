import { describe, expect, it } from "vitest";
import { pctText } from "../../src/components/focus/focus-text";
import { chooseTarget } from "../../src/server/focus/goal";

// Seeded property test (ADR 0121, G14): a target the player is shown must be a real step down.
// No property-test library: inputs come from mulberry32, as in profile-core's seeded tests.
function mulberry32(seed: number) {
  let a = seed >>> 0;
  return () => {
    a = (a + 0x6d2b79f5) >>> 0;
    let t = a;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

/** What the card shows, as a number: "0.3%" is 0.3. */
const shown = (rate: number) => Number.parseFloat(pctText(rate));

/** The baselines that matter: low rates (per-move keys, MATH.md Findings 2) and the full range. */
function baselines(n: number, seed: number): number[] {
  const r = mulberry32(seed);
  const out: number[] = [];
  for (let i = 0; i < n; i++) out.push(i % 2 === 0 ? r() * 0.01 : r());
  // The edges MATH.md names: 0.000667, 0.001, 0.002, 0.0029 (with a peer of 0.0026), 0.005.
  out.push(0.0005, 0.000667, 0.0008, 0.001, 0.0015, 0.002, 0.0029, 0.005, 1);
  return out;
}

function expectStep(baseline: number, peer: number | null) {
  const t = chooseTarget({ baseline, peer });
  if (t === null) return;
  const context = `baseline ${baseline}, peer ${peer}: target ${t.rate} (${t.basis})`;
  expect(t.rate, context).toBeGreaterThan(0);
  expect(t.rate, context).toBeLessThan(baseline);
  expect(shown(t.rate), context).toBeLessThan(shown(baseline));
}

describe("chooseTarget: a shown target is always a step down", () => {
  it("with no peer, over 100,000 seeded baselines", () => {
    for (const b of baselines(100_000, 1)) expectStep(b, null);
  });

  it("with a peer median anywhere below the baseline, over 100,000 seeded pairs", () => {
    const r = mulberry32(2);
    for (const b of baselines(100_000, 3)) expectStep(b, b * r());
    // MATH.md A13(b): a peer just under 0.9b that rounds up to the baseline.
    expectStep(0.0029, 0.0026);
  });

  it("still sets a target where a real step fits", () => {
    expect(chooseTarget({ baseline: 0.2, peer: null })).toEqual({ rate: 0.15, basis: "relative" });
    expect(chooseTarget({ baseline: 0.2, peer: 0.17 })).toEqual({ rate: 0.17, basis: "peer" });
  });
});
