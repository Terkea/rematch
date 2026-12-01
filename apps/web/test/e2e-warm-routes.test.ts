import { mkdirSync, mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { afterEach, describe, expect, it, vi } from "vitest";
import { appRoutes, E2E_ROUTES, warmRoutes } from "../e2e/support/warm-routes";

// e2e-fakes on PR #193 (2026-12-01): `next dev` compiled routes on demand while the specs ran,
// and a render read a manifest that a parallel compile had just truncated ("Unexpected end of
// JSON input", /welcome/age 500). globalSetup now compiles the routes the specs reach first, one
// at a time.

const APP_DIR = join(dirname(fileURLToPath(import.meta.url)), "../src/app");

describe("appRoutes", () => {
  let dir: string | undefined;
  afterEach(() => {
    if (dir) rmSync(dir, { recursive: true, force: true });
    dir = undefined;
  });

  function tree(files: string[]): string {
    dir = mkdtempSync(join(tmpdir(), "warm-routes-"));
    for (const file of files) {
      mkdirSync(dirname(join(dir, file)), { recursive: true });
      writeFileSync(join(dir, file), "");
    }
    return dir;
  }

  it("maps pages and route handlers to URLs, dropping groups and filling dynamic segments", () => {
    const root = tree([
      "page.tsx",
      "layout.tsx",
      "(auth)/welcome/age/page.tsx",
      "(app)/app/games/[gameId]/page.tsx",
      "api/auth/[...all]/route.ts",
      "api/health/route.ts",
      "docs/[[...slug]]/page.tsx",
      "_private/page.tsx",
      "@modal/photo/page.tsx",
      "components/chart.tsx",
    ]);
    expect(appRoutes(root)).toEqual([
      "/",
      "/api/auth/warmup",
      "/api/health",
      "/app/games/warmup",
      "/docs/warmup",
      "/photo",
      "/welcome/age",
    ]);
  });
});

describe("E2E_ROUTES", () => {
  it("names only routes the app serves, so a rename cannot leave a route cold", () => {
    const routes = appRoutes(APP_DIR);
    for (const route of E2E_ROUTES) expect(routes).toContain(route);
  });
});

describe("warmRoutes", () => {
  it("requests one route at a time, in order, and ignores the status", async () => {
    let inFlight = 0;
    let most = 0;
    const seen: string[] = [];
    const fetcher = vi.fn(async (url: string) => {
      inFlight += 1;
      most = Math.max(most, inFlight);
      seen.push(url);
      await new Promise((resolve) => setTimeout(resolve, 5));
      inFlight -= 1;
      return new Response(null, { status: url.endsWith("/b") ? 500 : 307 });
    });
    await warmRoutes("http://web:3100", ["/a", "/b", "/c"], fetcher);
    expect(seen).toEqual(["http://web:3100/a", "http://web:3100/b", "http://web:3100/c"]);
    expect(most).toBe(1);
  });

  it("does not follow redirects, so a redirect cannot compile a second route in parallel", async () => {
    const fetcher = vi.fn(async (_url: string, _init?: RequestInit) => new Response(null));
    await warmRoutes("http://web:3100", ["/app"], fetcher);
    expect(fetcher.mock.calls[0]?.[1]).toMatchObject({ redirect: "manual" });
  });
});
