import { useState } from "react"
import { DataList, Page, Sections, todayIso, titleCase, uniqueSorted, useAction, useLoad } from "@edulink/ui"
import { api } from "../../lib/api.js"
import { newClientId, send, useAssignments } from "../../lib/ui.js"

const STATUSES = ["present", "absent", "late", "excused"]

function Register({ context, className, date, period, onSaved }) {
  const [entries, setEntries] = useState(() => Object.fromEntries(context.roster.map((s) => [s.id, { status: s.attendance?.status || "present", note: s.attendance?.note || "" }])))
  const [reason, setReason] = useState("")
  const action = useAction()
  const set = (id, key, value) => setEntries((current) => ({ ...current, [id]: { ...current[id], [key]: value } }))
  const list = () => context.roster.map((s) => ({ student_id: s.id, ...entries[s.id] }))
  const save = () => action.run(async () => {
    await send("/api/teacher/attendance/register", "POST", {
      class_name: className, date, period: context.mode === "per_period" ? period : null, entries: list(),
      client_id: newClientId("attendance"), base_version: context.register?.version ?? null,
    })
    onSaved()
  }, "Register saved.")
  const correct = () => action.run(async () => {
    if (reason.trim().length < 3) throw new Error("Say why the register needs correcting.")
    await send("/api/teacher/attendance/corrections", "POST", { register_id: context.register.id, reason: reason.trim(), proposed: { entries: list() } })
    setReason("")
  }, "Correction sent to the school admin.")

  return (
    <>
      {context.locked && <p className="notice">This register is locked. Change the entries, then send a correction request.</p>}
      <DataList label="Register" rows={context.roster} emptyTitle="No students in this class" columns={[
        { key: "name", label: "Student" },
        { key: "status", label: "Status", render: (s) => <select aria-label={`${s.name} status`} value={entries[s.id].status} onChange={(e) => set(s.id, "status", e.target.value)}>{STATUSES.map((v) => <option key={v} value={v}>{titleCase(v)}</option>)}</select> },
        { key: "note", label: "Note", render: (s) => <input aria-label={`${s.name} note`} value={entries[s.id].note} onChange={(e) => set(s.id, "note", e.target.value)} /> },
      ]} />
      {context.locked
        ? <div className="row"><input aria-label="Correction reason" placeholder="Reason for correction" value={reason} onChange={(e) => setReason(e.target.value)} /><button type="button" className="btn" disabled={action.busy} onClick={correct}>Request correction</button></div>
        : context.roster.length > 0 && <div><button type="button" className="btn" disabled={action.busy} onClick={save}>Save register</button></div>}
      {action.notice}
    </>
  )
}

function authorityMessage(context) {
  if (context.role === "not_class_teacher") return `Only the class teacher${context.class_teacher ? ` (${context.class_teacher})` : ""} can take this register.`
  if (context.role.startsWith("locked_by=")) return `This register is locked by ${context.role.slice("locked_by=".length)}.`
  return `This lesson is timetabled to ${context.role.split("=")[1] || "another teacher"}.`
}

export default function TeacherAttendance() {
  const assignments = useAssignments()
  const [view, setView] = useState("register")
  const [chosen, setChosen] = useState("")
  const [date, setDate] = useState(todayIso)
  const [period, setPeriod] = useState(1)
  const classes = uniqueSorted((assignments.data || []).map((a) => a.class_name))
  const className = chosen || classes[0] || ""
  const context = useLoad(className ? () => api(`/api/teacher/attendance/context?class_name=${encodeURIComponent(className)}&date=${date}&period=${period}`) : null, [className, date, period])
  const absentees = useLoad(view === "absentees" && className ? () => api(`/api/teacher/attendance/absentees?class_name=${encodeURIComponent(className)}`).then((d) => d.absentees) : null, [view, className])

  return (
    <Page title="Attendance" filter={{ label: "Class", value: className, onChange: setChosen, options: classes.map((c) => ({ value: c, label: c })) }}>
      <Sections label="Attendance sections" value={view} onChange={setView} items={[{ value: "register", label: "Register" }, { value: "absentees", label: "Often absent" }]} />
      {assignments.data && !classes.length && <p className="muted">No classes are assigned to you yet.</p>}
      {view === "register" && <>
        <div className="filters">
          <label className="field"><span>Date</span><input type="date" value={date} onChange={(e) => setDate(e.target.value)} /></label>
          <label className="field"><span>Period</span><input type="number" min="1" value={period} onChange={(e) => setPeriod(Number(e.target.value) || 1)} /></label>
        </div>
        {context.error && <p className="auth-error" role="alert">{context.error}</p>}
        {context.data && (context.data.role === "authority"
          ? <Register key={`${className}:${date}:${period}:${context.data.register?.version ?? 0}`} context={context.data} className={className} date={date} period={period} onSaved={context.reload} />
          : <p className="notice">{authorityMessage(context.data)}</p>)}
      </>}
      {view === "absentees" && className && <DataList label="Often absent" rows={absentees.data} error={absentees.error} onRetry={absentees.reload} rowKey={(s) => s.student_id} emptyTitle="Nobody is below 75% attendance" columns={[
        { key: "name", label: "Student" }, { key: "rate_percent", label: "Rate", render: (s) => `${s.rate_percent}%` }, { key: "sessions", label: "Sessions" },
      ]} />}
    </Page>
  )
}
