// Attendance, timetable and cover, discipline, notes, UNEB.
import { api, authFile, button, expect, field, heading, PEOPLE, row, test, tokenOf, url } from "./helpers.js"

test.describe.configure({ mode: "serial" })
const admin = { storageState: authFile("admin") }
const teacher = { storageState: authFile("teacher") }

test.describe("attendance: teacher", () => {
  test.use(teacher)
  test("takes the register", async ({ page }) => {
    await page.goto(url("teacher", "/attendance"))
    await page.getByLabel("Amina Nakato status").selectOption("absent")
    await page.getByLabel("Amina Nakato note").fill("Sick")
    await page.getByLabel("Brian Okello status").selectOption("late")
    await button(page, "Save register").click()
    await expect(page.getByText("Register saved.")).toBeVisible()
    await page.reload()
    await expect(page.getByLabel("Amina Nakato status")).toHaveValue("absent")
    await expect(page.getByLabel("Brian Okello status")).toHaveValue("late")
    await button(page, "Often absent").click()
    await expect(page.getByRole("table", { name: "Often absent" }).or(page.getByText("Nobody is below 75%"))).toBeVisible()
  })
})

test.describe("attendance: admin", () => {
  test.use(admin)
  test("sees the day and the other views", async ({ page }) => {
    await page.goto(url("admin", "/attendance"))
    await expect(row(page, "Rate by class", "S4")).toBeVisible()
    await button(page, "Chronic absence").click()
    await expect(page.getByRole("table", { name: "Chronic absence" }).or(page.getByText("No chronic absence"))).toBeVisible()
    await button(page, "Corrections").click()
    await expect(page.getByRole("table", { name: "Corrections" }).or(page.getByText("No open corrections"))).toBeVisible()
  })
})

test.describe("timetable: admin", () => {
  test.use(admin)
  test("sets periods, adds, edits and deletes lessons", async ({ page }) => {
    await page.goto(url("admin", "/timetable"))
    await button(page, "Periods").click()
    await button(page, "Add period").click()
    await page.getByLabel(/Period \d+ start/).last().fill("08:00")
    await page.getByLabel(/Period \d+ end/).last().fill("08:40")
    await button(page, "Save periods").click()
    await expect(page.getByText("Periods saved.")).toBeVisible()
    await button(page, "Lessons").click()
    const add = async (day, period, subject) => {
      await button(page, "Add lesson").click()
      const form = page.getByRole("dialog", { name: "Add lesson" })
      await field(form, "Class").fill("S4")
      await field(form, "Day").selectOption({ label: day })
      await field(form, "Period").fill(period)
      await field(form, "Subject").fill(subject)
      await field(form, "Teacher").selectOption({ label: PEOPLE.teacher.name })
      await button(form, "Save").click()
      await expect(form).toBeHidden()
    }
    await add("Monday", "1", "Mathematics")
    await add("Tuesday", "1", "Temporary")
    await row(page, "Lessons", "Temporary").getByRole("button", { name: "Edit" }).click()
    const edit = page.getByRole("dialog", { name: "Edit lesson" })
    await field(edit, "Subject").fill("Physics")
    await button(edit, "Save").click()
    page.once("dialog", (dialog) => dialog.accept())
    await row(page, "Lessons", "Physics").getByRole("button", { name: "Delete" }).click()
    await expect(row(page, "Lessons", "Physics")).toHaveCount(0)
  })
})

test.describe("timetable: teacher", () => {
  test.use(teacher)
  test("sees their lessons and cover", async ({ page }) => {
    await page.goto(url("teacher", "/timetable"))
    await expect(row(page, "My lessons", "Mathematics")).toContainText("Monday")
    await button(page, "Cover").click()
    await expect(page.getByRole("table", { name: "Cover requests" }).or(page.getByText("No cover requests"))).toBeVisible()
  })
})

