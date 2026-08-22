import { useEffect, useState } from "react"
import { api } from "../../lib/api"
import { useAuth } from "../../lib/auth"

export default function TeacherProfile() {
  const { user } = useAuth()
  const [submissions, setSubmissions] = useState(null)

  useEffect(() => {
    api(`/api/teacher/submission-status?term=Term 1&year=${new Date().getFullYear()}`)
      .then((d) => setSubmissions(d.submissions))
      .catch(() => setSubmissions([]))
  }, [])

  return (
    <div>
      <h2 className="page-title">Profile</h2>
      <div className="skeleton-card" style={{ background: "var(--surface)" }}>
        <p><strong>{user?.name}</strong></p>
        <p className="muted">{user?.subject}</p>
        <p className="muted">{user?.phone}</p>
      </div>

      <h3 className="page-subtitle">This term's submissions</h3>
      <table className="data-table">
        <thead><tr><th>Class</th><th>Subject</th><th>Status</th></tr></thead>
        <tbody>
          {(submissions || []).map((s) => (
            <tr key={s.id}>
              <td>{s.class_name}</td>
              <td>{s.subject}</td>
              <td><span className={`badge badge--${s.status}`}>{s.status}</span></td>
            </tr>
          ))}
          {submissions?.length === 0 && <tr><td colSpan={3} className="muted">No submissions this term.</td></tr>}
        </tbody>
      </table>
    </div>
  )
}
