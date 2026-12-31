import { expect, test } from "@playwright/test"
import { expectNoSidewaysScroll, made, setup, url } from "./support.js"

const student = { id: 1, name: "Amina Nakato", class_name: "S1", parent_phone: "+256700000001", status: "active" }
const teacher = { id: 2, name: "Peter Ouma", subject: "Maths", phone: "+256700000002", can_teach: true, active: true }
const routes = {
  "GET /api/admin/me/access": { access: {}, features: {}, is_owner: true },
  "GET /api/admin/dashboard": { student_count: 1, teacher_count: 1, cards: {}, pending_review: [] },
  "GET /api/admin/students": { students: [student], total: 1 },
  "GET /api/admin/students/1/subjects": { subjects: [], year: 2027 },
  "GET /api/admin/teachers": { teachers: [teacher] },
  "GET /api/admin/submissions": { submissions: [{ id: 4, class_name: "S1", subject: "Maths", term: "Term 1", year: 2027 }] },
  "GET /api/admin/submissions/4/marks": { marks: [{ id: 1, student_id: 1, mark: 70, out_of: 100 }], out_of_range: [] },
  "GET /api/admin/grading-schemes": { schemes: [] },
  "GET /api/admin/mobile-builds": { items: [] },
  "GET /api/admin/domains": {},
  "GET /api/admin/bursar/overview": { expected_ugx: 100, collected_ugx: 40, outstanding_ugx: 60, collection_rate: 40, students_in_default: 1, by_class: [] },
  "GET /api/admin/attendance/overview": { rate_percent: 90, register_count: 2, flagged_midday: 0, missing_register_classes: [], rate_by_class: [] },
  "GET /api/admin/timetable": { slots: [] },
  "GET /api/admin/periods": { periods: [] },
  "GET /api/admin/discipline": { incidents: [] },
  "GET /api/admin/discipline/categories": { categories: ["Other"] },
  "GET /api/admin/communications/summary": { total_parents: 1, push_enabled: 0, sms_only: 1, unreachable: 0 },
  "GET /api/admin/communications/notices": { notices: [] },
  "GET /api/admin/analytics/summary": { no_marks: true },
  "GET /api/admin/analytics/by-class": { classes: [] },
  "GET /api/admin/uneb/candidates": { students: [] },
  "GET /api/admin/uneb/readiness": { candidate_count: 0, progress_percent: 0 },
  "GET /api/admin/staff": { staff: [] },
  "GET /api/admin/subscription": { subscription: { plan: "standard" }, features: {} },
  "GET /api/admin/grading/effective": { settings: [], version: 0 },
}
const PAGES = [
  ["/dashboard", "Dashboard"], ["/students", "Students"], ["/teachers", "Teachers"], ["/submissions", "Submission review"], ["/settings", "Settings"],
  ["/mobile-apps", "Mobile apps"], ["/domains", "School domains"], ["/fees", "Fees"], ["/attendance", "Attendance"], ["/timetable", "Timetable"],
  ["/discipline", "Discipline"], ["/communications", "Messages"], ["/analytics", "Analytics"], ["/uneb", "UNEB readiness and candidate setup"],
  ["/staff-access", "Staff access"], ["/subscription", "Subscription"], ["/grading-profile", "Grading profile"],
]

for (const [path, heading] of PAGES) {
  test(`${path} loads and fits a phone`, async ({ page }) => {
    await page.setViewportSize({ width: 390, height: 844 })
    await setup(page, "admin", routes)
    await page.goto(url("admin", path))
    await expect(page.getByRole("heading", { level: 1, name: heading })).toBeVisible()
    await expectNoSidewaysScroll(page)
  })
}

test("adding a student validates the phone number", async ({ page }) => {
  const calls = await setup(page, "admin", { ...routes, "POST /api/admin/students": {} })
  await page.goto(url("admin", "/students"))
  await page.getByRole("button", { name: "Add student" }).click()
  const panel = page.getByRole("dialog", { name: "Add student" })
  await panel.getByLabel("Name", { exact: true }).fill("Brian")
  await panel.getByLabel("Class", { exact: true }).fill("S1")
  await panel.getByLabel("Parent phone").fill("0700")
  await panel.getByRole("button", { name: "Add student" }).click()
  await expect(panel.getByRole("alert")).toContainText("+2567")
  await panel.getByLabel("Parent phone").fill("+256700000009")
  await panel.getByRole("button", { name: "Add student" }).click()
  await expect(panel).toBeHidden()
  expect(made(calls, "POST", "/api/admin/students")).toHaveLength(1)
})

test("submissions are approved from the side-by-side review", async ({ page }) => {
  const calls = await setup(page, "admin", { ...routes, "POST /api/admin/submissions/4/approve": {} })
  await page.goto(url("admin", "/submissions"))
  await page.getByRole("button", { name: "Review S1 Maths" }).click()
  await page.getByRole("button", { name: "Approve" }).click()
  await expect(page.getByText("Submission approved.")).toBeVisible()
  expect(made(calls, "POST", "/api/admin/submissions/4/approve")).toHaveLength(1)
})

test("old tool routes redirect", async ({ page }) => {
  await setup(page, "admin", routes)
  await page.goto(url("admin", "/student-tools"))
  await expect(page).toHaveURL(/\/students$/)
})
