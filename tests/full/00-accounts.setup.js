// Builds two schools from an empty database and signs in once per role through the real screens.
import { api, authFile, button, expect, field, mark, PEOPLE, saveState, sms, state, test, TERM, url, YEAR } from "./helpers.js"

test.describe.configure({ mode: "serial" })

test("create the superadmin", async () => {
  await api("POST", "/api/superadmin/bootstrap", { body: { bootstrap_key: "nope", ...PEOPLE.superadmin }, status: 403 })
  await api("POST", "/api/superadmin/bootstrap", { body: { bootstrap_key: "e2e-bootstrap", name: "Root", ...PEOPLE.superadmin } })
})

test("superadmin signs in with password and SMS code", async ({ page }) => {
  await page.goto(url("superadmin", "/login"))
  await field(page, "Username").fill(PEOPLE.superadmin.username)
  await field(page, "Password").fill("wrong-password")
  await button(page, "Continue").click()
  await expect(page.getByRole("alert")).toContainText("Invalid credentials")
  const since = mark()
  await field(page, "Password").fill(PEOPLE.superadmin.password)
  await button(page, "Continue").click()
  await field(page, "Verification code").fill(await sms(PEOPLE.superadmin.phone, since))
  await button(page, "Verify and sign in").click()
  await expect(page).toHaveURL(/\/schools$/)
  await page.context().storageState({ path: authFile("superadmin") })
})

test("enroll two schools through the screen", async ({ browser }) => {
  const context = await browser.newContext({ storageState: authFile("superadmin") })
  const page = await context.newPage()
  await page.goto(url("superadmin", "/schools"))
  await expect(page.getByText("No schools yet")).toBeVisible()
  for (const [school, admin, key] of [["Alpha School", PEOPLE.admin, "admin"], ["Beta School", PEOPLE.betaAdmin, "betaAdmin"]]) {
    const since = mark()
    await button(page, "Enroll school").click()
    const form = page.getByRole("dialog", { name: "Enroll school" })
    await field(form, "School name").fill(school)
    await field(form, "District").fill("Kampala")
    await field(form, "School admin name").fill(admin.name)
    await field(form, "School admin phone").fill(admin.phone)
    // Not needed on SQLite, but the form marks them required.
    await field(form, "Database name").fill("")
    await field(form, "Database connection string").fill("")
    await form.locator("form").evaluate((element) => element.querySelectorAll("[required]").forEach((input) => {
      if (!input.value) input.removeAttribute("required")
    }))
    await button(form, "Enroll school").click()
    await expect(page.getByText(`Enrolled ${school}`)).toBeVisible()
    saveState({ [`${key}Temp`]: await sms(admin.phone, since, /Temporary password: (\S+)/) })
  }
  const { body } = await api("GET", "/api/superadmin/schools", { token: JSON.parse(JSON.stringify(await page.evaluate(() => localStorage.getItem("edulink_superadmin_token")))) })
  const byName = Object.fromEntries(body.schools.map((s) => [s.name, s]))
  expect(byName["Alpha School"].slug).toBe("alpha-school")
  saveState({ alphaId: byName["Alpha School"].id, betaId: byName["Beta School"].id })
  const token = await page.evaluate(() => localStorage.getItem("edulink_superadmin_token"))
  for (const id of [byName["Alpha School"].id, byName["Beta School"].id]) {
    await api("PUT", `/api/superadmin/schools/${id}/subscription`, { token, body: { plan: "premium", status: "active", access_start: `${YEAR}-01-01`, access_end: `${YEAR + 1}-12-31`, grace_days: 7 } })
  }
  await context.close()
})

test("admin replaces the temporary password and signs in", async ({ page }) => {
  await page.goto(url("admin", "/login"))
  await expect(page.getByRole("heading", { name: /Alpha School Admin/ })).toBeVisible()
  const signIn = async (password) => {
    const since = mark()
    await field(page, "Phone number").fill(PEOPLE.admin.phone)
    await field(page, "Password").fill(password)
    await button(page, "Continue").click()
    await field(page, "Verification code").fill(await sms(PEOPLE.admin.phone, since))
    await button(page, "Verify and sign in").click()
  }
  await signIn(state().adminTemp)
  await field(page, "New password").fill("short")
  await field(page, "Confirm password").fill("short")
  await button(page, "Set password").click()
  await expect(page.getByRole("alert")).toContainText("at least 8")
  await field(page, "New password").fill(PEOPLE.admin.password)
  await field(page, "Confirm password").fill("something-else")
  await button(page, "Set password").click()
  await expect(page.getByRole("alert")).toContainText("don't match")
  await field(page, "Confirm password").fill(PEOPLE.admin.password)
  await button(page, "Set password").click()
  await expect(page.getByText("Password set.")).toBeVisible()
  await signIn(PEOPLE.admin.password)
  await expect(page).toHaveURL(/\/dashboard$/)
  await page.context().storageState({ path: authFile("admin") })
})

