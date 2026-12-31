export const ugx = (value) => `UGX ${Number(value || 0).toLocaleString("en-UG")}`

export const titleCase = (value) => {
  const text = String(value ?? "").replaceAll("_", " ").trim()
  return text ? text[0].toUpperCase() + text.slice(1) : ""
}

export const shortDate = (value) => (value ? String(value).slice(0, 10) : "—")

export const todayIso = (now = new Date()) =>
  `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, "0")}-${String(now.getDate()).padStart(2, "0")}`

export const TERMS = ["Term 1", "Term 2", "Term 3"]

export const formatBytes = (value) => {
  const bytes = Number(value)
  if (!Number.isFinite(bytes) || bytes <= 0) return "—"
  if (bytes < 1024) return `${bytes} B`
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`
}

export function matchesSearch(row, query, keys) {
  const needle = String(query || "").trim().toLowerCase()
  if (!needle) return true
  return keys.some((key) => String(row?.[key] ?? "").toLowerCase().includes(needle))
}

export const uniqueSorted = (values) =>
  [...new Set(values.filter(Boolean))].sort((a, b) => String(a).localeCompare(String(b), undefined, { numeric: true }))

export function newClientId(prefix) {
  return globalThis.crypto?.randomUUID?.() || `${prefix}-${Date.now()}-${Math.random().toString(36).slice(2, 10)}`
}

export function errorMessage(error) {
  const detail = error?.body?.detail
  if (typeof detail === "string") return detail
  if (Array.isArray(detail)) return detail.map((item) => item.msg || JSON.stringify(item)).join("; ")
  if (detail) return detail.message || detail.detail || JSON.stringify(detail)
  return error?.message || "Something went wrong."
}

/** Minimal CSV/TSV parser for pasted spreadsheet rows. First line is the header. */
export function parseTable(text) {
  const lines = String(text || "").split(/\r?\n/).filter((line) => line.trim())
  if (lines.length < 2) return []
  const delimiter = lines[0].includes("\t") ? "\t" : ","
  const split = (line) => {
    const cells = []
    let cell = ""
    let quoted = false
    for (let i = 0; i < line.length; i += 1) {
      const ch = line[i]
      if (ch === '"') {
        if (quoted && line[i + 1] === '"') { cell += '"'; i += 1 } else quoted = !quoted
      } else if (ch === delimiter && !quoted) { cells.push(cell.trim()); cell = "" } else cell += ch
    }
    cells.push(cell.trim())
    return cells
  }
  const header = split(lines[0]).map((name) => name.toLowerCase().replace(/\s+/g, "_"))
  return lines.slice(1).map((line) => Object.fromEntries(split(line).map((cell, i) => [header[i] || `column_${i + 1}`, cell])))
}
