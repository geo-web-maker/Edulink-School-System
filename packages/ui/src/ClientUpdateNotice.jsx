import { useEffect, useState } from "react"

export function ClientUpdateNotice() {
  const [details, setDetails] = useState(null)
  const [error, setError] = useState("")
  useEffect(() => {
    const handler = (event) => setDetails(event.detail || {})
    window.addEventListener("edulink:update-required", handler)
    return () => window.removeEventListener("edulink:update-required", handler)
  }, [])
  if (!details) return null

  const installUpdate = async () => {
    const url = details.download_url
    if (!url) return
    try {
      const { Capacitor, registerPlugin } = await import("@capacitor/core")
      if (Capacitor.isNativePlatform()) {
        if (!/^https:\/\//i.test(url) || !/^[0-9a-f]{64}$/i.test(String(details.sha256 || ""))) {
          setError("A verified school-specific APK is not available yet. Contact your school administrator.")
          return
        }
        const updater = registerPlugin("NativeUpdater")
        await updater.downloadAndInstall({ url, sha256: details.sha256, fileName: "edulink-update.apk" })
        return
      }
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : "The update could not be started.")
      return
    }
    window.location.assign(url)
  }

  return (
    <div role="alertdialog" aria-modal="true" aria-labelledby="edulink-update-title" style={{ position: "fixed", inset: 0, zIndex: 10000, display: "grid", placeItems: "center", padding: "1rem", background: "rgba(0,0,0,.68)" }}>
      <section style={{ maxWidth: 440, width: "100%", padding: "1.5rem", borderRadius: 16, background: "var(--surface, #fff)", color: "var(--text, #111827)", boxShadow: "0 20px 60px rgba(0,0,0,.3)" }}>
        <h2 id="edulink-update-title">Please update EduLink</h2>
        <p>{details.detail || "This version is no longer supported. Install the latest app version to continue."}</p>
        <p className="muted">Required client build: {details.minimum_client_build ?? "latest"}</p>
        {error && <p className="auth-error" role="alert">{error}</p>}
        {details.download_url ? <button className="btn" onClick={() => void installUpdate()}>Update now</button> : <p className="muted">Contact your school administrator for the current installation link.</p>}
      </section>
    </div>
  )
}
