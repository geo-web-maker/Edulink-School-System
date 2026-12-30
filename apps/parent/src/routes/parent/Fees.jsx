import { useEffect, useState } from "react"
import { useParams } from "react-router-dom"
import { api, apiBlob } from "../../lib/api"
import { SkeletonCard } from "../../components/Skeleton"

export default function ParentFees() {
  const { studentId } = useParams()
  const [data, setData] = useState(null)
  const [selected, setSelected] = useState([])
  const [message, setMessage] = useState("")
  const [error, setError] = useState("")
  const load = () => api(`/api/parent/fees/${studentId}`).then((value) => {
    setData(value); setSelected((value.optional_items || []).filter((item) => item.opted_in).map((item) => item.id))
  }).catch((err) => setError(err.message))
  useEffect(() => { load() }, [studentId])
  const saveOptional = async () => {
    setError(""); setMessage("")
    try {
      await api(`/api/parent/fees/${studentId}/optional-items`, { method: "PUT", body: JSON.stringify({ fee_item_ids: selected, term: data.term, year: data.year }) })
      setMessage("Optional fee choices saved."); load()
    } catch (err) { setError(err.message) }
  }
  const downloadReceipt = async (paymentId) => {
    try {
      const { blob, filename } = await apiBlob(`/api/parent/fees/${studentId}/receipts/${paymentId}/pdf`)
      const url = URL.createObjectURL(blob); const anchor = document.createElement("a")
      anchor.href = url; anchor.download = filename; anchor.click(); URL.revokeObjectURL(url)
    } catch (err) { setError(err.message) }
  }
  if (!data) return error ? <p className="auth-error">{error}</p> : <SkeletonCard />
  return <div>
    <h2 className="page-title">{data.student.name} — Fees</h2>
    <p className="muted">{data.school} · {data.term} {data.year}</p>
    <div className="card-grid">
      <div className="stat-card"><span className="stat-card__value">UGX {Number(data.total_ugx).toLocaleString()}</span><span>Total expected</span></div>
      <div className="stat-card"><span className="stat-card__value">UGX {Number(data.paid_ugx).toLocaleString()}</span><span>Paid</span></div>
      <div className="stat-card"><span className="stat-card__value">UGX {Number(data.balance_ugx).toLocaleString()}</span><span>Outstanding</span></div>
    </div>
    <h3 className="page-subtitle">Fee breakdown</h3>
    <table className="data-table"><thead><tr><th>Item</th><th>Amount</th></tr></thead><tbody>
      {(data.breakdown || []).map((item) => <tr key={item.id}><td>{item.item}</td><td>UGX {Number(item.amount_ugx).toLocaleString()}</td></tr>)}
      {(data.adjustments || []).map((item) => <tr key={`adjustment-${item.id}`}><td>{item.label}</td><td>UGX {Number(item.amount_ugx).toLocaleString()}</td></tr>)}
      {!!data.brought_forward_ugx && <tr><td>Balance brought forward</td><td>UGX {Number(data.brought_forward_ugx).toLocaleString()}</td></tr>}
    </tbody></table>
    {!!(data.optional_items || []).length && <><h3 className="page-subtitle">Optional fees</h3><div className="note-form">
      {(data.optional_items || []).map((item) => <label className="auth-field auth-field--inline" key={item.id}>
        <input type="checkbox" checked={selected.includes(item.id)} onChange={(e) => setSelected((items) => e.target.checked ? [...items, item.id] : items.filter((id) => id !== item.id))} />
        <span>{item.item} — UGX {Number(item.amount_ugx).toLocaleString()}</span>
      </label>)}
      <button type="button" className="btn" onClick={saveOptional}>Save optional choices</button>
    </div></>}
    <h3 className="page-subtitle">Payment history</h3>
    <table className="data-table"><thead><tr><th>Receipt</th><th>Date</th><th>Method</th><th>Amount</th><th></th></tr></thead><tbody>
      {(data.payment_history || []).map((payment) => <tr key={payment.id}><td>{payment.receipt_no}</td><td>{payment.received_at}</td><td>{payment.method}</td><td>UGX {Number(payment.amount_ugx).toLocaleString()}</td><td><button className="btn btn--small btn--ghost" onClick={() => downloadReceipt(payment.id)}>PDF</button></td></tr>)}
      {!(data.payment_history || []).length && <tr><td colSpan="5" className="muted">No payments recorded for this term.</td></tr>}
    </tbody></table>
    <p className="muted">Due date: {data.due_date || "Not specified"}. Payments are recorded by the school bursar.</p>
    {message && <p role="status" className="muted">{message}</p>}{error && <p className="auth-error">{error}</p>}
  </div>
}
