import { readdirSync } from "node:fs";
import { join } from "node:path";

/** Fills every dynamic segment; the page or handler only has to compile, not succeed. */
const PLACEHOLDER = "warmup";

const ENTRY = /^(page|route)\.(tsx|ts|jsx|js)$/;

/** App-directory metadata files and the URL each is served at; each compiles like a route. */
const METADATA: [RegExp, (base: string, ext: string) => string][] = [
  [/^(favicon)\.(ico)$/, (base, ext) => `${base}.${ext}`],
  [
    /^(icon|apple-icon|opengraph-image|twitter-image)\.(ico|jpe?g|png|gif|svg|tsx?|jsx?)$/,
    (base) => base,
  ],
  [/^(manifest)\.(ts|js|json|webmanifest)$/, () => "manifest.webmanifest"],
  [/^(robots)\.(ts|js|txt)$/, () => "robots.txt"],
  [/^(sitemap)\.(ts|js|xml)$/, () => "sitemap.xml"],
];

/** One URL the app answers: its warm-up URL, and a pattern for the paths it serves. */
export type AppRoute = {
  /** The URL with dynamic segments filled with the placeholder, as in `E2E_ROUTES`. */
  url: string;
  /** Matches every path the route serves. */
  pattern: RegExp;
  /** How many dynamic segments it has; a static route wins over a dynamic one. */
  dynamic: number;
  kind: "page" | "metadata";
};

const escapeRegExp = (text: string) => text.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");

function route(segments: string[], kind: AppRoute["kind"], prefixOnly = false): AppRoute {
  let source = "";
  let dynamic = 0;
  const url: string[] = [];
  for (const segment of segments) {
    if (segment.startsWith("[[...")) {
      source += "(?:/.+)?";
      dynamic += 1;
      url.push(PLACEHOLDER);
    } else if (segment.startsWith("[...")) {
      source += "/.+";
      dynamic += 1;
      url.push(PLACEHOLDER);
    } else if (segment.startsWith("[")) {
      source += "/[^/]+";
      dynamic += 1;
      url.push(PLACEHOLDER);
    } else {
      source += `/${escapeRegExp(segment)}`;
      url.push(segment);
    }
  }
  // An icon served with a hash or a size suffix (`/icon-abc123.svg`) is still the icon route.
  const tail = prefixOnly ? "(?:[-.][^/]*)?" : "";
  return {
    url: `/${url.join("/")}`,
    pattern: new RegExp(`^${source || "/"}${source ? tail : ""}/?$`),
    dynamic,
    kind,
  };
}

/**
 * Every route the App Router serves under `appDir`: pages and route handlers, and the metadata
 * files (`favicon.ico`, `icon.*`, `manifest.ts`, ...). Route groups `(x)` and parallel-route slots
 * `@x` are dropped and private folders `_x` skipped.
 */
export function appRouteTable(appDir: string): AppRoute[] {
  const routes = new Map<string, AppRoute>();
  const walk = (dir: string, segments: string[]): void => {
    for (const entry of readdirSync(dir, { withFileTypes: true })) {
      const name = entry.name;
      if (entry.isFile()) {
        if (ENTRY.test(name)) {
          const r = route(segments, "page");
          routes.set(r.url, r);
        }
        for (const [file, served] of METADATA) {
          const match = file.exec(name);
          if (match?.[1] && match[2]) {
            const r = route([...segments, served(match[1], match[2])], "metadata", true);
            routes.set(r.url, r);
          }
        }
      } else if (entry.isDirectory() && !name.startsWith("_")) {
        const grouped = (name.startsWith("(") && name.endsWith(")")) || name.startsWith("@");
        walk(join(dir, name), grouped ? segments : [...segments, name]);
      }
    }
  };
  walk(appDir, []);
  return [...routes.values()].sort((a, b) => a.dynamic - b.dynamic || a.url.localeCompare(b.url));
}

/**
 * Every URL the App Router serves under `appDir` as a page or route handler, dynamic segments
 * (`[x]`, `[...x]`, `[[...x]]`) filled with a placeholder. Sorted.
 */
export function appRoutes(appDir: string): string[] {
  return appRouteTable(appDir)
    .filter((r) => r.kind === "page")
    .map((r) => r.url)
    .sort();
}

/** The route that serves `pathname` (its warm-up URL), or undefined for a static file or a 404. */
export function routeOf(pathname: string, table: readonly AppRoute[]): string | undefined {
  return table.find((r) => r.pattern.test(pathname))?.url;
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

/**
 * The routes `requests` ("METHOD /path") reached that `warmed` does not hold, each once, with the
 * first request that reached it: "/app/games/warmup (GET /app/games/123)". Paths no route serves
 * (`/_next/` assets, public files, 404s) are not routes, so they are skipped.
 */
export function coldRoutes(
  requests: readonly string[],
  table: readonly AppRoute[],
  warmed: readonly string[],
): string[] {
  const cold = new Map<string, string>();
  for (const request of requests) {
    const path = request.slice(request.indexOf(" ") + 1);
    if (path.startsWith("/_next/")) continue;
    const route = routeOf(path, table);
    if (route && !warmed.includes(route) && !cold.has(route)) {
      cold.set(route, `${route} (${request})`);
    }
  }
  return [...cold.values()];
}
