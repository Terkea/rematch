import { fileURLToPath } from "node:url";
import { expect, type Page, test } from "@playwright/test";
import { seedCoach } from "./support/coach";
import { adultPage, seedFixtures } from "./support/game-pages";
import { gotoSettled } from "./support/mail";

// Visual baselines for the game pages (M5a Task 13, as M4 Task 28 does for the styleguide), in
// the four visual projects (390 and 1440, light and dark, reduced motion). The data is the
// e2e-fixtures seed: public fixture games and synthetic ones with fixed dates, so the pages are
// the same on every run. Baselines are made in the Linux qa container only:
//   ... run --rm --no-deps qa sh -c "cd apps/web && node node_modules/@playwright/test/cli.js \
//     test game-pages-visual --project='visual-*' --update-snapshots"

/** The day the coach baselines show as today (src/server/clock.ts, `ci-e2e-now`). */
const BASELINE_NOW = "2026-11-23T12:00:00.000Z";

const SHOT = {
  animations: "disabled",
  maxDiffPixelRatio: 0.001,
  // On a whole tall page 0.001 is about 600 pixels: a new icon or a moved label fits under it
  // (the sound toggle and the strip's corner name both did, M4 T28). The stricter bound wins.
  maxDiffPixels: 40,
  // Hides next dev's own issue badge, which is not part of the page (support/screenshot.css).
  stylePath: fileURLToPath(new URL("./support/screenshot.css", import.meta.url)),
} as const;

/**
 * The whole page, captured as one tall viewport rather than with `fullPage`: Chromium's fullPage
 * capture resizes the view under the page, and the trend (which measures its parent) is caught
 * mid-measure and blank at 1440. A tall viewport measures once, before the capture.
 */
async function wholePage(page: Page, name: string): Promise<void> {
  const width = page.viewportSize()?.width ?? 1440;
  // The page's height is where its content ends, the footer's bottom edge, not scrollHeight:
  // something after the footer (only the toast region and the route announcer are there)
  // sometimes adds 16 px of blank scroll height (weakness.png at 1440, 3128 against 3112 with
  // every section in place: main on 2026-11-28, and #149). The smaller of the two is used, so a
  // normal run measures as it always did; both are logged, so a real change in length shows.
  const { content, scroll } = await page.evaluate(() => {
    // The site footer: the one outside <main> (the coach page has its own inside it).
    const footer = [...document.querySelectorAll("footer")]
      .filter((f) => !f.closest("main"))
      .at(-1);
    const bottom = footer ? footer.getBoundingClientRect().bottom + window.scrollY : 0;
    return {
      content: Math.ceil(bottom) || document.documentElement.scrollHeight,
      scroll: document.documentElement.scrollHeight,
    };
  });
  console.log(`${name}: content height ${content}, scroll height ${scroll}`);
  const height = Math.min(content, scroll);
  await page.setViewportSize({ width, height });
  await page.waitForTimeout(500);
  await expect(page).toHaveScreenshot(name, SHOT);
  // The visible text too (M4 T28): a copy change moves too few pixels to fail a 0.001 ratio on
  // its own (M5a T13 found four such edits passing), so the text snapshot catches it.
  // biome-ignore lint/performance/useDomNodeTextContent: the visible text is the point
  const text = await page.locator("main").innerText();
  const lines = text.split("\n").map((l) => l.trimEnd());
  expect(`${lines.join("\n").trim()}\n`).toMatchSnapshot(name.replace(/\.png$/, ".txt"));
}

async function ready(page: Page, url: string, selector: string): Promise<void> {
  await gotoSettled(page, url);
  await page.waitForFunction(
    (sel) => {
      const el = document.querySelector(sel);
      return el !== null && Object.keys(el).some((key) => key.startsWith("__reactProps"));
    },
    selector,
    { timeout: 180_000 },
  );
  await page.evaluate(() => document.fonts.ready);
}

test("the game pages look as they did", async ({ browser, request }, info) => {
  test.skip(!info.project.name.startsWith("visual-"), "runs in the visual projects");
  test.setTimeout(600_000);
  const page = await adultPage(browser, request);
  const { analysedId } = seedFixtures();
  const { viewport, colorScheme } = info.project.use;
  const base = viewport ?? { width: 1440, height: 900 };
  await page.setViewportSize(base);
  await page.emulateMedia({ colorScheme: colorScheme ?? "light", reducedMotion: "reduce" });

  // The overview, once the trend has drawn (T4: the capture waits for the trend SVG). All time
  // controls: the default is rapid (I8), and the seed's rapid games are too few for the line.
  // All time: the seed's games are fixed days, and the default 90 days roll past them.
  await ready(page, "/app?tc=all&from=all", "[data-filter-bar] a");
  await expect(page.locator("[data-chart='trend'] svg [data-part='mean']").first()).toBeAttached();
  const drawn = () =>
    page.evaluate(() => {
      const svg = document.querySelector("[data-chart='trend'] svg[role='img']");
      const clip = Number(svg?.querySelector("clipPath rect")?.getAttribute("width"));
      return svg !== null && Math.abs(clip - svg.getBoundingClientRect().width) <= 1;
    });
  await expect.poll(drawn).toBe(true);
  await wholePage(page, "overview.png");
  await expect.poll(drawn).toBe(true);

  await page.setViewportSize(base);
  await ready(page, "/app/games", "section[aria-label='Results and sort'] [role='combobox']");
  await wholePage(page, "games.png");

  // The review on the player's blunder (62... in the fixture), with the ?ply= that skips the
  // reveal.
  await page.setViewportSize(base);
  await ready(page, `/app/games/${analysedId}?ply=62`, "[data-review]");
  await expect(page.locator("[data-review]")).toHaveAttribute("data-reveal", "done");
  await wholePage(page, "review.png");

  await page.context().close();
});

test("the coach pages look as they did", async ({ browser, request }, info) => {
  test.skip(!info.project.name.startsWith("visual-"), "runs in the visual projects");
  test.setTimeout(600_000);
  const page = await adultPage(browser, request);
  seedFixtures();
  // seedFixtures wrote the coach world; seeding again gives its ids (the same rows, rewritten).
  const { threadId } = seedCoach();
  // The weakness, area and progress timelines run to today: pin it to the day the baselines
  // were made (the server honours the cookie under E2E_CLOCK=1, ADR 0110).
  await page
    .context()
    .addCookies([{ name: "ci-e2e-now", value: BASELINE_NOW, url: new URL(page.url()).origin }]);
  const { viewport, colorScheme } = info.project.use;
  const base = viewport ?? { width: 1440, height: 900 };
  await page.emulateMedia({ colorScheme: colorScheme ?? "light", reducedMotion: "reduce" });

  // Fixed dates only (the seed's module comment), so the text snapshots hold on every run.
  const routes = [
    { url: "/app/report?from=all", name: "report.png", ready: "[data-report-version]" },
    { url: "/app/weaknesses/W1?from=all", name: "weakness.png", ready: "main h1" },
    {
      url: "/app/areas/endgame?from=all",
      name: "area-endgame.png",
      ready: "main [data-filter-bar]",
    },
    { url: "/app/progress?from=all", name: "progress.png", ready: "main [data-filter-bar]" },
    { url: `/app/coach/${threadId}`, name: "coach-thread.png", ready: "textarea" },
  ];
  for (const r of routes) {
    await page.setViewportSize(base);
    await ready(page, r.url, r.ready);
    await wholePage(page, r.name);
  }
  await page.context().close();
});
