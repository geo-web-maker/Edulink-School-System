import { useState } from "react"
import { useNavigate } from "react-router-dom"
import { useAuth } from "@edulink/auth/context"
import { ThemeControl } from "../theme/ThemeProvider.jsx"

export default function SuperadminLoginPage() {
  const [username, setUsername] = useState("")
  const [password, setPassword] = useState("")
  const [otp, setOtp] = useState("")
  const [pendingToken, setPendingToken] = useState(null)
  const [error, setError] = useState("")
  const [busy, setBusy] = useState(false)
  const { requestSuperadminLogin, verifySuperadminOtp } = useAuth()
  const navigate = useNavigate()

  const submit = async (event) => {
    event.preventDefault()
    setError("")
    setBusy(true)
    try {
      const data = await requestSuperadminLogin(username, password)
      setPendingToken(data.pending_token)
    } catch (requestError) {
      setError(requestError.message || "Login failed")
    } finally {
      setBusy(false)
    }
  }

  const verify = async (event) => {
    event.preventDefault()
    setError("")
    setBusy(true)
    try {
      await verifySuperadminOtp(pendingToken, otp)
      navigate("/schools")
    } catch (verifyError) {
      setError(verifyError.message || "Invalid code")
    } finally {
      setBusy(false)
    }
  }

  return (
    <main className="auth-page">
      <section className="auth-card" aria-labelledby="superadmin-login-title">
        <div className="auth-tools"><ThemeControl /></div>
        <h1 className="auth-title" id="superadmin-login-title">EduLink Superadmin</h1>
        {!pendingToken ? (
          <form onSubmit={submit} className="auth-form">
            <label className="auth-field"><span>Username</span><input autoComplete="username" value={username} onChange={(event) => setUsername(event.target.value)} required /></label>
            <label className="auth-field"><span>Password</span><input autoComplete="current-password" type="password" value={password} onChange={(event) => setPassword(event.target.value)} required /></label>
            {error && <p className="auth-error" role="alert">{error}</p>}
            <button className="auth-submit" disabled={busy}>{busy ? "Please wait..." : "Continue"}</button>
          </form>
        ) : (
          <form onSubmit={verify} className="auth-form">
            <p className="muted">A verification code was sent by SMS.</p>
            <label className="auth-field"><span>Verification code</span><input autoComplete="one-time-code" inputMode="numeric" value={otp} onChange={(event) => setOtp(event.target.value)} required /></label>
            {error && <p className="auth-error" role="alert">{error}</p>}
            <button className="auth-submit" disabled={busy}>{busy ? "Verifying..." : "Verify and sign in"}</button>
          </form>
        )}
      </section>
    </main>
  )
}
