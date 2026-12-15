import { mkdtempSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { defineConfig, devices } from "@playwright/test";

const dataDir = mkdtempSync(join(tmpdir(), "rr-e2e-"));
// E2E_API_PORT / E2E_WEB_PORT let the suite run beside dev servers already on 8000 / 5173.
const apiPort = process.env.E2E_API_PORT || "8000";
const webPort = process.env.E2E_WEB_PORT || "5173";

export default defineConfig({
  testDir: "./e2e",
  timeout: 30_000,
  workers: 1,
  use: { baseURL: `http://localhost:${webPort}` },
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"] } }],
  webServer: [
    {
      command: `uv run uvicorn backend.main:app --port ${apiPort}`,
      cwd: "..",
      url: `http://localhost:${apiPort}/api/v1/health`,
      reuseExistingServer: !process.env.CI,
      env: {
        MOCK_MCP: "true",
        DATA_DIR: dataDir,
        CORS_ORIGINS: JSON.stringify([`http://localhost:${webPort}`, `http://127.0.0.1:${webPort}`]),
      },
    },
    {
      command: `npm run dev -- --port ${webPort} --strictPort`,
      url: `http://localhost:${webPort}`,
      reuseExistingServer: !process.env.CI,
      env: { VITE_API_URL: `http://localhost:${apiPort}/api/v1` },
    },
  ],
});
