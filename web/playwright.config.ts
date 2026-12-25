import { defineConfig } from "@playwright/test";

const port = 8012;

export default defineConfig({
  testDir: "tests",
  // The tests share one server and two of them change its data.
  workers: 1,
  forbidOnly: true,
  reporter: [["list"]],
  outputDir: "test-results",
  use: { baseURL: `http://127.0.0.1:${port}` },
  webServer: {
    command: `uv run python -m tests.e2e_server ${port}`,
    cwd: "..",
    url: `http://127.0.0.1:${port}/api/meta`,
    reuseExistingServer: false,
    timeout: 120_000,
  },
});
