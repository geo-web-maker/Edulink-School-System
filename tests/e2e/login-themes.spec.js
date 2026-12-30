import { expect, test } from "@playwright/test"

const apps = [
  { name: "parent", port: 5173, heading: "alpha-school" },
  { name: "teacher", port: 5174, heading: "Teacher" },
  { name: "admin", port: 5175, heading: "Admin" },
  { name: "superadmin", port: 5176, heading: "EduLink Superadmin" },
]

for (const app of apps) {
  for (const theme of ["light", "dark"]) {
    test(`${app.name} login renders in ${theme} theme on desktop and mobile`, async ({ page }) => {
      await page.route(/\/api\/schools\/branding\?slug=alpha-school/, async (route) => {
        await route.fulfill({
          status: 200,
          contentType: "application/json",
          body: JSON.stringify({
            school_id: 1,
            name: "Alpha School",
            primary_color: "#164e63",
            secondary_color: "#0f766e",
            logo_url: null,
          }),
        })
      })

      await page.setViewportSize({ width: 1440, height: 1000 })
      await page.goto(`http://127.0.0.1:${app.port}/login`)
      const themeControl = page.getByRole("combobox", { name: "Colour theme" })
      await expect(themeControl).toBeVisible()
      await themeControl.selectOption(theme)
      await expect(page.locator("html")).toHaveAttribute("data-theme", theme)
      if (app.name === "parent") {
        await expect(page.getByRole("heading", { name: "Alpha School" })).toBeVisible()
      } else {
        await expect(page.getByRole("heading").first()).toBeVisible()
      }
      await page.screenshot({ path: `test-results/screenshots/${app.name}-${theme}-desktop.png`, fullPage: true })

      await page.setViewportSize({ width: 390, height: 844 })
      await expect(themeControl).toBeVisible()
      await expect(page.getByRole("heading").first()).toBeVisible()
      await page.screenshot({ path: `test-results/screenshots/${app.name}-${theme}-mobile.png`, fullPage: true })
    })
  }
}
