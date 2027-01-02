import { useCallback, useEffect, useState } from "react"
import QRCode from "qrcode"
import { EmptyState, Loading, Page, formatBytes } from "@edulink/ui"
import { api } from "../../lib/api"

const APPS = { parent: "Parent", teacher: "Teacher", admin: "Admin" }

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

  const requestBuild = async (app) => {
    setBusy(true)
    setMessage("")
    try {
      const data = await api("/api/admin/mobile-builds", {
        method: "POST",
        body: JSON.stringify({ app }),
      })
      setMessage(`${APPS[app]} app build #${data.build.id} queued.`)
      await refresh()
    } catch (error) {
      setMessage(error.message || "Could not request the app build.")
    } finally {
      setBusy(false)
    }
  }

  return (
    <Page title="Mobile apps" subtitle="Build and download this school's Android apps. The signing certificate is unique to your school.">
      <div className="row">
        {Object.entries(APPS).map(([app, label]) => <button key={app} type="button" className="btn btn--small" disabled={busy} onClick={() => void requestBuild(app)}>Build {label.toLowerCase()} app</button>)}
        <button type="button" className="btn btn--small btn--ghost" onClick={() => void refresh()}>Refresh status</button>
      </div>
      {message && <p className="muted" role="status">{message}</p>}
      <h2>Build history</h2>
      {items === null ? <Loading /> : items.length === 0 ? <EmptyState title="No mobile builds requested yet" /> : (
        <div className="card-grid">
          {items.map((build) => (
            <article className="card" key={build.id}>
              <div style={{ display: "flex", justifyContent: "space-between", gap: "1rem", flexWrap: "wrap" }}>
                <strong>{APPS[build.app] || build.app} · {build.version}</strong>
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
    </Page>
  )
}
