import test from "node:test"
import assert from "node:assert/strict"
import { APP_ROLES, getEnvironmentConfig, getOfflineDatabaseName, getRoleConfig, deriveApiBaseUrl } from "../src/index.js"

test("each role app has an independent token and user key", () => {
  assert.deepEqual(APP_ROLES, ["parent", "teacher", "admin", "superadmin"])
  const configs = APP_ROLES.map(getRoleConfig)
  assert.equal(new Set(configs.map((item) => item.tokenStorageKey)).size, APP_ROLES.length)
  assert.equal(new Set(configs.map((item) => item.userStorageKey)).size, APP_ROLES.length)
})

test("role environment config keeps the admin handoff destination", () => {
  const config = getEnvironmentConfig("superadmin", {
    VITE_API_URL: "https://api.example.test",
    VITE_SCHOOL_SLUG: "",
    VITE_ADMIN_APP_URL: "https://admin.example.test",
  })
  assert.equal(config.apiBaseUrl, "https://api.example.test")
  assert.equal(config.adminAppUrl, "https://admin.example.test")
})


test("offline databases are isolated by role, school and signed-in identity", () => {
  const parentA = getOfflineDatabaseName("parent", { role: "parent", phone: "+256700000001", school_id: 1 })
  const parentB = getOfflineDatabaseName("parent", { role: "parent", phone: "+256700000002", school_id: 1 })
  const parentOtherSchool = getOfflineDatabaseName("parent", { role: "parent", phone: "+256700000001", school_id: 2 })
  const teacherA = getOfflineDatabaseName("teacher", { role: "teacher", id: 1, school_id: 1 })
  assert.equal(new Set([parentA, parentB, parentOtherSchool, teacherA]).size, 4)
  assert.ok(!parentA.includes("256700000001"), "the IndexedDB database name should not expose the phone number")
  assert.equal(parentA, getOfflineDatabaseName("parent", { role: "parent", phone: "+256700000001", school_id: 1 }))
})


test("production role hostnames derive the matching API host without a school id in the bundle", () => {
  assert.equal(deriveApiBaseUrl("parent.greenhill.example"), "https://api.greenhill.example")
  assert.equal(deriveApiBaseUrl("teacher.school.example."), "https://api.school.example")
  assert.equal(deriveApiBaseUrl("admin.school.example"), "https://api.school.example")
  assert.equal(deriveApiBaseUrl("superadmin.edulink.example"), "https://api.edulink.example")
  assert.equal(deriveApiBaseUrl("unverified.example"), "")
  assert.equal(deriveApiBaseUrl("localhost"), "")
})
