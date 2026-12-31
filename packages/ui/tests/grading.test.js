import test from "node:test"
import assert from "node:assert/strict"
import { DEFAULT_PRESET, parseSettings, previewScore, validateDraft, weightTotal } from "../src/logic/grading.js"

const copy = () => structuredClone(DEFAULT_PRESET)

test("the default preset is valid", () => {
  assert.deepEqual(validateDraft(copy()), [])
  assert.equal(weightTotal(DEFAULT_PRESET.components), 100)
})

test("problems are reported while editing", () => {
  const weights = copy()
  weights.components[0].weight_percent = 10
  assert.match(validateDraft(weights).join(" "), /Weights total 90%/)
  const overlap = copy()
  overlap.bands[1].max_percent = 85
  assert.match(validateDraft(overlap).join(" "), /overlap/)
  const gap = copy()
  gap.bands[1].max_percent = 70
  assert.match(validateDraft(gap).join(" "), /Gap between bands/)
  assert.match(validateDraft({ colour: 1 }).join(" "), /Unknown setting: colour/)
  assert.deepEqual(validateDraft([]), ["Settings must be a JSON object."])
})

test("score preview weights components and picks a band", () => {
  assert.deepEqual(previewScore(copy(), { "Continuous assessment": "50", Exam: "90" }), { percent: 82, grade: "A" })
  assert.equal(previewScore(copy(), { Exam: "90" }), null)
  assert.equal(previewScore(copy(), { "Continuous assessment": "101", Exam: "90" }), null)
})

test("standalone components do not count", () => {
  const data = copy()
  data.components.push({ name: "Project", max_score: 10, weight_percent: 50, standalone: true })
  assert.deepEqual(validateDraft(data), [])
  assert.equal(previewScore(data, { "Continuous assessment": "100", Exam: "100" }).percent, 100)
})

test("JSON editor input", () => {
  assert.deepEqual(parseSettings('{"pass_mark":40}'), { data: { pass_mark: 40 } })
  assert.match(parseSettings("{").error, /Invalid JSON/)
  assert.match(parseSettings("[1]").error, /JSON object/)
})
