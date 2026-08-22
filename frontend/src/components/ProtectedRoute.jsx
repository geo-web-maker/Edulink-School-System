import { Navigate } from "react-router-dom"
import { useAuth } from "../lib/auth"

// Guide S3, S9 rule #1: this is UX only. It stops an unauthenticated
// user from seeing a flash of the wrong screen -- it is NOT the
// security boundary. Every /api/admin|teacher|parent/* endpoint
// re-checks role from the JWT server-side regardless of what this
// component allowed through client-side.
export default function ProtectedRoute({ role, children }) {
  const { user } = useAuth()
  if (!user) return <Navigate to="/login" replace />
  const roles = Array.isArray(role) ? role : [role]
  if (!roles.includes(user.role)) return <Navigate to="/login" replace />
  return children
}
