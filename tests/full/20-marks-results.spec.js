// The main journey: teacher enters marks, admin reviews and releases, parent reads the report card.
import { api, authFile, button, expect, field, heading, panel, row, test, TERM, tokenOf, url, YEAR } from "./helpers.js"

test.describe.configure({ mode: "serial" })

const openMarks = async (page) => {
  await page.goto(url("teacher", "/marks"))
  await page.getByLabel("Term:").selectOption("Term 1")
  await expect(page.getByLabel("Amina Nakato Mark")).toBeVisible()
}

test.describe("teacher", () => {
  test.use({ storageState: authFile("teacher") })

  test("parent sees nothing before release", async () => {
    const parent = tokenOf("parent")
    const { body } = await api("GET", "/api/parent/children", { token: parent })
    const results = await api("GET", `/api/parent/results/${body.children[0].id}?term=Term%201&year=${YEAR}`, { token: parent })
    expect(results.body.published).toBe(false)
  })

  test("out-of-range marks block saving", async ({ page }) => {
    await openMarks(page)
    await page.getByLabel("Amina Nakato Mark").fill("150")
    await expect(button(page, "Submit for review")).toBeDisabled()
    await expect(button(page, "Save draft")).toBeDisabled()
    await page.getByLabel("Amina Nakato Mark").fill("-1")
    await expect(button(page, "Save draft")).toBeDisabled()
  })

  test("saves a draft that is still there after a reload", async ({ page }) => {
    await openMarks(page)
    await page.getByLabel("Amina Nakato Mark").fill("78")
    await button(page, "Save draft").click()
    await expect(page.getByText("draft", { exact: true })).toBeVisible()
    await openMarks(page)
    await expect(page.getByLabel("Amina Nakato Mark")).toHaveValue(/^78/)
  })

  test("imports a spreadsheet file into the grid", async ({ page }) => {
    await openMarks(page)
    await page.locator('input[type="file"]').setInputFiles({ name: "marks.csv", mimeType: "text/csv", buffer: Buffer.from("Student,Mark\nBrian Okello,64\nNobody,10\n") })
    await expect(page.getByText("Import preview")).toBeVisible()
    await button(page, "Apply ready rows to grid").click()
    await expect(page.getByLabel("Brian Okello Mark")).toHaveValue("64")
    await button(page, "Submit for review").click()
    await expect(page.getByText("submitted", { exact: true })).toBeVisible()
  })

  test("the profile page lists the submission", async ({ page }) => {
    await page.goto(url("teacher", "/profile"))
    await page.getByRole("combobox", { name: "Term" }).selectOption("Term 1")
    await expect(row(page, "Submissions", "S4")).toContainText("submitted")
  })
})

test.describe("admin", () => {
  test.use({ storageState: authFile("admin") })

  test("sends a query back to the teacher", async ({ page }) => {
    await page.goto(url("admin", "/submissions"))
    await page.getByRole("button", { name: /Review S4/ }).click()
    await field(page, "Query to the teacher").fill("Please check Amina")
    await button(page, "Send query").click()
    await expect(page.getByText("Query sent.")).toBeVisible()
  })

  test("teacher resubmits and admin approves", async ({ page, browser }) => {
    const context = await browser.newContext({ storageState: authFile("teacher") })
    const teacher = await context.newPage()
    await openMarks(teacher)
    await teacher.getByLabel("Amina Nakato Mark").fill("81")
    await button(teacher, "Submit for review").click()
    await expect(teacher.getByText("submitted", { exact: true })).toBeVisible()
    await page.goto(url("admin", "/submissions"))
    await page.getByRole("button", { name: /Review S4/ }).click()
    await expect(page.getByRole("table", { name: "Marks" })).toContainText("81")
    await button(page, "Approve").click()
    await expect(page.getByText("Submission approved.")).toBeVisible()
    await openMarks(teacher)
    await expect(teacher.getByText("approved and is read-only")).toBeVisible()
    await expect(teacher.getByLabel("Amina Nakato Mark")).toBeDisabled()
    await context.close()
  })

  test("releases the results", async ({ page }) => {
    await page.goto(url("admin", "/settings"))
    await expect(heading(page, "Settings")).toBeVisible()
    await field(page, "Class").fill("S4")
    await field(page, "Term").selectOption("Term 1")
    await button(page, "Release results").click()
    await expect(page.getByText("Results released for S4.")).toBeVisible()
  })

  test("analytics shows the marks and builds the school report", async ({ page }) => {
    await page.goto(url("admin", "/analytics"))
    await page.getByRole("combobox", { name: "Term" }).selectOption("Term 1")
    await expect(row(page, "By class", "S4")).toBeVisible()
    for (const [tab, table] of [["By subject", "By subject"], ["Ranking", "Ranking"], ["Needs attention", "Needs attention"]]) {
      await button(page, tab).click()
      await expect(page.getByRole("table", { name: table }).or(page.getByText("No data for this term"))).toBeVisible()
    }
    const download = page.waitForEvent("download", { timeout: 90_000 })
    await button(page, "School report PDF").click()
    expect((await download).suggestedFilename()).toMatch(/\.pdf$/)
  })
})

test.describe("parent", () => {
  test.use({ storageState: authFile("parent") })

  test("reads results, past terms and downloads the report card", async ({ page }) => {
    await page.goto(url("parent", "/home"))
    await page.getByRole("link", { name: "Results" }).click()
    await expect(page.getByRole("cell", { name: "Mathematics" })).toBeVisible()
    await expect(page.getByRole("cell", { name: /81/ })).toBeVisible()
    const download = page.waitForEvent("download")
    await button(page, "Download report card (PDF)").click()
    expect((await download).suggestedFilename()).toMatch(/report_card\.pdf$/)
    await button(page, "Past terms").click()
    await expect(page.getByText(`Term 1 ${YEAR}`)).toBeVisible()
    await button(page, "Close history").click()
  })

  test("cannot open another family's child", async () => {
    const admin = tokenOf("admin")
    const { body } = await api("GET", "/api/admin/students", { token: admin })
    const other = body.students.find((s) => s.name === "Brian Okello")
    for (const route of [`results/${other.id}`, `results/${other.id}/pdf`, `fees/${other.id}`]) {
      const answer = await api("GET", `/api/parent/${route}`, { token: tokenOf("parent"), status: "any" })
      expect([403, 404], route).toContain(answer.status)
    }
  })
})
