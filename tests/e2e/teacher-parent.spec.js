import { expect, test } from "@playwright/test"
import { expectNoSidewaysScroll, made, setup, url } from "./support.js"

const teacherRoutes = {
  "GET /api/teacher/marks-assignments": { assignments: [{ class_name: "S1", subject: "Maths" }] },
  "GET /api/teacher/marks-sheet": { components: [], students: [{ id: 1, name: "Amina", mark: null }], status: "draft", version: 0 },
  "GET /api/teacher/notes": { notes: [] },
  "GET /api/teacher/submission-status": { submissions: [] },
  "GET /api/teacher/attendance/context": { mode: "per_period", role: "authority", locked: false, register: null, roster: [{ id: 1, name: "Amina" }] },
  "GET /api/teacher/discipline": { incidents: [] },
  "GET /api/teacher/timetable/snapshot": { slots: [{ c: "S1", d: 1, p: 1, s: "Maths", t: 1 }], periods: [], covers: [] },
  "GET /api/teacher/messages": { messages: [] },
  "GET /api/teacher/analytics": { count: 0 },
  "GET /api/teacher/uneb/subjects": { subjects: [] },
}

for (const path of ["/marks", "/notes", "/profile", "/attendance", "/discipline", "/timetable", "/messages", "/analytics", "/uneb"]) {
  test(`teacher ${path} loads and fits a phone`, async ({ page }) => {
    await page.setViewportSize({ width: 390, height: 844 })
    await setup(page, "teacher", teacherRoutes)
    await page.goto(url("teacher", path))
    await expect(page.getByRole("heading", { level: 1 })).toBeVisible()
    await expectNoSidewaysScroll(page)
  })
}

test("teacher saves an attendance register", async ({ page }) => {
  const calls = await setup(page, "teacher", { ...teacherRoutes, "POST /api/teacher/attendance/register": {} })
  await page.goto(url("teacher", "/attendance"))
  await page.getByLabel("Amina status").selectOption("late")
  await page.getByRole("button", { name: "Save register" }).click()
  await expect.poll(() => made(calls, "POST", "/api/teacher/attendance/register").length).toBe(1)
  expect(made(calls, "POST", "/api/teacher/attendance/register")[0].body.entries[0].status).toBe("late")
})

test("teacher marks out of range cannot be submitted", async ({ page }) => {
  await setup(page, "teacher", teacherRoutes)
  await page.goto(url("teacher", "/marks"))
  await page.getByLabel("Amina Mark").fill("150")
  await expect(page.getByRole("button", { name: "Submit for review" })).toBeDisabled()
})

test("parent reads a school message", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 })
  const calls = await setup(page, "parent", {
    "GET /api/parent/messages": { messages: [{ id: 9, subject: "Visiting day", body: "Come at 10.", read: false, created_at: "2027-01-02" }] },
    "GET /api/parent/notification-settings": { phone: "+256700000000", push_enabled: false, push_available: false },
    "POST /api/parent/messages/9/read": {},
  })
  await page.goto(url("parent", "/messages"))
  await page.getByRole("button", { name: "Read Visiting day" }).click()
  await expect(page.getByRole("dialog", { name: "Visiting day" })).toContainText("Come at 10.")
  await expect.poll(() => made(calls, "POST", "/api/parent/messages/9/read").length).toBe(1)
  await expectNoSidewaysScroll(page)
})
