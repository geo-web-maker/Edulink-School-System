import { useState } from "react"
import { Badge, Card, DataList, Form, FormPanel, Page, Sections, SidePanel, Stat, newClientId, saveBlob, shortDate, titleCase, ugx, useAction, useLoad } from "@edulink/ui"
import { api, apiBlob } from "../../lib/api.js"
import { currentTerm, send, thisYear } from "../../lib/ui.js"
import TermPicker from "../../components/TermPicker.jsx"

const BASE = "/api/admin/bursar"
const METHODS = [{ value: "mobile_money", label: "Mobile money" }, { value: "bank_deposit", label: "Bank deposit" }, { value: "cash", label: "Cash" }]

function StudentPanel({ student, term, year, onClose, onChanged }) {
  const [clientId, setClientId] = useState(() => newClientId("pay"))
  const [kind, setKind] = useState("payment")
  const [message, setMessage] = useState("")
  return (
    <SidePanel title={student.name} onClose={onClose}>
      <p>{student.class_name} · balance <strong>{ugx(student.balance_ugx)}</strong></p>
      <Sections label="Entry type" value={kind} onChange={setKind} items={[{ value: "payment", label: "Record payment" }, { value: "adjustment", label: "Adjustment" }]} />
      {message && <p className="notice" role="status">{message}</p>}
      {kind === "payment" ? <PaymentForm key={clientId} onSubmit={async (v) => {
        const result = await send(`${BASE}/payments`, "POST", { ...v, student_id: student.id, term, year, client_id: clientId })
        setMessage(result.overpayment_warning || "Payment recorded.")
        setClientId(newClientId("pay"))
        onChanged()
      }} /> : <AdjustmentForm onSubmit={async (v) => {
        await send(`${BASE}/adjustments`, "POST", { ...v, student_id: student.id, term, year })
        setMessage("Adjustment added.")
        onChanged()
      }} />}
    </SidePanel>
  )
}
const PaymentForm = ({ onSubmit }) => <Form submitLabel="Record payment" onSubmit={onSubmit} fields={[
  { name: "amount_ugx", label: "Amount (UGX)", type: "number", min: 1, required: true },
  { name: "method", label: "Method", type: "select", options: METHODS, required: true, value: "mobile_money" },
  { name: "reference", label: "Transaction reference" },
]} />
const AdjustmentForm = ({ onSubmit }) => <Form submitLabel="Add adjustment" onSubmit={onSubmit} fields={[
  { name: "label", label: "Label", required: true, placeholder: "Bursary" },
  { name: "amount_ugx", label: "Amount (UGX, negative reduces the balance)", type: "number", required: true },
  { name: "reason", label: "Reason", required: true, minLength: 3 },
]} />

