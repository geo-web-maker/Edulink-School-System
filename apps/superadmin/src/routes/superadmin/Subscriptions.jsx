import { useState } from "react"
import { Badge, Card, DataList, FormPanel, Page, Stat, matchesSearch, shortDate, subscriptionSummary, titleCase, todayIso, ugx, useLoad } from "@edulink/ui"
import { api } from "../../lib/api.js"

const PLANS = [{ value: "basic_trial", label: "Basic trial" }, { value: "standard", label: "Standard" }, { value: "premium", label: "Premium" }]
const METHODS = [{ value: "mobile_money", label: "Mobile money" }, { value: "bank_transfer", label: "Bank transfer" }, { value: "cash", label: "Cash" }]
const send = (path, method, body) => api(path, { method, body: JSON.stringify(body) })

/** A few billing requests at a time, so a long school list does not flood the API. */
async function loadOverview() {
  const { schools } = await api("/api/superadmin/schools")
  const rows = []
  for (let i = 0; i < schools.length; i += 6) {
    rows.push(...await Promise.all(schools.slice(i, i + 6).map(async (school) => {
      try {
        const billing = await api(`/api/superadmin/schools/${school.id}/billing`)
        return { ...school, outstanding: billing.outstanding_ugx }
      } catch {
        return { ...school, outstanding: null }
      }
    })))
  }
  return rows
}

