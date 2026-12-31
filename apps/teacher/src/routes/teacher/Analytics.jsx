import { useState } from "react"
import { Page, Stat, TERMS, useLoad } from "@edulink/ui"
import { api } from "../../lib/api.js"
import { thisYear, useAssignments } from "../../lib/ui.js"

export default function TeacherAnalytics() {
  const assignments = useAssignments()
  const [index, setIndex] = useState(0)
  const [term, setTerm] = useState("Term 1")
  const [year, setYear] = useState(thisYear)
  const scope = assignments.data?.[index]
  const result = useLoad(scope ? () => api(`/api/teacher/analytics?${new URLSearchParams({ class_name: scope.class_name, subject: scope.subject, term, year: String(year) })}`) : null, [scope?.class_name, scope?.subject, term, year])
  const d = result.data
  const shown = (value, suffix = "") => (value === null || value === undefined ? "—" : `${value}${suffix}`)
  const names = (list) => (list || []).map((x) => (typeof x === "string" ? x : x.name || x.student)).join(", ") || "None"
  return (
    <Page title="Analytics" filter={{ label: "Class and subject", value: String(index), onChange: (v) => setIndex(Number(v)), options: (assignments.data || []).map((a, i) => ({ value: String(i), label: `${a.class_name} · ${a.subject}` })) }}>
      <div className="filters">
        <label className="field"><span>Term</span><select value={term} onChange={(e) => setTerm(e.target.value)}>{TERMS.map((t) => <option key={t}>{t}</option>)}</select></label>
        <label className="field"><span>Year</span><input type="number" value={year} onChange={(e) => setYear(Number(e.target.value))} /></label>
      </div>
      {result.error && <p className="auth-error" role="alert">{result.error}</p>}
      {d && <>
        <div className="card-grid">
          <Stat value={shown(d.count)} label="Marks" /><Stat value={shown(d.average)} label="Average" /><Stat value={shown(d.pass_rate, "%")} label="Pass rate" />
          <Stat value={shown(d.change_vs_previous_term)} label="Change from last term" /><Stat value={shown(d.attendance_rate, "%")} label="Attendance" />
        </div>
        {d.grade_distribution && <p>Grades: {Object.entries(d.grade_distribution).map(([g, n]) => `${g}: ${n}`).join(", ") || "None"}</p>}
        <p>Needs attention: {names(d.needs_attention)}</p>
        <p>Most improved: {names(d.most_improved)}</p>
        {d.note && <p className="muted">{d.note}</p>}
      </>}
    </Page>
  )
}
