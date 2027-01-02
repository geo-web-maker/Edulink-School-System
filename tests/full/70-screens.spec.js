// Every screen of every app, on a desktop and a phone: it opens, has a title, fits, and logs no errors.
import { authFile, expect, noSidewaysScroll, test, url } from "./helpers.js"

const SCREENS = {
  admin: ["dashboard", "students", "teachers", "submissions", "settings", "mobile-apps", "domains", "fees", "attendance", "timetable", "discipline", "communications", "analytics", "uneb", "staff-access", "subscription", "grading-profile", "app-center"],
  teacher: ["marks", "notes", "profile", "attendance", "discipline", "timetable", "messages", "analytics", "uneb", "app-center"],
  superadmin: ["schools", "mobile-builds", "subscriptions", "grading", "diagnostics", "app-center"],
  parent: ["home", "messages", "app-center"],
}
const SIZES = { desktop: { width: 1440, height: 900 }, phone: { width: 390, height: 844 } }

for (const [app, screens] of Object.entries(SCREENS)) {
  test.describe(app, () => {
    test.use({ storageState: authFile(app) })
    for (const [size, viewport] of Object.entries(SIZES)) {
      for (const screen of screens) {
        test(`${screen} on ${size}`, async ({ page }) => {
          const failed = []
          page.on("console", (message) => { if (message.type() === "error") failed.push(message.text()) })
          await page.setViewportSize(viewport)
          await page.goto(url(app, `/${screen}`))
          await expect(page).toHaveURL(new RegExp(`/${screen}$`))
          await expect(page.locator(".page-title").first()).toBeVisible()
          await page.waitForLoadState("networkidle")
          await noSidewaysScroll(page)
          await expect(page.getByRole("alert")).toHaveCount(0)
          expect(failed).toEqual([])
          await page.screenshot({ path: `test-results/full-screens/${app}-${screen}-${size}.png`, fullPage: true })
        })
      }
    }
  })
}

for (const app of ["admin", "teacher", "superadmin"]) {
  test.describe(`${app} phone navigation`, () => {
    test.use({ storageState: authFile(app), viewport: SIZES.phone })
    test("the More sheet reaches the other pages", async ({ page }) => {
      await page.goto(url(app, "/app-center"))
      const tabs = page.getByRole("navigation", { name: "Mobile navigation" })
      await tabs.getByRole("button", { name: "More" }).click()
      await page.getByRole("dialog", { name: "More pages" }).getByRole("link", { name: "App Center" }).click()
      await expect(page).toHaveURL(/\/app-center$/)
    })
  })
}
