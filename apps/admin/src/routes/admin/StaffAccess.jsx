import { useState } from "react"
import { DataList, Form, FormPanel, Page, Sections, SidePanel, matchesSearch, shortDate, titleCase, useLoad } from "@edulink/ui"
import { api } from "../../lib/api.js"
import { phoneRule, send } from "../../lib/ui.js"

const PAGES = ["dashboard", "analytics", "students", "teachers", "attendance", "timetable", "bursar", "discipline", "communications", "submissions", "settings", "staff"]
const LEVELS = [{ value: "off", label: "Off" }, { value: "view", label: "View" }, { value: "edit", label: "Edit" }]
const accessFields = (access = {}) => PAGES.map((p) => ({ name: `page_${p}`, label: titleCase(p), type: "select", required: true, options: LEVELS, value: access[p] || "off" }))
const toAccess = (v) => Object.fromEntries(PAGES.map((p) => [p, v[`page_${p}`]]))

export default function StaffAccess() {
  const [view, setView] = useState("staff")
  const [search, setSearch] = useState("")
  const [panel, setPanel] = useState(null)
  const staff = useLoad(() => api("/api/admin/staff").then((d) => d.staff), [])
  const audit = useLoad(view === "audit" ? () => api("/api/admin/audit").then((d) => d.audit) : null, [view])
  const selected = staff.data?.find((s) => s.id === panel)
  const close = () => setPanel(null)
  return (
    <Page title="Staff access" search={search} onSearch={setSearch} searchLabel="Search" action={{ label: "Add staff", onClick: () => setPanel("add") }}>
      <Sections label="Staff sections" value={view} onChange={setView} items={[{ value: "staff", label: "Staff" }, { value: "audit", label: "Audit log" }]} />
      {view === "staff" && <DataList label="Staff" rows={staff.data?.filter((s) => matchesSearch(s, search, ["name", "phone"]))} error={staff.error} onRetry={staff.reload} columns={[
        { key: "name", label: "Name" }, { key: "phone", label: "Phone" }, { key: "summary", label: "Access", render: (s) => (s.is_owner ? "Owner" : s.summary) }, { key: "status", label: "Status" },
      ]} actions={(s) => !s.is_owner && <button type="button" className="btn btn--small btn--ghost" aria-label={`Edit access for ${s.name}`} onClick={() => setPanel(s.id)}>Edit</button>} />}
      {view === "audit" && <DataList label="Audit log" rows={audit.data?.filter((a) => matchesSearch(a, search, ["action", "category"]))} error={audit.error} onRetry={audit.reload} emptyTitle="No events" columns={[
        { key: "at", label: "When", render: (a) => shortDate(a.at) }, { key: "actor_id", label: "Actor" }, { key: "category", label: "Category" }, { key: "action", label: "Action" },
      ]} />}
      {panel === "add" && <FormPanel title="Add staff" submitLabel="Add staff" onClose={close} onDone={staff.reload}
        fields={[{ name: "name", label: "Name", required: true }, { name: "phone", label: "Phone", type: "tel", required: true, placeholder: "+2567XXXXXXXX" }, ...accessFields()]}
        onSubmit={(v) => { phoneRule(v.phone); return send("/api/admin/staff", "POST", { name: v.name, phone: v.phone, access: toAccess(v) }) }} />}
      {selected && <SidePanel title={selected.name} onClose={close}>
        <Form submitLabel="Save access" fields={accessFields(selected.access)} onSubmit={(v) => send(`/api/admin/staff/${selected.id}/access`, "PUT", { access: toAccess(v) })} onDone={() => { staff.reload(); close() }} />
        <Form submitLabel="Remove staff" danger fields={[]} onSubmit={() => (window.confirm(`Remove ${selected.name}?`) ? send(`/api/admin/staff/${selected.id}`, "DELETE").then(() => true) : false)} onDone={(ok) => { if (ok) { staff.reload(); close() } }} />
      </SidePanel>}
    </Page>
  )
}
