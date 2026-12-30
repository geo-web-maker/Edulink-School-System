import { createContext, useContext, useState } from "react"

const AuthContext = createContext(null)

export function useAuth() {
  return useContext(AuthContext)
}

export function useAuthSession(apiClient) {
  const [user, setUser] = useState(() => apiClient.getStoredUser())

  const saveSession = async (token, nextUser) => {
    const saved = await apiClient.setSession(token, nextUser)
    if (!saved) throw new Error("This device could not save the sign-in session securely.")
    setUser(nextUser)
  }

  const logout = async () => {
    await apiClient.clearSession()
    setUser(null)
  }

  return { user, setUser, saveSession, logout }
}

export function AuthContextProvider({ value, children }) {
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}
