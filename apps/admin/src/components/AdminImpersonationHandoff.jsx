import { useEffect, useRef, useState } from "react"
import { useNavigate } from "react-router-dom"
import { useAuth } from "@edulink/auth/context"

export default function AdminImpersonationHandoff({ apiClient }) {
  const navigate = useNavigate()
  const { saveSession } = useAuth()
  const started = useRef(false)
  const [error, setError] = useState("")

  useEffect(() => {
    if (started.current) return
    started.current = true
    const fragment = new URLSearchParams(window.location.hash.replace(/^#/, ""))
    const code = fragment.get("code")
    // Where Exit returns to. Web addresses only, never javascript: and the like.
    const back = /^https?:\/\//i.test(fragment.get("back") || "") ? fragment.get("back") : ""
    if (!code) {
      setError("The admin handoff link is missing its code. Return to Superadmin and try again.")
      return
    }
    // Remove the fragment credential from browser history before the API call.
    window.history.replaceState({}, document.title, window.location.pathname)
    apiClient.api("/api/superadmin/impersonation/exchange", {
      method: "POST",
      body: JSON.stringify({ code }),
    }).then(async (data) => {
      await saveSession(data.token, { ...data.user, back })
      navigate("/dashboard", { replace: true })
    }).catch((exchangeError) => {
      setError(exchangeError.message || "This handoff link is invalid or has expired.")
    })
  }, [apiClient, navigate, saveSession])

  return (
    <main className="auth-page">
      <section className="auth-card" aria-live="polite">
        <h1 className="auth-title">Opening school admin</h1>
        {error ? <p className="auth-error" role="alert">{error}</p> : <p className="muted">Verifying the secure handoff link…</p>}
        {error && <p className="muted">The code can be used only once and expires after two minutes. Return to Superadmin to create a new link.</p>}
      </section>
    </main>
  )
}