test("second school's admin, for the isolation tests", async ({ page }) => {
  const school_id = state().betaId
  const login = async (password) => {
    const since = mark()
    const first = await api("POST", "/api/admin/auth/login", { body: { phone: PEOPLE.betaAdmin.phone, password, school_id } })
    return (await api("POST", "/api/admin/auth/verify-2fa", { body: { pending_token: first.body.pending_token, otp: await sms(PEOPLE.betaAdmin.phone, since) } })).body
  }
  const changed = await login(state().betaAdminTemp)
  await api("POST", "/api/admin/auth/set-new-password", { body: { change_token: changed.change_token, new_password: PEOPLE.betaAdmin.password } })
  const { token } = await login(PEOPLE.betaAdmin.password)
  await page.goto(url("admin", "/login"))
  await page.evaluate((value) => localStorage.setItem("edulink_admin_token", value), token)
  await page.context().storageState({ path: authFile("betaAdmin") })
})

test.describe("admin adds the people", () => {
  test.use({ storageState: authFile("admin") })

  test("students, with phone validation and duplicates refused", async ({ page }) => {
    await page.goto(url("admin", "/students"))
    const add = async (name, className, phone, index = "") => {
      await button(page, "Add student").first().click()
      const form = page.getByRole("dialog", { name: "Add student" })
      await field(form, "Name").fill(name)
      await field(form, "Class").fill(className)
      await field(form, "Parent phone").fill(phone)
      await field(form, "UNEB index number (S3, S4, S6)").fill(index)
      await button(form, "Add student").click()
      return form
    }
    let form = await add("Bad Phone", "S4", "0700000000")
    await expect(form.getByRole("alert")).toContainText("+2567")
    await button(form, "Close").click()
    for (const [name, className, phone, index] of [
      ["Amina Nakato", "S4", PEOPLE.parent.phone, "U0001/001"],
      ["Brian Okello", "S4", PEOPLE.otherParent.phone, "U0001/002"],
    ]) {
      form = await add(name, className, phone, index)
      await expect(form).toBeHidden()
      await expect(page.getByRole("cell", { name })).toBeVisible()
    }
    form = await add("Amina Nakato", "S4", PEOPLE.parent.phone)
    await expect(form.getByRole("alert")).toBeVisible()
  })

  test("a teacher, their classes and class-teacher role", async ({ page }) => {
    await page.goto(url("admin", "/teachers"))
    const since = mark()
    await button(page, "Add teacher").first().click()
    const form = page.getByRole("dialog", { name: "Add teacher" })
    await field(form, "Name").fill(PEOPLE.teacher.name)
    await field(form, "Subject").fill(PEOPLE.teacher.subject)
    await field(form, "Phone").fill(PEOPLE.teacher.phone)
    await button(form, "Add teacher").click()
    await expect(page.getByText(`${PEOPLE.teacher.name} was created`)).toBeVisible()
    saveState({ teacherTemp: await sms(PEOPLE.teacher.phone, since, /(?:password|Password)[^:]*: (\S+)/) })

    await page.getByRole("button", { name: `Manage ${PEOPLE.teacher.name}` }).click()
    const manage = page.getByRole("dialog", { name: PEOPLE.teacher.name })
    await button(manage, "Add class").click()
    await field(manage, "Subject 1").fill(PEOPLE.teacher.subject)
    await field(manage, "Class 1").fill("S4")
    await button(manage, "Save subjects").click()
    await expect(manage.getByText("Subjects saved.")).toBeVisible()
    await field(manage, "Class (empty to clear)").fill("S4")
    await button(manage, "Save class teacher").click()
    await expect(manage.getByRole("alert")).toHaveCount(0)
  })
})

test("teacher replaces the temporary password and signs in", async ({ page }) => {
  await page.goto(url("teacher", "/login"))
  const signIn = async (password) => {
    const since = mark()
    await field(page, "Phone number").fill(PEOPLE.teacher.phone)
    await field(page, "Password").fill(password)
    await button(page, "Continue").click()
    await field(page, "Verification code").fill(await sms(PEOPLE.teacher.phone, since))
    await button(page, "Verify and sign in").click()
  }
  await signIn(state().teacherTemp)
  await field(page, "New password").fill(PEOPLE.teacher.password)
  await field(page, "Confirm password").fill(PEOPLE.teacher.password)
  await button(page, "Set password").click()
  await expect(page.getByText("Password set.")).toBeVisible()
  await signIn(PEOPLE.teacher.password)
  await expect(page).toHaveURL(/\/marks$/)
  await page.context().storageState({ path: authFile("teacher") })
})

test("parent signs in with an SMS code", async ({ page }) => {
  await page.goto(url("parent", "/login"))
  await expect(page.getByRole("heading", { name: "Alpha School" })).toBeVisible()
  const since = mark()
  await field(page, "Phone number").fill(PEOPLE.parent.phone)
  await button(page, "Send verification code").click()
  await field(page, "Verification code").fill("000000")
  await button(page, "Verify and sign in").click()
  await expect(page.getByRole("alert")).toContainText("Invalid")
  await field(page, "Verification code").fill(await sms(PEOPLE.parent.phone, since))
  await button(page, "Verify and sign in").click()
  await expect(page).toHaveURL(/\/home$/)
  await expect(page.getByRole("heading", { name: "Amina Nakato" })).toBeVisible()
  await expect(page.getByRole("heading", { name: "Brian Okello" })).toHaveCount(0)
  await page.context().storageState({ path: authFile("parent") })
  saveState({ ready: true, term: TERM })
})
