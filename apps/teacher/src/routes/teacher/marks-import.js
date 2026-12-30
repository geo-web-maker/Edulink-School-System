const normalize = (value) => String(value ?? "").trim().toLowerCase().replace(/\s+/g, " ")
const compact = (value) => normalize(value).replace(/[^a-z0-9]/g, "")

const NAME_HEADERS = new Set(["student", "student name", "name", "learner", "learner name"])
const INDEX_HEADERS = new Set(["index", "index no", "index number", "uneb index", "uneb index number", "registration number"])

function componentHeaderIndex(headers, componentName) {
  const wanted = compact(componentName)
  return headers.findIndex((value) => compact(value) === wanted)
}

function studentLookup(students) {
  const byName = new Map()
  const byIndex = new Map()
  for (const student of students) {
    byName.set(normalize(student.name), student)
    if (student.index_number) byIndex.set(compact(student.index_number), student)
  }
  return { byName, byIndex }
}

function resolveStudent(identifier, lookups, preferred = "auto") {
  const value = String(identifier ?? "").trim()
  if (!value) return null
  const indexMatch = lookups.byIndex.get(compact(value))
  if (preferred === "index") return indexMatch || null
  const nameMatch = lookups.byName.get(normalize(value))
  if (preferred === "name") return nameMatch || null
  return nameMatch || indexMatch || null
}

/** Parse rows from a SheetJS array-of-arrays into safe, preview-only row data. */
export function parseImportedMarks(matrix, students, components) {
  if (!Array.isArray(matrix) || matrix.length === 0) return []
  const rows = matrix.map((row) => Array.isArray(row) ? row : [row])
  const first = rows[0].map((cell) => String(cell ?? "").trim())
  const nameCol = first.findIndex((v) => NAME_HEADERS.has(normalize(v)))
  const indexCol = first.findIndex((v) => INDEX_HEADERS.has(normalize(v)))
  const hasHeader = nameCol >= 0 || indexCol >= 0
  const headers = hasHeader ? first : []
  const data = hasHeader ? rows.slice(1) : rows
  const identifierCol = hasHeader ? (nameCol >= 0 ? nameCol : indexCol) : 0
  const identifierType = hasHeader ? (nameCol >= 0 ? "name" : "index") : "auto"
  const componentColumns = components.map((component, index) => {
    const found = hasHeader ? componentHeaderIndex(headers, component.name) : -1
    return { component, column: found >= 0 ? found : (hasHeader ? -1 : index + 1) }
  })
  const lookups = studentLookup(students)

  return data.map((cells, rowIndex) => {
    const identifier = cells[identifierCol]
    const student = resolveStudent(identifier, lookups, identifierType)
    const scores = {}
    const errors = []
    for (const { component, column } of componentColumns) {
      if (column < 0) continue
      const raw = cells[column]
      if (raw === undefined || raw === null || String(raw).trim() === "") continue
      const score = Number(String(raw).trim().replace(/,/g, ""))
      if (!Number.isFinite(score) || score < 0 || score > Number(component.max_score)) {
        errors.push(`${component.name} must be between 0 and ${component.max_score}`)
      } else {
        scores[component.name] = score
      }
    }
    const status = !student ? "Name not found" : errors.length ? "Out of range" : "Ready"
    return {
      row: rowIndex + (hasHeader ? 2 : 1),
      identifier: String(identifier ?? ""),
      studentId: student?.id ?? null,
      studentName: student?.name ?? "—",
      scores,
      status,
      errors,
    }
  }).filter((row) => row.identifier || Object.keys(row.scores).length)
}

/** Paste supports named/indexed rows, plus the guide's row-order single-column paste. */
export function parsePastedMarks(text, students, components, startIndex = 0) {
  const trimmed = String(text ?? "").trim()
  if (!trimmed) return []
  const delimiter = trimmed.includes("\t") ? "\t" : ","
  const matrix = trimmed.split(/\r?\n/).map((line) => line.split(delimiter).map((cell) => cell.trim()))
  const rows = parseImportedMarks(matrix, students, components)
  if (rows.some((row) => row.status !== "Name not found") || matrix[0].length > 1 &&
      (NAME_HEADERS.has(normalize(matrix[0][0])) || INDEX_HEADERS.has(normalize(matrix[0][0])))) {
    return rows
  }
  // Headerless mark-only paste: preserve row order from the focused grid row.
  return matrix.map((cells, index) => {
    const scores = {}
    components.forEach((component, componentIndex) => {
      const raw = cells[componentIndex]
      if (raw === undefined || String(raw).trim() === "") return
      const score = Number(String(raw).trim())
      if (Number.isFinite(score) && score >= 0 && score <= Number(component.max_score)) scores[component.name] = score
    })
    const student = students[startIndex + index]
    return { row: index + 1, studentId: student?.id ?? null,
      studentName: student?.name ?? "—", scores,
      status: student && Object.keys(scores).length ? "Ready" : "Name not found", errors: [] }
  }).filter((row) => row.studentId !== null)
}
