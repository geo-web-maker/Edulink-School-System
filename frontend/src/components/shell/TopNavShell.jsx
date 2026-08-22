import { Link, useLocation, useNavigate } from "react-router-dom"
import { useAuth } from "../../lib/auth"
import SyncStatus from "../SyncStatus"

// Guide S8: "Simple top nav bar, no sidebar, centered content column...
// only 2-3 destinations. A sidebar for 3 items is overkill."
export default function TopNavShell({ items, title, children }) {
  const { user, logout } = useAuth()
  const location = useLocation()
  const navigate = useNavigate()

  return (
    <div className="shell shell--topnav">
      <header className="shell__topnav-bar">
        <div className="shell__brand">{title}</div>
        <nav className="shell__topnav-links">
          {items.map((item) => (
            <Link
              key={item.to}
              to={item.to}
              className={"shell__nav-link" + (location.pathname.startsWith(item.to) ? " shell__nav-link--active" : "")}
            >
              {item.label}
            </Link>
          ))}
        </nav>
        <SyncStatus />
        <button className="shell__logout" onClick={() => { logout(); navigate("/login") }}>
          Log out
        </button>
      </header>

      <main className="shell__content shell__content--centered">{children}</main>

      <nav className="shell__bottom-tabs">
        {items.map((item) => (
          <Link key={item.to} to={item.to} className="shell__bottom-tab">
            {item.label}
          </Link>
        ))}
      </nav>
    </div>
  )
}
