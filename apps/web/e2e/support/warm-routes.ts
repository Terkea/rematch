import { readdirSync } from "node:fs";
import { join } from "node:path";

/** Fills every dynamic segment; the page or handler only has to compile, not succeed. */
const PLACEHOLDER = "warmup";

const ENTRY = /^(page|route)\.(tsx|ts|jsx|js)$/;

/**
 * Every URL the App Router serves under `appDir`: one per page or route handler, route groups
 * `(x)` and parallel-route slots `@x` dropped, private folders `_x` skipped, dynamic segments
 * (`[x]`, `[...x]`, `[[...x]]`) filled with a placeholder. Sorted.
 */
export function appRoutes(appDir: string): string[] {
  const routes = new Set<string>();
  const walk = (dir: string, segments: string[]): void => {
    for (const entry of readdirSync(dir, { withFileTypes: true })) {
      if (entry.isFile() && ENTRY.test(entry.name)) {
        routes.add(`/${segments.join("/")}`);
      } else if (entry.isDirectory() && !entry.name.startsWith("_")) {
        const name = entry.name;
        const next =
          (name.startsWith("(") && name.endsWith(")")) || name.startsWith("@")
            ? segments
            : [...segments, name.startsWith("[") ? PLACEHOLDER : name];
        walk(join(dir, name), next);
      }
    }
  };
  walk(appDir, []);
  return [...routes].sort();
}

/**
 * The routes the dev-server e2e reaches, which globalSetup compiles before any spec runs: the
 * pages and handlers the @fakes specs (accounts, cookies) visit, as the e2e-fakes job's server log
 * lists them, dynamic segments filled (`/api/auth/warmup` stands for better-auth's catch-all). Not every route: kept compiled, all 56 (or the 40 outside
 * the design lab) took one `next dev` past 8 GiB on a shared Docker host, where the OOM killer
 * stopped it; and Next restarts a dev server whose heap passes 80% of its limit. A spec that
 * reaches a route missing here still works: that route compiles on its first visit, and only that
 * visit can meet the race.
 */
export const E2E_ROUTES = [
  "/api/health",
  // A returning user's magic link lands on "/", which redirects into the app.
  "/",
  "/sign-in",
  "/api/auth/warmup",
  "/sign-in/check-email",
  "/welcome/age",
  "/api/age",
  "/blocked",
  "/app",
  "/app/accounts",
  "/api/sync",
  "/api/events",
  "/api/accounts",
  "/api/accounts/chesscom",
  "/api/accounts/chesscom/warmup/verify",
  "/api/accounts/warmup",
] as const;

type Fetcher = (url: string, init?: RequestInit) => Promise<Response>;

/**
 * Makes `next dev` compile each route before the specs run, strictly one request at a time.
 *
 * `next dev` compiles a route on its first request and rewrites shared manifests
 * (build-manifest.json, server/server-reference-manifest.json, ...) on every compile, without an
 * atomic rename. A render loads those manifests without a retry (RouteModule.loadManifests), so a
 * render that overlaps another route's compile can read a truncated file and fail with
 * "SyntaxError: Unexpected end of JSON input" (e2e-fakes, PR #193). Compiling the routes up front,
 * serially, leaves no compile to overlap a spec's render. Redirects are not followed: a page that
 * redirects has compiled by then, and following would start a second compile.
 */
export async function warmRoutes(
  base: string,
  routes: readonly string[],
  fetcher: Fetcher = fetch,
): Promise<void> {
  for (const route of routes) {
    const res = await fetcher(`${base}${route}`, { redirect: "manual" });
    // The compile is done once the response starts; drop the body (/api/events never ends).
    await res.body?.cancel().catch(() => undefined);
  }
}
