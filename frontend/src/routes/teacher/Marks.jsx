import { useEffect, useMemo, useState } from "react"
import { api } from "../../lib/api"
import { queueWrite } from "../../lib/sync"
import { SkeletonGrid } from "../../components/Skeleton"

// Guide S6: "Three input paths feed ONE editable grid - don't build
// them as separate flows." Paste and direct typing are both wired here
// (highest-value/lowest-risk per the guide, built first); file upload
// is the documented follow-up (see the TODO below) since it needs
// SheetJS + a roster-matching preview step the guide explicitly says
// must gate before any DB write ("preview and flag before committing").
export default function TeacherMarks() {
  const [className, setClassName] = useState("S4 Blue")
  const [students, setStudents] = useState(null)
  const [marks, setMarks] = useState({}) // student_id -> mark string
  const [dirty, setDirty] = useState({}) // student_id -> bool, for the pending-sync clock icon
  const [outOfRange, setOutOfRange] = useState({})
  const [comment, setComment] = useState("")
  const [status, setStatus] = useState("")

  useEffect(() => {
    setStudents(null)
    api(`/api/teacher/students/${encodeURIComponent(className)}`)
      .then((data) => setStudents(data.students))
      .catch(() => setStudents([]))
  }, [className])

  const validate = (studentId, value) => {
    const n = Number(value)
    setOutOfRange((prev) => ({ ...prev, [studentId]: value !== "" && (Number.isNaN(n) || n < 0 || n > 100) }))
  }

  const setMark = (studentId, value) => {
    setMarks((prev) => ({ ...prev, [studentId]: value }))
    setDirty((prev) => ({ ...prev, [studentId]: true }))
    validate(studentId, value)
  }

  // Guide S6 point 1: paste-event handler reads tab/newline-delimited
  // clipboard text directly into the grid -- "no file parsing needed,
  // no column-mapping ambiguity." Assumes one pasted value per visible
  // row, in row order, which matches how teachers copy a single mark
  // column out of their own spreadsheet.
  const handlePaste = (e, startIndex) => {
    const text = e.clipboardData.getData("text")
    if (!text.includes("\t") && !text.includes("\n") && text.trim().split(/\s+/).length <= 1) return // single value, let default paste happen
    e.preventDefault()
    const values = text.split(/\r?\n/).filter((l) => l.length).map((l) => l.split("\t")[0].trim())
    values.forEach((val, i) => {
      const student = students[startIndex + i]
      if (student) setMark(student.id, val)
    })
  }

  const handleKeyDown = (e, index) => {
    if (e.key === "Enter" || e.key === "ArrowDown") {
      e.preventDefault()
      document.getElementById(`mark-input-${index + 1}`)?.focus()
    } else if (e.key === "ArrowUp") {
      e.preventDefault()
      document.getElementById(`mark-input-${index - 1}`)?.focus()
    }
  }

  const anyOutOfRange = useMemo(() => Object.values(outOfRange).some(Boolean), [outOfRange])

  const handleSubmit = async () => {
    if (anyOutOfRange) { setStatus("Fix out-of-range marks before submitting."); return }
    const entries = Object.entries(marks)
      .filter(([, v]) => v !== "")
      .map(([student_id, mark]) => ({ student_id: Number(student_id), mark: Number(mark), out_of: 100 }))
    if (entries.length === 0) { setStatus("No marks entered."); return }

    const body = { class_name: className, term: "Term 1", year: new Date().getFullYear(), marks: entries, comment }
    try {
      await api("/api/teacher/submit-marks", { method: "POST", body: JSON.stringify(body) })
      setStatus("Submitted for review.")
      setDirty({})
    } catch (err) {
      // Offline (or transient failure) -- queue it instead of losing the
      // teacher's work. lib/sync.js drains this on reconnect and
      // surfaces a 409 conflict badge if the submission moved on server
      // in the meantime.
      await queueWrite({ endpoint: "/api/teacher/submit-marks", body, entityType: "marks", entityId: className })
      setStatus("Offline - queued, will submit when back online.")
    }
  }

  return (
    <div>
      <h2 className="page-title">Marks entry</h2>
      <div className="marks-toolbar">
        <label>
          Class:
          <select value={className} onChange={(e) => setClassName(e.target.value)}>
            <option>S4 Blue</option>
            <option>S3 Green</option>
            <option>S2 Red</option>
          </select>
        </label>
        {anyOutOfRange && <span className="badge badge--danger">Out-of-range marks - check red cells</span>}
      </div>

      {students === null ? (
        <SkeletonGrid rows={6} cols={3} />
      ) : (
        <table className="data-table marks-grid">
          <thead>
            <tr><th>Student</th><th>Mark /100</th><th>Status</th></tr>
          </thead>
          <tbody>
            {students.map((s, i) => (
              <tr key={s.id}>
                <td>{s.name}</td>
                <td>
                  <input
                    id={`mark-input-${i}`}
                    className={outOfRange[s.id] ? "mark-input mark-input--error" : "mark-input"}
                    value={marks[s.id] ?? ""}
                    onChange={(e) => setMark(s.id, e.target.value)}
                    onPaste={(e) => handlePaste(e, i)}
                    onKeyDown={(e) => handleKeyDown(e, i)}
                    inputMode="numeric"
                  />
                </td>
                <td>{dirty[s.id] && <span className="pending-clock" title="Pending sync">&#128337;</span>}</td>
              </tr>
            ))}
            {students.length === 0 && (
              <tr><td colSpan={3} className="muted">No students in this class yet.</td></tr>
            )}
          </tbody>
        </table>
      )}

      <label className="auth-field" style={{ marginTop: "1rem" }}>
        <span>Comment (optional)</span>
        <textarea value={comment} onChange={(e) => setComment(e.target.value)} rows={2} />
      </label>

      <button className="btn" onClick={handleSubmit}>Submit for review</button>
      {status && <p className="muted" style={{ marginTop: "0.5rem" }}>{status}</p>}

      {/* TODO (guide S6 point 2, build order S10 step 7): file-upload
          roster import via SheetJS, with name-matching preview before
          commit, is not implemented in this pass. Paste + direct typing
          (this component) is the higher-value, lower-risk path the
          guide says to build first, and it's what's here. */}
    </div>
  )
}
