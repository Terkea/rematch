import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { describe, expect, it } from "vitest";
import nextConfig from "../next.config";

// M7: a browser-automation tool wrote `.playwright-mcp/` into the repo, which git offered to
// commit and the dev server watched, so every file it wrote set off Fast Refresh.

const ROOT = join(dirname(fileURLToPath(import.meta.url)), "../../..");

describe("tool output stays out of git and the dev watcher (M7)", () => {
  it("git ignores .playwright-mcp/", () => {
    const lines = readFileSync(join(ROOT, ".gitignore"), "utf8").split(/\r?\n/);
    expect(lines).toContain(".playwright-mcp/");
  });

  it("webpack's watcher ignores it, keeping node_modules and .git ignored", () => {
    const webpack = nextConfig.webpack;
    if (!webpack) throw new Error("no webpack hook");
    const out = webpack(
      { resolve: {}, watchOptions: { ignored: ["**/node_modules/**", "**/.git/**"] } },
      {} as never,
    ) as { watchOptions: { ignored: string[] } };
    expect(out.watchOptions.ignored).toEqual(
      expect.arrayContaining(["**/node_modules/**", "**/.git/**", "**/.playwright-mcp/**"]),
    );
  });

  it("extends a RegExp watcher rule the same way", () => {
    const webpack = nextConfig.webpack;
    if (!webpack) throw new Error("no webpack hook");
    const out = webpack(
      { resolve: {}, watchOptions: { ignored: /[\\/]node_modules[\\/]/ } },
      {} as never,
    ) as { watchOptions: { ignored: RegExp } };
    const rule = out.watchOptions.ignored;
    expect(rule.test("/app/node_modules/x.js")).toBe(true);
    expect(rule.test("/app/.playwright-mcp/page.png")).toBe(true);
    expect(rule.test("E:\\code\\.playwright-mcp\\page.png")).toBe(true);
    expect(rule.test("/app/src/playwright-mcp.ts")).toBe(false);
  });
});

// e2e-fakes (ADR 0122): a spec saving its storage state to e2e/.auth/ made Tailwind's CSS rebuild
// (it watches the whole app directory), so the dev server recompiled the root layout mid-run and
// rewrote the manifests a render was reading. The suite's own output is not a source.
describe("the e2e suite's output stays out of the dev watcher (ADR 0122)", () => {
  const E2E_OUTPUT = [
    "/app/apps/web/e2e/.auth/adult.json",
    "/app/apps/web/test-results/.last-run.json",
    "/app/apps/web/playwright-report/index.html",
  ];

  it("webpack's watcher ignores the storage states, results and report", () => {
    const webpack = nextConfig.webpack;
    if (!webpack) throw new Error("no webpack hook");
    const out = webpack(
      { resolve: {}, watchOptions: { ignored: ["**/node_modules/**"] } },
      {} as never,
    ) as { watchOptions: { ignored: string[] } };
    expect(out.watchOptions.ignored).toEqual(
      expect.arrayContaining([
        "**/node_modules/**",
        "**/e2e/.auth/**",
        "**/test-results/**",
        "**/playwright-report/**",
      ]),
    );
  });

  it("and so does a RegExp watcher rule, without ignoring the specs or the app", () => {
    const webpack = nextConfig.webpack;
    if (!webpack) throw new Error("no webpack hook");
    const out = webpack(
      { resolve: {}, watchOptions: { ignored: /[/]node_modules[/]/ } },
      {} as never,
    ) as { watchOptions: { ignored: RegExp } };
    const rule = out.watchOptions.ignored;
    for (const path of E2E_OUTPUT) expect(rule.test(path)).toBe(true);
    expect(rule.test("E:\\code\\apps\\web\\e2e\\.auth\\adult.json")).toBe(true);
    expect(rule.test("/app/apps/web/e2e/accounts.spec.ts")).toBe(false);
    expect(rule.test("/app/apps/web/src/app/test-results-view.tsx")).toBe(false);
  });
});
