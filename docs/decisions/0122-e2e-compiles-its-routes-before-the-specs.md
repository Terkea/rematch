# 0122. The dev-server e2e compiles its routes before the specs, and keeps them

Date: 2026-12-01. Status: accepted (lane `devrace`, branch `fix/e2e-dev-compile-race`). Builds on ADRs 0067 and 0121.

## Context

On 1 Dec 2026 the required `e2e-fakes` job failed on PR #193, which changed only repository settings, an ADR and a settings test. `accounts.spec.ts` ("a player connects Lichess, then signs in with it") reached `/welcome/age`, and the server answered 500 after 33.5 s with `SyntaxError: Unexpected end of JSON input ... at JSON.parse { page: '/welcome/age' }`. The stack had no app frames.

The error is `next dev`'s, not the app's. Next 16.4.6 on webpack compiles a route on its first request and, on every compile, rewrites shared manifests in `.next` (`build-manifest.json`, `server/server-reference-manifest.json`, `server/next-font-manifest.json` and others) in place, not by an atomic rename. A dev render reads about ten of them with `readFileSync` and `JSON.parse`, uncached and without a retry (`RouteModule.loadManifests`); `JSON.parse("")` on a file caught between the truncate and the write is exactly "Unexpected end of JSON input". Next's own `load-components.js` retries the build manifest three times in dev "to handle a race condition that can occur while app and pages are compiling at the same time"; the newer path has no such retry.

The specs compile routes as they go, and the dev server also disposes any route idle for 60 s (`onDemandEntries.maxInactiveAge`), so a route the suite used earlier is recompiled later. The failed run's server log shows it: `/sign-in/check-email`, `/api/accounts/chesscom` and `/api/accounts/[linkId]` each compiled twice, and `/welcome/age`, which had rendered in the previous test, took 33.4 s of Next time the second time while other requests and compiles were in flight. The app code in that render (the age page, its layouts, `proxy.ts`) parses no JSON.

Reproduced on a cold `.next` in compose: a loop in the web container read nine of the dev manifests (six of them ones `loadManifests` reads) while globalSetup compiled 40 routes one at a time. `JSON.parse` rejected 2,991 of those reads, every one a zero-length file, in all nine manifests; 1,380 were `server/next-font-manifest.json`, which every render reads.

## Decision

1. **globalSetup compiles the routes the specs reach first, one at a time** (`apps/web/e2e/support/warm-routes.ts`, `E2E_ROUTES`), on the dev server only (not under `E2E_PRODUCTION=1`). The list is the pages and handlers the `@fakes` specs visit, as the e2e-fakes server log lists them, with dynamic segments filled with `warmup`; a unit test checks every entry against `src/app`. Each request waits for its response before the next starts and does not follow redirects; a page has compiled before it redirects.
2. **The e2e dev server keeps what it compiled.** `docker-compose.e2e.yml` sets `E2E_KEEP_ROUTES_COMPILED=1`, and only then `next.config.ts` sets `onDemandEntries` to keep routes for 24 hours and up to 1,000 of them. Everyday `next dev` keeps Next's defaults.
3. **The dev watcher ignores the suite's own output** (`e2e/.auth/`, `test-results/`, `playwright-report/`, in `next.config.ts` beside the M7 rule for `.playwright-mcp/`). With 1 and 2 alone, the reader above still caught truncated manifests mid-run: `accounts.spec.ts` saves its storage state to `e2e/.auth/adult.json`, Tailwind rebuilt `globals.css` on that write, and webpack sent a hot update of the root layout, rewriting `build-manifest.json` while the specs rendered.

With all three, no compile runs while a spec renders, so no render can read a half-written manifest.

## Options considered

1. **Re-run or retry the test, or raise its timeouts** (rejected). It hides the race, and ADR 0121 forbids re-running a red job.
2. **Warm every route in `src/app`** (rejected). Kept compiled, all 56 routes (and the 40 outside the design lab) took the dev server past 8 GiB on a shared Docker host, where the OOM killer stopped it; capping the heap at 4 GiB instead made Next restart the dev server mid-warmup, as it does when the heap passes 80% of its limit.
3. **Warm the routes only** (rejected alone). Next disposes them after 60 s idle and the next visit recompiles, as three routes did in the failed run.
4. **Patch Next to retry or write atomically** (rejected). A patched dependency must be carried through every upgrade; the fix belongs upstream.
5. **Run the `@fakes` specs on a production build** (not now). It removes on-demand compiles entirely, as the main e2e job already does (ADR 0067), but the `@fakes` specs run only on the dev server today, and moving them is a larger change.

## Consequences

- `e2e-fakes` (and any e2e run on the dev server) compiles 16 routes before the first spec; the specs then run without compile pauses on those routes. Checked twice on a cold `.next` in compose: the warmup took 97 s and 84 s, the three `@fakes` specs passed, and the manifest reader caught no truncated read after the first spec's first request.
- A `@fakes` spec that reaches a route not in `E2E_ROUTES` fails on the dev server, naming the route: the specs take `test` from `e2e/support/route-guard.ts`, a fixture that records every request the browser sends the app (redirect hops, RSC and API calls, in every context) and maps each path to its route. A unit test also scans the specs' literal `goto`, `gotoSettled`, `request` and `toHaveURL`/`waitForURL` paths, which covers API calls no browser makes.
- The e2e dev server keeps every route it compiles in memory for the run.
