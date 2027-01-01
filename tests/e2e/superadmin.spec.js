import { expect, test } from "@playwright/test"
import { expectNoSidewaysScroll, made, setup, url } from "./support.js"

const school = { id: 7, name: "Alpha School", slug: "alpha", location: "Kampala", level: "secondary", offers_o_level: true, offers_a_level: false, plan: "standard", access_end: "2099-01-01", status: "active", grace_days: 7, sms_credit_balance: 40, student_count: 120, teacher_count: 9, has_admin: true, mobile_signing_key_ready: false }
const preset = { id: 3, name: "UCE default", description: "", version: 1, data: { pass_mark: 50, outcome_type: "letter", rounding: { decimals: 0, method: "half_up" }, components: [{ name: "Exam", max_score: 100, weight_percent: 100, standalone: false }], bands: [{ label: "P", min_percent: 50, max_percent: 100 }, { label: "F", min_percent: 0, max_percent: 49.99 }] } }
const routes = {
  "GET /api/superadmin/schools": { schools: [school] },
  "GET /api/superadmin/schools/7/details": { details: null },
  "GET /api/superadmin/schools/7/domains": { items: [], status: "using_edulink_domain" },
  "GET /api/superadmin/databases": { databases: [{ id: 1, name: "Main database", purpose: "primary", status: "active", secret_name: "DATABASE_URL", school_count: 1, region: "" }] },
  "GET /api/superadmin/diagnostics/system": { checks: [{ key: "database", label: "Database", status: "ok", detail: "Answered in 3 ms" }, { key: "sms", label: "SMS provider", status: "down", detail: "Unreachable" }], performance: { requests: 40, avg_ms: 25, error_rate: 0, routes: [{ route: "GET /api/parent/children", count: 40, avg_ms: 25, max_ms: 90, avg_queries: 6 }] } },
  "GET /api/superadmin/diagnostics/schools": { schools: [{ id: 7, name: "Alpha School", issues: ["Low SMS credit"], last_staff_seen_at: null, sms_credits: 4 }] },
  "GET /api/superadmin/diagnostics/events": { events: [{ id: 1, at: "2027-01-01T08:00:00Z", reference: "AB12CD34", school_name: "Alpha School", path: "GET /api/parent/children", message: "ValueError" }] },
  "GET /api/superadmin/grading/presets": { presets: [preset] },
  "GET /api/superadmin/schools/7/billing": { outstanding_ugx: 250000, invoices: [{ id: 5, number: "INV-5", period: "Term 1", amount_ugx: 250000, status: "due" }], payments: [], scheduled_payments: [] },
  "GET /api/superadmin/schools/7/subscription": { plan: "standard", access_end: "2099-01-01", grace_days: 7, features: { bursar: { enabled: true, description: "Fees" } } },
  "GET /api/superadmin/mobile-builds": { items: [{ id: 1, school_id: 7, app: "parent", version: "1.0.0", version_code: 1, status: "succeeded", size_bytes: 2048 }] },
}

test("schools: search, enroll and manage", async ({ page }) => {
  const calls = await setup(page, "superadmin", { ...routes, "POST /api/superadmin/schools": { school: { name: "Beta" }, admin: { name: "Ann" } } })
  await page.goto(url("superadmin", "/schools"))
  await expect(page.getByRole("cell", { name: "Alpha School" })).toBeVisible()
  await page.getByRole("searchbox", { name: "Search schools" }).fill("zzz")
  await expect(page.getByText("No schools match")).toBeVisible()
  await page.getByRole("searchbox", { name: "Search schools" }).fill("")

  await page.getByRole("button", { name: "Enroll school" }).click()
  const enroll = page.getByRole("dialog", { name: "Enroll school" })
  await enroll.getByLabel("School name").fill("Beta")
  await enroll.getByLabel("District").fill("Wakiso")
  await enroll.getByLabel("School admin name").fill("Ann")
  await enroll.getByLabel("School admin phone").fill("+256700000000")
  await enroll.getByRole("button", { name: "Enroll school" }).click()
  await expect(page.getByText("Enrolled Beta")).toBeVisible()
  expect(made(calls, "POST", "/api/superadmin/schools")[0].body).toMatchObject({ name: "Beta", district: "Wakiso" })

  await page.getByRole("button", { name: "Manage Alpha School" }).click()
  const panel = page.getByRole("dialog", { name: "Alpha School" })
  await expect(panel.getByRole("heading", { name: "Branding" })).toBeVisible()
  await expect(panel.getByRole("button", { name: "Create key" })).toBeVisible()
  await expect(panel.getByRole("button", { name: "View as admin" })).toBeEnabled()
  await page.keyboard.press("Escape")
  await expect(panel).toBeHidden()
})

test("subscriptions: detail panel records a payment", async ({ page }) => {
  const calls = await setup(page, "superadmin", { ...routes, "POST /api/superadmin/schools/7/payments": {} })
  await page.goto(url("superadmin", "/subscriptions"))
  await page.getByRole("button", { name: "Open Alpha School" }).click()
  await expect(page.getByText("SMS credits: 40")).toBeVisible()
  await page.getByRole("button", { name: "Record payment" }).click()
  const panel = page.getByRole("dialog", { name: "Record payment" })
  await panel.getByLabel("Invoice").selectOption("5")
  await panel.getByLabel("Extends access to").fill("2099-05-01")
  await panel.getByRole("button", { name: "Record payment" }).click()
  await expect(panel).toBeHidden()
  expect(made(calls, "POST", "/api/superadmin/schools/7/payments")[0].body).toMatchObject({ invoice_id: 5, amount_ugx: 250000 })
})

