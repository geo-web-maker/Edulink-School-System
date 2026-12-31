import { useState } from "react"
import { Badge, Card, DataList, ErrorState, FormPanel, Loading, Page, saveBlob, shortDate, titleCase, ugx, useAction, useLoad } from "@edulink/ui"
import { api, apiBlob } from "../../lib/api.js"
import { send } from "../../lib/ui.js"

const BASE = "/api/admin/subscription"

export default function Subscription() {
  const info = useLoad(() => api(BASE), [])
  const [panel, setPanel] = useState(null)
  const action = useAction()
  if (info.error) return <ErrorState message={info.error} onRetry={info.reload} />
  if (!info.data) return <Loading />
  const d = info.data
  const sub = d.subscription || {}
  const receipt = (r) => action.run(async () => {
    const file = await apiBlob(`${BASE}/receipts/${r.id}/pdf`)
    saveBlob({ blob: file.blob, filename: file.filename || `receipt-${r.id}.pdf` })
  })
  return (
    <Page title="Subscription" action={{ label: "Schedule payment", onClick: () => setPanel("pay") }}>
      {action.notice}
      <Card title={`${titleCase(sub.plan || "basic_trial")} plan`}>
        <Badge>{sub.status_label || titleCase(sub.status)}</Badge>
        <span>Paid until {shortDate(sub.access_end)}{sub.days_left !== undefined && sub.days_left !== null ? ` · ${sub.days_left} day(s) left` : ""}</span>
        <ul>{Object.entries(d.features || {}).map(([k, f]) => <li key={k}>{titleCase(k)}: {f.enabled ? "included" : "not included"}</li>)}</ul>
      </Card>
      <Card title="How to pay"><p style={{ whiteSpace: "pre-wrap" }}>{d.how_to_pay || "Contact EduLink support."}</p></Card>
      <Card title="Scheduled payments">
        <DataList label="Scheduled payments" rows={d.scheduled_payments || []} emptyTitle="None scheduled" columns={[
          { key: "expected_date", label: "Date", render: (p) => shortDate(p.expected_date) }, { key: "amount_ugx", label: "Amount", render: (p) => ugx(p.amount_ugx) },
          { key: "method", label: "Method", render: (p) => titleCase(p.method) }, { key: "status", label: "Status" },
        ]} />
      </Card>
      <Card title="Receipts">
        <DataList label="Receipts" rows={d.receipts || []} emptyTitle="No receipts yet" columns={[
          { key: "received_at", label: "Date", render: (r) => shortDate(r.received_at) }, { key: "amount_ugx", label: "Amount", render: (r) => ugx(r.amount_ugx) }, { key: "reference", label: "Reference" },
        ]} actions={(r) => <button type="button" className="btn btn--small btn--ghost" onClick={() => receipt(r)}>PDF</button>} />
      </Card>
      <Card title="Support" actions={<button type="button" className="btn btn--small" onClick={() => setPanel("support")}>Contact support</button>}>
        <DataList label="Support messages" rows={d.messages || []} rowKey={(m) => m.id} emptyTitle="No messages" columns={[{ key: "subject", label: "Subject" }, { key: "body", label: "Message" }]} />
      </Card>
      {panel === "pay" && <FormPanel title="Schedule payment" submitLabel="Schedule" onClose={() => setPanel(null)} onDone={info.reload} fields={[
        { name: "amount_ugx", label: "Amount (UGX)", type: "number", min: 1, required: true },
        { name: "expected_date", label: "Expected date", type: "date", required: true },
        { name: "method", label: "Method", type: "select", required: true, value: "mobile_money", options: [{ value: "mobile_money", label: "Mobile money" }, { value: "bank_transfer", label: "Bank transfer" }, { value: "cash", label: "Cash" }] },
      ]} onSubmit={(v) => send(`${BASE}/scheduled-payments`, "POST", v)} />}
      {panel === "support" && <FormPanel title="Contact support" submitLabel="Send" onClose={() => setPanel(null)} onDone={info.reload} fields={[
        { name: "subject", label: "Subject", required: true }, { name: "body", label: "Message", type: "textarea", required: true },
      ]} onSubmit={(v) => send(`${BASE}/messages`, "POST", v)} />}
    </Page>
  )
}
