import { useState } from "react"
import { DataList, Form, FormPanel, Page, SidePanel, matchesSearch, newClientId, titleCase, uniqueSorted, useLoad } from "@edulink/ui"
import { api } from "../../lib/api.js"
import { CATEGORIES, send, useAssignments } from "../../lib/ui.js"

function LogPanel({ onClose, onDone }) {
  const assignments = useAssignments()
  const [chosen, setChosen] = useState("")
  const [clientId] = useState(() => newClientId("incident"))
  const classes = uniqueSorted((assignments.data || []).map((a) => a.class_name))
  const className = chosen || classes[0] || ""
  const students = useLoad(className ? () => api(`/api/teacher/students/${encodeURIComponent(className)}`).then((d) => d.students) : null, [className])
  return (
    <SidePanel title="Log incident" onClose={onClose}>
      <label className="field"><span>Class</span><select value={className} onChange={(e) => setChosen(e.target.value)}>{classes.map((c) => <option key={c}>{c}</option>)}</select></label>
      {!students.data ? <p className="muted">{students.error || "Loading students…"}</p> : <Form key={className} submitLabel="Log incident" fields={[
        { name: "student_id", label: "Student", type: "select", required: true, options: students.data.map((s) => ({ value: String(s.id), label: s.name })) },
        { name: "category", label: "Category", type: "select", required: true, options: CATEGORIES },
        { name: "description", label: "What happened", type: "textarea", required: true, minLength: 5 },
        { name: "escalate", label: "Escalate to the school admin", type: "checkbox" },
      ]} onSubmit={(v) => send("/api/teacher/discipline", "POST", { ...v, student_id: Number(v.student_id), client_id: clientId })} onDone={() => { onDone(); onClose() }} />}
    </SidePanel>
  )
}

export default function TeacherDiscipline() {
  const incidents = useLoad(() => api("/api/teacher/discipline").then((d) => d.incidents), [])
  const [search, setSearch] = useState("")
  const [panel, setPanel] = useState(null)
  return (
    <Page title="Discipline" subtitle="New records stay private to you until an admin reviews them." search={search} onSearch={setSearch} searchLabel="Search incidents" action={{ label: "Log incident", onClick: () => setPanel("log") }}>
      <DataList label="My incidents" rows={incidents.data?.filter((i) => matchesSearch(i, search, ["student", "category", "description"]))} error={incidents.error} onRetry={incidents.reload} emptyTitle="No incidents" columns={[
        { key: "date", label: "Date" }, { key: "student", label: "Student", render: (i) => i.student || i.student_name || `Student ${i.student_id}` }, { key: "category", label: "Category" },
        { key: "description", label: "Details" }, { key: "status", label: "Status", render: (i) => titleCase(i.status) },
      ]} actions={(i) => <button type="button" className="btn btn--small btn--ghost" onClick={() => setPanel(i.id)}>Follow up</button>} />
      {panel === "log" && <LogPanel onClose={() => setPanel(null)} onDone={incidents.reload} />}
      {typeof panel === "number" && <FormPanel title="Add follow-up" submitLabel="Add follow-up" onClose={() => setPanel(null)} onDone={incidents.reload}
        fields={[{ name: "note", label: "Note", type: "textarea", required: true, minLength: 2 }]} onSubmit={(v) => send(`/api/teacher/discipline/${panel}/follow-up`, "POST", v)} />}
    </Page>
  )
}
