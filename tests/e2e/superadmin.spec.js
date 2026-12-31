import { expect, test } from "@playwright/test"
import { expectNoSidewaysScroll, made, setup, url } from "./support.js"

const school = { id: 7, name: "Alpha School", slug: "alpha", location: "Kampala", level: "secondary", offers_o_level: true, offers_a_level: false, plan: "standard", access_end: "2099-01-01", status: "active", grace_days: 7, sms_credit_balance: 40, student_count: 120, teacher_count: 9, has_admin: true, mobile_signing_key_ready: false }
const preset = { id: 3, name: "UCE default", description: "", version: 1, data: { pass_mark: 50, outcome_type: "letter", rounding: { decimals: 0, method: "half_up" }, components: [{ name: "Exam", max_score: 100, weight_percent: 100, standalone: false }], bands: [{ label: "P", min_percent: 50, max_percent: 100 }, { label: "F", min_percent: 0, max_percent: 49.99 }] } }
const routes = {
  "GET /api/superadmin/schools": { schools: [school] },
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
  await enroll.getByLabel("School admin name").fill("Ann")
  await enroll.getByLabel("School admin phone").fill("+256700000000")
  await enroll.getByRole("button", { name: "Enroll school" }).click()
  await expect(page.getByText("Enrolled Beta")).toBeVisible()
  expect(made(calls, "POST", "/api/superadmin/schools")[0].body.name).toBe("Beta")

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
  for (const path of ["/schools", "/subscriptions", "/grading", "/mobile-builds"]) {
    test(`${path} fits the screen with icon-only tabs and a status ring`, async ({ page }) => {
      await setup(page, "superadmin", routes)
      await page.goto(url("superadmin", path))
      await expect(page.getByRole("navigation", { name: "Mobile navigation" }).getByRole("link", { name: "Schools" })).toBeVisible()
      await expect(page.locator("summary.shell__avatar")).toHaveAttribute("aria-label", /Account, (online|syncing)/)
      await expectNoSidewaysScroll(page)
    })
  }
})
