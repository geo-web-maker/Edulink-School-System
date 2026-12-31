import { expect } from "@playwright/test"

export const PORTS = { parent: 5173, teacher: 5174, admin: 5175, superadmin: 5176 }
export const url = (app, path) => `http://127.0.0.1:${PORTS[app]}${path}`

/**
 * Seed a signed-in session and mock the API.
 * routes: { "GET /api/path": body | (request) => body | { status, body } }
 * Returns the list of requests made, for assertions.
 */
export async function setup(page, app, routes, user = {}) {
  await page.addInitScript(([role, stored]) => {
    localStorage.setItem(`edulink_${role}_token`, "test-token")
    localStorage.setItem(`edulink_${role}_user`, JSON.stringify(stored))
  }, [app, { id: 1, name: "Test User", role: app, ...user }])
  const calls = []
  await page.route("http://127.0.0.1:8000/**", async (route) => {
    const request = route.request()
    const { pathname, search } = new URL(request.url())
    const headers = { "access-control-allow-origin": "*", "access-control-allow-headers": "*", "access-control-allow-methods": "*" }
    if (request.method() === "OPTIONS") return route.fulfill({ status: 204, headers })
    let json = null
    try { json = request.postDataJSON() } catch { /* multipart or empty */ }
    calls.push({ method: request.method(), path: pathname, search, body: json })
    let reply = routes[`${request.method()} ${pathname}`]
    if (typeof reply === "function") reply = reply(request)
    if (reply === undefined) return route.fulfill({ status: 404, headers, contentType: "application/json", body: JSON.stringify({ detail: `Not mocked: ${pathname}` }) })
    const status = reply?.status && "body" in reply ? reply.status : 200
    const body = reply?.status && "body" in reply ? reply.body : reply
    return route.fulfill({ status, headers, contentType: "application/json", body: JSON.stringify(body) })
  })
  return calls
}

export async function expectNoSidewaysScroll(page) {
  await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)).toBeLessThanOrEqual(1)
}

export const made = (calls, method, path) => calls.filter((c) => c.method === method && c.path === path)
