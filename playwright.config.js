import { defineConfig, devices } from "@playwright/test"

// These apps are intentionally independently served. VITE_SCHOOL_SLUG is
// supplied for the three school-facing sign-in screens; the API itself is
// mocked by the browser test so no database or SMS provider is required.
const apps = [
  { name: "parent", port: 5173, workspace: "@edulink/parent" },
  { name: "teacher", port: 5174, workspace: "@edulink/teacher" },
  { name: "admin", port: 5175, workspace: "@edulink/admin" },
  { name: "superadmin", port: 5176, workspace: "@edulink/superadmin" },
]

process.env.VITE_SCHOOL_SLUG ||= "alpha-school"
process.env.VITE_API_URL ||= "http://127.0.0.1:8000"

export default defineConfig({
  testDir: "./tests/e2e",
  fullyParallel: true,
  forbidOnly: Boolean(process.env.CI),
  retries: process.env.CI ? 1 : 0,
  workers: process.env.CI ? 4 : undefined,
  reporter: process.env.CI ? [["list"], ["html", { open: "never" }]] : "list",
  outputDir: "test-results/playwright",
  use: {
    ...devices["Desktop Chrome"],
    trace: "retain-on-failure",
    screenshot: "only-on-failure",
  },
  webServer: apps.map((app) => ({
    command: `npm run dev --workspace=${app.workspace} -- --host 127.0.0.1`,
    url: `http://127.0.0.1:${app.port}/login`,
    reuseExistingServer: !process.env.CI,
    timeout: 90_000,
    env: {
      VITE_SCHOOL_SLUG: process.env.VITE_SCHOOL_SLUG,
      VITE_API_URL: process.env.VITE_API_URL,
    },
  })),
})
