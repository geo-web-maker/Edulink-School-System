import { useEffect, useState } from "react"
import { Badge, Card, DataList, FormPanel, Page, Sections, Stat, useAction, useLoad } from "@edulink/ui"
import { api } from "../../lib/api.js"

const TONE = { ok: "approved", warning: "submitted", down: "danger" }
const LABEL = { ok: "Working", warning: "Check", down: "Down" }
const VIEWS = [{ value: "system", label: "System" }, { value: "schools", label: "Schools" }, { value: "errors", label: "Errors" }, { value: "alerts", label: "Alerts" }, { value: "databases", label: "Databases" }, { value: "backups", label: "Backups" }]

const when = (value) => (value ? new Date(value).toLocaleString() : "Never")

function System() {
  const data = useLoad(() => api("/api/superadmin/diagnostics/system"), [])
  const reload = data.reload
  // Refresh while the page is open and visible.
  useEffect(() => {
    const timer = window.setInterval(() => { if (!document.hidden) reload() }, 60000)
    return () => window.clearInterval(timer)
  }, [reload])
  const performance = data.data?.performance
  return (
    <>
      <DataList
        label="System health" rows={data.data?.checks ?? null} error={data.error} onRetry={reload} rowKey={(c) => c.key}
        columns={[
          { key: "label", label: "Service" },
          { key: "status", label: "State", render: (c) => <Badge tone={TONE[c.status]}>{LABEL[c.status]}</Badge> },
          { key: "detail", label: "Detail", render: (c) => (c.key === "cache" && c.used_bytes ? `${c.detail}, ${(c.used_bytes / 1048576).toFixed(1)} MB used, ${c.evicted} evicted` : c.detail) },
        ]}
      />
      {performance && (
        <>
          <div className="card-grid">
            <Stat value={performance.requests} label="Requests, last 24 hours" />
            <Stat value={`${performance.avg_ms} ms`} label="Average response" />
            <Stat value={`${performance.error_rate}%`} label="Failed requests" />
          </div>
          <Card title="Where the server spends its time">
            <DataList
              label="Slowest routes" rows={performance.routes} rowKey={(r) => r.route} emptyTitle="No requests measured yet"
              columns={[
                { key: "route", label: "Request", render: (r) => <span className="mono">{r.route}</span> },
                { key: "count", label: "Count" },
                { key: "avg_ms", label: "Average ms" },
                { key: "max_ms", label: "Slowest ms" },
                { key: "avg_queries", label: "DB queries each" },
              ]}
            />
          </Card>
        </>
      )}
    </>
  )
}

function Schools() {
  const data = useLoad(() => api("/api/superadmin/diagnostics/schools").then((d) => d.schools), [])
  return (
    <DataList
      label="School health" rows={data.data} error={data.error} onRetry={data.reload} emptyTitle="No schools yet"
      columns={[
        { key: "name", label: "School" },
        { key: "issues", label: "Needs attention", render: (s) => (s.issues.length ? <div className="row">{s.issues.map((issue) => <Badge key={issue} tone="submitted">{issue}</Badge>)}</div> : <Badge tone="approved">All good</Badge>) },
        { key: "last_staff_seen_at", label: "Last staff activity", render: (s) => when(s.last_staff_seen_at) },
        { key: "sms_credits", label: "SMS credit" },
      ]}
    />
  )
}

function Events({ level }) {
  const [reference, setReference] = useState("")
  const query = reference.trim().length === 8 ? `&reference=${encodeURIComponent(reference.trim())}` : ""
  const data = useLoad(() => api(`/api/superadmin/diagnostics/events?level=${level}${query}`).then((d) => d.events), [level, query])
  const errors = level === "error"
  return (
    <>
      {errors && <label className="field"><span>Find by reference</span><input value={reference} maxLength={8} onChange={(e) => setReference(e.target.value)} placeholder="8 characters" /></label>}
      <DataList
        label={errors ? "Recent errors" : "Alerts sent"} rows={data.data} error={data.error} onRetry={data.reload}
        emptyTitle={errors ? "No errors recorded" : "No alerts sent"}
        columns={errors ? [
          { key: "at", label: "Time", render: (e) => when(e.at) },
          { key: "reference", label: "Reference", render: (e) => <span className="mono">{e.reference}</span> },
          { key: "school_name", label: "School" },
          { key: "path", label: "Request" },
          { key: "message", label: "Error" },
        ] : [
          { key: "at", label: "Time", render: (e) => when(e.at) },
          { key: "message", label: "Message" },
        ]}
      />
    </>
  )
}

