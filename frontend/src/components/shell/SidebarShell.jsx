import { Link, useLocation, useNavigate } from "react-router-dom"
import { useAuth } from "../../lib/auth"
import SyncStatus from "../SyncStatus"

// Guide S8: "Persistent left sidebar... deep nav tree, a sidebar earns
// its place here" (admin) and "smaller sidebar... fewer sections than
// admin, same shell pattern, sized down" (teacher). One component,
// `items` prop varies the size/content -- not two separate shells.
export default function SidebarShell({ items, title, children, banner }) {
  const { user, logout } = useAuth()
  const location = useLocation()
  const navigate = useNavigate()

  return (
    <div className="shell shell--sidebar">
      <aside className="shell__sidebar">
        <div className="shell__brand">{title}</div>
        <nav className="shell__nav">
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
        <button className="shell__logout" onClick={() => { logout(); navigate("/login") }}>
          Log out
        </button>
      </aside>

      <div className="shell__main">
        {/* Guide-driven addition: surfaced when the JWT carries
            impersonated_by, so an admin session started via superadmin
            "View as admin" is never ambiguous. */}
        {banner && <div className="shell__banner">{banner}</div>}
        <header className="shell__topbar">
          <input className="shell__search" placeholder="Search..." aria-label="Search" />
          <SyncStatus />
          <span className="shell__avatar" title={user?.name || user?.username}>
            {(user?.name || user?.username || "?").slice(0, 1).toUpperCase()}
          </span>
        </header>
        <main className="shell__content">{children}</main>
      </div>

      {/* Mobile bottom tab bar (guide S8): fewer items than the sidebar,
          overflow collapses into "More" -- item[5+] folded here. */}
      <nav className="shell__bottom-tabs">
        {items.slice(0, 4).map((item) => (
          <Link key={item.to} to={item.to} className="shell__bottom-tab">
            {item.label}
          </Link>
        ))}
        {items.length > 4 && <span className="shell__bottom-tab">More</span>}
      </nav>
    </div>
  )
}
