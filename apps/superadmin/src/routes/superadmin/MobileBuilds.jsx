import { useCallback, useEffect, useState } from "react"
import { api } from "../../lib/api.js"

function formatBytes(value) {
  const bytes = Number(value)
  if (!Number.isFinite(bytes) || bytes <= 0) return "—"
  if (bytes < 1024) return `${bytes} B`
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`
}

export default function SuperadminMobileBuilds() {
  const [items, setItems] = useState(null)
  const [message, setMessage] = useState("")
  const refresh = useCallback(async () => {
    try {
      const result = await api("/api/superadmin/mobile-builds")
      setItems(result.items || [])
      setMessage("")
    } catch (error) {
      setMessage(error.message || "Could not load mobile build records.")
      setItems([])
    }
  }, [])
  useEffect(() => { void refresh() }, [refresh])

  return (
    <section>
      <h2 className="page-title">All school mobile builds</h2>
      <p className="muted">Global view of signed APK builds across schools. School administrators can request parent-app builds from their own Mobile Apps page.</p>
      <button className="btn btn--ghost" onClick={() => void refresh()}>Refresh</button>
      {message && <p className="muted" role="status">{message}</p>}
      {items === null ? <p className="muted">Loading builds…</p> : items.length === 0 ? <p className="muted">No mobile builds have been requested.</p> : (
        <div className="card-grid">
          {items.map((build) => (
            <article className="skeleton-card" key={build.id} style={{ background: "var(--surface)" }}>
              <div style={{ display: "flex", justifyContent: "space-between", gap: "1rem", flexWrap: "wrap" }}>
                <strong>School #{build.school_id} · {build.app} · {build.version}</strong>
                <span className="muted">{build.status}</span>
              </div>
              <p className="muted">Build #{build.id} · Version code {build.version_code}</p>
              {build.size_bytes ? <p className="muted">APK size: {formatBytes(build.size_bytes)}</p> : null}
              {build.certificate_fingerprint ? <p className="muted" style={{ overflowWrap: "anywhere" }}>Certificate: {build.certificate_fingerprint}</p> : null}
              {build.sha256 ? <p className="muted" style={{ overflowWrap: "anywhere" }}>SHA-256: {build.sha256}</p> : null}
              {build.failure_reason ? <p className="auth-error">{build.failure_reason}</p> : null}
              {build.download_url ? <a className="btn btn--small" href={build.download_url} target="_blank" rel="noreferrer">Download APK</a> : null}
            </article>
          ))}
        </div>
      )}
    </section>
  )
}
