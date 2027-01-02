// What must be refused: other schools, other roles, plan limits, disabled and deleted schools.
import { api, authFile, button, expect, field, mark, PEOPLE, state, test, tokenOf, url } from "./helpers.js"

test.describe.configure({ mode: "serial" })

const refused = async (method, route, token, codes, body) => {
  const answer = await api(method, route, { token, body, status: "any" })
  expect(codes, `${method} ${route} -> ${answer.status}`).toContain(answer.status)
}

test("no token, no data", async () => {
  for (const route of ["/api/admin/students", "/api/teacher/notes", "/api/parent/children", "/api/superadmin/schools"]) {
    await refused("GET", route, undefined, [401, 403])
  }
})

test("a token only works for its own role", async () => {
  for (const [who, route] of [["teacher", "/api/admin/students"], ["parent", "/api/admin/students"], ["parent", "/api/teacher/notes"], ["admin", "/api/superadmin/schools"], ["teacher", "/api/parent/children"]]) {
    await refused("GET", route, tokenOf(who), [401, 403])
  }
})

test("one school never sees or changes another's records", async () => {
  const alpha = (await api("GET", "/api/admin/students", { token: tokenOf("admin") })).body.students
  const beta = (await api("GET", "/api/admin/students", { token: tokenOf("betaAdmin") })).body.students
  expect(alpha.length).toBeGreaterThan(0)
  expect(beta).toEqual([])
  const target = alpha[0]
  await refused("PUT", `/api/admin/students/${target.id}`, tokenOf("betaAdmin"), [403, 404], { name: "Hijacked", class_name: "S1", parent_phone: "+256703000099" })
  await refused("DELETE", `/api/admin/students/${target.id}`, tokenOf("betaAdmin"), [403, 404], { confirm_name: target.name })
})

const setPlan = (plan) => api("PUT", `/api/superadmin/schools/${state().betaId}/subscription`, {
  token: tokenOf("superadmin"), body: { plan, status: "active", access_end: "2099-01-01", grace_days: 7 },
})

const FEATURE_ROUTES = {
  attendance: "/api/admin/attendance/chronic",
  timetable: "/api/admin/periods",
  uneb: "/api/admin/uneb/readiness?class_name=S4&year=2027&term=Term%201",
  bursar: "/api/admin/bursar/overview?term=Term%201&year=2027",
  communications: "/api/admin/communications/summary",
  discipline: "/api/admin/discipline",
  analytics: "/api/admin/analytics/summary?term=Term%201&year=2027",
}
const PLANS = {
  basic_trial: ["attendance", "timetable", "uneb"],
  standard: ["attendance", "timetable", "uneb", "bursar", "communications", "discipline"],
  premium: Object.keys(FEATURE_ROUTES),
}

for (const [plan, included] of Object.entries(PLANS)) {
  test(`${plan}: exactly its features are open`, async () => {
    await setPlan(plan)
    for (const [feature, route] of Object.entries(FEATURE_ROUTES)) {
      const answer = await api("GET", route, { token: tokenOf("betaAdmin"), status: "any" })
      if (included.includes(feature)) expect(answer.status, `${plan} ${feature}`).toBe(200)
      else expect([402, 403], `${plan} ${feature}`).toContain(answer.status)
    }
  })
}

test("disable locks the school out, enable lets it back", async ({ browser }) => {
  const context = await browser.newContext({ storageState: authFile("superadmin") })
  const page = await context.newPage()
  await page.goto(url("superadmin", "/schools"))
  await page.getByRole("button", { name: "Manage Beta School" }).click()
  const side = page.getByRole("dialog", { name: "Beta School" })
  page.once("dialog", (dialog) => dialog.accept())
  await button(side, "Disable school").click()
  await expect(side.getByText("School disabled.")).toBeVisible()
  await refused("GET", "/api/admin/students", tokenOf("betaAdmin"), [401, 402, 403])
  await refused("POST", "/api/admin/auth/login", undefined, [401, 402, 403], { phone: PEOPLE.betaAdmin.phone, password: PEOPLE.betaAdmin.password, school_id: state().betaId })
  await button(side, "Enable school").click()
  await expect(side.getByText("School enabled.")).toBeVisible()
  await api("GET", "/api/admin/students", { token: tokenOf("betaAdmin") })
  await context.close()
})

test.describe("delete", () => {
  test.use({ storageState: authFile("superadmin") })
  test("needs the school disabled and its exact name, then removes only that school", async ({ page }) => {
    await refused("POST", `/api/superadmin/schools/${state().betaId}/delete`, tokenOf("superadmin"), [409], { confirm_name: "Beta School", without_backup: true })
    await page.goto(url("superadmin", "/schools"))
    await page.getByRole("button", { name: "Manage Beta School" }).click()
    const side = page.getByRole("dialog", { name: "Beta School" })
    page.once("dialog", (dialog) => dialog.accept())
    await button(side, "Disable school").click()
    await field(side, "Type Beta School to confirm").fill("beta")
    await expect(button(side, "Delete school")).toBeDisabled()
    await field(side, "Type Beta School to confirm").fill("Beta School")
    await side.getByRole("checkbox", { name: "Delete without a backup" }).check()
    await button(side, "Delete school").click()
    await expect(page.getByText("Deleted Beta School.")).toBeVisible()
    await expect(page.getByRole("cell", { name: "Beta School" })).toHaveCount(0)
    await expect(page.getByRole("cell", { name: "Alpha School" })).toBeVisible()
    await refused("GET", "/api/admin/students", tokenOf("betaAdmin"), [401, 403, 404])
    const alpha = await api("GET", "/api/admin/students", { token: tokenOf("admin") })
    expect(alpha.body.students.length).toBeGreaterThan(0)
  })
})

test("a revoked teacher is shut out at once", async () => {
  const admin = tokenOf("admin")
  const teachers = (await api("GET", "/api/admin/teachers", { token: admin })).body.teachers
  const tom = teachers.find((t) => t.name === PEOPLE.teacher.name)
  await api("POST", `/api/admin/teachers/${tom.id}/revoke`, { token: admin })
  await refused("GET", "/api/teacher/notes", tokenOf("teacher"), [401, 403])
  await api("POST", `/api/admin/teachers/${tom.id}/reactivate`, { token: admin })
})
