import { useState } from "react"
import { Badge, DataList, Form, FormPanel, Page, SidePanel, titleCase, uniqueSorted, useAction, useLoad } from "@edulink/ui"
import { api } from "../../lib/api.js"
import { phoneRule, send, thisYear } from "../../lib/ui.js"
import ImportPanel from "../../components/ImportPanel.jsx"

const studentFields = (s = {}) => [
  { name: "name", label: "Name", required: true, value: s.name || "" },
  { name: "class_name", label: "Class", required: true, value: s.class_name || "" },
  { name: "parent_phone", label: "Parent phone", type: "tel", required: true, value: s.parent_phone || "", placeholder: "+2567XXXXXXXX" },
  { name: "uneb_index_number", label: "UNEB index number (S3, S4, S6)", value: s.uneb_index_number || "" },
]
const save = (path, method) => (values) => {
  phoneRule(values.parent_phone)
  return send(path, method, values)
}

function Subjects({ student }) {
  const data = useLoad(() => api(`/api/admin/students/${student.id}/subjects?year=${thisYear}`), [student.id])
  if (!data.data) return <p className="muted">{data.error || "Loading subjects…"}</p>
  return <Form submitLabel="Save optional subjects" fields={[{ name: "subjects", label: `Optional subjects ${thisYear} (comma separated)`, value: (data.data.subjects || []).join(", ") }]}
    onSubmit={(v) => send(`/api/admin/students/${student.id}/subjects`, "PUT", { year: thisYear, optional_subjects: v.subjects.split(",").map((x) => x.trim()).filter(Boolean) })}
    onDone={data.reload} />
}

function Manage({ student, onClose, onChanged }) {
  const action = useAction()
  const remove = () => {
    if (!window.confirm(`Remove ${student.name}? This cannot be undone.`)) return
    action.run(async () => { await send(`/api/admin/students/${student.id}`, "DELETE"); onChanged(); onClose() })
  }
  return (
    <SidePanel title={student.name} onClose={onClose}>
      <h3>Details</h3>
      <Form submitLabel="Save details" fields={studentFields(student)} onSubmit={save(`/api/admin/students/${student.id}`, "PUT")} onDone={onChanged} />
      <h3>Subjects</h3>
      <Subjects student={student} />
      <h3>Status</h3>
      <Form submitLabel="Change status" fields={[
        { name: "status", label: "Status", type: "select", required: true, value: student.status || "active", options: ["active", "expelled", "graduated", "withdrawn"].map((v) => ({ value: v, label: titleCase(v) })) },
        { name: "note", label: "Note", type: "textarea", rows: 2 },
      ]} onSubmit={(v) => send(`/api/admin/students/${student.id}/status`, "POST", v)} onDone={onChanged} />
      <button type="button" className="btn btn--danger" disabled={action.busy} onClick={remove}>Remove student</button>
      {action.notice}
    </SidePanel>
  )
}

function Promote({ classes, onClose, onDone }) {
  const [plan, setPlan] = useState(null)
  return (
    <SidePanel title="Promote a class" onClose={onClose}>
      <Form submitLabel="Preview promotion" fields={[
        { name: "from_class", label: "From class", type: "select", required: true, options: classes },
        { name: "to_class", label: "To class", required: true },
        { name: "year", label: "Year", type: "number", required: true, value: String(thisYear) },
      ]} onSubmit={async (v) => {
        const body = { ...v, student_ids: null }
        setPlan({ body, result: await send("/api/admin/students/promote/preview", "POST", body) })
      }} />
      {plan && <>
        <p role="status">Promote {plan.body.from_class} to {plan.body.to_class} for {plan.body.year}?</p>
        <Form key={JSON.stringify(plan.body)} submitLabel="Promote class" fields={[]} danger onSubmit={() => send("/api/admin/students/promote", "POST", plan.body)} onDone={() => { onDone(); onClose() }} />
      </>}
    </SidePanel>
  )
}

export default function AdminStudents() {
  const students = useLoad(() => api("/api/admin/students?limit=200").then((d) => d), [])
  const [search, setSearch] = useState("")
  const [className, setClassName] = useState("")
  const [panel, setPanel] = useState(null)
  const [message, setMessage] = useState("")
  const all = students.data?.students
  const classes = uniqueSorted((all || []).map((s) => s.class_name))
  const rows = all?.filter((s) => (!className || s.class_name === className) && `${s.name} ${s.parent_phone} ${s.uneb_index_number || ""}`.toLowerCase().includes(search.trim().toLowerCase()))
  const managed = all?.find((s) => s.id === panel?.id)
  const close = () => setPanel(null)

  return (
    <Page title="Students" subtitle={students.data && students.data.total > (all?.length || 0) ? `Showing the first ${all.length} of ${students.data.total}.` : undefined}
      search={search} onSearch={setSearch} searchLabel="Search students"
      filter={{ label: "Class", value: className, onChange: setClassName, options: [{ value: "", label: "All classes" }, ...classes.map((c) => ({ value: c, label: c }))] }}
      action={{ label: "Add student", onClick: () => setPanel({ type: "add" }) }}>
      <div className="row">
        <button type="button" className="btn btn--small btn--ghost" onClick={() => setPanel({ type: "import" })}>Import list</button>
        <button type="button" className="btn btn--small btn--ghost" onClick={() => setPanel({ type: "promote" })}>Promote a class</button>
      </div>
      {message && <p className="notice" role="status">{message}</p>}
      <DataList label="Students" rows={rows} error={students.error} onRetry={students.reload} emptyTitle="No students to show" columns={[
        { key: "name", label: "Name" }, { key: "class_name", label: "Class" }, { key: "parent_phone", label: "Parent phone" },
        { key: "uneb_index_number", label: "UNEB index", render: (s) => s.uneb_index_number || "—" },
        { key: "status", label: "Status", render: (s) => <Badge>{titleCase(s.status || "active")}</Badge> },
      ]} actions={(s) => <button type="button" className="btn btn--small btn--ghost" aria-label={`Manage ${s.name}`} onClick={() => setPanel({ type: "manage", id: s.id })}>Manage</button>} />
      {panel?.type === "add" && <FormPanel title="Add student" submitLabel="Add student" fields={studentFields()} onSubmit={save("/api/admin/students", "POST")} onDone={students.reload} onClose={close} />}
      {panel?.type === "manage" && managed && <Manage student={managed} onClose={close} onChanged={students.reload} />}
      {panel?.type === "promote" && <Promote classes={classes} onClose={close} onDone={students.reload} />}
      {panel?.type === "import" && <ImportPanel title="Import students" path="/api/admin/students" columns={["name", "class name", "parent phone", "uneb index"]}
        toRow={(r) => ({ name: r.name || "", class_name: r.class_name || r.class || "", parent_phone: r.parent_phone || r.phone || "", uneb_index: r.uneb_index || r.uneb_index_number || "" })}
        onClose={close} onImported={(text) => { setMessage(text); students.reload() }} />}
    </Page>
  )
}
