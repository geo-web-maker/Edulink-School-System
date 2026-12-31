import { useState } from "react"
import { Card, ErrorState, Form, Loading, Page, TERMS, useAction, useLoad, weightTotal } from "@edulink/ui"
import { api } from "../../lib/api.js"
import { send, thisYear } from "../../lib/ui.js"

function Scheme({ scheme }) {
  const [components, setComponents] = useState(scheme.components)
  const action = useAction()
  return (
    <Card title={`${scheme.name} (${scheme.level}, ${scheme.outcome_type})`}>
      {components.map((c, i) => (
        <label className="field" key={c.id ?? i}><span>{c.name} weight %{c.standalone && " (standalone)"}</span>
          <input type="number" value={c.weight_percent} disabled={c.standalone} onChange={(e) => setComponents(components.map((x, j) => (i === j ? { ...x, weight_percent: e.target.value } : x)))} />
        </label>
      ))}
      <span className="muted">Weights total {weightTotal(components)}%</span>
      <button type="button" className="btn btn--small" disabled={action.busy} onClick={() => action.run(() => send(`/api/admin/grading-schemes/${scheme.id}/components`, "PUT",
        components.map((c) => ({ id: c.id, name: c.name, weight_percent: Number(c.weight_percent), standalone: c.standalone }))), "Scheme saved.")}>Save</button>
      {action.notice}
    </Card>
  )
}

export default function AdminSettings() {
  const schemes = useLoad(() => api("/api/admin/grading-schemes").then((d) => d.schemes), [])
  const [message, setMessage] = useState("")
  return (
    <Page title="Settings">
      <h2>Grading schemes</h2>
      {schemes.error ? <ErrorState message={schemes.error} onRetry={schemes.reload} /> : !schemes.data ? <Loading />
        : schemes.data.map((s) => <Scheme key={s.id} scheme={s} />)}
      <Card title="Release results">
        <Form submitLabel="Release results" fields={[
          { name: "class_name", label: "Class", required: true },
          { name: "term", label: "Term", type: "select", options: TERMS, required: true, value: "Term 1" },
          { name: "year", label: "Year", type: "number", required: true, value: String(thisYear) },
        ]} onSubmit={async (v) => {
          await send("/api/admin/results/release", "POST", { ...v, published: true })
          setMessage(`Results released for ${v.class_name}.`)
        }} />
        {message && <p className="notice" role="status">{message}</p>}
      </Card>
    </Page>
  )
}
