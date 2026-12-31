import { useState } from "react"
import { Badge, DataList, Form, Page, SidePanel, Stat, matchesSearch, shortDate, titleCase, useAction, useLoad } from "@edulink/ui"
import { api } from "../../lib/api.js"
import { send } from "../../lib/ui.js"

const BASE = "/api/admin/communications"

function Compose({ onClose, onSent }) {
  const [review, setReview] = useState(null)
  return (
    <SidePanel title="New notice" onClose={onClose}>
      <div hidden={Boolean(review)}>
        <Form submitLabel="Review notice" fields={[
          { name: "audience_type", label: "Send to", type: "select", required: true, value: "school_parents", options: [{ value: "school_parents", label: "All parents" }, { value: "class", label: "Parents of a class" }, { value: "parent", label: "One parent" }, { value: "teachers", label: "Teachers" }] },
          { name: "audience_value", label: "Class name or parent phone", required: true, show: (v) => ["class", "parent"].includes(v.audience_type) },
          { name: "subject", label: "Subject", required: true },
          { name: "body", label: "Message", type: "textarea", required: true, rows: 6 },
          { name: "priority", label: "Priority", type: "select", required: true, value: "general", options: [{ value: "general", label: "General" }, { value: "urgent", label: "Urgent" }] },
          { name: "sms", label: "Also send by SMS", type: "checkbox" },
          { name: "send_at", label: "Schedule for (optional)", type: "datetime-local" },
        ]} onSubmit={async ({ sms, ...v }) => {
          if (v.subject.length > 120) throw new Error("Subject must be 120 characters or fewer.")
          const body = { ...v, audience_value: ["class", "parent"].includes(v.audience_type) ? v.audience_value.trim() : null, channels: sms ? ["in_app", "sms"] : ["in_app"], send_at: v.send_at || null, source: "manual" }
          setReview({ body, result: await send(`${BASE}/notices?dry_run=true`, "POST", body) })
        }} />
      </div>
      {review && <>
        <p role="status">{review.result.audience_count} recipient(s), about {review.result.sms_estimate} SMS{review.result.scheduled ? ", scheduled" : ""}.</p>
        <Form fields={[]} submitLabel="Send notice" onSubmit={() => send(`${BASE}/notices`, "POST", review.body)} onDone={() => { onSent(); onClose() }} />
        <button type="button" className="btn btn--ghost" onClick={() => setReview(null)}>Back</button>
      </>}
    </SidePanel>
  )
}

function Detail({ id, onClose }) {
  const detail = useLoad(() => api(`${BASE}/notices/${id}`), [id])
  const d = detail.data
  return (
    <SidePanel title={d?.notice?.subject || "Notice"} onClose={onClose}>
      {!d ? <p className="muted">{detail.error || "Loading…"}</p> : <>
        <p>{d.notice.body}</p>
        <ul>{Object.entries(d.counts || {}).map(([k, v]) => <li key={k}>{titleCase(k)}: {typeof v === "object" ? JSON.stringify(v) : v}</li>)}</ul>
        {d.failed?.length > 0 && <p className="auth-error">{d.failed.length} delivery(ies) failed.</p>}
      </>}
    </SidePanel>
  )
}

export default function Communications() {
  const summary = useLoad(() => api(`${BASE}/summary`), [])
  const notices = useLoad(() => api(`${BASE}/notices`).then((d) => d.notices), [])
  const [search, setSearch] = useState("")
  const [panel, setPanel] = useState(null)
  const action = useAction()
  const s = summary.data
  return (
    <Page title="Messages" search={search} onSearch={setSearch} searchLabel="Search notices" action={{ label: "New notice", onClick: () => setPanel("new") }}>
      {s && <div className="card-grid"><Stat value={s.total_parents} label="Parents" /><Stat value={s.push_enabled} label="Push enabled" /><Stat value={s.sms_only} label="SMS only" /><Stat value={s.unreachable} label="Unreachable" /></div>}
      <div><button type="button" className="btn btn--small btn--ghost" disabled={action.busy} onClick={() => action.run(async () => { const r = await send(`${BASE}/process-due`, "POST", {}); notices.reload(); return r }, (r) => `${r.queued} scheduled notice(s) queued.`)}>Send due notices</button></div>
      {action.notice}
      <DataList label="Notices" rows={notices.data?.filter((n) => matchesSearch(n, search, ["subject", "body"]))} error={notices.error} onRetry={notices.reload} emptyTitle="No notices yet" columns={[
        { key: "created_at", label: "Created", render: (n) => shortDate(n.created_at) }, { key: "subject", label: "Subject" },
        { key: "audience_type", label: "Audience", render: (n) => titleCase(n.audience_type) },
        { key: "status", label: "Status", render: (n) => <Badge tone={n.status === "scheduled" ? "submitted" : "default"}>{titleCase(n.status)}</Badge> },
      ]} actions={(n) => <>
        <button type="button" className="btn btn--small btn--ghost" aria-label={`Details of ${n.subject}`} onClick={() => setPanel(n.id)}>Details</button>
        {n.status === "scheduled" && <button type="button" className="btn btn--small btn--ghost" onClick={() => window.confirm("Cancel this notice?") && action.run(async () => { await send(`${BASE}/notices/${n.id}/cancel`, "POST", {}); notices.reload() }, "Notice cancelled.")}>Cancel</button>}
      </>} />
      {panel === "new" && <Compose onClose={() => setPanel(null)} onSent={notices.reload} />}
      {typeof panel === "number" && <Detail id={panel} onClose={() => setPanel(null)} />}
    </Page>
  )
}
