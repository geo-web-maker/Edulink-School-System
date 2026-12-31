import { useEffect, useRef, useState } from "react"
import { DataList, Page } from "@edulink/ui"
import { api } from "../../lib/api.js"

const yearNow = new Date().getFullYear()
const fields = [
  "uneb_index_number", "student_name", "subject_achievement_score", "activity_of_integration_score",
  "project_planning_score", "project_implementation_score", "class_name", "gender",
]

export default function AdminUNEB() {
  const [className, setClassName] = useState("S4")
  const [year, setYear] = useState(yearNow)
  const [term, setTerm] = useState("Term 1")
  const [students, setStudents] = useState([])
  const [readiness, setReadiness] = useState(null)
  const [subjects, setSubjects] = useState({})
  const [template, setTemplate] = useState(null)
  const [mapping, setMapping] = useState({})
  const [templateName, setTemplateName] = useState("")
  const [busy, setBusy] = useState(false)
  const [status, setStatus] = useState("")
  const fileRef = useRef(null)

  const load = async () => {
    setBusy(true); setStatus("")
    const query = new URLSearchParams({ class_name: className, year: String(year), term })
    try {
      const [candidateData, readinessData] = await Promise.all([
        api(`/api/admin/uneb/candidates?class_name=${encodeURIComponent(className)}&year=${year}`),
        api(`/api/admin/uneb/readiness?${query}`),
      ])
      setStudents(candidateData.students || [])
      setReadiness(readinessData)
      setSubjects(Object.fromEntries((candidateData.students || []).map((item) => [item.student_id, (item.subjects || []).join(", ")])) )
    } catch (error) { setStatus(error.message || "Could not load UNEB candidate data.") }
    finally { setBusy(false) }
  }
  useEffect(() => { void load() /* fetch when scope changes */
  }, [className, year, term])

  const saveCandidates = async () => {
    setBusy(true); setStatus("")
    try {
      const assignments = students.filter((student) => !student.blocked).map((student) => ({
        student_id: student.student_id,
        subjects: String(subjects[student.student_id] || "").split(",").map((value) => value.trim()).filter(Boolean),
      }))
      const result = await api("/api/admin/uneb/candidates", { method: "PUT", body: JSON.stringify({ class_name: className, year: Number(year), assignments }) })
      setStatus(`${result.updated_subject_assignments} candidate subject assignment(s) saved.`)
      await load()
    } catch (error) { setStatus(error.message || "Could not save candidate assignments.") }
    finally { setBusy(false) }
  }

  const identifyTemplate = async (file) => {
    if (!file) return
    if (file.size > 10 * 1024 * 1024) { setStatus("Template is too large. Choose a file under 10 MB."); return }
    setBusy(true); setStatus("")
    try {
      const XLSX = await import("xlsx")
      const workbook = XLSX.read(await file.arrayBuffer(), { type: "array", raw: false })
      const sheetName = workbook.SheetNames[0]
      const worksheet = workbook.Sheets[sheetName]
      const matrix = XLSX.utils.sheet_to_json(worksheet, { header: 1, raw: false, defval: "" })
      const headers = (matrix[0] || []).map((cell) => String(cell ?? "").trim()).filter(Boolean)
      if (!headers.length) throw new Error("No header row was found in the first worksheet.")
      const result = await api("/api/admin/uneb/template/identify", { method: "POST", body: JSON.stringify({ headers, sheet_name: sheetName }) })
      // Known templates return a plain {header: field} mapping; new
      // templates return confidence objects. Normalize both to one UI shape.
      const suggestions = result.suggestions || Object.fromEntries(
        Object.entries(result.column_map || {}).map(([header, field]) => [header, {
          field, confidence: 1, needs_review: false,
        }]),
      )
      setTemplate({ ...result, suggestions })
      setTemplateName(file.name)
      setMapping(Object.fromEntries(Object.entries(suggestions).map(([header, detail]) => [header, detail.field || ""])))
      setStatus(result.known ? "A previously confirmed template mapping was recognized." : "Review every proposed column mapping. Low-confidence fields must be confirmed manually.")
    } catch (error) { setStatus(error.message || "Could not inspect the workbook headers.") }
    finally { setBusy(false) }
  }

  const confirmMapping = async () => {
    if (!template?.fingerprint) return
    const columnMap = Object.fromEntries(Object.entries(mapping).filter(([, field]) => field))
    if (!Object.keys(columnMap).length) { setStatus("Choose at least one mapped field before confirming."); return }
    setBusy(true)
    try {
      await api("/api/admin/uneb/template/confirm", { method: "POST", body: JSON.stringify({
        fingerprint: template.fingerprint, template_label: templateName,
        column_map: columnMap,
        confidence: Object.fromEntries(Object.entries(template.suggestions || {}).map(([header, detail]) => [header, detail.confidence])),
      }) })
      setStatus("Column mapping saved for future recognition. The uploaded workbook is not stored as the official export template.")
      setTemplate({ ...template, confirmed: true })
    } catch (error) { setStatus(error.message || "Could not save the mapping.") }
    finally { setBusy(false) }
  }

  return <Page title="UNEB readiness and candidate setup" subtitle="Candidate entry is limited to S3, S4 and S6. The platform does not invent UNEB workbook layouts; official export stays disabled until EduLink receives and validates the real workbook template.">
    <div className="marks-toolbar" style={{ flexWrap: "wrap" }}>
      <label>Candidate class <select value={className} onChange={(event) => setClassName(event.target.value)}>{["S3", "S4", "S6"].map((item) => <option key={item}>{item}</option>)}</select></label>
      <label>Term <select value={term} onChange={(event) => setTerm(event.target.value)}><option>Term 1</option><option>Term 2</option><option>Term 3</option></select></label>
      <label>Year <input type="number" value={year} onChange={(event) => setYear(Number(event.target.value))} style={{ width: 90 }} /></label>
      <button className="btn btn--small btn--ghost" onClick={() => void load()} disabled={busy}>Reload</button>
    </div>
    {readiness && <section className="note-card" style={{ marginBottom: "1rem" }}>
      <div className="review-actions"><strong>{readiness.candidate_count} assigned candidate-subject(s)</strong><strong>{readiness.progress_percent}% complete</strong></div>
      <div style={{ height: 8, borderRadius: 8, background: "var(--surface-2)", overflow: "hidden", marginTop: 8 }}>
        <div style={{ width: `${readiness.progress_percent}%`, height: "100%", background: "var(--accent, #2563eb)" }} />
      </div>
      <p className="muted">{readiness.completed_components} of {readiness.required_components} required components recorded.</p>
      {readiness.missing_index?.length > 0 && <p className="badge badge--danger">{readiness.missing_index.length} student(s) need a UNEB index number.</p>}
    </section>}
    <h3>Candidate subject assignments</h3>
    <DataList label="Candidate subjects" rows={busy && !students.length ? null : students} rowKey={(s) => s.student_id} emptyTitle="No active students in this candidate class" columns={[
      { key: "name", label: "Student" },
      { key: "index_number", label: "Index number", render: (s) => s.index_number || "Missing" },
      { key: "subjects", label: "Subjects (separate with commas)", render: (student) => <input aria-label={`${student.name} subjects`} value={subjects[student.student_id] || ""} disabled={student.blocked}
        onChange={(event) => setSubjects((old) => ({ ...old, [student.student_id]: event.target.value }))} /> },
      { key: "status", label: "Status", render: (s) => s.blocked ? <span className="badge badge--danger">Index required</span> : <span className="badge">Eligible</span> },
    ]} />
    <button className="btn" onClick={() => void saveCandidates()} disabled={busy || !students.length}>Save candidate subjects</button>
    {readiness?.blockers?.length > 0 && <section className="note-card" style={{ marginTop: "1rem" }}><h3>Readiness blockers</h3>
      <ul>{readiness.blockers.map((item) => <li key={`${item.student_id}:${item.subject}`}>{item.student} · {item.subject}: {item.missing.join(", ")}</li>)}</ul></section>}

    <section className="note-card" style={{ marginTop: "1.5rem" }}>
      <h3>Workbook column mapping</h3>
      <p className="muted">Upload a genuine UNEB workbook to fingerprint its headers. Confirmations are remembered across schools, but mapping alone does not make it a validated export template.</p>
      <input ref={fileRef} type="file" accept=".xlsx,.xls" onChange={(event) => { void identifyTemplate(event.target.files?.[0]); event.target.value = "" }} />
      {template && <>
        <p><strong>{templateName}</strong> · Fingerprint <code>{template.fingerprint}</code></p>
        <table className="data-table data-list"><thead><tr><th>Workbook header</th><th>Suggested field</th><th>Confidence</th><th>Review</th></tr></thead>
          <tbody>{Object.entries(template.suggestions || {}).map(([header, detail]) => <tr key={header}>
            <td data-label="Header">{header}</td><td data-label="Field"><select aria-label={`Field for ${header}`} value={mapping[header] || ""} onChange={(event) => setMapping((old) => ({ ...old, [header]: event.target.value }))}>
              <option value="">Unmapped</option>{fields.map((field) => <option key={field}>{field}</option>)}</select></td>
            <td data-label="Confidence">{Math.round((detail.confidence || 0) * 100)}%</td>
            <td data-label="Review">{detail.needs_review || (detail.confidence || 0) < 0.72 ? <span className="badge badge--danger">Confirm manually</span> : <span className="badge">Suggested</span>}</td>
          </tr>)}</tbody></table>
        <button className="btn" onClick={() => void confirmMapping()} disabled={busy || template.known || template.confirmed}>Confirm mapping</button>
      </>}
    </section>
    <section className="note-card" style={{ marginTop: "1rem" }}>
      <h3>Official UNEB export</h3>
      <p className="badge badge--danger">NOT RUN · TEMPLATE NOT LOADED</p>
      <p className="muted">The export button remains disabled until the owner supplies the actual current UNEB CA/project workbook and it is validated and installed as the official template.</p>
      <button className="btn" disabled title="Official workbook template has not been supplied">Export UNEB workbook</button>
    </section>
    {status && <p role="status" className="muted" style={{ marginTop: "1rem" }}>{status}</p>}
  </Page>
}
