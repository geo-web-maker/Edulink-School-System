import { AuthContextProvider, useAuthSession } from "./context.jsx"

export function ParentAuthProvider({ apiClient, children }) {
  const session = useAuthSession(apiClient)

  const requestParentOtp = (phone, schoolId) => apiClient.api("/api/parent/request-otp", {
    method: "POST",
    body: JSON.stringify({ phone, school_id: Number(schoolId) }),
  })

  const verifyParentOtp = async (phone, schoolId, otp) => {
    const data = await apiClient.api("/api/parent/verify-otp", {
      method: "POST",
      body: JSON.stringify({ phone, school_id: Number(schoolId), otp }),
    })
    const user = { phone: data.phone, school_id: Number(schoolId), role: "parent" }
    await session.saveSession(data.token, user)
    return "parent"
  }

  return (
    <AuthContextProvider value={{
      ...session,
      requestParentOtp,
      verifyParentOtp,
    }}>
      {children}
    </AuthContextProvider>
  )
}
