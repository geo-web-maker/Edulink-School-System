import { useCallback, useEffect, useState } from "react"
import QRCode from "qrcode"
import { api } from "../../lib/api"

function formatBytes(value) {
  if (!Number.isFinite(Number(value))) return "—"
  const bytes = Number(value)
  if (bytes < 1024) return `${bytes} B`
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`
}

export default function MobileApps() {
  const [items, setItems] = useState(null)
  const [busy, setBusy] = useState(false)
  const [message, setMessage] = useState("")
  const [qr, setQr] = useState({})

  const refresh = useCallback(async () => {
    try {
      const data = await api("/api/admin/mobile-builds")
      setItems(data.items || [])
      const images = {}
      for (const build of data.items || []) {
        if (build.download_url) {
          try { images[build.id] = await QRCode.toDataURL(build.download_url, { width: 180, margin: 1 }) } catch { /* QR optional */ }
        }
      }
      setQr(images)
    } catch (error) {
      setMessage(error.message || "Could not load mobile builds.")
      setItems([])
    }
  }, [])

  useEffect(() => { void refresh() }, [refresh])

  const requestBuild = async () => {
    setBusy(true)
    setMessage("")
    try {
      const data = await api("/api/admin/mobile-builds", {
        method: "POST",
        body: JSON.stringify({ app: "parent" }),
      })
      setMessage(`Parent app build #${data.build.id} queued.`)
      await refresh()
    } catch (error) {
      setMessage(error.message || "Could not request the app build.")
    } finally {
      setBusy(false)
    }
  }

  return (
    <section>
      <h2 className="page-title">Mobile apps</h2>
      <p className="muted">Build and download the Android Parent app for this school. The signing certificate is unique to your school.</p>
      <button className="btn" disabled={busy} onClick={requestBuild}>{busy ? "Requesting…" : "Build parent Android app"}</button>
      <button className="btn btn--ghost" style={{ marginLeft: ".5rem" }} onClick={() => void refresh()}>Refresh status</button>
      {message && <p className="muted" role="status">{message}</p>}
      <h3 className="page-subtitle" style={{ marginTop: "1.5rem" }}>Build history</h3>
      {items === null ? <p className="muted">Loading builds…</p> : items.length === 0 ? <p className="muted">No mobile builds requested yet.</p> : (
        <div className="card-grid">
          {items.map((build) => (
            <article className="skeleton-card" key={build.id} style={{ background: "var(--surface)" }}>
              <div style={{ display: "flex", justifyContent: "space-between", gap: "1rem", flexWrap: "wrap" }}>
                <strong>Parent · {build.version}</strong>
                <span className="muted" aria-label={`Build status ${build.status}`}>{build.status}</span>
              </div>
              <p className="muted">Build #{build.id} · Version code {build.version_code}</p>
              {build.size_bytes ? <p className="muted">APK size: {formatBytes(build.size_bytes)}</p> : null}
              {build.certificate_fingerprint ? <p className="muted" style={{ overflowWrap: "anywhere" }}>Certificate: {build.certificate_fingerprint}</p> : null}
              {build.sha256 ? <p className="muted" style={{ overflowWrap: "anywhere" }}>SHA-256: {build.sha256}</p> : null}
              {build.failure_reason ? <p className="auth-error">{build.failure_reason}</p> : null}
              {build.download_url ? (
                <div style={{ display: "flex", alignItems: "center", gap: "1rem", flexWrap: "wrap" }}>
                  <a className="btn btn--small" href={build.download_url} target="_blank" rel="noreferrer">Download APK</a>
                  {qr[build.id] ? <img src={qr[build.id]} alt={`QR code for build ${build.version}`} width="144" height="144" /> : null}
                  <small className="muted">The download link and QR code expire after a few minutes. Refresh to generate a new link.</small>
                </div>
              ) : null}
            </article>
          ))}
        </div>
      )}
    </section>
  )
}
