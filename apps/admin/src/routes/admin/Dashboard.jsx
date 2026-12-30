import { useEffect, useState } from "react"
import { Link } from "react-router-dom"
import { api } from "../../lib/api"
import { SkeletonCard } from "../../components/Skeleton"

export default function AdminDashboard() {
  const [data, setData] = useState(null)

  useEffect(() => {
    api("/api/admin/dashboard").then(setData).catch(() => {})
  }, [])

  if (!data) return <SkeletonCard />

  return (
    <div>
      <h2 className="page-title">Dashboard</h2>
      <div className="card-grid">
        <div className="stat-card"><span className="stat-card__value">{data.student_count}</span><span>Students</span></div>
        <div className="stat-card"><span className="stat-card__value">{data.teacher_count}</span><span>Teachers</span></div>
        {data.cards?.pending_submissions && <div className="stat-card"><span className="stat-card__value">{data.cards.pending_submissions.count}</span><span>Pending review</span></div>}
      </div>

      {data.cards?.subscription_renewal && <section className="note-card" role="status" style={{ marginTop: "1rem" }}>
        <strong>Subscription renewal</strong>
        <p>{data.cards.subscription_renewal.days_left < 0
          ? `Your subscription expired ${Math.abs(data.cards.subscription_renewal.days_left)} day(s) ago.`
          : data.cards.subscription_renewal.days_left === 0
            ? "Your subscription expires today."
            : `Your subscription expires in ${data.cards.subscription_renewal.days_left} day(s).`}</p>
        <Link to="/subscription" className="btn btn--small">View subscription</Link>
      </section>}

      <div className="card-grid" style={{ marginTop: "1rem" }}>
        {data.cards?.missing_registers && <div className="stat-card"><span className="stat-card__value">{data.cards.missing_registers.count}</span><span>Missing registers today</span><Link to="/attendance">Open attendance</Link></div>}
        {data.cards?.open_attendance_corrections && <div className="stat-card"><span className="stat-card__value">{data.cards.open_attendance_corrections.count}</span><span>Open attendance corrections</span><Link to="/attendance">Review corrections</Link></div>}
      </div>

      {data.cards?.pending_submissions && <>
      <h3 className="page-subtitle">Awaiting review</h3>
      <table className="data-table">
        <thead><tr><th>Class</th><th>Subject</th><th>Term</th></tr></thead>
        <tbody>
          {data.pending_review.map((s) => (
            <tr key={s.id}><td>{s.class_name}</td><td>{s.subject}</td><td>{s.term} {s.year}</td></tr>
          ))}
          {data.pending_review.length === 0 && <tr><td colSpan={3} className="muted">Nothing pending.</td></tr>}
        </tbody>
      </table>
      <Link to="/submissions" className="btn" style={{ marginTop: "1rem", display: "inline-block" }}>Review submissions</Link>
      </>}
    </div>
  )
}
