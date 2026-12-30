import test from "node:test"
import assert from "node:assert/strict"
import { createApiClient } from "../src/index.js"

test("independent app clients do not overwrite one another's sessions", async () => {
  const values = new Map()
  globalThis.window = {
    localStorage: {
      getItem: (key) => values.has(key) ? values.get(key) : null,
      setItem: (key, value) => values.set(key, String(value)),
      removeItem: (key) => values.delete(key),
    },
  }

  try {
    const parent = createApiClient({
      baseUrl: "http://localhost:8000",
      tokenStorageKey: "edulink_parent_token",
      userStorageKey: "edulink_parent_user",
      isNativePlatform: () => false,
    })
    const admin = createApiClient({
      baseUrl: "http://localhost:8000",
      tokenStorageKey: "edulink_admin_token",
      userStorageKey: "edulink_admin_user",
      isNativePlatform: () => false,
    })

    await parent.initialize()
    await admin.initialize()
    await parent.setSession("parent-jwt", { role: "parent" })
    await admin.setSession("admin-jwt", { role: "admin" })

    assert.equal(parent.getToken(), "parent-jwt")
    assert.equal(admin.getToken(), "admin-jwt")
    assert.deepEqual(parent.getStoredUser(), { role: "parent" })
    assert.deepEqual(admin.getStoredUser(), { role: "admin" })

    await parent.clearSession()
    assert.equal(parent.getToken(), null)
    assert.equal(admin.getToken(), "admin-jwt")
  } finally {
    delete globalThis.window
  }
})

test("client refuses missing or shared-identity storage keys", () => {
  assert.throws(() => createApiClient({ baseUrl: "", tokenStorageKey: "", userStorageKey: "user" }))
})
