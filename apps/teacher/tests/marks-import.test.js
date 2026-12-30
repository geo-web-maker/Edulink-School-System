import test from "node:test"
import assert from "node:assert/strict"
import { parseImportedMarks, parsePastedMarks } from "../src/routes/teacher/marks-import.js"

const students = [
  { id: 1, name: "Alice Namusoke", index_number: "U001" },
  { id: 2, name: "Brian  Okello", index_number: "U002" },
]
const components = [
  { name: "CA", max_score: 30 },
  { name: "Exam", max_score: 70 },
]

test("import matches names case-insensitively and ignores extra spacing", () => {
  const rows = parseImportedMarks([
    ["Student Name", "CA", "Exam"],
    [" alice   namusoke ", "24", "58"],
  ], students, components)
  assert.equal(rows[0].studentId, 1)
  assert.equal(rows[0].status, "Ready")
  assert.deepEqual(rows[0].scores, { CA: 24, Exam: 58 })
})

test("import matches UNEB index and flags out-of-range scores", () => {
  const rows = parseImportedMarks([
    ["Index Number", "CA", "Exam"],
    ["U002", "31", "40"],
  ], students, components)
  assert.equal(rows[0].studentId, 2)
  assert.equal(rows[0].status, "Out of range")
  assert.match(rows[0].errors[0], /CA/)
})

test("unmatched students are previewed, not silently mapped by row", () => {
  const rows = parseImportedMarks([
    ["Student", "CA", "Exam"],
    ["Unknown Learner", "10", "20"],
  ], students, components)
  assert.equal(rows[0].status, "Name not found")
  assert.equal(rows[0].studentId, null)
})

test("headerless import requires an identifier column and validates numeric input", () => {
  const rows = parseImportedMarks([["U001", "0", "58.5"]], students, components)
  assert.equal(rows[0].status, "Ready")
  assert.deepEqual(rows[0].scores, { CA: 0, Exam: 58.5 })
})

test("pasting a mark-only block starts at the focused row", () => {
  const rows = parsePastedMarks("12\t55\n24\t60", students, components, 0)
  assert.equal(rows[0].studentId, 1)
  assert.equal(rows[1].studentId, 2)
  assert.deepEqual(rows[1].scores, { CA: 24, Exam: 60 })
})
