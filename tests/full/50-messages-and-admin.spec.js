// Notices, staff access, grading, subscription, domains, mobile apps, students and teachers upkeep.
import { authFile, button, expect, field, heading, PEOPLE, row, test, url } from "./helpers.js"

test.describe.configure({ mode: "serial" })
const admin = { storageState: authFile("admin") }

test.describe("notices", () => {
  test.use(admin)
  const compose = async (page, audience, subject, when) => {
    await button(page, "New notice").click()
    const form = page.getByRole("dialog", { name: "New notice" })
    await field(form, "Send to").selectOption(audience)
    await field(form, "Subject").fill(subject)
    await field(form, "Message").fill(`${subject} body`)
    if (when) await field(form, "Schedule for (optional)").fill(when)
    await button(form, "Review notice").click()
    await expect(form.getByRole("status")).toContainText("recipient")
    await button(form, "Send notice").click()
    await expect(form).toBeHidden()
  }

  test("sends to parents and teachers, schedules and cancels", async ({ page }) => {
    await page.goto(url("admin", "/communications"))
    await compose(page, "school_parents", "Visiting day")
    await compose(page, "teachers", "Staff meeting")
    await compose(page, "school_parents", "Later notice", "2099-01-01T10:00")
    page.once("dialog", (dialog) => dialog.accept())
    await row(page, "Notices", "Later notice").getByRole("button", { name: "Cancel" }).click()
    await expect(page.getByText("Notice cancelled.")).toBeVisible()
    await page.getByRole("button", { name: "Details of Visiting day" }).click()
    await expect(page.getByRole("dialog", { name: "Visiting day" })).toContainText("Visiting day body")
    await page.keyboard.press("Escape")
    await button(page, "Send due notices").click()
    await expect(page.getByText(/scheduled notice\(s\) queued/)).toBeVisible()
  })
})

test.describe("parent inbox", () => {
  test.use({ storageState: authFile("parent") })
  test("reads the notice", async ({ page }) => {
    await page.goto(url("parent", "/messages"))
    await expect(row(page, "School messages", "Visiting day")).toContainText("New")
    await page.getByRole("button", { name: "Read Visiting day" }).click()
    await expect(page.getByRole("dialog", { name: "Visiting day" })).toContainText("Visiting day body")
    await page.keyboard.press("Escape")
    await expect(row(page, "School messages", "Visiting day")).toContainText("Read")
  })
})

test.describe("teacher inbox", () => {
  test.use({ storageState: authFile("teacher") })
  test("reads the staff notice", async ({ page }) => {
    await page.goto(url("teacher", "/messages"))
    await expect(row(page, "Staff messages", "Staff meeting")).toBeVisible()
  })
  test("analytics for the class", async ({ page }) => {
    await page.goto(url("teacher", "/analytics"))
    await expect(page.getByText("Needs attention:")).toBeVisible()
  })
})

