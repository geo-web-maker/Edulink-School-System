import { useState } from "react"
import { DataList, Page, Sections, Stat, todayIso, useAction, useLoad } from "@edulink/ui"
import { api } from "../../lib/api.js"
import { send } from "../../lib/ui.js"

const BASE = "/api/admin/attendance"
const listed = (value) => (Array.isArray(value) ? value.map((v) => (typeof v === "string" ? v : v.class_name)).join(", ") : value ?? "None")

export default function Attendance() {
  const [view, setView] = useState("overview")
  const [date, setDate] = useState(todayIso)
  const overview = useLoad(() => api(`${BASE}/overview?date=${date}`), [date])
  const chronic = useLoad(view === "chronic" ? () => api(`${BASE}/chronic`).then((d) => d.students) : null, [view])
  const corrections = useLoad(view === "corrections" ? () => api(`${BASE}/corrections`).then((d) => d.corrections) : null, [view])
  const action = useAction()
  const o = overview.data
  const byClass = o && (Array.isArray(o.rate_by_class) ? o.rate_by_class : Object.entries(o.rate_by_class || {}).map(([class_name, rate_percent]) => ({ class_name, rate_percent })))
  const resolve = (c, body) => action.run(async () => { await send(`${BASE}/corrections/${c.id}/resolve`, "POST", body); corrections.reload() }, "Correction resolved.")

  return (
    <Page title="Attendance">
      <Sections label="Attendance sections" value={view} onChange={setView} items={[{ value: "overview", label: "Day overview" }, { value: "chronic", label: "Chronic absence" }, { value: "corrections", label: "Corrections" }]} />
      {action.notice}
      {view === "overview" && <>
        <label className="field"><span>Date</span><input type="date" value={date} onChange={(e) => setDate(e.target.value)} /></label>
        {o && <div className="card-grid"><Stat value={`${o.rate_percent ?? "—"}%`} label="Attendance rate" /><Stat value={o.register_count} label="Registers" /><Stat value={[].concat(o.flagged_midday || []).length} label="Flagged at midday" /></div>}
        {o && <p>Missing registers: {listed(o.missing_register_classes) || "None"}</p>}
        <DataList label="Rate by class" rows={byClass} error={overview.error} onRetry={overview.reload} rowKey={(r) => r.class_name} columns={[{ key: "class_name", label: "Class" }, { key: "rate_percent", label: "Rate", render: (r) => `${r.rate_percent}%` }]} />
      </>}
      {view === "chronic" && <DataList label="Chronic absence" rows={chronic.data} error={chronic.error} onRetry={chronic.reload} rowKey={(s) => s.student_id} emptyTitle="No chronic absence" columns={[
        { key: "name", label: "Student" }, { key: "class_name", label: "Class" }, { key: "rate_percent", label: "Rate", render: (s) => `${s.rate_percent}%` }, { key: "sessions", label: "Sessions" },
      ]} />}
      {view === "corrections" && <DataList label="Corrections" rows={corrections.data} error={corrections.error} onRetry={corrections.reload} emptyTitle="No open corrections" columns={[
        { key: "kind", label: "Kind" }, { key: "reason", label: "Reason" },
        { key: "change", label: "Versions", render: (c) => <details><summary>Compare</summary><pre className="mono">{JSON.stringify(c.kind === "conflict" ? c.versions : c.proposed, null, 2)}</pre></details> },
      ]} actions={(c) => <>
        {c.kind === "conflict" ? <>
          <button type="button" className="btn btn--small" disabled={action.busy} onClick={() => resolve(c, { action: "approve", choose: "a" })}>Keep first</button>
          <button type="button" className="btn btn--small" disabled={action.busy} onClick={() => resolve(c, { action: "approve", choose: "b" })}>Keep second</button>
        </> : <button type="button" className="btn btn--small" disabled={action.busy} onClick={() => resolve(c, { action: "approve" })}>Approve</button>}
        <button type="button" className="btn btn--small btn--ghost" disabled={action.busy} onClick={() => resolve(c, { action: "dismiss" })}>Dismiss</button>
      </>} />}
    </Page>
  )
}
