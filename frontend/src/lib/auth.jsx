import { createContext, useContext, useState } from "react"
import { api, clearSession, getStoredUser, setSession } from "./api"

// Guide S3: one auth context, role decoded from the JWT the backend
// issues -- replaces the three separate auth systems (Django session
// cookies, teacher_portal localStorage, Reflex state) the old three-
// frontend build had.
//
// Three shapes, matching the backend exactly:
//   parent:     phone -> OTP -> token                    (one factor)
//   teacher:    phone+password -> SMS OTP -> token        (two factors)
//   superadmin: username+password -> SMS OTP -> token     (two factors)
// Staff/superadmin logins are two network calls now (step1 returns a
// short-lived pending_token, step2 exchanges it + the OTP for a real
// token) -- callers must hold the pending_token client-side between
// the two calls; it's never written to localStorage since it's not a
// session credential.

const AuthCtx = createContext(null)

export function useAuth() {
  return useContext(AuthCtx)
}

export function AuthProvider({ children }) {
  const [user, setUser] = useState(() => getStoredUser())

  // -- Teacher/admin: two-step --------------------------------------------
  const requestStaffLogin = (phone, password, school_id) =>
    api("/api/teacher/login", {
      method: "POST",
      body: JSON.stringify({ phone, password, school_id: Number(school_id) }),
    }) // -> { requires_otp: true, pending_token }

  const verifyStaffOtp = async (pending_token, otp) => {
    const data = await api("/api/teacher/verify-2fa", { method: "POST", body: JSON.stringify({ pending_token, otp }) })
    if (data.requires_password_change) {
      // Guide-driven: temp password (or a post-reset password) doesn't
      // get a session -- caller must complete /set-new-password first.
      return { requiresPasswordChange: true, changeToken: data.change_token }
    }
    const role = data.teacher.role // teacher | admin
    setSession(data.token, { ...data.teacher, role })
    setUser({ ...data.teacher, role })
    return { requiresPasswordChange: false, role }
  }

  const setNewStaffPassword = (change_token, new_password) =>
    api("/api/teacher/set-new-password", { method: "POST", body: JSON.stringify({ change_token, new_password }) })

  const requestStaffPasswordReset = (phone, school_id) =>
    api("/api/teacher/forgot-password", { method: "POST", body: JSON.stringify({ phone, school_id: Number(school_id) }) })

  const confirmStaffPasswordReset = (phone, school_id, otp, new_password) =>
    api("/api/teacher/reset-password", {
      method: "POST",
      body: JSON.stringify({ phone, school_id: Number(school_id), otp, new_password }),
    })

  // -- Parent: one-step, OTP only ------------------------------------------
  const requestParentOtp = (phone, school_id) =>
    api("/api/parent/request-otp", { method: "POST", body: JSON.stringify({ phone, school_id: Number(school_id) }) })

  const verifyParentOtp = async (phone, school_id, otp) => {
    const data = await api("/api/parent/verify-otp", {
      method: "POST",
      body: JSON.stringify({ phone, school_id: Number(school_id), otp }),
    })
    const parentUser = { phone: data.phone, role: "parent" }
    setSession(data.token, parentUser)
    setUser(parentUser)
    return "parent"
  }

  // -- Superadmin: two-step, same shape as staff ---------------------------
  const requestSuperadminLogin = (username, password) =>
    api("/api/superadmin/login", { method: "POST", body: JSON.stringify({ username, password }) })

  const verifySuperadminOtp = async (pending_token, otp) => {
    const data = await api("/api/superadmin/verify-2fa", { method: "POST", body: JSON.stringify({ pending_token, otp }) })
    const suUser = { role: "admin", is_superadmin: true }
    setSession(data.token, suUser)
    setUser(suUser)
    return "admin"
  }

  // Guide-driven addition: superadmin "view as admin" -- exchanges the
  // superadmin token for a short-lived real admin token scoped to one
  // school (routers/superadmin.py:impersonate_school_admin). The resulting
  // session is an ordinary admin session in every way except it carries
  // impersonated_by/school_name for the AdminShell banner.
  const impersonateSchool = async (schoolId) => {
    const data = await api(`/api/superadmin/schools/${schoolId}/impersonate`, { method: "POST" })
    const adminUser = { role: "admin", name: data.admin_name, school_name: data.school_name, impersonated_by: true }
    setSession(data.token, adminUser)
    setUser(adminUser)
    return "admin"
  }

  const logout = () => {
    clearSession()
    setUser(null)
  }

  return (
    <AuthCtx.Provider
      value={{
        user,
        requestStaffLogin,
        verifyStaffOtp,
        setNewStaffPassword,
        requestStaffPasswordReset,
        confirmStaffPasswordReset,
        requestParentOtp,
        verifyParentOtp,
        requestSuperadminLogin,
        verifySuperadminOtp,
        impersonateSchool,
        logout,
      }}
    >
      {children}
    </AuthCtx.Provider>
  )
}