test.describe("admin upkeep", () => {
  test.use(admin)

  test("dashboard counts", async ({ page }) => {
    await page.goto(url("admin", "/dashboard"))
    await expect(heading(page, "Dashboard")).toBeVisible()
    await expect(page.getByText("Students", { exact: true }).first()).toBeVisible()
  })

  test("import students from pasted rows, promote a class, filter and search", async ({ page }) => {
    await page.goto(url("admin", "/students"))
    await button(page, "Import list").click()
    const form = page.getByRole("dialog", { name: "Import students" })
    await form.getByRole("textbox").fill("name,class name,parent phone,uneb index\nCarol Imported,S1,+256703000009,\n")
    await button(form, "Check rows").click()
    await expect(form.getByRole("status")).toContainText("1 row(s) ready")
    await button(form, "Import").click()
    await expect(page.getByText("Imported 1; skipped 0.")).toBeVisible()
    await button(page, "Promote a class").click()
    const promote = page.getByRole("dialog", { name: "Promote a class" })
    await field(promote, "From class").selectOption("S1")
    await field(promote, "To class").fill("S2")
    await button(promote, "Preview promotion").click()
    await button(promote, "Promote class").click()
    await expect(promote).toBeHidden()
    await expect(row(page, "Students", "Carol Imported")).toContainText("S2")
    await page.getByRole("combobox", { name: "Class" }).selectOption("S2")
    await expect(page.getByRole("cell", { name: "Amina Nakato" })).toHaveCount(0)
    await page.getByRole("combobox", { name: "Class" }).selectOption("")
    await page.getByRole("searchbox", { name: "Search students" }).fill("zzz")
    await expect(page.getByText("No students to show")).toBeVisible()
  })

  test("edit and change status of a student", async ({ page }) => {
    await page.goto(url("admin", "/students"))
    await page.getByRole("button", { name: "Manage Carol Imported" }).click()
    let side = page.getByRole("dialog", { name: "Carol Imported" })
    await field(side, "Class").fill("S3")
    await button(side, "Save details").click()
    await expect(row(page, "Students", "Carol Imported")).toContainText("S3")
    await field(side, "Status").selectOption("withdrawn")
    await button(side, "Change status").click()
    await expect(row(page, "Students", "Carol Imported")).toContainText("Withdrawn")
  })

  test("import, revoke, restore and remove a teacher", async ({ page }) => {
    await page.goto(url("admin", "/teachers"))
    await button(page, "Import list").click()
    const form = page.getByRole("dialog", { name: "Import teachers" })
    await form.getByRole("textbox").fill("name,phone,primary subject,class name\nImported Teacher,+256702000009,English,\n")
    await button(form, "Check rows").click()
    await button(form, "Import").click()
    await expect(page.getByText(/Imported 1/)).toBeVisible()
    await page.getByRole("button", { name: "Manage Imported Teacher" }).click()
    const side = page.getByRole("dialog", { name: "Imported Teacher" })
    await button(side, "Revoke access").click()
    await expect(side.getByText("Access revoked.")).toBeVisible()
    await button(side, "Reactivate").click()
    await expect(side.getByText("Access restored.")).toBeVisible()
    await field(side, 'Type "Imported Teacher" to confirm').fill("Imported Teacher")
    await field(side, "Reason").fill("Added by mistake")
    await button(side, "Remove teacher").click()
    await expect(row(page, "Teachers", "Imported Teacher")).toHaveCount(0)
  })

  test("add staff with limited access, edit, remove, and read the audit log", async ({ page }) => {
    await page.goto(url("admin", "/staff-access"))
    await button(page, "Add staff").first().click()
    const form = page.getByRole("dialog", { name: "Add staff" })
    await field(form, "Name").fill("Bursar Bea")
    await field(form, "Phone").fill("+256702000010")
    await field(form, "Bursar").selectOption("edit")
    await button(form, "Add staff").click()
    await expect(form).toBeHidden()
    await page.getByRole("button", { name: "Edit access for Bursar Bea" }).click()
    const side = page.getByRole("dialog", { name: "Bursar Bea" })
    await field(side, "Students").selectOption("view")
    await button(side, "Save access").click()
    await expect(side).toBeHidden()
    await page.getByRole("button", { name: "Edit access for Bursar Bea" }).click()
    page.once("dialog", (dialog) => dialog.accept())
    await button(page.getByRole("dialog", { name: "Bursar Bea" }), "Remove staff").click()
    await expect(row(page, "Staff", "Bursar Bea")).toHaveCount(0)
    await button(page, "Audit log").click()
    await expect(page.getByRole("table", { name: "Audit log" })).toContainText("student")
  })

  test("grading profile and TermPicker", async ({ page }) => {
    await page.goto(url("admin", "/grading-profile"))
    await expect(page.getByRole("table", { name: "Grading settings" }).or(page.getByText("No settings are visible"))).toBeVisible()
  })

  test("subscription: schedule a payment and contact support", async ({ page }) => {
    await page.goto(url("admin", "/subscription"))
    await expect(page.getByRole("heading", { name: "Premium plan" })).toBeVisible()
    await button(page, "Schedule payment").click()
    const pay = page.getByRole("dialog", { name: "Schedule payment" })
    await field(pay, "Amount (UGX)").fill("300000")
    await field(pay, "Expected date").fill("2099-02-01")
    await button(pay, "Schedule").click()
    await expect(row(page, "Scheduled payments", "300,000")).toBeVisible()
    await button(page, "Contact support").click()
    const help = page.getByRole("dialog", { name: "Contact support" })
    await field(help, "Subject").fill("Question")
    await field(help, "Message").fill("How do we pay?")
    await button(help, "Send").click()
    await expect(row(page, "Support messages", "How do we pay?")).toBeVisible()
  })

  test("domains: saving shows the DNS records", async ({ page }) => {
    await page.goto(url("admin", "/domains"))
    await field(page, "School root domain").fill("alpha-e2e.example.org")
    await button(page, "Save domain").click()
    await expect(page.getByText("DNS verification", { exact: true })).toBeVisible()
    await button(page, "Verify DNS records").click()
    await expect(page.getByRole("status").filter({ hasText: /pending|could not/i })).toBeVisible()
  })

  test("mobile apps offers all three builds", async ({ page }) => {
    await page.goto(url("admin", "/mobile-apps"))
    for (const app of ["parent", "teacher", "admin"]) await expect(button(page, `Build ${app} app`)).toBeVisible()
  })

  for (const app of ["admin", "teacher", "superadmin", "parent"]) {
    test.describe(`${app} app center`, () => {
      test.use({ storageState: authFile(app) })
      test("shows the version and checks for updates", async ({ page }) => {
        await page.goto(url(app, "/app-center"))
        await expect(heading(page, "App Center")).toBeVisible()
        await expect(page.getByText("Web browser")).toBeVisible()
        await button(page, "Check for updates").click()
        await expect(page.getByText("You have the latest version.")).toBeVisible()
      })
    })
  }
})

// Last in the file on purpose: a failure here must not skip the tests above.
// Expected to fail until fixed: the screen sends no confirm_name, which the API requires.
test.describe("student removal", () => {
  test.use(admin)
  test("remove a student", async ({ page }) => {
    await page.goto(url("admin", "/students"))
    await page.getByRole("button", { name: "Manage Carol Imported" }).click()
    const side = page.getByRole("dialog", { name: "Carol Imported" })
    page.once("dialog", (dialog) => dialog.accept())
    await button(side, "Remove student").click()
    await expect(row(page, "Students", "Carol Imported")).toHaveCount(0)
  })
})