test("grading: editor validates, previews, and reviews before applying", async ({ page }) => {
  const calls = await setup(page, "superadmin", {
    ...routes,
    "POST /api/superadmin/grading/presets/3/apply": (request) => (request.url().includes("dry_run=true")
      ? { changes: [{ school_id: 7, scope_type: "school", scope_value: null, existing_profile_id: null, keys: ["pass_mark"] }] }
      : { applied: 1 }),
  })
  await page.goto(url("superadmin", "/grading"))
  await page.getByLabel("Exam (out of 100)").fill("75")
  await expect(page.getByText("75% · P")).toBeVisible()

  await page.getByRole("button", { name: "Apply to schools" }).click()
  const panel = page.getByRole("dialog")
  await panel.getByRole("checkbox", { name: "Alpha School" }).check()
  await panel.getByRole("button", { name: "Review changes" }).click()
  await expect(panel.getByRole("cell", { name: "New profile" })).toBeVisible()
  await panel.getByRole("button", { name: "Apply preset" }).click()
  await expect(page.getByText("Applied to 1 profile(s).")).toBeVisible()
  expect(made(calls, "POST", "/api/superadmin/grading/presets/3/apply").map((c) => c.search)).toEqual(["?dry_run=true", ""])

  await page.getByRole("button", { name: "JSON" }).click()
  await page.getByRole("textbox", { name: "Settings (JSON)" }).fill("{")
  await expect(page.getByRole("button", { name: "Save preset" })).toBeDisabled()
})

test("school details are saved from the manage panel", async ({ page }) => {
  const calls = await setup(page, "superadmin", { ...routes, "PUT /api/superadmin/schools/7/details": { details: {} } })
  await page.goto(url("superadmin", "/schools"))
  await page.getByRole("button", { name: "Manage Alpha School" }).click()
  const panel = page.getByRole("dialog", { name: "Alpha School" })
  await panel.getByLabel("District").fill("Kampala")
  await panel.getByRole("button", { name: "Save details" }).click()
  await expect(panel.getByText("Details saved.")).toBeVisible()
  expect(made(calls, "PUT", "/api/superadmin/schools/7/details")[0].body).toMatchObject({ district: "Kampala", database_id: 1 })
})

test("diagnostics: system, schools, errors and databases", async ({ page }) => {
  await setup(page, "superadmin", routes)
  await page.goto(url("superadmin", "/diagnostics"))
  await expect(page.getByRole("cell", { name: "Unreachable" })).toBeVisible()
  await expect(page.getByText("GET /api/parent/children")).toBeVisible()
  await page.getByRole("button", { name: "Schools", exact: true }).click()
  await expect(page.getByText("Low SMS credit")).toBeVisible()
  await page.getByRole("button", { name: "Errors" }).click()
  await expect(page.getByText("AB12CD34")).toBeVisible()
  await page.getByRole("button", { name: "Databases" }).click()
  await expect(page.getByRole("cell", { name: "DATABASE_URL" })).toBeVisible()
  await page.getByRole("button", { name: "Add database" }).click()
  await expect(page.getByRole("dialog", { name: "Add database" })).toBeVisible()
})

test("a school domain is added from the manage panel", async ({ page }) => {
  const calls = await setup(page, "superadmin", { ...routes, "POST /api/superadmin/schools/7/domains": { status: "pending_dns" } })
  await page.goto(url("superadmin", "/schools"))
  await page.getByRole("button", { name: "Manage Alpha School" }).click()
  const panel = page.getByRole("dialog", { name: "Alpha School" })
  await panel.getByLabel("School domain").fill("alpha.sc.ug")
  await panel.getByRole("button", { name: "Save domain" }).click()
  await expect.poll(() => made(calls, "POST", "/api/superadmin/schools/7/domains").length).toBe(1)
  expect(made(calls, "POST", "/api/superadmin/schools/7/domains")[0].body).toEqual({ root_domain: "alpha.sc.ug" })
})

test("mobile builds lists school names, and errors can be retried", async ({ page }) => {
  let fail = true
  await setup(page, "superadmin", { ...routes, "GET /api/superadmin/mobile-builds": () => (fail ? { status: 500, body: { detail: "Build service down" } } : routes["GET /api/superadmin/mobile-builds"]) })
  await page.goto(url("superadmin", "/mobile-builds"))
  await expect(page.getByText("Build service down")).toBeVisible()
  fail = false
  await page.getByRole("button", { name: "Try again" }).click()
  await expect(page.getByRole("cell", { name: "Alpha School" })).toBeVisible()
})

test.describe("phone", () => {
  test.use({ viewport: { width: 390, height: 844 } })
  for (const path of ["/schools", "/subscriptions", "/grading", "/mobile-builds", "/diagnostics"]) {
    test(`${path} fits the screen with icon-only tabs and a status ring`, async ({ page }) => {
      await setup(page, "superadmin", routes)
      await page.goto(url("superadmin", path))
      await expect(page.getByRole("navigation", { name: "Mobile navigation" }).getByRole("link", { name: "Schools" })).toBeVisible()
      await expect(page.locator("summary.shell__avatar")).toHaveAttribute("aria-label", /Account, (online|syncing)/)
      await expectNoSidewaysScroll(page)
    })
  }
})