function Detail({ school, onChanged }) {
  const base = `/api/superadmin/schools/${school.id}`
  const billing = useLoad(() => api(`${base}/billing`), [school.id])
  const sub = useLoad(() => api(`${base}/subscription`), [school.id])
  const [form, setForm] = useState(null)
  const [sms, setSms] = useState(null)
  const done = () => { billing.reload(); sub.reload(); onChanged() }
  const invoices = billing.data?.invoices || []
  const due = invoices.filter((i) => i.status === "due")
  const features = Object.entries(sub.data?.features || {})
  const status = subscriptionSummary(school)

  const forms = {
    payment: {
      title: "Record payment", submitLabel: "Record payment",
      fields: [
        { name: "invoice_id", label: "Invoice", type: "select", placeholder: "No invoice", options: due.map((i) => ({ value: String(i.id), label: `${i.number} · ${i.period} · ${ugx(i.amount_ugx)}` })) },
        { name: "amount_ugx", label: "Amount (UGX)", type: "number", min: 1, required: true, value: due[0] ? String(due[0].amount_ugx) : "" },
        { name: "method", label: "Method", type: "select", options: METHODS, required: true, value: "mobile_money" },
        { name: "reference", label: "Transaction reference" },
        { name: "extends_access_to", label: "Extends access to", type: "date", required: true },
      ],
      onSubmit: (v) => send(`${base}/payments`, "POST", { ...v, invoice_id: v.invoice_id ? Number(v.invoice_id) : null }),
    },
    invoice: {
      title: "Create invoice", submitLabel: "Create invoice",
      fields: [
        { name: "period", label: "Period", required: true, placeholder: "Term 1 annual plan" },
        { name: "amount_ugx", label: "Amount (UGX)", type: "number", min: 1, required: true },
        { name: "due_date", label: "Due date", type: "date", required: true },
      ],
      onSubmit: (v) => send(`${base}/invoices`, "POST", v),
    },
    plan: {
      title: "Change plan", submitLabel: "Save plan",
      fields: [
        { name: "plan", label: "Plan", type: "select", options: PLANS, required: true, value: sub.data?.plan || "basic_trial" },
        { name: "status", label: "Status", type: "select", required: true, value: school.status === "suspended" ? "suspended" : "active", options: [{ value: "active", label: "Active" }, { value: "suspended", label: "Suspended" }] },
        { name: "access_start", label: "Access starts", type: "date", value: sub.data?.access_start?.slice(0, 10) || todayIso() },
        { name: "access_end", label: "Access ends", type: "date", value: sub.data?.access_end?.slice(0, 10) || "" },
        { name: "grace_days", label: "Grace days", type: "number", min: 0, max: 30, value: String(sub.data?.grace_days ?? 7) },
      ],
      onSubmit: (v) => send(`${base}/subscription`, "PUT", { ...v, access_start: v.access_start || null, access_end: v.access_end || null, grace_days: v.grace_days ?? 7 }),
    },
    features: {
      title: "Feature access", submitLabel: "Save features",
      fields: features.map(([key, f]) => ({ name: key, label: `${titleCase(key)}: ${f.description}`, type: "checkbox", value: f.enabled })),
      onSubmit: (v) => send(`${base}/features`, "PUT", { features: v }),
    },
    sms: {
      title: "Top up SMS credits", submitLabel: "Add credits",
      fields: [
        { name: "credits", label: "Credits", type: "number", min: 1, max: 1000000, required: true },
        { name: "reference", label: "Purchase reference" },
      ],
      onSubmit: async (v) => { const r = await send(`${base}/sms-credits`, "POST", v); setSms(r.sms_credit_balance); return r },
    },
  }

  return (
    <Card title={school.name}>
      <div className="row"><Badge tone={status.tone}>{status.label}</Badge><span>{titleCase(school.plan || "basic_trial")} plan</span></div>
      <span className="muted">Paid until {shortDate(school.access_end)} · SMS credits: {sms ?? school.sms_credit_balance ?? 0}</span>
      <div className="row">
        <button type="button" className="btn" disabled={!billing.data} onClick={() => setForm("payment")}>Record payment</button>
        <button type="button" className="btn btn--ghost" onClick={() => setForm("invoice")}>Create invoice</button>
        <button type="button" className="btn btn--ghost" disabled={!sub.data} onClick={() => setForm("plan")}>Change plan</button>
        <button type="button" className="btn btn--ghost" onClick={() => setForm("sms")}>Top up SMS</button>
        <button type="button" className="btn btn--ghost" disabled={!sub.data} onClick={() => setForm("features")}>Feature access</button>
      </div>
      {sub.error && <p className="auth-error" role="alert">{sub.error}</p>}
      <Stat value={billing.data ? ugx(billing.data.outstanding_ugx) : "…"} label="Outstanding" />

      <h3>Invoices</h3>
      <DataList label="Invoices" rows={billing.data?.invoices} error={billing.error} onRetry={billing.reload} emptyTitle="No invoices" columns={[
        { key: "period", label: "Period" },
        { key: "amount_ugx", label: "Amount", render: (i) => ugx(i.amount_ugx) },
        { key: "status", label: "Status", render: (i) => <Badge tone={i.status === "paid" ? "approved" : "submitted"}>{titleCase(i.status)}</Badge> },
      ]} />

      <h3>Payments</h3>
      <DataList label="Payments" rows={billing.data?.payments} emptyTitle="No payments" columns={[
        { key: "received_at", label: "Date", render: (p) => shortDate(p.received_at) },
        { key: "amount_ugx", label: "Amount", render: (p) => ugx(p.amount_ugx) },
        { key: "method", label: "Method", render: (p) => titleCase(p.method) },
        { key: "reference", label: "Reference" },
      ]} />

      {billing.data?.scheduled_payments?.some((p) => p.status === "scheduled") && <>
        <h3>Scheduled by the school</h3>
        <DataList label="Scheduled payments" rows={billing.data.scheduled_payments.filter((p) => p.status === "scheduled")} columns={[
          { key: "expected_date", label: "Expected", render: (p) => shortDate(p.expected_date) },
          { key: "amount_ugx", label: "Amount", render: (p) => ugx(p.amount_ugx) },
          { key: "method", label: "Method", render: (p) => titleCase(p.method) },
        ]} actions={(p) => <button type="button" className="btn btn--small btn--ghost" onClick={() => setForm({ tick: p })}>Mark paid</button>} />
      </>}

      {typeof form === "string" && <FormPanel {...forms[form]} onClose={() => setForm(null)} onDone={done} />}
      {form?.tick && <FormPanel title={`Mark ${ugx(form.tick.amount_ugx)} as paid`} submitLabel="Confirm payment" onClose={() => setForm(null)} onDone={done}
        fields={[{ name: "extends_access_to", label: "Extends access to", type: "date", required: true }, { name: "reference", label: "Reference" }]}
        onSubmit={(v) => send(`/api/superadmin/scheduled-payments/${form.tick.id}/tick`, "POST", v)} />}
    </Card>
  )
}

