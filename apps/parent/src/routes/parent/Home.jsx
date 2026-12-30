import { useEffect, useState } from "react"
import { Link } from "react-router-dom"
import { api } from "../../lib/api"
import { cacheAll, cachePut } from "../../lib/db"
import { SkeletonList } from "../../components/Skeleton"

export default function ParentHome() {
  const [children, setChildren] = useState(null)
  const [school, setSchool] = useState(null)
  const [unreadCount, setUnreadCount] = useState(0)

  useEffect(() => {
    // Cache-through read (guide S2 offline layer): render whatever's in
    // IndexedDB immediately, then replace with the network response.
    cacheAll("cachedStudents").then((rows) => { if (rows.length) setChildren(rows) })
    api("/api/parent/children")
      .then((data) => {
        setChildren(data.children)
        setSchool(data.school)
        setUnreadCount(data.unread_message_count || 0)
        cachePut("cachedStudents", data.children)
      })
      .catch(() => {})
  }, [])

  return (
    <div>
      <h2 className="page-title">{school ? school.name : "Your children"}</h2>
      {unreadCount > 0 && <p className="muted"><Link to="/messages">You have {unreadCount} unread school message{unreadCount === 1 ? "" : "s"}.</Link></p>}
      {children === null ? (
        <SkeletonList rows={2} />
      ) : (
        <div className="card-grid">
          {children.map((child) => (
            <div className="child-card" key={child.id}>
              <h3>{child.name}</h3>
              <p className="muted">{child.class_name}</p>
              <div className="child-card__actions">
                <Link to={`/results/${child.id}`} className="btn btn--small">Results</Link>
                <Link to={`/fees/${child.id}`} className="btn btn--small btn--ghost">Fees</Link>
              </div>
              {child.fee_balance_ugx !== undefined && <p className="muted">Fee balance: UGX {Number(child.fee_balance_ugx).toLocaleString()}</p>}
              {child.latest_discipline && <p className="muted">Latest school incident: {child.latest_discipline.category} ({child.latest_discipline.date})</p>}
            </div>
          ))}
          {children.length === 0 && <p className="muted">No children linked to this number yet.</p>}
        </div>
      )}
    </div>
  )
}