test.describe("discipline", () => {
  test.describe("teacher", () => {
    test.use(teacher)
    test("logs an incident and follows it up", async ({ page }) => {
      await page.goto(url("teacher", "/discipline"))
      await button(page, "Log incident").first().click()
      const form = page.getByRole("dialog", { name: "Log incident" })
      await field(form, "Student").selectOption({ label: "Amina Nakato" })
      await field(form, "Category").selectOption("Late to class")
      await field(form, "What happened").fill("Arrived twenty minutes late")
      await button(form, "Log incident").click()
      await expect(form).toBeHidden()
      await page.getByRole("button", { name: "Follow up" }).first().click()
      const follow = page.getByRole("dialog", { name: "Add follow-up" })
      await field(follow, "Note").fill("Spoke to her")
      await button(follow, "Add follow-up").click()
      await expect(follow).toBeHidden()
    })
  })
  test.describe("admin", () => {
    test.use(admin)
    test("reviews it, shows it to the parent and adds a category", async ({ page }) => {
      await page.goto(url("admin", "/discipline"))
      await page.getByRole("button", { name: "Review incident for Amina Nakato" }).click()
      const form = page.getByRole("dialog", { name: /Amina Nakato/ })
      await field(form, "Status").selectOption("reviewed")
      await field(form, "Visible to parent").check()
      await button(form, "Save").click()
      await expect(form).toBeHidden()
      await expect(row(page, "Incidents", "Amina Nakato")).toContainText("Reviewed")
      await button(page, "Repeat incidents").click()
      await expect(page.getByRole("table", { name: "Repeat incidents" }).or(page.getByText("No repeat incidents"))).toBeVisible()
      await button(page, "Categories").click()
      await field(page, "New category").fill("Noise making")
      await button(page, "Add category").click()
      await expect(page.getByRole("listitem").filter({ hasText: "Noise making" })).toBeVisible()
    })
  })
  test.describe("parent", () => {
    test.use({ storageState: authFile("parent") })
    test("sees the shared incident", async ({ page }) => {
      await page.goto(url("parent", "/home"))
      await expect(page.getByText("Late to class")).toBeVisible()
    })
  })
})

test.describe("notes", () => {
  test.use(teacher)
  test("adds, filters, searches and reads a note", async ({ page }) => {
    await page.goto(url("teacher", "/notes"))
    await button(page, "Add note").first().click()
    const form = page.getByRole("dialog", { name: "Add note" })
    await field(form, "Title").fill("Quadratics")
    await field(form, "Subject").fill("Mathematics")
    await field(form, "Class").fill("S4")
    await field(form, "Content").fill("Complete the square first.")
    await button(form, "Add note").click()
    await expect(form).toBeHidden()
    await page.getByRole("combobox", { name: "Show" }).selectOption("mine")
    await page.getByRole("searchbox", { name: "Search notes" }).fill("quad")
    await page.getByRole("button", { name: "Read Quadratics" }).click()
    await expect(page.getByRole("dialog", { name: "Quadratics" })).toContainText("Complete the square")
    await page.keyboard.press("Escape")
    await page.getByRole("searchbox", { name: "Search notes" }).fill("zzz")
    await expect(page.getByText("No notes yet")).toBeVisible()
  })
})

test.describe("UNEB", () => {
  test.describe("admin", () => {
    test.use(admin)
    test("assigns candidate subjects; export stays locked without a template", async ({ page }) => {
      await page.goto(url("admin", "/uneb"))
      await page.getByLabel("Amina Nakato subjects").fill("Mathematics")
      await button(page, "Save candidate subjects").click()
      await expect(page.getByText("saved.", { exact: false })).toBeVisible()
      await expect(button(page, "Export UNEB workbook")).toBeDisabled()
    })
    test("maps the columns of an uploaded workbook", async ({ page }) => {
      await page.goto(url("admin", "/uneb"))
      await page.locator('input[type="file"]').setInputFiles({ name: "uneb.xlsx", mimeType: "application/octet-stream", buffer: Buffer.from("Index Number,Student Name,Gender\nU1,A,F\n") })
      await expect(page.getByLabel("Field for Index Number")).toBeVisible()
      await page.getByLabel("Field for Index Number").selectOption("uneb_index_number")
      await button(page, "Confirm mapping").click()
      await expect(page.getByText("Column mapping saved")).toBeVisible()
    })
  })
  test.describe("teacher", () => {
    test.use(teacher)
    test("enters a component score", async ({ page }) => {
      await page.goto(url("teacher", "/uneb"))
      await page.getByLabel("Amina Nakato Subject achievement").fill("2")
      await button(page, "Save scores").click()
      await expect(page.getByLabel("Amina Nakato Subject achievement")).toHaveValue(/^2/)
      await expect(page.getByText("1 of 4 components complete")).toBeVisible()
    })
  })
})
