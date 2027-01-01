import { AuthContextProvider, useAuthSession } from "./context.jsx"

export function SuperadminAuthProvider({ apiClient, adminAppUrl = "/", children }) {
  const session = useAuthSession(apiClient)

  const requestSuperadminLogin = (username, password) => apiClient.api("/api/superadmin/login", {
    method: "POST",
    body: JSON.stringify({ username, password }),
  })

  const verifySuperadminOtp = async (pendingToken, otp) => {
    const data = await apiClient.api("/api/superadmin/verify-2fa", {
      method: "POST",
      body: JSON.stringify({ pending_token: pendingToken, otp }),
    })
    await session.saveSession(data.token, data.user || { role: "superadmin", is_superadmin: true })
    return "superadmin"
  }

  const impersonateSchool = async (schoolId, { canEdit = false } = {}) => {
    const data = await apiClient.api(`/api/superadmin/schools/${schoolId}/impersonate`, {
      method: "POST",
      body: JSON.stringify({ can_edit: canEdit }),
    })
    return { ...data, adminAppUrl }
  }

  return (
    <AuthContextProvider value={{
      ...session,
      requestSuperadminLogin,
      verifySuperadminOtp,
      impersonateSchool,
    }}>
      {children}
    </AuthContextProvider>
  )
}
