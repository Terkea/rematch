import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { type BrowserContext, test as base, type Request } from "@playwright/test";
import { appRouteTable, coldRoutes, E2E_ROUTES } from "./warm-routes";

export { expect } from "@playwright/test";

const TABLE = appRouteTable(join(dirname(fileURLToPath(import.meta.url)), "../../src/app"));

/**
 * The @fakes specs' `test`: on the dev server it records every request the browser sends the app
 * (document navigations and each redirect hop, RSC fetches, API calls, server actions) in every
 * context the test opens, and fails the test naming each route globalSetup did not warm
 * (`E2E_ROUTES`). Such a route compiles mid-run, where a render can read a half-written manifest
 * (ADR 0122). A production run (E2E_PRODUCTION=1) compiles nothing, so the guard is off there.
 */
export const test = base.extend<{ warmRouteGuard: undefined }>({
  warmRouteGuard: [
    async ({ browser, context, baseURL }, use) => {
      if (process.env.E2E_PRODUCTION === "1") {
        await use(undefined);
        return;
      }
      const app = new URL(baseURL ?? "http://localhost:3100");
      const isApp = (url: URL) =>
        url.port === app.port &&
        (url.hostname === app.hostname || ["localhost", "127.0.0.1"].includes(url.hostname));
      const requests: string[] = [];
      const record = (request: Request) => {
        const url = new URL(request.url());
        if (isApp(url)) requests.push(`${request.method()} ${url.pathname}`);
      };
      const watch = (ctx: BrowserContext) => ctx.on("request", record);
      watch(context);
      // A spec may open its own context (accounts.spec.ts signs in a second browser).
      const newContext = browser.newContext.bind(browser);
      browser.newContext = async (...args) => {
        const ctx = await newContext(...args);
        watch(ctx);
        return ctx;
      };
      try {
        await use(undefined);
      } finally {
        browser.newContext = newContext;
      }
      const cold = coldRoutes(requests, TABLE, E2E_ROUTES);
      if (cold.length > 0) {
        throw new Error(
          `The spec reached routes globalSetup does not warm; add them to E2E_ROUTES ` +
            `(e2e/support/warm-routes.ts), or they compile mid-run (ADR 0122):\n  ${cold.join("\n  ")}`,
        );
      }
    },
    { auto: true },
  ],
});
