export const DEFAULT_PRESET = {
  pass_mark: 50,
  outcome_type: "letter",
  rounding: { decimals: 0, method: "half_up" },
  components: [
    { name: "Continuous assessment", max_score: 100, weight_percent: 20, standalone: false },
    { name: "Exam", max_score: 100, weight_percent: 80, standalone: false },
  ],
  bands: [
    { label: "A", min_percent: 80, max_percent: 100 },
    { label: "B", min_percent: 65, max_percent: 79.99 },
    { label: "C", min_percent: 50, max_percent: 64.99 },
    { label: "F", min_percent: 0, max_percent: 49.99 },
  ],
}

export const SETTING_LABELS = {
  components: "Assessment components",
  bands: "Grade bands",
  outcome_type: "Outcome type",
  division_rules: "Division rules",
  subject_rules: "Subject rules",
  pass_mark: "Pass mark",
  rounding: "Rounding",
  missing_mark_policy: "Missing mark policy",
  report_fields: "Report card fields",
  ranking_rules: "Ranking rules",
  release_rules: "Release rules",
  export_layouts: "Export layouts",
  attendance_mode: "Attendance mode",
}

export const weightTotal = (components = []) =>
  components.filter((c) => !c.standalone).reduce((sum, c) => sum + Number(c.weight_percent || 0), 0)

/** Client-side copy of the server's checks, so problems show while editing. */
export function validateDraft(data) {
  const problems = []
  if (!data || typeof data !== "object" || Array.isArray(data)) return ["Settings must be a JSON object."]
  if (!Object.keys(data).length) problems.push("Add at least one setting.")
  const unknown = Object.keys(data).filter((key) => !SETTING_LABELS[key])
  if (unknown.length) problems.push(`Unknown setting: ${unknown.join(", ")}.`)
  if ("components" in data) {
    const rows = Array.isArray(data.components) ? data.components : []
    if (!rows.length) problems.push("Add at least one component.")
    if (rows.some((c) => !String(c.name || "").trim())) problems.push("Every component needs a name.")
    const names = rows.map((c) => String(c.name || "").trim().toLowerCase())
    if (new Set(names).size !== names.length) problems.push("Component names must be unique.")
    if (rows.some((c) => !(Number(c.max_score) > 0))) problems.push("Maximum scores must be above 0.")
    if (rows.length && Math.abs(weightTotal(rows) - 100) > 0.01) problems.push(`Weights total ${weightTotal(rows)}%, not 100%.`)
  }
  if ("bands" in data) {
    const rows = Array.isArray(data.bands) ? data.bands : []
    if (!rows.length) return [...problems, "Add at least one grade band."]
    if (rows.some((b) => !String(b.label || "").trim())) problems.push("Every band needs a label.")
    const labels = rows.map((b) => String(b.label || "").trim().toLowerCase())
    if (new Set(labels).size !== labels.length) problems.push("Band labels must be unique.")
    const sorted = [...rows].sort((a, b) => Number(a.min_percent) - Number(b.min_percent))
    if (sorted.some((b) => Number(b.min_percent) > Number(b.max_percent))) problems.push("A band starts above where it ends.")
    if (Number(sorted[0].min_percent) !== 0 || Number(sorted.at(-1).max_percent) !== 100) problems.push("Bands must cover 0 to 100.")
    for (let i = 1; i < sorted.length; i += 1) {
      const gap = Number(sorted[i].min_percent) - Number(sorted[i - 1].max_percent)
      if (gap <= 0) problems.push(`Bands ${sorted[i - 1].label} and ${sorted[i].label} overlap.`)
      else if (Number(gap.toFixed(4)) > 0.011) problems.push(`Gap between bands ${sorted[i - 1].label} and ${sorted[i].label}.`)
    }
  }
  return problems
}

/** Same arithmetic as POST /grading/preview, applied to the unsaved draft. */
export function previewScore(data, scores) {
  const components = (data?.components || []).filter((c) => !c.standalone)
  if (!components.length) return null
  let total = 0
  for (const component of components) {
    const raw = scores[component.name]
    if (raw === undefined || raw === "") return null
    const value = Number(raw)
    if (!Number.isFinite(value) || value < 0 || value > Number(component.max_score)) return null
    total += (value / Number(component.max_score)) * Number(component.weight_percent)
  }
  const factor = 10 ** Number(data.rounding?.decimals || 0)
  const percent = Math.round((total + Number.EPSILON) * factor) / factor
  const band = (data.bands || []).find((b) => Number(b.min_percent) <= percent && percent <= Number(b.max_percent))
  return { percent, grade: band?.label ?? null }
}

export function parseSettings(text) {
  try {
    const data = JSON.parse(text)
    if (!data || typeof data !== "object" || Array.isArray(data)) return { error: "Settings must be a JSON object." }
    return { data }
  } catch (error) {
    return { error: `Invalid JSON: ${error.message}` }
  }
}
