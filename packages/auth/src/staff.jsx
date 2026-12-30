import { AuthContextProvider, useAuthSession } from "./context.jsx"

export function StaffAuthProvider({ apiClient, role, children }) {
  if (role !== "teacher" && role !== "admin") {
    throw new Error("StaffAuthProvider role must be teacher or admin")
  }
  const session = useAuthSession(apiClient)
  const prefix = `/api/${role}/auth`

  const requestStaffLogin = (phone, password, schoolId) => apiClient.api(`${prefix}/login`, {
    method: "POST",
    body: JSON.stringify({ phone, password, school_id: Number(schoolId) }),
  })

  const verifyStaffOtp = async (pendingToken, otp) => {
    const data = await apiClient.api(`${prefix}/verify-2fa`, {
      method: "POST",
      body: JSON.stringify({ pending_token: pendingToken, otp }),
    })
    if (data.requires_password_change) {
      return { requiresPasswordChange: true, changeToken: data.change_token }
    }
    const nextUser = { ...data.teacher, role }
    await session.saveSession(data.token, nextUser)
    return { requiresPasswordChange: false, role }
  }

  const setNewStaffPassword = (changeToken, newPassword) => apiClient.api(`${prefix}/set-new-password`, {
    method: "POST",
    body: JSON.stringify({ change_token: changeToken, new_password: newPassword }),
  })

  const requestStaffPasswordReset = (phone, schoolId) => apiClient.api(`${prefix}/forgot-password`, {
    method: "POST",
    body: JSON.stringify({ phone, school_id: Number(schoolId) }),
  })

  const confirmStaffPasswordReset = (phone, schoolId, otp, newPassword) => apiClient.api(`${prefix}/reset-password`, {
    method: "POST",
    body: JSON.stringify({ phone, school_id: Number(schoolId), otp, new_password: newPassword }),
  })

  return (
    <AuthContextProvider value={{
      ...session,
      requestStaffLogin,
      verifyStaffOtp,
      setNewStaffPassword,
      requestStaffPasswordReset,
      confirmStaffPasswordReset,
    }}>
      {children}
    </AuthContextProvider>
  )
}
