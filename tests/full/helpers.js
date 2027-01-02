import fs from "node:fs"
import path from "node:path"
import { test as base, expect, request as playwrightRequest } from "@playwright/test"

export { expect }
export const API = "http://127.0.0.1:8000"
const RUN = path.resolve("test-results/full-run")
const LOG = path.join(RUN, "api.log")
const STATE = path.join(RUN, "state.json")
const PORTS = { parent: 5173, teacher: 5174, admin: 5175, superadmin: 5176 }

export const url = (app, route = "/") => `http://127.0.0.1:${PORTS[app]}${route}`
export const authFile = (who) => path.join(RUN, `auth-${who}.json`)
export const YEAR = new Date().getFullYear()
export const TERM = `Term ${Math.min(3, Math.floor(new Date().getMonth() / 4) + 1)}`

export const PEOPLE = {
  superadmin: { username: "root", password: "Superadmin-pass-123", phone: "+256700000001" },
  admin: { name: "Ann Admin", phone: "+256701000001", password: "Admin-pass-123" },
  betaAdmin: { name: "Ben Admin", phone: "+256701000002", password: "Admin-pass-123" },
  teacher: { name: "Tom Teacher", phone: "+256702000001", password: "Teacher-pass-123", subject: "Mathematics" },
  parent: { phone: "+256703000001" },
  otherParent: { phone: "+256703000002" },
}

export const saveState = (patch) => fs.writeFileSync(STATE, JSON.stringify({ ...state(), ...patch }, null, 2))
export function state() {
  try { return JSON.parse(fs.readFileSync(STATE, "utf8")) } catch { return {} }
}

// -- SMS ------------------------------------------------------------------------

/** Where the API log ends now; pass it to sms() to see only newer messages. */
export const mark = () => (fs.existsSync(LOG) ? fs.statSync(LOG).size : 0)

export async function sms(phone, since, pattern = /is (\d{6})/) {
  let found
  await expect.poll(() => {
    const lines = fs.readFileSync(LOG).subarray(since).toString().split("\n")
    const text = lines.filter((line) => line.includes(`[SMS MOCK] To ${phone}:`)).join("\n")
    found = [...text.matchAll(new RegExp(pattern, "g"))].at(-1)?.[1]
    return Boolean(found)
  }, { message: `no SMS to ${phone} matching ${pattern}`, timeout: 15_000 }).toBe(true)
  return found
}

// -- API ------------------------------------------------------------------------

export async function api(method, route, { token, body, status } = {}) {
  const context = await playwrightRequest.newContext()
  const response = await context.fetch(`${API}${route}`, {
    method,
    headers: token ? { Authorization: `Bearer ${token}` } : {},
    data: body,
  })
  const json = await response.json().catch(() => null)
  await context.dispose()
  if (status === undefined) expect(response.ok(), `${method} ${route} -> ${response.status()} ${JSON.stringify(json)}`).toBe(true)
  else if (status !== "any") expect(response.status(), `${method} ${route}`).toBe(status)
  return { status: response.status(), body: json }
}

/** The signed-in token a UI session stored. */
export function tokenOf(who) {
  const saved = JSON.parse(fs.readFileSync(authFile(who), "utf8"))
  const key = `edulink_${who === "betaAdmin" ? "admin" : who}_token`
  for (const origin of saved.origins) {
    const item = origin.localStorage.find((entry) => entry.name === key)
    if (item) return item.value
  }
  throw new Error(`No token saved for ${who}`)
}

// -- Pages ----------------------------------------------------------------------

/** Every test fails on an uncaught page error or an unexpected server crash. */
export const test = base.extend({
  page: async ({ page }, use) => {
    const problems = []
    page.on("pageerror", (error) => problems.push(`page error: ${error.message}`))
    page.on("response", (response) => {
      if (response.status() === 500) problems.push(`500 from ${response.request().method()} ${response.url()}`)
    })
    await use(page)
    expect(problems).toEqual([])
  },
})

export const panel = (page, name) => page.getByRole("dialog", name ? { name } : undefined)
export const row = (page, table, text) => page.getByRole("table", { name: table }).getByRole("row").filter({ hasText: text })
export const heading = (page, name) => page.getByRole("heading", { level: 1, name })
export const button = (scope, name) => scope.getByRole("button", { name, exact: true })
export const field = (scope, label) => scope.getByLabel(label, { exact: true })

export async function noSidewaysScroll(page) {
  const extra = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)
  expect(extra, "page scrolls sideways").toBeLessThanOrEqual(1)
}
