import { useState } from "react"
import { DataList, FormPanel, Page, Sections, todayIso, useAction, useLoad } from "@edulink/ui"
import { api } from "../../lib/api.js"
import { useAuth } from "../../lib/auth"
import { newClientId, send } from "../../lib/ui.js"

const DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"]

export default function TeacherTimetable() {
  const { user } = useAuth()
  const me = Number(user?.id)
  const snapshot = useLoad(() => api("/api/teacher/timetable/snapshot"), [])
  const [view, setView] = useState("mine")
  const [declaring, setDeclaring] = useState(false)
  const [clientId, setClientId] = useState(() => newClientId("cover"))
  const action = useAction()
  const slots = snapshot.data?.slots
  const times = new Map((snapshot.data?.periods || []).map((p) => [p.n, `${p.s}–${p.e}`]))
  const mine = slots?.filter((s) => s.t === me).sort((a, b) => a.d - b.d || a.p - b.p)
  const covers = snapshot.data?.covers.filter((c) => c.original_teacher_id === me || c.covering_teacher_id === me)
  const others = (slots || []).filter((s) => s.t !== me)
  const respond = (cover, accept) => action.run(async () => { await send(`/api/teacher/cover-requests/${cover.id}/respond`, "POST", { accept }); snapshot.reload() }, accept ? "Cover accepted." : "Cover declined.")

  return (
    <Page title="Timetable" action={{ label: "Declare cover", disabled: !others.length, onClick: () => setDeclaring(true) }}>
      <Sections label="Timetable sections" value={view} onChange={setView} items={[{ value: "mine", label: "My lessons" }, { value: "cover", label: "Cover" }]} />
      {action.notice}
      {view === "mine" && <DataList label="My lessons" rows={mine} error={snapshot.error} onRetry={snapshot.reload} rowKey={(s) => `${s.c}:${s.d}:${s.p}`} emptyTitle="No lessons timetabled" columns={[
        { key: "d", label: "Day", render: (s) => DAYS[s.d - 1] }, { key: "p", label: "Period", render: (s) => `${s.p}${times.has(s.p) ? ` (${times.get(s.p)})` : ""}` },
        { key: "c", label: "Class" }, { key: "s", label: "Subject" },
      ]} />}
      {view === "cover" && <DataList label="Cover requests" rows={covers} error={snapshot.error} emptyTitle="No cover requests" columns={[
        { key: "date", label: "Date" }, { key: "period", label: "Period" }, { key: "class_name", label: "Class" },
        { key: "role", label: "Your part", render: (c) => (c.covering_teacher_id === me ? "Covering" : "Being covered") },
        { key: "status", label: "Status" },
      ]} actions={(c) => c.status === "requested" && c.original_teacher_id === me && <>
        <button type="button" className="btn btn--small" disabled={action.busy} onClick={() => respond(c, true)}>Accept</button>
        <button type="button" className="btn btn--small btn--ghost" disabled={action.busy} onClick={() => respond(c, false)}>Decline</button>
      </>} />}
      {declaring && <FormPanel title="Declare cover" submitLabel="Declare cover" onClose={() => setDeclaring(false)} onDone={() => { setClientId(newClientId("cover")); snapshot.reload() }} fields={[
        { name: "date", label: "Date", type: "date", required: true, value: todayIso() },
        { name: "lesson", label: "Lesson you are covering", type: "select", required: true, options: others.map((s, i) => ({ value: String(i), label: `${DAYS[s.d - 1]} P${s.p} · ${s.c} · ${s.s}` })) },
      ]} onSubmit={(v) => {
        const lesson = others[Number(v.lesson)]
        return send("/api/teacher/cover-requests/declare", "POST", { date: v.date, period: lesson.p, class_name: lesson.c, original_teacher_id: lesson.t, client_id: clientId })
      }} />}
    </Page>
  )
}