function Structure({ term, year }) {
  const query = `term=${encodeURIComponent(term)}&year=${year}`
  const structure = useLoad(() => api(`${BASE}/fee-structure?${query}`), [term, year])
  const [draft, setDraft] = useState(null)
  const action = useAction()
  const data = draft ?? (structure.data && { due_date: structure.data.due_date || "", items: structure.data.items || [] })
  if (!data) return <DataList label="Fee items" columns={[]} rows={null} error={structure.error} onRetry={structure.reload} />
  const edit = (i, key, value) => setDraft({ ...data, items: data.items.map((item, j) => (i === j ? { ...item, [key]: value } : item)) })
  const previousTerm = term === "Term 1" ? ["Term 3", year - 1] : [`Term ${Number(term.slice(-1)) - 1}`, year]
  return (
    <Card title="Fee structure">
      {data.items.map((item, i) => (
        <div className="row" key={item.id ?? `new-${i}`}>
          <input aria-label={`Fee name ${i + 1}`} placeholder="Fee name" value={item.name} onChange={(e) => edit(i, "name", e.target.value)} />
          <input aria-label={`Amount ${i + 1}`} type="number" value={item.amount_ugx} onChange={(e) => edit(i, "amount_ugx", e.target.value)} />
          <input aria-label={`Classes ${i + 1}`} placeholder="Classes (empty = all)" value={Array.isArray(item.applies_to) ? item.applies_to.join(", ") : item.applies_to || ""} onChange={(e) => edit(i, "applies_to", e.target.value)} />
          <label className="field--inline"><input type="checkbox" checked={Boolean(item.optional)} onChange={(e) => edit(i, "optional", e.target.checked)} /> Optional</label>
          <button type="button" className="btn btn--small btn--ghost" onClick={() => setDraft({ ...data, items: data.items.filter((_, j) => j !== i) })}>Remove</button>
        </div>
      ))}
      <div className="row">
        <button type="button" className="btn btn--small btn--ghost" onClick={() => setDraft({ ...data, items: [...data.items, { name: "", amount_ugx: 0, applies_to: [], optional: false }] })}>Add fee</button>
        <button type="button" className="btn btn--small btn--ghost" disabled={action.busy} onClick={() => {
          if (!window.confirm(`Copy the fee structure from ${previousTerm.join(" ")}?`)) return
          action.run(async () => {
            await send(`${BASE}/fee-structure/copy?source_term=${encodeURIComponent(previousTerm[0])}&source_year=${previousTerm[1]}&target_term=${encodeURIComponent(term)}&target_year=${year}`)
            setDraft(null); structure.reload()
          }, "Copied.")
        }}>Copy previous term</button>
      </div>
      <label className="field"><span>Due date</span><input type="date" value={data.due_date} onChange={(e) => setDraft({ ...data, due_date: e.target.value })} /></label>
      <button type="button" className="btn" disabled={action.busy} onClick={() => action.run(async () => {
        const items = data.items.map((item, i) => ({ ...item, amount_ugx: Number(item.amount_ugx), sort_order: i + 1,
          applies_to: (Array.isArray(item.applies_to) ? item.applies_to : String(item.applies_to || "").split(",")).map((x) => x.trim()).filter(Boolean) }))
        await send(`${BASE}/fee-structure?${query}`, "PUT", { due_date: data.due_date || null, items, brought_forward: {} })
        setDraft(null); structure.reload()
      }, "Fee structure saved.")}>Save structure</button>
      {action.notice}
    </Card>
  )
}

