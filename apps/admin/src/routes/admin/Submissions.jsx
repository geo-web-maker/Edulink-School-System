import { useState } from "react"
import { Card, DataList, Form, Page, matchesSearch, useAction, useLoad } from "@edulink/ui"
import { api } from "../../lib/api.js"
import { send } from "../../lib/ui.js"

function Review({ submission, onDone }) {
  const detail = useLoad(() => api(`/api/admin/submissions/${submission.id}/marks`), [submission.id])
  const action = useAction()
  const bad = detail.data?.out_of_range?.length || 0
  return (
    <Card title={`${submission.class_name} · ${submission.subject}`}>
      {bad > 0 && <p className="auth-error">{bad} mark(s) out of range. Send a query instead of approving.</p>}
      <DataList label="Marks" rows={detail.data?.marks} error={detail.error} onRetry={detail.reload} columns={[
        { key: "student_id", label: "Student", render: (m) => m.student_name || `Student ${m.student_id}` },
        { key: "mark", label: "Mark", render: (m) => <span className={m.mark < 0 || m.mark > m.out_of ? "mark-input--error" : undefined}>{m.mark}/{m.out_of}</span> },
      ]} />
      <button type="button" className="btn" disabled={!detail.data || bad > 0 || action.busy}
        onClick={() => action.run(async () => { await send(`/api/admin/submissions/${submission.id}/approve`); onDone("Submission approved.") })}>Approve</button>
      {action.notice}
      <Form submitLabel="Send query" fields={[{ name: "message", label: "Query to the teacher", type: "textarea", rows: 2, required: true }]}
        onSubmit={(v) => send(`/api/admin/submissions/${submission.id}/query`, "POST", v)} onDone={() => onDone("Query sent.")} />
    </Card>
  )
}

export default function AdminSubmissions() {
  const list = useLoad(() => api("/api/admin/submissions?status=submitted").then((d) => d.submissions), [])
  const [search, setSearch] = useState("")
  const [id, setId] = useState(null)
  const [message, setMessage] = useState("")
  const rows = list.data?.filter((s) => matchesSearch(s, search, ["class_name", "subject"]))
  const selected = list.data?.find((s) => s.id === id)
  return (
    <Page title="Submission review" search={search} onSearch={setSearch} searchLabel="Search class or subject">
      {message && <p className="notice" role="status">{message}</p>}
      <div className={selected ? "split" : undefined}>
        <DataList label="Submissions" rows={rows} error={list.error} onRetry={list.reload} selectedKey={id} emptyTitle="Nothing awaiting review" columns={[
          { key: "class_name", label: "Class" }, { key: "subject", label: "Subject" }, { key: "term", label: "Term", render: (s) => `${s.term} ${s.year}` },
        ]} actions={(s) => <button type="button" className="btn btn--small btn--ghost" aria-label={`Review ${s.class_name} ${s.subject}`} onClick={() => { setMessage(""); setId(s.id) }}>Review</button>} />
        {selected && <Review key={selected.id} submission={selected} onDone={(text) => { setMessage(text); setId(null); list.reload() }} />}
      </div>
    </Page>
  )
}
