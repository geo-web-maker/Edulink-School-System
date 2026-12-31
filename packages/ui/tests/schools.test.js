import test from "node:test"
import assert from "node:assert/strict"
import { cycles, handoffUrl, subscriptionSummary } from "../src/logic/schools.js"

const now = new Date(2027, 0, 10, 15, 0)
const key = (school) => subscriptionSummary(school, now).key

test("subscription states", () => {
  assert.equal(key({ status: "suspended", access_end: "2030-01-01" }), "suspended")
  assert.equal(key({}), "open")
  assert.equal(key({ access_end: "nonsense" }), "invalid")
  assert.equal(key({ access_end: "2027-01-09" }), "expired")
  assert.equal(key({ access_end: "2027-01-10" }), "expiring")
  assert.equal(key({ access_end: "2027-01-24" }), "expiring")
  assert.equal(key({ access_end: "2027-01-25" }), "active")
  assert.equal(subscriptionSummary({ access_end: "2027-01-11" }, now).label, "Expires in 1 day")
})

test("school cycles", () => {
  assert.equal(cycles({ offers_o_level: true, offers_a_level: true }), "O-level, A-level")
  assert.equal(cycles({}), "")
})

test("handoff URL supports per-school domains and keeps the code in the fragment", () => {
  assert.equal(handoffUrl("https://admin.{slug}.edulink.example/", { slug: "alpha" }, "a b", "http://x.test"), "https://admin.alpha.edulink.example/handoff#code=a%20b")
  assert.equal(handoffUrl("/", { slug: "alpha" }, "c", "http://x.test"), "http://x.test/handoff#code=c")
  assert.equal(handoffUrl("http://localhost:5175", {}, "c", "http://x.test"), "http://localhost:5175/handoff#code=c")
})