export default function Fees() {
  const [term, setTerm] = useState(currentTerm)
  const [year, setYear] = useState(thisYear)
  const [view, setView] = useState("overview")
  const [search, setSearch] = useState("")
  const [student, setStudent] = useState(null)
  const [voiding, setVoiding] = useState(null)
  const action = useAction()
  const scope = `term=${encodeURIComponent(term)}&year=${year}`
  const overview = useLoad(() => api(`${BASE}/overview?${scope}`), [term, year])
  const students = useLoad(view === "students" ? () => api(`${BASE}/students?q=${encodeURIComponent(search)}&${scope}`).then((d) => d.students) : null, [view, search, term, year])
  const payments = useLoad(view === "payments" ? () => api(`${BASE}/payments?${scope}`).then((d) => d.payments) : null, [view, term, year])
  const defaulters = useLoad(view === "defaulters" ? () => api(`${BASE}/defaulters?${scope}`).then((d) => d.defaulters) : null, [view, term, year])
  const refresh = () => { overview.reload(); students.reload(); payments.reload() }
  const o = overview.data

  const receipt = (p) => action.run(async () => {
    const file = await apiBlob(`${BASE}/receipts/${p.id}/pdf`)
    saveBlob({ blob: file.blob, filename: file.filename || `receipt-${p.receipt_no}.pdf` })
  })
  const remind = () => action.run(() => send(`${BASE}/defaulters/reminders`, "POST", { student_ids: defaulters.data.map((d) => d.student_id), term, year }),
    (r) => `${r?.queued_student_ids?.length || 0} reminder(s) queued.`)

  return (
    <Page title="Fees" search={search} onSearch={view === "students" ? setSearch : undefined} searchLabel="Search students">
      <TermPicker term={term} year={year} onTerm={setTerm} onYear={setYear} />
      <Sections label="Fees sections" value={view} onChange={setView} items={[["overview", "Overview"], ["students", "Students"], ["payments", "Payments"], ["defaulters", "Defaulters"], ["structure", "Fee structure"]].map(([value, label]) => ({ value, label }))} />
      {action.notice}
      {view === "overview" && <>
        {o && <div className="card-grid">
          <Stat value={ugx(o.expected_ugx)} label="Expected" /><Stat value={ugx(o.collected_ugx)} label="Collected" />
          <Stat value={ugx(o.outstanding_ugx)} label="Outstanding" /><Stat value={`${o.collection_rate}%`} label="Collection rate" />
          <Stat value={o.students_in_default} label="Students in default" />
        </div>}
        <DataList label="By class" rows={o?.by_class} error={overview.error} onRetry={overview.reload} rowKey={(r) => r.class_name} columns={[
          { key: "class_name", label: "Class" }, { key: "students", label: "Students" },
          { key: "expected_ugx", label: "Expected", render: (r) => ugx(r.expected_ugx) },
          { key: "paid_ugx", label: "Paid", render: (r) => ugx(r.paid_ugx) },
          { key: "outstanding_ugx", label: "Outstanding", render: (r) => ugx(r.outstanding_ugx) },
        ]} />
      </>}
      {view === "students" && <DataList label="Students" rows={students.data} error={students.error} onRetry={students.reload} emptyTitle="No students match" columns={[
        { key: "name", label: "Student" }, { key: "class_name", label: "Class" }, { key: "balance_ugx", label: "Balance", render: (s) => ugx(s.balance_ugx) },
      ]} actions={(s) => <button type="button" className="btn btn--small btn--ghost" aria-label={`Open ${s.name}`} onClick={() => setStudent(s)}>Open</button>} />}
      {view === "payments" && <DataList label="Payments" rows={payments.data} error={payments.error} onRetry={payments.reload} emptyTitle="No payments this term" columns={[
        { key: "receipt_no", label: "Receipt" }, { key: "student_name", label: "Student" },
        { key: "amount_ugx", label: "Amount", render: (p) => ugx(p.amount_ugx) },
        { key: "method", label: "Method", render: (p) => titleCase(p.method) },
        { key: "received_at", label: "Date", render: (p) => shortDate(p.received_at) },
        { key: "voided", label: "Status", render: (p) => <Badge tone={p.voided ? "danger" : "approved"}>{p.voided ? "Voided" : "Valid"}</Badge> },
      ]} actions={(p) => <>
        <button type="button" className="btn btn--small btn--ghost" onClick={() => receipt(p)}>PDF</button>
        {!p.voided && <button type="button" className="btn btn--small btn--ghost" onClick={() => action.run(() => send(`${BASE}/receipts/${p.id}/sms`), "Receipt SMS queued.")}>SMS</button>}
        {!p.voided && <button type="button" className="btn btn--small btn--ghost" onClick={() => setVoiding(p)}>Void</button>}
      </>} />}
      {view === "defaulters" && <>
        <div><button type="button" className="btn" disabled={!defaulters.data?.length || action.busy} onClick={() => window.confirm(`Send SMS reminders to ${defaulters.data.length} parent(s)?`) && remind()}>Send reminders</button></div>
        <DataList label="Defaulters" rows={defaulters.data} error={defaulters.error} onRetry={defaulters.reload} rowKey={(d) => d.student_id} emptyTitle="No defaulters" columns={[
          { key: "name", label: "Student" }, { key: "class_name", label: "Class" }, { key: "parent_phone", label: "Parent" },
          { key: "balance_ugx", label: "Balance", render: (d) => ugx(d.balance_ugx) },
        ]} />
      </>}
      {view === "structure" && <Structure key={`${term}${year}`} term={term} year={year} />}
      {student && <StudentPanel student={student} term={term} year={year} onClose={() => setStudent(null)} onChanged={refresh} />}
      {voiding && <FormPanel title={`Void receipt ${voiding.receipt_no}`} submitLabel="Void payment" danger onClose={() => setVoiding(null)} onDone={refresh}
        fields={[{ name: "reason", label: "Reason", required: true, minLength: 4 }]} onSubmit={(v) => send(`${BASE}/payments/${voiding.id}/void`, "POST", v)} />}
    </Page>
  )
}
