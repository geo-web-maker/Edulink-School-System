import { useState } from "react"
import { useNavigate } from "react-router-dom"
import { useAuth } from "../lib/auth"

// Guide S3/S9: superadmin's own hardened entry, not linked from the
// general LoginPage -- reachable only by navigating here directly.
// Same two-step shape as staff login: username+password, then SMS OTP.
export default function SuperadminLoginPage() {
  const [username, setUsername] = useState("")
  const [password, setPassword] = useState("")
  const [otp, setOtp] = useState("")
  const [pendingToken, setPendingToken] = useState(null)
  const [error, setError] = useState("")
  const [busy, setBusy] = useState(false)
  const { requestSuperadminLogin, verifySuperadminOtp } = useAuth()
  const navigate = useNavigate()

  const handleStep1 = async (e) => {
    e.preventDefault()
    setError(""); setBusy(true)
    try {
      const data = await requestSuperadminLogin(username, password)
      setPendingToken(data.pending_token)
    } catch (err) {
      setError(err.message || "Login failed")
    } finally {
      setBusy(false)
    }
  }

  const handleStep2 = async (e) => {
    e.preventDefault()
    setError(""); setBusy(true)
    try {
      await verifySuperadminOtp(pendingToken, otp)
      navigate("/superadmin/schools")
    } catch (err) {
      setError(err.message || "Invalid code")
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="auth-page">
      <div className="auth-card">
        <h1 className="auth-title">EduLink - Superadmin</h1>

        {!pendingToken && (
          <form onSubmit={handleStep1} className="auth-form">
            <label className="auth-field">
              <span>Username</span>
              <input value={username} onChange={(e) => setUsername(e.target.value)} />
            </label>
            <label className="auth-field">
              <span>Password</span>
              <input value={password} onChange={(e) => setPassword(e.target.value)} type="password" />
            </label>
            {error && <p className="auth-error">{error}</p>}
            <button className="auth-submit" disabled={busy}>{busy ? "..." : "Continue"}</button>
          </form>
        )}

        {pendingToken && (
          <form onSubmit={handleStep2} className="auth-form">
            <p className="muted">A verification code was sent by SMS.</p>
            <label className="auth-field">
              <span>Verification code</span>
              <input value={otp} onChange={(e) => setOtp(e.target.value)} placeholder="6-digit code" />
            </label>
            {error && <p className="auth-error">{error}</p>}
            <button className="auth-submit" disabled={busy}>{busy ? "..." : "Verify & log in"}</button>
          </form>
        )}
      </div>
    </div>
  )
}
