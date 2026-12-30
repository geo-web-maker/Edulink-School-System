import { useState } from "react"
import { Link, useLocation, useNavigate } from "react-router-dom"
import { useAuth } from "@edulink/auth/context"
import { ThemeControl } from "../theme/ThemeProvider.jsx"

export default function SidebarShell({ items, title, children, banner, syncStatus = null }) {
  const { user, logout } = useAuth()
  const location = useLocation()
  const navigate = useNavigate()
  const [moreOpen, setMoreOpen] = useState(false)
  const mobileItems = items.length > 4 ? items.slice(0, 4) : items
  const moreItems = items.length > 4 ? items.slice(4) : []

  const signOut = () => {
    logout()
    navigate("/login")
  }

  return (
    <div className="shell shell--sidebar">
      <aside className="shell__sidebar">
        <div className="shell__brand">{title}</div>
        <nav className="shell__nav" aria-label="Main navigation">
          {items.map((item) => (
            <Link key={item.to} to={item.to} className={`shell__nav-link${location.pathname.startsWith(item.to) ? " shell__nav-link--active" : ""}`}>
              {item.label}
            </Link>
          ))}
        </nav>
        <div className="shell__sidebar-footer"><button className="shell__logout" onClick={signOut}>Log out</button></div>
      </aside>

      <div className="shell__main">
        {banner && <div className="shell__banner">{banner}</div>}
        <header className="shell__topbar">
          <input className="shell__search" placeholder="Search..." aria-label="Search" />
          {syncStatus}
          <ThemeControl />
          <span className="shell__avatar" title={user?.name || user?.username || user?.phone}>
            {(user?.name || user?.username || user?.phone || "?").slice(0, 1).toUpperCase()}
          </span>
        </header>
        <main className="shell__content">{children}</main>
      </div>

      <nav className="shell__bottom-tabs" aria-label="Mobile navigation">
        {mobileItems.map((item) => (
          <Link key={item.to} to={item.to} className={`shell__bottom-tab${location.pathname.startsWith(item.to) ? " shell__bottom-tab--active" : ""}`}>
            {item.label}
          </Link>
        ))}
        {moreItems.length > 0 && <button type="button" className="shell__bottom-tab shell__bottom-tab--button" aria-expanded={moreOpen} onClick={() => setMoreOpen((open) => !open)}>More</button>}
      </nav>

      {moreOpen && moreItems.length > 0 && (
        <div className="mobile-more-backdrop" onClick={() => setMoreOpen(false)}>
          <section className="mobile-more-sheet" role="dialog" aria-modal="true" aria-labelledby="mobile-more-title" onClick={(event) => event.stopPropagation()}>
            <div className="mobile-more-sheet__header"><h2 id="mobile-more-title">More pages</h2><button type="button" className="btn btn--ghost" onClick={() => setMoreOpen(false)}>Close</button></div>
            {moreItems.map((item) => (
              <Link key={item.to} to={item.to} className="mobile-more-sheet__link" onClick={() => setMoreOpen(false)}>{item.label}</Link>
            ))}
            <button type="button" className="mobile-more-sheet__logout" onClick={signOut}>Log out</button>
          </section>
        </div>
      )}
    </div>
  )
}
