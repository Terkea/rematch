import { readdirSync, readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { describe, expect, it } from "vitest";
import { appRouteTable, coldRoutes, E2E_ROUTES, routeOf } from "../e2e/support/warm-routes";

// ADR 0122 follow-up: globalSetup warms E2E_ROUTES, so a @fakes spec that reaches a route not in
// that list compiles it mid-run and can meet the manifest race again. The route guard (a
// Playwright fixture) fails such a spec on the dev server; these tests pin its mapping, and a
// static scan covers the requests the browser never makes (APIRequestContext calls).

const WEB = join(dirname(fileURLToPath(import.meta.url)), "..");
const TABLE = appRouteTable(join(WEB, "src/app"));
const E2E = join(WEB, "e2e");

describe("routeOf", () => {
  it("maps request paths to their route, dynamic segments normalised", () => {
    expect(routeOf("/", TABLE)).toBe("/");
    expect(routeOf("/welcome/age", TABLE)).toBe("/welcome/age");
    expect(routeOf("/app/accounts/", TABLE)).toBe("/app/accounts");
    expect(routeOf("/api/accounts/3f1c2a4e-0000-4000-8000-000000000000", TABLE)).toBe(
      "/api/accounts/warmup",
    );
    expect(routeOf("/api/accounts/chesscom/abc/verify", TABLE)).toBe(
      "/api/accounts/chesscom/warmup/verify",
    );
    expect(routeOf("/api/accounts/chesscom", TABLE)).toBe("/api/accounts/chesscom");
    expect(routeOf("/api/auth/magic-link/verify", TABLE)).toBe("/api/auth/warmup");
    expect(routeOf("/app/games/123", TABLE)).toBe("/app/games/warmup");
  });

  it("maps the app's metadata files, which compile like routes", () => {
    expect(routeOf("/favicon.ico", TABLE)).toBe("/favicon.ico");
    expect(routeOf("/icon.svg", TABLE)).toBe("/icon");
    expect(routeOf("/manifest.webmanifest", TABLE)).toBe("/manifest.webmanifest");
  });

  it("maps nothing for a public file or a path no route serves", () => {
    expect(routeOf("/brand/logo.svg", TABLE)).toBeUndefined();
    expect(routeOf("/no/such/page", TABLE)).toBeUndefined();
  });
});

describe("coldRoutes", () => {
  it("names each route a request reached that globalSetup did not warm, once", () => {
    const requests = [
      "GET /sign-in",
      "GET /app/accounts",
      "GET /app/games/123",
      "GET /app/games/456",
      "POST /api/accounts/abc",
      "GET /_next/static/chunks/main.js",
      "GET /brand/logo.svg",
    ];
    expect(
      coldRoutes(requests, TABLE, ["/sign-in", "/app/accounts", "/api/accounts/warmup"]),
    ).toEqual(["/app/games/warmup (GET /app/games/123)"]);
  });

  it("finds none for the routes E2E_ROUTES lists", () => {
    expect(
      coldRoutes(
        E2E_ROUTES.map((r) => `GET ${r}`),
        TABLE,
        E2E_ROUTES,
      ),
    ).toEqual([]);
  });
});

/** The app paths a file names literally: goto, gotoSettled, request calls and URL regexes. */
function literalPaths(source: string): string[] {
  const paths: string[] = [];
  const calls =
    /(?:goto|gotoSettled\(\s*\w+\s*,|request\.(?:get|post|put|patch|delete|fetch))\(?\s*["'`](\/[^"'`?$]*)/g;
  for (const match of source.matchAll(calls)) if (match[1]) paths.push(match[1]);
  // toHaveURL(/\/welcome\/age$/) and waitForURL(/\/app/): the regex's literal path.
  const regexes = /(?:toHaveURL|waitForURL)\(\s*\/((?:\\\/[\w-]+)+)\$?\//g;
  for (const match of source.matchAll(regexes))
    if (match[1]) paths.push(match[1].replaceAll("\\/", "/"));
  return paths;
}

describe("the @fakes specs' literal paths", () => {
  const specs = readdirSync(E2E)
    .filter((f) => f.endsWith(".spec.ts"))
    .filter((f) => readFileSync(join(E2E, f), "utf8").includes('"@fakes"'));

  it("are found (accounts and cookies at least)", () => {
    expect(specs).toEqual(expect.arrayContaining(["accounts.spec.ts", "cookies.spec.ts"]));
  });

  it("each run under the route guard", () => {
    for (const spec of specs) {
      expect(readFileSync(join(E2E, spec), "utf8"), spec).toMatch(
        /import \{[^}]*\btest\b[^}]*\} from "\.\/support\/route-guard"/,
      );
    }
  });

  it("all reach warmed routes", () => {
    const files = [...specs.map((f) => join(E2E, f)), join(E2E, "support/mail.ts")];
    const requests = files.flatMap((file) =>
      literalPaths(readFileSync(file, "utf8")).map((path) => `GET ${path}`),
    );
    expect(requests.length).toBeGreaterThan(5);
    expect(coldRoutes(requests, TABLE, E2E_ROUTES)).toEqual([]);
  });
});
