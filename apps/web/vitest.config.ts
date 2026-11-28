import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

// Server tests (database, redis) share chess_web_test, so files run one at a time.
export default defineConfig({
  plugins: [react()],
  test: {
    fileParallelism: false,
    setupFiles: ["./test/setup.ts"],
    include: ["test/**/*.test.{ts,tsx}"],
    // expect.poll waits for a condition and returns as soon as it holds; its 1 s default ceiling
    // was too short for async cleanup on a loaded CI runner, and one leaked channel then failed
    // every test after it in test/events/route.test.ts (PR #142, 2026-11-28).
    expect: { poll: { timeout: 10_000 } },
  },
});
