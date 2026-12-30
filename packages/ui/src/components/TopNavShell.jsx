import { Link, useLocation, useNavigate } from "react-router-dom"
import { useAuth } from "@edulink/auth/context"
import { ThemeControl } from "../theme/ThemeProvider.jsx"

export default function TopNavShell({ items, title, children, syncStatus = null }) {
  const { user, logout } = useAuth()
  const location = useLocation()
  const navigate = useNavigate()
  const signOut = () => { logout(); navigate("/login") }

  return (
    <div className="shell shell--topnav">
      <header className="shell__topnav-bar">
        <div className="shell__brand">{title}</div>
        <nav className="shell__topnav-links" aria-label="Main navigation">
          {items.map((item) => (
            <Link key={item.to} to={item.to} className={`shell__nav-link${location.pathname.startsWith(item.to) ? " shell__nav-link--active" : ""}`}>
              {item.label}
            </Link>
          ))}
        </nav>
        {syncStatus}
        <ThemeControl />
        <span className="shell__avatar" title={user?.name || user?.phone}>{(user?.name || user?.phone || "?").slice(0, 1).toUpperCase()}</span>
        <button className="shell__logout" onClick={signOut}>Log out</button>
      </header>
      <main className="shell__content shell__content--centered">{children}</main>
      <nav className="shell__bottom-tabs" aria-label="Mobile navigation">
        {items.map((item) => (
          <Link key={item.to} to={item.to} className={`shell__bottom-tab${location.pathname.startsWith(item.to) ? " shell__bottom-tab--active" : ""}`}>{item.label}</Link>
        ))}
      </nav>
    </div>
  )
}
