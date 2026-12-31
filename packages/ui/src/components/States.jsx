export function Loading({ rows = 4, label = "Loading" }) {
  return (
    <div className="skeleton-list" role="status" aria-label={label}>
      {Array.from({ length: rows }, (_, i) => <div key={i} className="skeleton-block skeleton-block--row" />)}
    </div>
  )
}

export function EmptyState({ title, children }) {
  return <div className="state"><strong>{title}</strong>{children && <div className="muted">{children}</div>}</div>
}

export function ErrorState({ message, onRetry }) {
  return (
    <div className="state state--error" role="alert">
      <span>{message}</span>
      {onRetry && <button type="button" className="btn btn--ghost" onClick={onRetry}>Try again</button>}
    </div>
  )
}

export function Badge({ tone = "default", children }) {
  return <span className={`badge badge--${tone}`}>{children}</span>
}

export function Stat({ value, label }) {
  return <div className="stat-card"><span className="stat-card__value">{value ?? "—"}</span><span>{label}</span></div>
}

export function Card({ title, actions, children }) {
  return (
    <section className="card">
      {(title || actions) && <div className="card__head">{title && <h3>{title}</h3>}<div className="row">{actions}</div></div>}
      {children}
    </section>
  )
}
