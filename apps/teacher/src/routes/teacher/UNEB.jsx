import { useEffect, useMemo, useState } from "react"
import { Page } from "@edulink/ui"
import { api } from "../../lib/api.js"

const components = [
  ["subject_achievement", "Subject achievement"],
  ["activity_of_integration", "Activity of integration"],
  ["project_planning", "Project planning"],
  ["project_implementation", "Project implementation"],
]

export default function TeacherUNEB() {
  const [subjects, setSubjects] = useState([])
  const [scope, setScope] = useState({ class_name: "", subject: "", term: "Term 1", year: new Date().getFullYear() })
  const [rows, setRows] = useState([])
  const [dirty, setDirty] = useState({})
  const [status, setStatus] = useState("")
  const [loading, setLoading] = useState(false)
  const [saving, setSaving] = useState(false)

  useEffect(() => {
    api("/api/teacher/uneb/subjects").then((data) => {
      const items = data.subjects || []
      setSubjects(items)
      if (items.length) setScope((old) => ({ ...old, class_name: items[0].class_name, subject: items[0].subject }))
      else setStatus("No S3, S4 or S6 UNEB subject assignments were found for your account.")
    }).catch((error) => setStatus(error.message || "Could not load your UNEB assignments."))
  }, [])

  const load = async () => {
    if (!scope.class_name || !scope.subject) return
    setLoading(true); setStatus("")
    try {
      const query = new URLSearchParams({ ...scope, year: String(scope.year) })
      const result = await api(`/api/teacher/uneb/readiness?${query}`)
      setRows((result.rows || []).map((row) => ({ ...row })))
      setDirty({})
    } catch (error) { setStatus(error.message || "Could not load UNEB candidate scores.") }
    finally { setLoading(false) }
  }
  useEffect(() => { if (scope.class_name && scope.subject) void load() /* scope change fetch */
  }, [scope.class_name, scope.subject, scope.term, scope.year])

  const setScore = (studentId, key, value) => {
    setRows((previous) => previous.map((row) => row.student_id === studentId ? { ...row, [key]: value === "" ? null : Number(value) } : row))
    setDirty((previous) => ({ ...previous, [`${studentId}:${key}`]: true }))
  }
  const completed = useMemo(() => rows.reduce((count, row) => count + components.filter(([key]) => row[key] !== null && row[key] !== undefined).length, 0), [rows])
  const required = rows.length * components.length

  const save = async () => {
    const changes = Object.entries(dirty).filter(([, value]) => value).map(([key]) => {
      const [studentId, component] = key.split(":")
      const row = rows.find((item) => item.student_id === Number(studentId))
      return { student_id: Number(studentId), component, score: row?.[component] ?? null }
    })
    if (!changes.length) { setStatus("No changes to save."); return }
    setSaving(true); setStatus("")
    try {
      for (const change of changes) {
        await api("/api/teacher/uneb/component-score", { method: "POST", body: JSON.stringify({
          student_id: change.student_id, class_name: scope.class_name, subject: scope.subject,
          term: scope.term, year: Number(scope.year), component: change.component, score: change.score,
        }) })
      }
      setStatus(`${changes.length} component score(s) saved.`)
      await load()
    } catch (error) { setStatus(error.message || "Some UNEB scores could not be saved. Check the sheet and retry.") }
    finally { setSaving(false) }
  }

  const choices = subjects.filter((item) => item.class_name === scope.class_name)
  const classes = [...new Set(subjects.map((item) => item.class_name))]

  return <Page title="UNEB candidate scores" subtitle="Enter the four required components for your assigned S3, S4 or S6 candidates. Readiness is informational and does not block entering a score.">
    <div className="marks-toolbar" style={{ flexWrap: "wrap" }}>
      <label>Class <select value={scope.class_name} onChange={(event) => {
        const class_name = event.target.value
        const first = subjects.find((item) => item.class_name === class_name)
        setScope((old) => ({ ...old, class_name, subject: first?.subject || "" }))
      }}>{classes.map((item) => <option key={item}>{item}</option>)}</select></label>
      <label>Subject <select value={scope.subject} onChange={(event) => setScope((old) => ({ ...old, subject: event.target.value }))}>{choices.map((item) => <option key={item.subject}>{item.subject}</option>)}</select></label>
      <label>Term <select value={scope.term} onChange={(event) => setScope((old) => ({ ...old, term: event.target.value }))}><option>Term 1</option><option>Term 2</option><option>Term 3</option></select></label>
      <label>Year <input type="number" value={scope.year} onChange={(event) => setScope((old) => ({ ...old, year: Number(event.target.value) }))} style={{ width: 90 }} /></label>
      <button className="btn btn--small btn--ghost" onClick={() => void load()} disabled={loading}>Reload</button>
    </div>
    {rows.length > 0 && <div className="note-card" style={{ marginBottom: "1rem" }}>
      <strong>{completed} of {required} components complete</strong>
      <div style={{ background: "var(--surface-2)", height: 8, borderRadius: 8, marginTop: 8, overflow: "hidden" }}>
        <div style={{ width: `${required ? completed / required * 100 : 0}%`, height: "100%", background: "var(--accent, #2563eb)" }} />
      </div>
    </div>}
    {loading ? <p className="muted">Loading candidates…</p> : <div style={{ overflowX: "auto" }}>
      <table className="data-table data-list"><thead><tr><th>Student</th><th>Index</th>{components.map(([key, label]) => <th key={key}>{label}</th>)}<th>Missing</th></tr></thead>
        <tbody>{rows.map((row) => <tr key={row.student_id}><td data-label="Student">{row.student}</td><td data-label="Index">{row.index_number || "—"}</td>
          {components.map(([key, label]) => <td key={key} data-label={label}><input aria-label={`${row.student} ${label}`} type="number" min="0" step="0.1" value={row[key] ?? ""}
            onChange={(event) => setScore(row.student_id, key, event.target.value)} style={{ width: 88 }} /></td>)}
          <td data-label="Missing">{row.missing?.length ? row.missing.join(", ") : "Complete"}</td></tr>)}
          {rows.length === 0 && <tr><td colSpan={7} className="muted">No candidate subjects have been assigned to students for this class and year.</td></tr>}
        </tbody>
      </table></div>}
    <div className="marks-toolbar" style={{ marginTop: "1rem" }}><button className="btn" onClick={() => void save()} disabled={saving || !Object.keys(dirty).length}>Save scores</button></div>
    {status && <p role="status" className="muted">{status}</p>}
  </Page>
}
