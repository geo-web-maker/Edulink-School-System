import { useNavigate } from "react-router-dom"
import { useAuth } from "@edulink/auth/context"

/** Shown while a superadmin is inside a school's admin app. */
export default function VisitBanner() {
  const { user, logout } = useAuth()
  const navigate = useNavigate()

  const exit = async () => {
    const back = user.back
    await logout()
    if (back) window.location.assign(back)
    else navigate("/login")
  }

  return (
    <div className="row" role="status">
      <strong>Viewing {user.school_name} as superadmin</strong>
      <span>{user.can_edit ? "Editing is on: your changes are real." : "View only."}</span>
      <button type="button" className="btn btn--small" onClick={exit}>Exit</button>
    </div>
  )
}
