import { useEffect, useMemo, useRef, useState } from "react"
import { Page } from "@edulink/ui"
import { api } from "../../lib/api"
import { queueWrite } from "../../lib/sync"
import { SkeletonGrid } from "../../components/Skeleton"
import { parseImportedMarks, parsePastedMarks } from "./marks-import.js"

const nowYear = new Date().getFullYear()
const clientId = () => globalThis.crypto?.randomUUID?.() || `marks-${Date.now()}-${Math.random().toString(36).slice(2)}`

export default function TeacherMarks() {
  const [assignments, setAssignments] = useState([])
  const [className, setClassName] = useState("")
  const [subject, setSubject] = useState("")
  const [term, setTerm] = useState("Term 1")
  const [year, setYear] = useState(nowYear)
  const [sheet, setSheet] = useState(null)
  const [students, setStudents] = useState([])
  const [components, setComponents] = useState([])
  const [scores, setScores] = useState({})
  const [dirty, setDirty] = useState({})
  const [comment, setComment] = useState("")
  const [status, setStatus] = useState("")
  const [loading, setLoading] = useState(false)
  const [preview, setPreview] = useState([])
  const [previewName, setPreviewName] = useState("")
  const [saving, setSaving] = useState(false)
  const fileInput = useRef(null)

  useEffect(() => {
    api("/api/teacher/marks-assignments")
      .then((data) => {
        const rows = data.assignments || []
        setAssignments(rows)
        if (rows.length) { setClassName(rows[0].class_name); setSubject(rows[0].subject) }
        else setStatus("No subject/class assignments are configured for your account. Ask your administrator to assign them.")
      })
      .catch((error) => setStatus(error.message || "Could not load your teaching assignments."))
  }, [])

  const loadSheet = async () => {
    if (!className || !subject || !term || !year) return
    setLoading(true); setStatus(""); setSheet(null); setPreview([])
    try {
      const query = new URLSearchParams({ class_name: className, subject, term, year: String(year) })
      const data = await api(`/api/teacher/marks-sheet?${query}`)
      const profileComponents = data.components?.length ? data.components : [{ name: "Mark", max_score: 100, weight_percent: 100 }]
      setSheet(data); setStudents(data.students || []); setComponents(profileComponents)
      const initial = {}
      for (const student of data.students || []) {
        initial[student.id] = {}
        for (const component of profileComponents) {
          const saved = data.components?.length ? student.scores?.[component.name] : student.mark
          initial[student.id][component.name] = saved === null || saved === undefined ? "" : String(saved)
        }
      }
      setScores(initial); setDirty({}); setComment("")
    } catch (error) {
      setStatus(error.message || "Could not load the marks sheet.")
    } finally { setLoading(false) }
  }

  useEffect(() => {
    if (className && subject) void loadSheet()
    // Intentional: fetch only when the chosen scope changes.
  }, [className, subject, term, year])

  const setScore = (studentId, componentName, value) => {
    setScores((previous) => ({ ...previous, [studentId]: { ...(previous[studentId] || {}), [componentName]: value } }))
    setDirty((previous) => ({ ...previous, [studentId]: true }))
  }

  const validation = useMemo(() => {
    const problems = {}
    for (const student of students) {
      for (const component of components) {
        const value = scores[student.id]?.[component.name] ?? ""
        if (value === "") continue
        const number = Number(value)
        if (!Number.isFinite(number) || number < 0 || number > Number(component.max_score)) {
          problems[`${student.id}:${component.name}`] = true
        }
      }
    }
    return problems
  }, [students, components, scores])
  const anyOutOfRange = Object.keys(validation).length > 0
  const enteredCount = students.filter((student) => components.every((component) => {
    const value = scores[student.id]?.[component.name] ?? ""
    return value !== "" && Number.isFinite(Number(value)) && Number(value) >= 0 && Number(value) <= Number(component.max_score)
  })).length

  const applyRows = (rows) => {
    const ready = rows.filter((row) => row.status === "Ready" && row.studentId)
    if (!ready.length) { setStatus("No ready rows to apply. Check the preview and correct unmatched or out-of-range rows."); return }
    setScores((previous) => {
      const next = { ...previous }
      for (const row of ready) next[row.studentId] = { ...(next[row.studentId] || {}), ...Object.fromEntries(
        components.map((component) => [component.name, row.scores[component.name] === undefined ? (next[row.studentId]?.[component.name] ?? "") : String(row.scores[component.name])]),
      ) }
      return next
    })
    setDirty((previous) => ({ ...previous, ...Object.fromEntries(ready.map((row) => [row.studentId, true])) }))
    setStatus(`${ready.length} ready row(s) applied to the grid. Nothing has been saved yet.`)
    setPreview([])
  }

  const readFile = async (file) => {
    if (!file) return
    if (file.size > 10 * 1024 * 1024) { setStatus("File is too large. Choose a file under 10 MB."); return }
    try {
      const XLSX = await import("xlsx")
      const workbook = XLSX.read(await file.arrayBuffer(), { type: "array", raw: false })
      const firstSheet = workbook.Sheets[workbook.SheetNames[0]]
      if (!firstSheet) throw new Error("The workbook has no sheets.")
      const matrix = XLSX.utils.sheet_to_json(firstSheet, { header: 1, raw: false, defval: "" })
      const rows = parseImportedMarks(matrix, students, components)
      setPreview(rows); setPreviewName(file.name)
      setStatus(`${rows.filter((row) => row.status === "Ready").length} ready row(s) in ${file.name}. Review before applying.`)
    } catch (error) {
      setStatus(error.message || "Could not read this spreadsheet. Try .xlsx, .xls or .csv.")
    }
  }

  const handlePaste = (event, startIndex) => {
    const text = event.clipboardData.getData("text")
    if (!text.includes("\t") && !text.includes("\n") && !text.includes(",")) return
    event.preventDefault()
    const parsed = parsePastedMarks(text, students, components, startIndex)
    if (!parsed.length) { setStatus("No matching student rows found in the pasted block."); return }
    applyRows(parsed)
  }

  const save = async (targetStatus) => {
    if (!sheet) return
    if (anyOutOfRange) { setStatus("Fix out-of-range scores before saving."); return }
    const changedIds = Object.keys(dirty).filter((id) => dirty[id])
    if (!changedIds.length && targetStatus === "draft") { setStatus("No changes to save."); return }
    const entries = changedIds.map((id) => {
      const values = scores[id] || {}
      if (sheet.components?.length) {
        return { student_id: Number(id), components: Object.fromEntries(components.map((component) => {
          const value = values[component.name]
          return [component.name, value === "" || value === undefined ? null : Number(value)]
        })) }
      }
      const value = values.Mark
      return { student_id: Number(id), mark: value === "" || value === undefined ? null : Number(value), out_of: 100 }
    })
    const body = { class_name: className, subject, term, year: Number(year), marks: entries,
      comment, status: targetStatus, base_version: sheet.version, client_id: clientId() }
    setSaving(true)
    try {
      const result = await api("/api/teacher/submit-marks", { method: "POST", body: JSON.stringify(body) })
      setStatus(result.message || `Marks ${targetStatus}.`)
      await loadSheet()
    } catch (error) {
      if (error?.status >= 400 && error.status < 500) {
        const detail = error.body?.detail
        setStatus(typeof detail === "string" ? detail : detail?.students ? `${detail.message}: ${detail.students.join(", ")}` : error.message)
      } else {
        try {
          await queueWrite({ endpoint: "/api/teacher/submit-marks", body, entityType: "marks", entityId: `${className}:${subject}:${term}:${year}` })
          setStatus(`${targetStatus === "draft" ? "Draft" : "Submission"} queued offline. It will sync with this signed-in account when connectivity returns.`)
        } catch (queueError) { setStatus(queueError.message || error.message || "Could not save marks.") }
      }
    } finally { setSaving(false) }
  }

  const subjectChoices = [...new Set(assignments.filter((row) => row.class_name === className).map((row) => row.subject))]

  return (
    <Page title="Marks entry">
      <div className="marks-toolbar" style={{ flexWrap: "wrap" }}>
        <label>Class: <select value={className} onChange={(event) => {
          const next = event.target.value; setClassName(next)
          const first = assignments.find((row) => row.class_name === next); setSubject(first?.subject || "")
        }}>
          {assignments.map((row) => <option key={`${row.class_name}:${row.subject}`} value={row.class_name}>{row.class_name}</option>)
            .filter((option, index, all) => all.findIndex((item) => item.key === option.key || item.props.value === option.props.value) === index)}
        </select></label>
        <label>Subject: <select value={subject} onChange={(event) => setSubject(event.target.value)}>
          {subjectChoices.map((item) => <option key={item}>{item}</option>)}
        </select></label>
        <label>Term: <select value={term} onChange={(event) => setTerm(event.target.value)}>
          <option>Term 1</option><option>Term 2</option><option>Term 3</option>
        </select></label>
        <label>Year: <input type="number" min="2000" max="2100" value={year} onChange={(event) => setYear(Number(event.target.value))} style={{ width: 90 }} /></label>
        <button className="btn btn--small btn--ghost" onClick={() => void loadSheet()} disabled={loading || !subject}>Reload</button>
      </div>
      {sheet && <div className="marks-toolbar" style={{ flexWrap: "wrap" }}>
        <strong>{enteredCount} of {students.length} entered</strong>
        <span className={`badge badge--${sheet.status === "approved" ? "approved" : sheet.status === "submitted" ? "submitted" : "default"}`}>{sheet.status}</span>
        <span className="muted">Profile components and maximum scores are controlled by your school.</span>
        <button className="btn btn--small btn--ghost" onClick={() => fileInput.current?.click()}>Paste or import</button>
        <input ref={fileInput} type="file" accept=".xlsx,.xls,.csv" hidden onChange={(event) => { void readFile(event.target.files?.[0]); event.target.value = "" }} />
      </div>}
      {sheet && sheet.status === "approved" && <p className="badge badge--approved">This submission has been approved and is read-only.</p>}
      {loading ? <SkeletonGrid rows={6} cols={Math.max(3, components.length + 1)} /> : sheet && (
        <div style={{ overflowX: "auto" }}>
          <table className="data-table data-list marks-grid">
            <thead><tr><th>Student</th>{components.map((component) => <th key={component.name}>{component.name} (/{component.max_score})</th>)}<th>Status</th></tr></thead>
            <tbody>{students.map((student, index) => (
              <tr key={student.id}>
                <td data-label="Student">{student.name}{student.index_number ? <div className="muted">{student.index_number}</div> : null}</td>
                {components.map((component, componentIndex) => {
                  const key = `${student.id}:${component.name}`
                  const invalid = Boolean(validation[key])
                  return <td key={component.name} data-label={`${component.name} (/${component.max_score})`}>
                    <input id={`mark-input-${index}-${componentIndex}`} className={invalid ? "mark-input mark-input--error" : "mark-input"}
                      aria-label={`${student.name} ${component.name}`} disabled={sheet.status === "approved"}
                      type="number" min="0" max={component.max_score} step="0.1" inputMode="decimal"
                      value={scores[student.id]?.[component.name] ?? ""}
                      onChange={(event) => setScore(student.id, component.name, event.target.value)}
                      onPaste={(event) => handlePaste(event, index)}
                      onKeyDown={(event) => { if (event.key === "Enter" || event.key === "ArrowDown") {
                        event.preventDefault(); document.getElementById(`mark-input-${Math.min(index + 1, students.length - 1)}-${componentIndex}`)?.focus()
                      } }} />
                    {invalid && <span className="badge badge--danger">0–{component.max_score}</span>}
                  </td>
                })}
                <td data-label="Status">{dirty[student.id] ? <span className="pending-clock" title="Unsaved changes">●</span> : null}</td>
              </tr>
            ))}{students.length === 0 && <tr><td colSpan={components.length + 2} className="muted">No active students in this class.</td></tr>}</tbody>
          </table>
        </div>
      )}
      {sheet && <>
        <label className="auth-field" style={{ marginTop: "1rem" }}><span>Comment (optional)</span>
          <textarea value={comment} onChange={(event) => setComment(event.target.value)} rows={2} disabled={sheet.status === "approved"} />
        </label>
        <div className="marks-toolbar" style={{ flexWrap: "wrap" }}>
          <button className="btn btn--ghost" onClick={() => void save("draft")} disabled={saving || sheet.status === "approved" || anyOutOfRange}>Save draft</button>
          <button className="btn" onClick={() => void save("submitted")} disabled={saving || sheet.status === "approved" || anyOutOfRange}>Submit for review</button>
          {anyOutOfRange && <span className="badge badge--danger">Out-of-range scores - check red cells</span>}
        </div>
      </>}
      {preview.length > 0 && <section className="note-card" style={{ marginTop: "1rem" }}>
        <div className="review-actions"><div><strong>Import preview</strong><p className="muted">{previewName} · Only Ready rows are applied. No server changes are made until Save.</p></div>
          <button className="btn btn--small btn--ghost" onClick={() => setPreview([])}>Close</button></div>
        <div style={{ overflowX: "auto" }}><table className="data-table"><thead><tr><th>Student</th>{components.map((component) => <th key={component.name}>{component.name}</th>)}<th>Status</th></tr></thead>
          <tbody>{preview.map((row) => <tr key={`${row.row}:${row.studentId || row.identifier}`}><td>{row.studentName}</td>
            {components.map((component) => <td key={component.name}>{row.scores[component.name] ?? "—"}</td>)}
            <td><span className={`badge ${row.status === "Ready" ? "badge--approved" : "badge--danger"}`}>{row.status}</span>{row.errors?.length ? <div className="muted">{row.errors.join("; ")}</div> : null}</td></tr>)}</tbody></table></div>
        <button className="btn" onClick={() => applyRows(preview)} style={{ marginTop: "0.75rem" }}>Apply ready rows to grid</button>
      </section>}
      {status && <p className="muted" role="status" style={{ marginTop: "0.75rem" }}>{status}</p>}
    </Page>
  )
}
