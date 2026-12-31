import test from "node:test"
import assert from "node:assert/strict"
import { errorMessage, formatBytes, matchesSearch, parseTable, shortDate, titleCase, todayIso, ugx, uniqueSorted } from "../src/logic/format.js"

test("money, labels, dates and sizes", () => {
  assert.equal(ugx(1500000), "UGX 1,500,000")
  assert.equal(ugx(null), "UGX 0")
  assert.equal(titleCase("mobile_money"), "Mobile money")
  assert.equal(shortDate("2027-01-05T10:00:00"), "2027-01-05")
  assert.equal(shortDate(null), "—")
  assert.equal(todayIso(new Date(2027, 0, 5)), "2027-01-05")
  assert.equal(formatBytes(2048), "2.0 KB")
  assert.equal(formatBytes(0), "—")
})

test("search and unique sorting", () => {
  assert.ok(matchesSearch({ name: "Alpha School" }, "alp", ["name"]))
  assert.ok(!matchesSearch({ name: "Alpha" }, "beta", ["name"]))
  assert.deepEqual(uniqueSorted(["S10", "S2", "", "S2"]), ["S2", "S10"])
})

test("server error shapes become one readable message", () => {
  assert.equal(errorMessage({ body: { detail: "Nope" } }), "Nope")
  assert.equal(errorMessage({ body: { detail: [{ msg: "a" }, { msg: "b" }] } }), "a; b")
  assert.equal(errorMessage({ body: { detail: { message: "Blocked" } } }), "Blocked")
  assert.equal(errorMessage(new Error("Offline")), "Offline")
})

test("pasted CSV and TSV rows use normalized headers", () => {
  assert.deepEqual(parseTable('Name,Class Name\n"Okello, Brian",S1'), [{ name: "Okello, Brian", class_name: "S1" }])
  assert.deepEqual(parseTable("name\tparent phone\nAmina\t+256700000000"), [{ name: "Amina", parent_phone: "+256700000000" }])
  assert.deepEqual(parseTable("name"), [])
})
