import { fileURLToPath } from "node:url";
import type { NextConfig } from "next";

// ADR 0026: workspace packages resolve source through the `development` export condition. Next 16
// exposes no custom export condition, and Turbopack cannot map the `./x.js` imports in @ci/db and
// @ci/chess-core to their `.ts` files (no extensionAlias). So both `next dev` and `next build` run on
// webpack (ADR-WEB-2). In development only, the two packages' entry points are aliased to source;
// production builds resolve them through the normal export map (dist, built first by turbo's ^build).
const dev = process.env.NODE_ENV !== "production";
const source = (path: string) => fileURLToPath(new URL(path, import.meta.url));

/**
 * Tool output in the checkout that the dev watcher must not follow: a browser tool's files (M7:
 * Fast Refresh churn), and the e2e suite's storage states, results and report. Tailwind watches
 * the whole app directory, so a spec saving `e2e/.auth/*.json` rebuilt the CSS and recompiled the
 * root layout mid-run, rewriting the manifests a render was reading (ADR 0122).
 */
const UNWATCHED = [
  "**/.playwright-mcp/**",
  "**/e2e/.auth/**",
  "**/test-results/**",
  "**/playwright-report/**",
];
const UNWATCHED_RE = String.raw`[\\/](\.playwright-mcp|e2e[\\/]\.auth|test-results|playwright-report)([\\/]|$)`;

/** webpack's `watchOptions.ignored` plus `UNWATCHED`, whichever form Next gave it. */
function ignoring(ignored: unknown): string[] | RegExp {
  if (ignored instanceof RegExp) {
    return new RegExp(`${ignored.source}|${UNWATCHED_RE}`, ignored.flags);
  }
  const list = Array.isArray(ignored) ? ignored : typeof ignored === "string" ? [ignored] : [];
  return [...list.filter((g): g is string => typeof g === "string" && g.length > 0), ...UNWATCHED];
}

/**
 * The e2e stack (docker-compose.e2e.yml) runs `next dev`, whose compiles rewrite shared manifests
 * in place while other requests read them, so a render overlapping a compile can fail with
 * "Unexpected end of JSON input" (e2e-fakes, PR #193). e2e's globalSetup compiles the routes the
 * specs reach first, one at a time; this keeps them compiled for the whole run instead of disposing
 * a route after 60 s idle (Next's default) and recompiling it in the middle of a spec (ADR 0122).
 */
const keepCompiled = dev && process.env.E2E_KEEP_ROUTES_COMPILED === "1";

const nextConfig: NextConfig = {
  output: "standalone",
  ...(keepCompiled
    ? { onDemandEntries: { maxInactiveAge: 24 * 60 * 60 * 1000, pagesBufferLength: 1000 } }
    : {}),
  // Keeps the dev indicator out of styleguide screenshots.
  devIndicators: false,
  // `next dev` would otherwise write an AGENTS.md when it detects a coding agent (T7 ruling, T24);
  // the project skills and CLAUDE.md are the agent rules here.
  agentRules: false,
  // The Compose `qa` service loads the dev server as http://web:3100; Next 16 blocks dev assets
  // (and so hydration) for origins not listed here.
  allowedDevOrigins: ["web"],
  outputFileTracingRoot: source("../.."),
  transpilePackages: ["@ci/ui", "@ci/db", "@ci/chess-core"],
  webpack(config) {
    config.watchOptions = {
      ...config.watchOptions,
      ignored: ignoring(config.watchOptions?.ignored),
    };
    config.resolve.extensionAlias = {
      ...config.resolve.extensionAlias,
      ".js": [".ts", ".tsx", ".js"],
    };
    if (dev) {
      config.resolve.alias = {
        ...config.resolve.alias,
        // Exact matches (`$`): a bare "@ci/db" alias would also rewrite "@ci/db/generated" to
        // ".../index.ts/generated", which breaks /api/events in development (T27).
        "@ci/db$": source("../../packages/db/src/index.ts"),
        "@ci/db/generated$": source("../../packages/db/src/generated/schema.ts"),
        "@ci/db/generated/relations$": source("../../packages/db/src/generated/relations.ts"),
        "@ci/chess-core$": source("../../packages/chess-core/src/index.ts"),
      };
    }
    return config;
  },
};

export default nextConfig;
