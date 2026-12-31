import { useState } from "react"
import { Badge, DataList, Form, FormPanel, Page, SidePanel, matchesSearch, useAction, useLoad } from "@edulink/ui"
import { api } from "../../lib/api.js"
import { phoneRule, send } from "../../lib/ui.js"
import ImportPanel from "../../components/ImportPanel.jsx"

function SubjectsEditor({ teacher }) {
  const data = useLoad(() => api(`/api/admin/teachers/${teacher.id}/subjects`), [teacher.id])
  const [rows, setRows] = useState(null)
  const action = useAction()
  const current = rows ?? data.data?.assignments?.map((a) => ({ subject: a.subject, class_name: a.class_name }))
  if (!current) return <p className="muted">{data.error || "Loading subjects…"}</p>
  const update = (i, key, value) => setRows(current.map((r, j) => (i === j ? { ...r, [key]: value } : r)))
  return (
    <div className="form">
      <span className="muted">Leave empty to allow any class under the display subject.</span>
      {current.map((r, i) => (
        <div className="row" key={i}>
          <input aria-label={`Subject ${i + 1}`} placeholder="Subject" value={r.subject} onChange={(e) => update(i, "subject", e.target.value)} />
          <input aria-label={`Class ${i + 1}`} placeholder="Class" value={r.class_name} onChange={(e) => update(i, "class_name", e.target.value)} />
          <button type="button" className="btn btn--small btn--ghost" onClick={() => setRows(current.filter((_, j) => j !== i))}>Remove</button>
        </div>
      ))}
      <div className="row">
        <button type="button" className="btn btn--small btn--ghost" onClick={() => setRows([...current, { subject: "", class_name: "" }])}>Add class</button>
        <button type="button" className="btn btn--small" disabled={action.busy} onClick={() => action.run(() => send(`/api/admin/teachers/${teacher.id}/subjects`, "PUT", current.filter((r) => r.subject && r.class_name)), "Subjects saved.")}>Save subjects</button>
      </div>
      {action.notice}
    </div>
  )
}

function Manage({ teacher, onClose, onChanged }) {
  const action = useAction()
  const toggle = () => action.run(async () => {
    await send(`/api/admin/teachers/${teacher.id}/${teacher.active ? "revoke" : "reactivate"}`)
    onChanged()
  }, teacher.active ? "Access revoked." : "Access restored.")
  return (
    <SidePanel title={teacher.name} onClose={onClose}>
      <p className="muted">{teacher.subject} · {teacher.phone}</p>
      {teacher.can_teach && <><h3>Subjects and classes</h3><SubjectsEditor teacher={teacher} /></>}
      <h3>Class teacher</h3>
      <Form submitLabel="Save class teacher" fields={[{ name: "class_name", label: "Class (empty to clear)" }]}
        onSubmit={(v) => send(`/api/admin/teachers/${teacher.id}/class-teacher`, "PUT", { class_name: v.class_name.trim() || null })} onDone={onChanged} />
      <h3>Access</h3>
      <button type="button" className="btn btn--ghost" disabled={action.busy} onClick={toggle}>{teacher.active ? "Revoke access" : "Reactivate"}</button>
      {action.notice}
      {!teacher.is_owner && <>
        <h3>Remove</h3>
        <Form submitLabel="Remove teacher" danger fields={[
          { name: "confirm_name", label: `Type "${teacher.name}" to confirm`, required: true },
          { name: "reason", label: "Reason", type: "textarea", rows: 2, required: true },
        ]} onSubmit={(v) => send(`/api/admin/teachers/${teacher.id}/remove`, "POST", v)} onDone={() => { onChanged(); onClose() }} />
      </>}
    </SidePanel>
  )
}

export default function AdminTeachers() {
  const teachers = useLoad(() => api("/api/admin/teachers").then((d) => d.teachers), [])
  const [search, setSearch] = useState("")
  const [status, setStatus] = useState("")
  const [panel, setPanel] = useState(null)
  const [message, setMessage] = useState("")
  const rows = teachers.data?.filter((t) => (!status || (status === "active") === Boolean(t.active)) && matchesSearch(t, search, ["name", "subject", "phone"]))
  const managed = teachers.data?.find((t) => t.id === panel?.id)
  const close = () => setPanel(null)

  return (
    <Page title="Teachers" search={search} onSearch={setSearch} searchLabel="Search teachers"
      filter={{ label: "Status", value: status, onChange: setStatus, options: [{ value: "", label: "All" }, { value: "active", label: "Active" }, { value: "revoked", label: "Revoked" }] }}
      action={{ label: "Add teacher", onClick: () => setPanel({ type: "add" }) }}>
      <div><button type="button" className="btn btn--small btn--ghost" onClick={() => setPanel({ type: "import" })}>Import list</button></div>
      {message && <p className="notice" role="status">{message}</p>}
      <DataList label="Teachers" rows={rows} error={teachers.error} onRetry={teachers.reload} emptyTitle="No teachers to show" columns={[
        { key: "name", label: "Name" }, { key: "subject", label: "Subject" }, { key: "phone", label: "Phone" },
        { key: "access", label: "Access", render: (t) => [t.can_teach && "Teacher", t.is_admin && "Admin"].filter(Boolean).join(" + ") || "No app access" },
        { key: "active", label: "Status", render: (t) => <><Badge tone={t.active ? "approved" : "danger"}>{t.active ? "Active" : "Revoked"}</Badge>{t.must_change_password && <Badge> Pending setup</Badge>}</> },
      ]} actions={(t) => <button type="button" className="btn btn--small btn--ghost" aria-label={`Manage ${t.name}`} onClick={() => setPanel({ type: "manage", id: t.id })}>Manage</button>} />
      {panel?.type === "add" && <FormPanel title="Add teacher" submitLabel="Add teacher" onClose={close} fields={[
        { name: "name", label: "Name", required: true },
        { name: "subject", label: "Subject", required: true },
        { name: "phone", label: "Phone", type: "tel", required: true, placeholder: "+2567XXXXXXXX" },
        { name: "can_teach", label: "Can teach", type: "checkbox", value: true },
        { name: "is_admin", label: "School admin", type: "checkbox" },
      ]} onSubmit={(v) => { phoneRule(v.phone); return send("/api/admin/teachers", "POST", v) }}
        onDone={(r) => { setMessage(`${r.teacher.name} was created and sent a temporary password by SMS.`); teachers.reload() }} />}
      {panel?.type === "manage" && managed && <Manage teacher={managed} onClose={close} onChanged={teachers.reload} />}
      {panel?.type === "import" && <ImportPanel title="Import teachers" path="/api/admin/teachers" columns={["name", "phone", "primary subject", "class name"]}
        toRow={(r) => ({ name: r.name || "", phone: r.phone || "", primary_subject: r.primary_subject || r.subject || "", class_name: r.class_name || r.class || "" })}
        onClose={close} onImported={(text) => { setMessage(text); teachers.reload() }} />}
    </Page>
  )
}
