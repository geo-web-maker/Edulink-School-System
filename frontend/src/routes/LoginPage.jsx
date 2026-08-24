import { useState } from "react"
import { useNavigate } from "react-router-dom"
import { useAuth } from "../lib/auth"
import { useBranding } from "../lib/branding"

// Guide S3: "One /login screen with a Parent / Staff toggle." Parent is
// phone -> OTP (one factor). Staff is phone+password -> SMS OTP (two
// factors) -- so the staff branch has the same two-step shape as the
// parent branch now, just with a password gate in front of it.
// Superadmin does NOT live on this form (S9 rule #3) -- separate route,
// never linked from here.
//
// Guide-driven addition: a staff login can also come back asking for a
// forced password change (temp password on first login, or after a
// self-service reset) -- that's a third staff state below, and a
// separate "forgot password" sub-flow that never touches the admin.
export default function LoginPage() {
  const [mode, setMode] = useState("staff") // staff | parent
  const [phone, setPhone] = useState("")
  const [password, setPassword] = useState("")
  const [otp, setOtp] = useState("")
  const [pendingToken, setPendingToken] = useState(null) // staff: set once step 1 succeeds
  const [otpSent, setOtpSent] = useState(false) // parent: true once request-otp succeeds
  const [error, setError] = useState("")
  const [busy, setBusy] = useState(false)

  // Forced/self-service password change state
  const [changeToken, setChangeToken] = useState(null) // set when verify-2fa says requires_password_change
  const [forgotFlow, setForgotFlow] = useState(false) // true once "Forgot password?" is clicked
  const [resetOtpSent, setResetOtpSent] = useState(false)
  const [newPassword, setNewPassword] = useState("")
  const [confirmPassword, setConfirmPassword] = useState("")
  const [info, setInfo] = useState("")

  const {
    requestStaffLogin, verifyStaffOtp, setNewStaffPassword,
    requestStaffPasswordReset, confirmStaffPasswordReset,
    requestParentOtp, verifyParentOtp,
  } = useAuth()
  const navigate = useNavigate()
  const branding = useBranding()

  const roleHome = { teacher: "/teacher/marks", admin: "/admin/dashboard", parent: "/parent/home" }

  const resetAllState = () => {
    setError(""); setInfo(""); setPendingToken(null); setOtpSent(false); setOtp("")
    setPassword(""); setChangeToken(null); setForgotFlow(false); setResetOtpSent(false)
    setNewPassword(""); setConfirmPassword("")
  }

  const switchMode = (next) => {
    setMode(next)
    resetAllState()
  }

  // -- Staff: step 1 (password) -> step 2 (SMS OTP) ------------------------
  const handleStaffStep1 = async (e) => {
    e.preventDefault()
    setError(""); setBusy(true)
    try {
      const data = await requestStaffLogin(phone, password, branding.schoolId)
      setPendingToken(data.pending_token)
    } catch (err) {
      setError(err.message || "Login failed")
    } finally {
      setBusy(false)
    }
  }

  const handleStaffStep2 = async (e) => {
    e.preventDefault()
    setError(""); setBusy(true)
    try {
      const result = await verifyStaffOtp(pendingToken, otp)
      if (result.requiresPasswordChange) {
        setChangeToken(result.changeToken)
        setPendingToken(null)
      } else {
        navigate(roleHome[result.role])
      }
    } catch (err) {
      setError(err.message || "Invalid code")
    } finally {
      setBusy(false)
    }
  }

  // -- Forced/self-service password change ----------------------------------
  const handleSetNewPassword = async (e) => {
    e.preventDefault()
    setError("")
    if (newPassword.length < 8) { setError("Password must be at least 8 characters"); return }
    if (newPassword !== confirmPassword) { setError("Passwords don't match"); return }
    setBusy(true)
    try {
      await setNewStaffPassword(changeToken, newPassword)
      resetAllState()
      setInfo("Password set. Please log in with your new password.")
    } catch (err) {
      setError(err.message || "Could not set password")
    } finally {
      setBusy(false)
    }
  }

  // -- Forgot password (self-service, no admin involved) --------------------
  const handleRequestReset = async (e) => {
    e.preventDefault()
    setError(""); setBusy(true)
    try {
      await requestStaffPasswordReset(phone, branding.schoolId)
      setResetOtpSent(true)
    } catch (err) {
      setError(err.message || "Could not send reset code")
    } finally {
      setBusy(false)
    }
  }

  const handleConfirmReset = async (e) => {
    e.preventDefault()
    setError("")
    if (newPassword.length < 8) { setError("Password must be at least 8 characters"); return }
    if (newPassword !== confirmPassword) { setError("Passwords don't match"); return }
    setBusy(true)
    try {
      await confirmStaffPasswordReset(phone, branding.schoolId, otp, newPassword)
      resetAllState()
      setInfo("Password reset. Please log in with your new password.")
    } catch (err) {
      setError(err.message || "Invalid or expired code")
    } finally {
      setBusy(false)
    }
  }

  // -- Parent: request OTP -> verify ----------------------------------------
  const handleRequestOtp = async (e) => {
    e.preventDefault()
    setError(""); setBusy(true)
    try {
      await requestParentOtp(phone, branding.schoolId)
      setOtpSent(true)
    } catch (err) {
      setError(err.message || "Could not send code")
    } finally {
      setBusy(false)
    }
  }

  const handleVerifyOtp = async (e) => {
    e.preventDefault()
    setError(""); setBusy(true)
    try {
      await verifyParentOtp(phone, branding.schoolId, otp)
      navigate(roleHome.parent)
    } catch (err) {
      setError(err.message || "Invalid code")
    } finally {
      setBusy(false)
    }
  }

  // branding.schoolId is resolved from VITE_SCHOOL_SLUG (see lib/branding.jsx).
  // This deploy is bound to exactly one school -- no picker, no fallback.
  if (branding.loading) {
    return (
      <div className="auth-page">
        <div className="auth-card"><p className="muted">Loading...</p></div>
      </div>
    )
  }
  if (!branding.schoolId) {
    return (
      <div className="auth-page">
        <div className="auth-card">
          <p className="muted">This deployment isn't linked to a school. Check VITE_SCHOOL_SLUG.</p>
        </div>
      </div>
    )
  }

  return (
    <div className="auth-page">
      <div className="auth-card">
        <h1 className="auth-title">
          {branding.logoUrl && <img src={branding.logoUrl} alt="" style={{ height: "32px", verticalAlign: "middle", marginRight: "8px" }} />}
          {branding.name || "EduLink"}
        </h1>

        <div className="auth-toggle">
          <button
            className={"auth-toggle__btn" + (mode === "parent" ? " auth-toggle__btn--active" : "")}
            onClick={() => switchMode("parent")}
          >
            Parent
          </button>
          <button
            className={"auth-toggle__btn" + (mode === "staff" ? " auth-toggle__btn--active" : "")}
            onClick={() => switchMode("staff")}
          >
            Staff
          </button>
        </div>

        {info && <p className="muted">{info}</p>}

        {/* Staff step 1: phone + password */}
        {mode === "staff" && !pendingToken && !changeToken && !forgotFlow && (
          <form onSubmit={handleStaffStep1} className="auth-form">
            <label className="auth-field">
              <span>Phone number</span>
              <input value={phone} onChange={(e) => setPhone(e.target.value)} placeholder="+2567..." />
            </label>
            <label className="auth-field">
              <span>Password</span>
              <input value={password} onChange={(e) => setPassword(e.target.value)} type="password" />
            </label>
            {error && <p className="auth-error">{error}</p>}
            <button className="auth-submit" disabled={busy}>{busy ? "..." : "Continue"}</button>
            <button type="button" className="auth-link" onClick={() => { resetAllState(); setForgotFlow(true) }}>
              Forgot password?
            </button>
          </form>
        )}

        {/* Staff step 2: SMS OTP */}
        {mode === "staff" && pendingToken && (
          <form onSubmit={handleStaffStep2} className="auth-form">
            <p className="muted">A verification code was sent by SMS.</p>
            <label className="auth-field">
              <span>Verification code</span>
              <input value={otp} onChange={(e) => setOtp(e.target.value)} placeholder="6-digit code" />
            </label>
            {error && <p className="auth-error">{error}</p>}
            <button className="auth-submit" disabled={busy}>{busy ? "..." : "Verify & log in"}</button>
          </form>
        )}

        {/* Forced password change (temp password on first login) */}
        {mode === "staff" && changeToken && (
          <form onSubmit={handleSetNewPassword} className="auth-form">
            <p className="muted">Set a new password to finish logging in.</p>
            <label className="auth-field">
              <span>New password</span>
              <input value={newPassword} onChange={(e) => setNewPassword(e.target.value)} type="password" />
            </label>
            <label className="auth-field">
              <span>Confirm password</span>
              <input value={confirmPassword} onChange={(e) => setConfirmPassword(e.target.value)} type="password" />
            </label>
            {error && <p className="auth-error">{error}</p>}
            <button className="auth-submit" disabled={busy}>{busy ? "..." : "Set password"}</button>
          </form>
        )}

        {/* Forgot password: request code */}
        {mode === "staff" && forgotFlow && !resetOtpSent && (
          <form onSubmit={handleRequestReset} className="auth-form">
            <label className="auth-field">
              <span>Phone number</span>
              <input value={phone} onChange={(e) => setPhone(e.target.value)} placeholder="+2567..." />
            </label>
            {error && <p className="auth-error">{error}</p>}
            <button className="auth-submit" disabled={busy}>{busy ? "..." : "Send reset code"}</button>
            <button type="button" className="auth-link" onClick={resetAllState}>Back to login</button>
          </form>
        )}

        {/* Forgot password: confirm code + new password */}
        {mode === "staff" && forgotFlow && resetOtpSent && (
          <form onSubmit={handleConfirmReset} className="auth-form">
            <p className="muted">A reset code was sent by SMS.</p>
            <label className="auth-field">
              <span>Reset code</span>
              <input value={otp} onChange={(e) => setOtp(e.target.value)} placeholder="6-digit code" />
            </label>
            <label className="auth-field">
              <span>New password</span>
              <input value={newPassword} onChange={(e) => setNewPassword(e.target.value)} type="password" />
            </label>
            <label className="auth-field">
              <span>Confirm password</span>
              <input value={confirmPassword} onChange={(e) => setConfirmPassword(e.target.value)} type="password" />
            </label>
            {error && <p className="auth-error">{error}</p>}
            <button className="auth-submit" disabled={busy}>{busy ? "..." : "Reset password"}</button>
          </form>
        )}

        {mode === "parent" && !otpSent && (
          <form onSubmit={handleRequestOtp} className="auth-form">
            <label className="auth-field">
              <span>Phone number</span>
              <input value={phone} onChange={(e) => setPhone(e.target.value)} placeholder="+2567..." />
            </label>
            {error && <p className="auth-error">{error}</p>}
            <button className="auth-submit" disabled={busy}>{busy ? "..." : "Send code"}</button>
          </form>
        )}

        {mode === "parent" && otpSent && (
          <form onSubmit={handleVerifyOtp} className="auth-form">
            <label className="auth-field">
              <span>Code sent by SMS</span>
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