function Databases({ adding, onClose }) {
  const data = useLoad(() => api("/api/superadmin/databases").then((d) => d.databases), [])
  return (
    <>
      <p className="muted">A record of the databases and what each is for. Connection strings stay in the server settings; adding one here does not connect to it.</p>
      <DataList
        label="Databases" rows={data.data} error={data.error} onRetry={data.reload}
        columns={[
          { key: "name", label: "Name" },
          { key: "purpose", label: "Purpose", render: (d) => (d.purpose === "parent_reads" ? "Parent reads" : "Main") },
          { key: "status", label: "Status" },
          { key: "secret_name", label: "Setting name", render: (d) => <span className="mono">{d.secret_name}</span> },
          { key: "school_count", label: "Schools" },
          { key: "region", label: "Region" },
        ]}
      />
      {adding && (
        <FormPanel title="Add database" onClose={onClose} onDone={data.reload} submitLabel="Add database"
          onSubmit={(values) => api("/api/superadmin/databases", { method: "POST", body: JSON.stringify(values) })}
          fields={[
            { name: "name", label: "Name", required: true },
            { name: "region", label: "Region" },
            { name: "purpose", label: "Purpose", type: "select", value: "primary", required: true, options: [{ value: "primary", label: "Main" }, { value: "parent_reads", label: "Parent reads" }] },
            { name: "status", label: "Status", type: "select", value: "standby", required: true, options: [{ value: "standby", label: "Standby" }, { value: "active", label: "Active" }, { value: "retired", label: "Retired" }] },
            { name: "secret_name", label: "Setting name", required: true, hint: "The environment variable name, for example REPLICA_URL. Never paste the connection string." },
          ]} />
      )}
    </>
  )
}

function Backups() {
  const data = useLoad(() => api("/api/superadmin/backups"), [])
  const action = useAction()
  const run = () => action.run(() => api("/api/superadmin/backups/run", { method: "POST" }), "Backup started. Reload in a few minutes.")
  return (
    <>
      {data.data && <p className="muted">{data.data.configured ? `Changes are saved every ${data.data.interval_minutes} minutes while the API is running, with a daily copy from GitHub Actions.` : "Backups are not configured. Set the B2 settings and the master key on the API."}</p>}
      <div className="row">
        <button type="button" className="btn" disabled={action.busy || !data.data?.configured} onClick={run}>Back up now</button>
        <button type="button" className="btn btn--ghost" onClick={data.reload}>Reload</button>
      </div>
      {action.notice}
      <DataList label="Backups" rows={data.data?.databases ?? null} error={data.error} onRetry={data.reload} rowKey={(d) => d.scope} columns={[
        { key: "label", label: "Database" },
        { key: "app", label: "Last from the app", render: (d) => when(d.app) },
        { key: "github", label: "Last from GitHub", render: (d) => when(d.github) },
        { key: "state", label: "State", render: (d) => (d.failed.length ? <Badge tone="danger">Last run failed</Badge> : d.stale ? <Badge tone="danger">Overdue</Badge> : d.last_success ? <Badge tone="approved">Working</Badge> : <Badge tone="submitted">Never run</Badge>) },
      ]} />
    </>
  )
}

export default function Diagnostics() {
  const [view, setView] = useState("system")
  const [adding, setAdding] = useState(false)
  return (
    <Page title="Diagnostics" action={view === "databases" ? { label: "Add database", onClick: () => setAdding(true) } : undefined}>
      <Sections label="Diagnostics view" items={VIEWS} value={view} onChange={setView} />
      {view === "system" && <System />}
      {view === "schools" && <Schools />}
      {view === "errors" && <Events key="errors" level="error" />}
      {view === "alerts" && <Events key="alerts" level="alert" />}
      {view === "databases" && <Databases adding={adding} onClose={() => setAdding(false)} />}
      {view === "backups" && <Backups />}
    </Page>
  )
}
