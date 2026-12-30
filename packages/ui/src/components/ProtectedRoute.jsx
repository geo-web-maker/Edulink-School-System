import { Navigate } from "react-router-dom"
import { useAuth } from "@edulink/auth/context"

export default function ProtectedRoute({ role, children }) {
  const { user } = useAuth()
  if (!user) return <Navigate to="/login" replace />
  const roles = Array.isArray(role) ? role : [role]
  if (!roles.includes(user.role)) return <Navigate to="/login" replace />
  return children
}
