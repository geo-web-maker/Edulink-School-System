import { useState } from "react"
import { Card, DataList, FormPanel, Page, Sections, todayIso, useAction, useLoad } from "@edulink/ui"
import { api } from "../../lib/api.js"
import { send } from "../../lib/ui.js"

const DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"]

export default function Timetable() {
  const [view, setView] = useState("slots")
  const [className, setClassName] = useState("")
  const [panel, setPanel] = useState(null)
  const teachers = useLoad(() => api("/api/admin/teachers").then((d) => d.teachers), [])
  const slots = useLoad(() => api(`/api/admin/timetable${className ? `?class_name=${encodeURIComponent(className)}` : ""}`).then((d) => d.slots), [className])
  const periods = useLoad(() => api("/api/admin/periods").then((d) => d.periods), [])
  const covers = useLoad(view === "cover" ? () => api("/api/admin/cover-requests").then((d) => d.requests) : null, [view])
  const [draft, setDraft] = useState(null)
  const action = useAction()
  const list = draft ?? periods.data
  const teacherOptions = (teachers.data || []).map((t) => ({ value: String(t.id), label: t.name }))
  const teacherName = (id) => teachers.data?.find((t) => t.id === id)?.name || (id ? `Teacher ${id}` : "—")
  const edit = (i, key, value) => setDraft(list.map((p, j) => (i === j ? { ...p, [key]: value } : p)))
  const resolve = (r, body) => action.run(async () => { await send(`/api/admin/cover-requests/${r.id}/resolve`, "POST", body); covers.reload() }, "Cover request updated.")

  return (
    <Page title="Timetable" search={className} onSearch={view === "slots" ? setClassName : undefined} searchLabel="Filter by class name"
      action={view === "slots" ? { label: "Add lesson", onClick: () => setPanel({ slot: {} }) } : view === "cover" ? { label: "Arrange cover", onClick: () => setPanel({ cover: true }) } : undefined}>
      <Sections label="Timetable sections" value={view} onChange={setView} items={[{ value: "slots", label: "Lessons" }, { value: "periods", label: "Periods" }, { value: "cover", label: "Cover" }]} />
      {action.notice}
      {view === "slots" && <DataList label="Lessons" rows={slots.data} error={slots.error} onRetry={slots.reload} emptyTitle="No lessons" columns={[
        { key: "class_name", label: "Class" }, { key: "day", label: "Day", render: (s) => DAYS[s.day - 1] }, { key: "period", label: "Period" },
        { key: "subject", label: "Subject" }, { key: "teacher_name", label: "Teacher" }, { key: "cover_status", label: "Cover", render: (s) => s.cover_status || "—" },
      ]} actions={(s) => <>
        <button type="button" className="btn btn--small btn--ghost" onClick={() => setPanel({ slot: s })}>Edit</button>
        <button type="button" className="btn btn--small btn--ghost" onClick={() => window.confirm("Delete this lesson?") && action.run(async () => { await send(`/api/admin/timetable/slot/${s.id}`, "DELETE"); slots.reload() })}>Delete</button>
      </>} />}
      {view === "periods" && <Card title="School periods">
        {!list && <p className="muted">{periods.error || "Loading…"}</p>}
        {list?.map((p, i) => <div className="row" key={i}>
          <strong>{p.number}</strong>
          <input type="time" aria-label={`Period ${p.number} start`} value={p.start} onChange={(e) => edit(i, "start", e.target.value)} />
          <input type="time" aria-label={`Period ${p.number} end`} value={p.end} onChange={(e) => edit(i, "end", e.target.value)} />
          <button type="button" className="btn btn--small btn--ghost" onClick={() => setDraft(list.filter((_, j) => j !== i))}>Remove</button>
        </div>)}
        {list && <div className="row">
          <button type="button" className="btn btn--small btn--ghost" onClick={() => setDraft([...list, { number: Math.max(0, ...list.map((p) => p.number)) + 1, start: "", end: "" }])}>Add period</button>
          <button type="button" className="btn btn--small" disabled={action.busy} onClick={() => action.run(async () => { await send("/api/admin/periods", "PUT", list.map(({ number, start, end }) => ({ number, start, end }))); setDraft(null); periods.reload() }, "Periods saved.")}>Save periods</button>
        </div>}
      </Card>}
      {view === "cover" && <DataList label="Cover requests" rows={covers.data} error={covers.error} onRetry={covers.reload} emptyTitle="No cover requests" columns={[
        { key: "date", label: "Date" }, { key: "period", label: "Period" }, { key: "class_name", label: "Class" },
        { key: "original_teacher_id", label: "Absent", render: (r) => teacherName(r.original_teacher_id) },
        { key: "covering_teacher_id", label: "Covering", render: (r) => teacherName(r.covering_teacher_id) },
        { key: "status", label: "Status" },
      ]} actions={(r) => !["confirmed", "cancelled"].includes(r.status) && <>
        {r.covering_teacher_id && <button type="button" className="btn btn--small" disabled={action.busy} onClick={() => resolve(r, { action: "confirm", winner_id: r.covering_teacher_id })}>Confirm</button>}
        <button type="button" className="btn btn--small btn--ghost" disabled={action.busy} onClick={() => resolve(r, { action: "cancel" })}>Cancel</button>
      </>} />}
      {panel?.slot && teachers.data && <FormPanel title={panel.slot.id ? "Edit lesson" : "Add lesson"} onClose={() => setPanel(null)} onDone={slots.reload} fields={[
        { name: "class_name", label: "Class", required: true, value: panel.slot.class_name || className },
        { name: "day", label: "Day", type: "select", required: true, value: String(panel.slot.day || 1), options: DAYS.map((d, i) => ({ value: String(i + 1), label: d })) },
        { name: "period", label: "Period", type: "number", min: 1, required: true, value: String(panel.slot.period || "") },
        { name: "subject", label: "Subject", required: true, value: panel.slot.subject || "" },
        { name: "teacher_id", label: "Teacher", type: "select", required: true, value: String(panel.slot.teacher_id || ""), options: teacherOptions },
      ]} onSubmit={(v) => send("/api/admin/timetable/slot", "PUT", { ...v, day: Number(v.day), teacher_id: Number(v.teacher_id) })} />}
      {panel?.cover && teachers.data && <FormPanel title="Arrange cover" submitLabel="Create request" onClose={() => setPanel(null)} onDone={covers.reload} fields={[
        { name: "date", label: "Date", type: "date", required: true, value: todayIso() },
        { name: "period", label: "Period", type: "number", min: 1, required: true },
        { name: "class_name", label: "Class", required: true },
        { name: "original_teacher_id", label: "Absent teacher", type: "select", required: true, options: teacherOptions },
        { name: "covering_teacher_id", label: "Covering teacher", type: "select", required: true, options: teacherOptions },
      ]} onSubmit={(v) => send("/api/admin/cover-requests", "POST", { ...v, original_teacher_id: Number(v.original_teacher_id), covering_teacher_id: Number(v.covering_teacher_id) })} />}
    </Page>
  )
}
