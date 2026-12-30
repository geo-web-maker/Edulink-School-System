import { useState } from "react"
import { useNavigate } from "react-router-dom"
import { useAuth } from "@edulink/auth/context"
import { useBranding } from "../branding.jsx"
import { ThemeControl } from "../theme/ThemeProvider.jsx"

export default function StaffLoginPage({ role }) {
  if (role !== "teacher" && role !== "admin") throw new Error("StaffLoginPage role must be teacher or admin")
  const [phone, setPhone] = useState("")
  const [password, setPassword] = useState("")
  const [otp, setOtp] = useState("")
  const [pendingToken, setPendingToken] = useState(null)
  const [changeToken, setChangeToken] = useState(null)
  const [forgotFlow, setForgotFlow] = useState(false)
  const [resetOtpSent, setResetOtpSent] = useState(false)
  const [newPassword, setNewPassword] = useState("")
  const [confirmPassword, setConfirmPassword] = useState("")
  const [error, setError] = useState("")
  const [info, setInfo] = useState("")
  const [busy, setBusy] = useState(false)
  const {
    requestStaffLogin,
    verifyStaffOtp,
    setNewStaffPassword,
    requestStaffPasswordReset,
    confirmStaffPasswordReset,
  } = useAuth()
  const branding = useBranding()
  const navigate = useNavigate()

  const resetAll = () => {
    setError("")
    setInfo("")
    setPendingToken(null)
    setChangeToken(null)
    setForgotFlow(false)
    setResetOtpSent(false)
    setOtp("")
    setPassword("")
    setNewPassword("")
    setConfirmPassword("")
  }

  const run = async (event, action, fallback) => {
    event.preventDefault()
    setError("")
    setBusy(true)
    try {
      await action()
    } catch (actionError) {
      setError(actionError.message || fallback)
    } finally {
      setBusy(false)
    }
  }

  const submitCredentials = (event) => run(event, async () => {
    const data = await requestStaffLogin(phone, password, branding.schoolId)
    setPendingToken(data.pending_token)
  }, "Login failed")

  const submitOtp = (event) => run(event, async () => {
    const result = await verifyStaffOtp(pendingToken, otp)
    if (result.requiresPasswordChange) {
      setChangeToken(result.changeToken)
      setPendingToken(null)
      return
    }
    navigate(role === "teacher" ? "/marks" : "/dashboard")
  }, "Invalid code")

  const submitNewPassword = (event) => run(event, async () => {
    if (newPassword.length < 8) throw new Error("Password must be at least 8 characters")
    if (newPassword !== confirmPassword) throw new Error("Passwords don't match")
    await setNewStaffPassword(changeToken, newPassword)
    resetAll()
    setInfo("Password set. Please sign in with your new password.")
  }, "Could not set password")

  const submitResetRequest = (event) => run(event, async () => {
    await requestStaffPasswordReset(phone, branding.schoolId)
    setResetOtpSent(true)
  }, "Could not send reset code")

  const submitReset = (event) => run(event, async () => {
    if (newPassword.length < 8) throw new Error("Password must be at least 8 characters")
    if (newPassword !== confirmPassword) throw new Error("Passwords don't match")
    await confirmStaffPasswordReset(phone, branding.schoolId, otp, newPassword)
    resetAll()
    setInfo("Password reset. Please sign in with your new password.")
  }, "Invalid or expired code")

  if (branding.loading) return <div className="auth-page"><div className="auth-card"><p className="muted">Loading school...</p></div></div>
  if (!branding.schoolId) return <div className="auth-page"><div className="auth-card"><p className="auth-error">This deployment is not linked to a school. Configure VITE_SCHOOL_SLUG.</p></div></div>

  return (
    <main className="auth-page">
      <section className="auth-card" aria-labelledby="staff-login-title">
        <div className="auth-tools"><ThemeControl /></div>
        <h1 className="auth-title" id="staff-login-title">
          {branding.logoUrl && <img src={branding.logoUrl} alt="" className="auth-logo" />}
          {branding.name || "EduLink"} {role === "teacher" ? "Teacher" : "Admin"}
        </h1>
        {info && <p className="auth-info" role="status">{info}</p>}

        {!pendingToken && !changeToken && !forgotFlow && (
          <form onSubmit={submitCredentials} className="auth-form">
            <label className="auth-field"><span>Phone number</span><input autoComplete="tel" inputMode="tel" value={phone} onChange={(event) => setPhone(event.target.value)} placeholder="+2567..." required /></label>
            <label className="auth-field"><span>Password</span><input autoComplete="current-password" value={password} onChange={(event) => setPassword(event.target.value)} type="password" required /></label>
            {error && <p className="auth-error" role="alert">{error}</p>}
            <button className="auth-submit" disabled={busy}>{busy ? "Please wait..." : "Continue"}</button>
            <button type="button" className="auth-link" onClick={() => { resetAll(); setForgotFlow(true) }}>Forgot password?</button>
          </form>
        )}

        {pendingToken && (
          <form onSubmit={submitOtp} className="auth-form">
            <p className="muted">A verification code was sent by SMS.</p>
            <label className="auth-field"><span>Verification code</span><input autoComplete="one-time-code" inputMode="numeric" value={otp} onChange={(event) => setOtp(event.target.value)} placeholder="6-digit code" required /></label>
            {error && <p className="auth-error" role="alert">{error}</p>}
            <button className="auth-submit" disabled={busy}>{busy ? "Verifying..." : "Verify and sign in"}</button>
          </form>
        )}

        {changeToken && (
          <form onSubmit={submitNewPassword} className="auth-form">
            <p className="muted">Set a new password to finish signing in.</p>
            <label className="auth-field"><span>New password</span><input autoComplete="new-password" type="password" value={newPassword} onChange={(event) => setNewPassword(event.target.value)} required /></label>
            <label className="auth-field"><span>Confirm password</span><input autoComplete="new-password" type="password" value={confirmPassword} onChange={(event) => setConfirmPassword(event.target.value)} required /></label>
            {error && <p className="auth-error" role="alert">{error}</p>}
            <button className="auth-submit" disabled={busy}>{busy ? "Saving..." : "Set password"}</button>
          </form>
        )}

        {forgotFlow && !resetOtpSent && (
          <form onSubmit={submitResetRequest} className="auth-form">
            <label className="auth-field"><span>Phone number</span><input autoComplete="tel" inputMode="tel" value={phone} onChange={(event) => setPhone(event.target.value)} placeholder="+2567..." required /></label>
            {error && <p className="auth-error" role="alert">{error}</p>}
            <button className="auth-submit" disabled={busy}>{busy ? "Sending..." : "Send reset code"}</button>
            <button type="button" className="auth-link" onClick={resetAll}>Back to sign in</button>
          </form>
        )}

        {forgotFlow && resetOtpSent && (
          <form onSubmit={submitReset} className="auth-form">
            <p className="muted">A reset code was sent by SMS.</p>
            <label className="auth-field"><span>Reset code</span><input autoComplete="one-time-code" inputMode="numeric" value={otp} onChange={(event) => setOtp(event.target.value)} required /></label>
            <label className="auth-field"><span>New password</span><input autoComplete="new-password" type="password" value={newPassword} onChange={(event) => setNewPassword(event.target.value)} required /></label>
            <label className="auth-field"><span>Confirm password</span><input autoComplete="new-password" type="password" value={confirmPassword} onChange={(event) => setConfirmPassword(event.target.value)} required /></label>
            {error && <p className="auth-error" role="alert">{error}</p>}
            <button className="auth-submit" disabled={busy}>{busy ? "Resetting..." : "Reset password"}</button>
          </form>
        )}
      </section>
    </main>
  )
}
