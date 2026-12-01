import { afterEach, describe, expect, it, vi } from "vitest";

// e2e-fakes on PR #193: `next dev` disposes a route 60 s after its last use and recompiles it on
// the next visit, and a render that overlaps a compile can read a half-written manifest. The e2e
// stack keeps every route it has compiled, so the routes globalSetup warmed stay compiled.

async function config() {
  vi.resetModules();
  return (await import("../next.config")).default;
}

afterEach(() => {
  vi.unstubAllEnvs();
});

describe("onDemandEntries", () => {
  it("keeps compiled routes for the whole run under E2E_KEEP_ROUTES_COMPILED=1", async () => {
    vi.stubEnv("E2E_KEEP_ROUTES_COMPILED", "1");
    const entries = (await config()).onDemandEntries;
    expect(entries?.maxInactiveAge).toBeGreaterThanOrEqual(24 * 60 * 60 * 1000);
    expect(entries?.pagesBufferLength).toBeGreaterThanOrEqual(1000);
  });

  it("leaves Next's defaults for everyday `next dev`", async () => {
    vi.stubEnv("E2E_KEEP_ROUTES_COMPILED", "");
    expect((await config()).onDemandEntries).toBeUndefined();
  });
});
