import { useEffect, useState } from "react"
import { Link } from "react-router-dom"
import { api } from "../../lib/api"
import { cacheAll, cachePut } from "../../lib/db"
import { SkeletonList } from "../../components/Skeleton"

export default function ParentHome() {
  const [children, setChildren] = useState(null)
  const [school, setSchool] = useState(null)

  useEffect(() => {
    // Cache-through read (guide S2 offline layer): render whatever's in
    // IndexedDB immediately, then replace with the network response.
    cacheAll("cachedStudents").then((rows) => { if (rows.length) setChildren(rows) })
    api("/api/parent/children")
      .then((data) => {
        setChildren(data.children)
        setSchool(data.school)
        cachePut("cachedStudents", data.children)
      })
      .catch(() => {})
  }, [])

  return (
    <div>
      <h2 className="page-title">{school ? school.name : "Your children"}</h2>
      {children === null ? (
        <SkeletonList rows={2} />
      ) : (
        <div className="card-grid">
          {children.map((child) => (
            <div className="child-card" key={child.id}>
              <h3>{child.name}</h3>
              <p className="muted">{child.class_name}</p>
              <div className="child-card__actions">
                <Link to={`/parent/results/${child.id}`} className="btn btn--small">Results</Link>
                <Link to={`/parent/fees/${child.id}`} className="btn btn--small btn--ghost">Fees</Link>
              </div>
            </div>
          ))}
          {children.length === 0 && <p className="muted">No children linked to this number yet.</p>}
        </div>
      )}
    </div>
  )
}
