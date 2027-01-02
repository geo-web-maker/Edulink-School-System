import { authFile, button, expect, field, row, test, TERM, url } from "./helpers.js"

test.describe.configure({ mode: "serial" })

test.describe("bursar", () => {
  test.use({ storageState: authFile("admin") })
  const open = async (page, tab) => {
    await page.goto(url("admin", "/fees"))
    await field(page, "Term").selectOption(TERM)
    await button(page, tab).click()
  }

  test("sets a fee structure with an optional item", async ({ page }) => {
    await open(page, "Fee structure")
    for (const [i, name, amount, optional] of [[1, "Tuition", "500000", false], [2, "Lunch", "100000", true]]) {
      await button(page, "Add fee").click()
      await page.getByLabel(`Fee name ${i}`).fill(name)
      await page.getByLabel(`Amount ${i}`).fill(amount)
      if (optional) await page.getByRole("checkbox", { name: "Optional" }).nth(i - 1).check()
    }
    await button(page, "Save structure").click()
    await expect(page.getByText("Fee structure saved.")).toBeVisible()
  })

  test("records a payment and an adjustment", async ({ page }) => {
    await open(page, "Students")
    await page.getByRole("button", { name: "Open Amina Nakato" }).click()
    const side = page.getByRole("dialog", { name: "Amina Nakato" })
    await field(side, "Amount (UGX)").fill("200000")
    await field(side, "Transaction reference").fill("MM-1")
    await button(side, "Record payment").last().click()
    await expect(side.getByRole("status")).toBeVisible()
    await button(side, "Adjustment").click()
    await field(side, "Label").fill("Bursary")
    await field(side, "Amount (UGX, negative reduces the balance)").fill("-50000")
    await field(side, "Reason").fill("Scholarship")
    await button(side, "Add adjustment").click()
    await expect(side.getByText("Adjustment added.")).toBeVisible()
  })

  test("receipt PDF, receipt SMS, defaulter reminders", async ({ page }) => {
    await open(page, "Payments")
    const download = page.waitForEvent("download")
    await row(page, "Payments", "Amina Nakato").getByRole("button", { name: "PDF" }).click()
    await download
    await row(page, "Payments", "Amina Nakato").getByRole("button", { name: "SMS" }).click()
    await expect(page.getByText("Receipt SMS queued.")).toBeVisible()
    await button(page, "Defaulters").click()
    await expect(row(page, "Defaulters", "Amina Nakato")).toContainText("250,000")
    page.once("dialog", (dialog) => dialog.accept())
    await button(page, "Send reminders").click()
    await expect(page.getByText(/reminder\(s\) queued/)).toBeVisible()
    await button(page, "Overview").click()
    await expect(row(page, "By class", "S4")).toBeVisible()
  })

  test("voids a payment only with a reason", async ({ page }) => {
    await open(page, "Payments")
    await row(page, "Payments", "Amina Nakato").getByRole("button", { name: "Void" }).click()
    const form = page.getByRole("dialog", { name: /Void receipt/ })
    await field(form, "Reason").fill("Entered twice")
    await button(form, "Void payment").click()
    await expect(row(page, "Payments", "Amina Nakato")).toContainText("Voided")
  })
})

test.describe("parent", () => {
  test.use({ storageState: authFile("parent") })
  test("sees the ledger and chooses an optional fee", async ({ page }) => {
    await page.goto(url("parent", "/home"))
    await page.getByRole("link", { name: "Fees" }).click()
    await expect(page.getByText("Tuition")).toBeVisible()
    await page.getByRole("checkbox", { name: /Lunch/ }).check()
    await button(page, "Save optional choices").click()
    await expect(page.getByText("Optional fee choices saved.")).toBeVisible()
    await page.reload()
    await expect(page.getByRole("checkbox", { name: /Lunch/ })).toBeChecked()
  })
})
