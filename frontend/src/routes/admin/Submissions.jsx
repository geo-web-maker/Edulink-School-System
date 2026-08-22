import { useEffect, useState } from "react"
import { api } from "../../lib/api"
import { SkeletonList } from "../../components/Skeleton"

// Guide S8: "Two-panel layouts: e.g. submission review puts the marks
// table and the approve/query panel side by side, not sequential."
export default function AdminSubmissions() {
  const [submissions, setSubmissions] = useState(null)
  const [selected, setSelected] = useState(null)
  const [detail, setDetail] = useState(null)
  const [queryMsg, setQueryMsg] = useState("")

  const load = () => {
    setSubmissions(null)
    api("/api/admin/submissions?status=submitted").then((d) => setSubmissions(d.submissions)).catch(() => setSubmissions([]))
  }
  useEffect(load, [])

  const openSubmission = (sub) => {
    setSelected(sub)
    setDetail(null)
    api(`/api/admin/submissions/${sub.id}/marks`).then(setDetail).catch(() => {})
  }

  const approve = async () => {
    await api(`/api/admin/submissions/${selected.id}/approve`, { method: "POST" })
    setSelected(null); setDetail(null); load()
  }

  const query = async () => {
    await api(`/api/admin/submissions/${selected.id}/query`, { method: "POST", body: JSON.stringify({ message: queryMsg }) })
    setQueryMsg(""); setSelected(null); setDetail(null); load()
  }

  return (
    <div>
      <h2 className="page-title">Submission review</h2>
      <div className="review-panels">
        <div className="review-panel">
          {submissions === null ? <SkeletonList /> : (
            <table className="data-table">
              <thead><tr><th>Class</th><th>Subject</th><th>Term</th></tr></thead>
              <tbody>
                {submissions.map((s) => (
                  <tr key={s.id} onClick={() => openSubmission(s)} className={selected?.id === s.id ? "row--selected" : ""} style={{ cursor: "pointer" }}>
                    <td>{s.class_name}</td><td>{s.subject}</td><td>{s.term} {s.year}</td>
                  </tr>
                ))}
                {submissions.length === 0 && <tr><td colSpan={3} className="muted">Nothing awaiting review.</td></tr>}
              </tbody>
            </table>
          )}
        </div>

        <div className="review-panel review-panel--detail">
          {!selected && <p className="muted">Select a submission to review its marks.</p>}
          {selected && !detail && <SkeletonList rows={3} />}
          {detail && (
            <>
              <h3 className="page-subtitle">{selected.class_name} - {selected.subject}</h3>
              {detail.out_of_range.length > 0 && (
                <p className="badge badge--danger">{detail.out_of_range.length} mark(s) out of range - flagged again here as a second gate</p>
              )}
              <table className="data-table">
                <thead><tr><th>Student ID</th><th>Mark</th></tr></thead>
                <tbody>
                  {detail.marks.map((m) => {
                    const bad = m.mark < 0 || m.mark > m.out_of
                    return (
                      <tr key={m.id}>
                        <td>{m.student_id}</td>
                        <td className={bad ? "mark-input--error" : ""}>{m.mark}/{m.out_of}</td>
                      </tr>
                    )
                  })}
                </tbody>
              </table>

              <div className="review-actions">
                <button className="btn" onClick={approve} disabled={detail.out_of_range.length > 0}>Approve</button>
                <div className="review-actions__query">
                  <input placeholder="Query message" value={queryMsg} onChange={(e) => setQueryMsg(e.target.value)} />
                  <button className="btn btn--ghost" onClick={query} disabled={!queryMsg}>Send query</button>
                </div>
              </div>
            </>
          )}
        </div>
      </div>
    </div>
  )
}
