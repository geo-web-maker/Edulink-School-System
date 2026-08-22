import { useEffect, useState } from "react"
import { useParams } from "react-router-dom"
import { api } from "../../lib/api"
import { SkeletonCard } from "../../components/Skeleton"

export default function ParentFees() {
  const { studentId } = useParams()
  const [data, setData] = useState(null)

  useEffect(() => {
    api(`/api/parent/fees/${studentId}`).then(setData).catch(() => {})
  }, [studentId])

  if (!data) return <SkeletonCard />

  return (
    <div>
      <h2 className="page-title">{data.student.name} - Fees</h2>
      <table className="data-table">
        <thead><tr><th>Item</th><th>Amount</th></tr></thead>
        <tbody>
          {data.breakdown.map((b) => (
            <tr key={b.item}><td>{b.item}</td><td>UGX {b.amount.toLocaleString()}</td></tr>
          ))}
        </tbody>
      </table>
      <div className="fee-summary">
        <p>Total: <strong>UGX {data.total.toLocaleString()}</strong></p>
        <p>Paid: UGX {data.paid.toLocaleString()}</p>
        <p>Balance: <strong>UGX {data.balance.toLocaleString()}</strong> (due {data.due_date})</p>
      </div>
    </div>
  )
}
