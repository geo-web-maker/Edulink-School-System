import { useEffect, useState } from "react"
import { api } from "../../lib/api"
import { SkeletonList } from "../../components/Skeleton"

// Guide S5: "grading scheme(s) applied automatically, customizable
// after enrollment" -- this is that customization screen.
export default function AdminSettings() {
  const [schemes, setSchemes] = useState(null)
  const [release, setRelease] = useState({ class_name: "", term: "Term 1", year: new Date().getFullYear() })
  const [releaseStatus, setReleaseStatus] = useState("")

  useEffect(() => {
    api("/api/admin/grading-schemes").then((d) => setSchemes(d.schemes)).catch(() => setSchemes([]))
  }, [])

  const updateComponentWeight = (schemeIdx, compIdx, value) => {
    setSchemes((prev) => {
      const next = [...prev]
      next[schemeIdx] = { ...next[schemeIdx], components: [...next[schemeIdx].components] }
      next[schemeIdx].components[compIdx] = { ...next[schemeIdx].components[compIdx], weight_percent: Number(value) }
      return next
    })
  }

  const saveScheme = async (scheme) => {
    await api(`/api/admin/grading-schemes/${scheme.id}/components`, {
      method: "PUT",
      body: JSON.stringify(scheme.components.map((c) => ({ id: c.id, name: c.name, weight_percent: c.weight_percent, standalone: c.standalone }))),
    })
  }

  const handleRelease = async (e) => {
    e.preventDefault()
    await api("/api/admin/results/release", { method: "POST", body: JSON.stringify({ ...release, published: true }) })
    setReleaseStatus(`Results released for ${release.class_name}.`)
  }

  return (
    <div>
      <h2 className="page-title">Settings</h2>

      <h3 className="page-subtitle">Grading schemes</h3>
      {schemes === null ? <SkeletonList /> : schemes.map((scheme, si) => (
        <div className="skeleton-card" style={{ background: "var(--surface)", marginBottom: "1rem" }} key={scheme.id}>
          <p><strong>{scheme.name}</strong> <span className="muted">({scheme.level}, {scheme.outcome_type})</span></p>
          {scheme.components.map((c, ci) => (
            <div className="note-form__row" key={c.id ?? ci} style={{ marginTop: "0.5rem" }}>
              <span style={{ minWidth: "8rem" }}>{c.name}{c.standalone && " (standalone)"}</span>
              <input
                type="number"
                value={c.weight_percent}
                onChange={(e) => updateComponentWeight(si, ci, e.target.value)}
                style={{ width: "5rem" }}
                disabled={c.standalone}
              />
              <span>%</span>
            </div>
          ))}
          <button className="btn btn--small" style={{ marginTop: "0.75rem" }} onClick={() => saveScheme(scheme)}>Save</button>
        </div>
      ))}

      <h3 className="page-subtitle">Release results</h3>
      <form className="note-form__row" onSubmit={handleRelease}>
        <input placeholder="Class" value={release.class_name} onChange={(e) => setRelease({ ...release, class_name: e.target.value })} required />
        <input placeholder="Term" value={release.term} onChange={(e) => setRelease({ ...release, term: e.target.value })} required />
        <input type="number" placeholder="Year" value={release.year} onChange={(e) => setRelease({ ...release, year: Number(e.target.value) })} required />
        <button className="btn">Release</button>
      </form>
      {releaseStatus && <p className="muted">{releaseStatus}</p>}
    </div>
  )
}
