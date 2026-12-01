import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { describe, expect, it } from "vitest";

// The landing page states the film's size and length (Video.astro). These lines measure the
// committed file, and the site's claims sidecar cites them (ADR 0121), so the page can't drift
// from the film.
const SITE = join(dirname(fileURLToPath(import.meta.url)), "..");
const film = readFileSync(join(SITE, "public", "media", "rematch.mp4"));
const VIDEO = readFileSync(join(SITE, "src", "components", "Video.astro"), "utf8");

/** The movie's duration in seconds, from its mvhd box (version 0 or 1). */
function seconds(mp4: Buffer): number {
  const at = mp4.indexOf("mvhd");
  const v1 = mp4[at + 4] === 1;
  const timescale = mp4.readUInt32BE(at + (v1 ? 24 : 16));
  const duration = v1 ? Number(mp4.readBigUInt64BE(at + 28)) : mp4.readUInt32BE(at + 20);
  return duration / timescale;
}

describe("the landing page's film", () => {
  it("is the size the page states", () => {
    expect(Math.round(film.length / 1_000_000)).toBe(4); // "(MP4, 4 MB)"
    expect(VIDEO).toContain("(MP4, 4 MB)");
  });
  it("is the length the page states", () => {
    expect(seconds(film) / 60).toBe(1); // "1:00, with sound", "One minute"
    expect(VIDEO).toContain("1:00, with sound");
    expect(VIDEO).toContain("One minute, with sound");
  });
});
