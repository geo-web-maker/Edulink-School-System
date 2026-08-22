import { useEffect, useState } from "react"
import { useParams } from "react-router-dom"
import { api, apiBlob } from "../../lib/api"
import { SkeletonCard } from "../../components/Skeleton"

export default function ParentResults() {
  const { studentId } = useParams()
  const [data, setData] = useState(null)
  const [error, setError] = useState("")
  const [downloading, setDownloading] = useState(false)

  useEffect(() => {
    api(`/api/parent/results/${studentId}`)
      .then(setData)
      .catch((err) => setError(err.message))
  }, [studentId])

  const handleDownloadPdf = async () => {
    setDownloading(true)
    try {
      const { blob, filename } = await apiBlob(`/api/parent/results/${studentId}/pdf`)
      const url = URL.createObjectURL(blob)
      const a = document.createElement("a")
      a.href = url
      a.download = filename
      a.click()
      URL.revokeObjectURL(url)
    } catch (err) {
      setError(err.message)
    } finally {
      setDownloading(false)
    }
  }

  if (error) return <p className="auth-error">{error}</p>
  if (!data) return <SkeletonCard />

  if (!data.published) {
    return <p className="muted">Results for this term haven't been released yet.</p>
  }

  return (
    <div>
      <div className="marks-toolbar">
        <h2 className="page-title">{data.student.name} - {data.term} {data.year}</h2>
        <button className="btn btn--small" onClick={handleDownloadPdf} disabled={downloading}>
          {downloading ? "Preparing..." : "Download report card (PDF)"}
        </button>
      </div>
      <p className="muted">Average: {data.average}%</p>
      <table className="data-table">
        <thead>
          <tr><th>Subject</th><th>Mark</th><th>Grade</th><th>Comment</th></tr>
        </thead>
        <tbody>
          {data.results.map((r) => (
            <tr key={r.subject}>
              <td>{r.subject}</td>
              <td>{r.mark}/{r.out_of} ({r.percent}%)</td>
              <td><span className="badge">{r.grade}</span></td>
              <td>{r.comment || "-"}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}
