import { useState } from "react"
import { useNavigate } from "react-router-dom"
import { useAuth } from "@edulink/auth/context"
import { useBranding } from "../branding.jsx"
import { ThemeControl } from "../theme/ThemeProvider.jsx"

export default function ParentLoginPage() {
  const [phone, setPhone] = useState("")
  const [otp, setOtp] = useState("")
  const [otpSent, setOtpSent] = useState(false)
  const [error, setError] = useState("")
  const [busy, setBusy] = useState(false)
  const { requestParentOtp, verifyParentOtp } = useAuth()
  const branding = useBranding()
  const navigate = useNavigate()

  const submitPhone = async (event) => {
    event.preventDefault()
    setError("")
    setBusy(true)
    try {
      await requestParentOtp(phone, branding.schoolId)
      setOtpSent(true)
    } catch (requestError) {
      setError(requestError.message || "Could not send code")
    } finally {
      setBusy(false)
    }
  }

  const submitOtp = async (event) => {
    event.preventDefault()
    setError("")
    setBusy(true)
    try {
      await verifyParentOtp(phone, branding.schoolId, otp)
      navigate("/home")
    } catch (verifyError) {
      setError(verifyError.message || "Invalid code")
    } finally {
      setBusy(false)
    }
  }

  if (branding.loading) {
    return <div className="auth-page"><div className="auth-card"><p className="muted">Loading school...</p></div></div>
  }
  if (!branding.schoolId) {
    return <div className="auth-page"><div className="auth-card"><p className="auth-error">This deployment is not linked to a school. Configure VITE_SCHOOL_SLUG.</p></div></div>
  }

  return (
    <main className="auth-page">
      <section className="auth-card" aria-labelledby="parent-login-title">
        <div className="auth-tools"><ThemeControl /></div>
        <h1 className="auth-title" id="parent-login-title">
          {branding.logoUrl && <img src={branding.logoUrl} alt="" className="auth-logo" />}
          {branding.name || "EduLink Parent"}
        </h1>
        <p className="auth-intro">Sign in to view your child’s school information.</p>
        {!otpSent ? (
          <form onSubmit={submitPhone} className="auth-form">
            <label className="auth-field">
              <span>Phone number</span>
              <input autoComplete="tel" inputMode="tel" value={phone} onChange={(event) => setPhone(event.target.value)} placeholder="+2567..." required />
            </label>
            {error && <p className="auth-error" role="alert">{error}</p>}
            <button className="auth-submit" disabled={busy}>{busy ? "Sending..." : "Send verification code"}</button>
          </form>
        ) : (
          <form onSubmit={submitOtp} className="auth-form">
            <p className="muted">A verification code was sent by SMS to {phone}.</p>
            <label className="auth-field">
              <span>Verification code</span>
              <input autoComplete="one-time-code" inputMode="numeric" value={otp} onChange={(event) => setOtp(event.target.value)} placeholder="6-digit code" required />
            </label>
            {error && <p className="auth-error" role="alert">{error}</p>}
            <button className="auth-submit" disabled={busy}>{busy ? "Verifying..." : "Verify and sign in"}</button>
            <button type="button" className="auth-link" onClick={() => { setOtpSent(false); setOtp(""); setError("") }}>Use a different phone number</button>
          </form>
        )}
      </section>
    </main>
  )
}
