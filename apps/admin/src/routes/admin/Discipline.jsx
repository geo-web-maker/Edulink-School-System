import { useState } from "react"
import { Badge, DataList, Form, FormPanel, Page, Sections, SidePanel, matchesSearch, titleCase, todayIso, useLoad } from "@edulink/ui"
import { api } from "../../lib/api.js"
import { send } from "../../lib/ui.js"

const BASE = "/api/admin/discipline"
const SEVERITY = ["minor", "moderate", "severe"].map((v) => ({ value: v, label: titleCase(v) }))
const STATUS = ["open", "reviewed", "closed"].map((v) => ({ value: v, label: titleCase(v) }))
const flags = (i = {}) => [
  { name: "parent_visible", label: "Visible to parent", type: "checkbox", value: Boolean(i.parent_visible) },
  { name: "notify_parent", label: "Notify parent now", type: "checkbox" },
]

export default function Discipline() {
  const [view, setView] = useState("log")
  const [search, setSearch] = useState("")
  const [status, setStatus] = useState("")
  const [panel, setPanel] = useState(null)
  const incidents = useLoad(() => api(BASE).then((d) => d.incidents), [])
  const categories = useLoad(() => api(`${BASE}/categories`).then((d) => d.categories), [])
  const students = useLoad(panel === "add" ? () => api("/api/admin/students?limit=200").then((d) => d.students) : null, [panel === "add"])
  const repeats = useLoad(view === "repeat" ? () => api(`${BASE}/repeat`).then((d) => d.repeat_incidents) : null, [view])
  const rows = incidents.data?.filter((i) => (!status || i.status === status) && matchesSearch(i, search, ["student", "class_name", "category"]))
  const open = incidents.data?.find((i) => i.id === panel?.id)
  const close = () => setPanel(null)

  return (
    <Page title="Discipline" search={search} onSearch={view === "log" ? setSearch : undefined} searchLabel="Search incidents"
      filter={view === "log" ? { label: "Status", value: status, onChange: setStatus, options: [{ value: "", label: "All statuses" }, ...STATUS] } : undefined}
      action={{ label: "Log incident", onClick: () => setPanel("add") }}>
      <Sections label="Discipline sections" value={view} onChange={setView} items={[{ value: "log", label: "Incidents" }, { value: "repeat", label: "Repeat incidents" }, { value: "categories", label: "Categories" }]} />
      {view === "log" && <DataList label="Incidents" rows={rows} error={incidents.error} onRetry={incidents.reload} emptyTitle="No incidents" columns={[
        { key: "date", label: "Date" }, { key: "student", label: "Student" }, { key: "class_name", label: "Class" }, { key: "category", label: "Category" },
        { key: "severity", label: "Severity", render: (i) => <Badge tone={i.severity === "severe" ? "danger" : "default"}>{titleCase(i.severity)}</Badge> },
        { key: "status", label: "Status", render: (i) => <>{titleCase(i.status)}{i.needs_review && <Badge tone="submitted"> Needs review</Badge>}</> },
      ]} actions={(i) => <button type="button" className="btn btn--small btn--ghost" aria-label={`Review incident for ${i.student}`} onClick={() => setPanel({ id: i.id })}>Review</button>} />}
      {view === "repeat" && <DataList label="Repeat incidents" rows={repeats.data} error={repeats.error} onRetry={repeats.reload} rowKey={(r) => r.student_id} emptyTitle="No repeat incidents" columns={[
        { key: "student", label: "Student" }, { key: "class_name", label: "Class" }, { key: "count", label: "Incidents" }, { key: "latest", label: "Latest", render: (r) => `${r.latest.date} · ${r.latest.category}` },
      ]} />}
      {view === "categories" && <>
        <ul>{(categories.data || []).map((c) => <li key={c}>{c}</li>)}</ul>
        <Form key={categories.data?.length} submitLabel="Add category" fields={[{ name: "name", label: "New category", required: true }]} onSubmit={(v) => send(`${BASE}/categories`, "POST", v)} onDone={categories.reload} />
      </>}
      {panel === "add" && (students.data && categories.data ? <FormPanel title="Log incident" submitLabel="Log incident" onClose={close} onDone={incidents.reload} fields={[
        { name: "student_id", label: "Student", type: "select", required: true, options: students.data.map((s) => ({ value: String(s.id), label: `${s.name} · ${s.class_name}` })) },
        { name: "date", label: "Date", type: "date", required: true, value: todayIso() },
        { name: "category", label: "Category", type: "select", required: true, options: categories.data },
        { name: "severity", label: "Severity", type: "select", required: true, value: "minor", options: SEVERITY },
        { name: "description", label: "What happened", type: "textarea", required: true },
        { name: "action_taken", label: "Action taken" },
        ...flags(),
      ]} onSubmit={(v) => send(BASE, "POST", { ...v, student_id: Number(v.student_id) })} /> : <SidePanel title="Log incident" onClose={close}><p className="muted">{students.error || categories.error || "Loading…"}</p></SidePanel>)}
      {open && <FormPanel title={`${open.student} · ${open.category}`} onClose={close} onDone={incidents.reload} fields={[
        { name: "severity", label: "Severity", type: "select", required: true, value: open.severity, options: SEVERITY },
        { name: "status", label: "Status", type: "select", required: true, value: open.status, options: STATUS },
        { name: "action_taken", label: "Action taken", type: "textarea", value: open.action_taken || "" },
        ...flags(open),
      ]} onSubmit={(v) => send(`${BASE}/${open.id}`, "PUT", v)}><p>{open.description}</p></FormPanel>}
    </Page>
  )
}
