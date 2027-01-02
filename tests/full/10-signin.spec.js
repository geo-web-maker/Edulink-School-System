import { authFile, button, expect, field, mark, PEOPLE, sms, test, url } from "./helpers.js"

for (const app of ["admin", "teacher", "superadmin", "parent"]) {
  test(`${app}: protected pages send a signed-out visitor to sign in`, async ({ page }) => {
    await page.goto(url(app, "/app-center"))
    await expect(page).toHaveURL(/\/login$/)
  })
}

for (const app of ["admin", "teacher"]) {
  test(`${app}: wrong password is refused`, async ({ page }) => {
    await page.goto(url(app, "/login"))
    await field(page, "Phone number").fill(PEOPLE[app].phone)
    await field(page, "Password").fill("not-the-password")
    await button(page, "Continue").click()
    await expect(page.getByRole("alert")).toContainText("Invalid credentials")
  })
}

test("teacher cannot sign in to the admin app", async ({ page }) => {
  await page.goto(url("admin", "/login"))
  await field(page, "Phone number").fill(PEOPLE.teacher.phone)
  await field(page, "Password").fill(PEOPLE.teacher.password)
  await button(page, "Continue").click()
  await expect(page.getByRole("alert")).toContainText("Invalid credentials")
})

test("an unregistered parent gets no code and cannot get in", async ({ page }) => {
  await page.goto(url("parent", "/login"))
  await field(page, "Phone number").fill("+256709999999")
  await button(page, "Send verification code").click()
  await field(page, "Verification code").fill("123456")
  await button(page, "Verify and sign in").click()
  await expect(page.getByRole("alert")).toContainText("Invalid")
  await button(page, "Use a different phone number").click()
  await expect(field(page, "Phone number")).toBeVisible()
})

test("teacher resets a forgotten password", async ({ page }) => {
  await page.goto(url("teacher", "/login"))
  await button(page, "Forgot password?").click()
  await field(page, "Phone number").fill(PEOPLE.teacher.phone)
  const since = mark()
  await button(page, "Send reset code").click()
  await field(page, "Reset code").fill(await sms(PEOPLE.teacher.phone, since))
  await field(page, "New password").fill(PEOPLE.teacher.password)
  await field(page, "Confirm password").fill(PEOPLE.teacher.password)
  await button(page, "Reset password").click()
  await expect(page.getByText("Password reset.")).toBeVisible()
})

for (const [app, start] of [["admin", "/dashboard"], ["teacher", "/marks"], ["superadmin", "/schools"], ["parent", "/home"]]) {
  test.describe(`${app} session`, () => {
    test.use({ storageState: authFile(app) })
    test("survives a reload and ends on log out", async ({ page }) => {
      await page.goto(url(app, start))
      await page.reload()
      await expect(page).toHaveURL(new RegExp(`${start}$`))
      await page.getByRole("button", { name: "Log out" }).first().click()
      await expect(page).toHaveURL(/\/login$/)
    })
  })
}

test("the colour theme choice is kept", async ({ page }) => {
  await page.goto(url("admin", "/login"))
  await page.getByRole("combobox", { name: "Colour theme" }).selectOption("dark")
  await page.reload()
  await expect(page.locator("html")).toHaveAttribute("data-theme", "dark")
})