function PaymentInstructions({ onClose }) {
  const settings = useLoad(() => api("/api/superadmin/platform-settings"), [])
  if (!settings.data) return <FormPanel title="Payment instructions" onClose={onClose} fields={[]} submitLabel={settings.error || "Loading…"} onSubmit={async () => { throw new Error(settings.error || "Still loading.") }} />
  return <FormPanel title="Payment instructions" submitLabel="Save instructions" onClose={onClose}
    fields={[{ name: "how_to_pay", label: "Shown to school owners", type: "textarea", rows: 8, value: settings.data.how_to_pay }]}
    onSubmit={(v) => send("/api/superadmin/platform-settings", "PUT", v)} />
}

function PlanComparison() {
  const data = useLoad(() => api("/api/superadmin/plans"), [])
  const plans = data.data?.plans || []
  const rows = data.data && [
    ...data.data.core.map((c) => ({ key: c.name, name: c.name, description: c.description, plans: Object.fromEntries(plans.map((p) => [p.key, true])) })),
    ...data.data.features.map((f) => ({ ...f, name: titleCase(f.key) })),
  ]
  return (
    <Card title="What each plan includes">
      <span className="muted">Feature access on a school overrides its plan.</span>
      <DataList label="Plan comparison" rows={rows} error={data.error} onRetry={data.reload} rowKey={(r) => r.key} columns={[
        { key: "name", label: "Feature" },
        { key: "description", label: "What it covers" },
        ...plans.map((p) => ({ key: p.key, label: p.label, render: (r) => (r.plans[p.key] ? "Yes" : "—") })),
      ]} />
    </Card>
  )
}

export default function Subscriptions() {
  const schools = useLoad(loadOverview, [])
  const [search, setSearch] = useState("")
  const [filter, setFilter] = useState("")
  const [selectedId, setSelectedId] = useState(null)
  const [instructions, setInstructions] = useState(false)
  const rows = schools.data?.filter((s) => {
    if (filter === "expiring" && !["expiring", "expired"].includes(subscriptionSummary(s).key)) return false
    if (filter === "unpaid" && !(s.outstanding > 0)) return false
    return matchesSearch(s, search, ["name", "location"])
  })
  const selected = schools.data?.find((s) => s.id === selectedId)

  return (
    <Page
      title="Subscriptions" subtitle="Pick a school to manage its plan and billing."
      search={search} onSearch={setSearch} searchLabel="Search schools"
      filter={{ label: "Filter", value: filter, onChange: setFilter, options: [{ value: "", label: "All schools" }, { value: "expiring", label: "Expiring or expired" }, { value: "unpaid", label: "Unpaid" }] }}
      action={{ label: "Payment instructions", onClick: () => setInstructions(true) }}
    >
      <div className={selected ? "split" : undefined}>
        <DataList
          label="School subscriptions" rows={rows} error={schools.error} onRetry={schools.reload} selectedKey={selectedId}
          emptyTitle="No schools to show"
          columns={[
            { key: "name", label: "School" },
            { key: "plan", label: "Plan", render: (s) => <Badge>{titleCase(s.plan || "basic_trial")}</Badge> },
            { key: "access_end", label: "Paid until", render: (s) => shortDate(s.access_end) },
            { key: "outstanding", label: "Balance", render: (s) => (s.outstanding === null ? "Unavailable" : ugx(s.outstanding)) },
          ]}
          actions={(s) => <button type="button" className="btn btn--small btn--ghost" aria-label={`Open ${s.name}`} aria-pressed={s.id === selectedId} onClick={() => setSelectedId(s.id)}>Open</button>}
        />
        {selected && <Detail key={selected.id} school={selected} onChanged={schools.reload} />}
      </div>
      <PlanComparison />
      {instructions && <PaymentInstructions onClose={() => setInstructions(false)} />}
    </Page>
  )
}
