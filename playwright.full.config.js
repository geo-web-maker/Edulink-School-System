// Full end-to-end suite: real API on a throwaway SQLite database, all four apps.
import fs from "node:fs"
import path from "node:path"
import { defineConfig, devices } from "@playwright/test"

const run = path.resolve("test-results/full-run")
// This file is loaded again by every worker: only the first load may wipe the data.
if (!process.env.E2E_STARTED) {
  fs.rmSync(run, { recursive: true, force: true })
  fs.mkdirSync(run, { recursive: true })
  process.env.E2E_STARTED = "1"
}

const API = "http://127.0.0.1:8000"
const apps = { parent: 5173, teacher: 5174, admin: 5175, superadmin: 5176 }

export default defineConfig({
  testDir: "./tests/full",
  // The specs build on one another's data, so they run one at a time, in file order.
  workers: 1,
  fullyParallel: false,
  retries: 0,
  forbidOnly: Boolean(process.env.CI),
  timeout: 60_000,
  expect: { timeout: 10_000 },
  reporter: [["list"], ["html", { open: "never", outputFolder: "playwright-report/full" }]],
  outputDir: "test-results/full",
  use: { ...devices["Desktop Chrome"], trace: "retain-on-failure", screenshot: "only-on-failure" },
  projects: [
    { name: "setup", testMatch: /.*\.setup\.js/ },
    { name: "full", testMatch: /.*\.spec\.js/, dependencies: ["setup"] },
  ],
  webServer: [
    {
      // The log file is how the tests read SMS codes: without an SMS provider the API prints them.
      command: `python -u -m uvicorn backend.main:app --host 127.0.0.1 --port 8000 > "${path.join(run, "api.log")}" 2>&1`,
      url: `${API}/api/health`,
      reuseExistingServer: false,
      timeout: 120_000,
      env: {
        ENVIRONMENT: "development",
        DATABASE_URL: `sqlite:///${path.join(run, "e2e.db")}`,
        SECRET_KEY: "e2e-only-secret-not-for-real-use-000000",
        SUPERADMIN_BOOTSTRAP_KEY: "e2e-bootstrap",
        PYTHONUNBUFFERED: "1",
        BACKUP_ENABLED: "false",
        EGOSMS_USERNAME: "",
        EGOSMS_PASSWORD: "",
      },
    },
    ...Object.entries(apps).map(([name, port]) => ({
      command: `npm run dev --workspace=@edulink/${name} -- --host 127.0.0.1`,
      url: `http://127.0.0.1:${port}/login`,
      reuseExistingServer: false,
      timeout: 120_000,
      env: { VITE_SCHOOL_SLUG: "alpha-school", VITE_API_URL: API, VITE_ADMIN_APP_URL: "http://127.0.0.1:5175" },
    })),
  ],
})
