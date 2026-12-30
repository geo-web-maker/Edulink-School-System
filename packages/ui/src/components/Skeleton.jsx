// Guide S8: "skeleton loading screens matching real layout shape (not a
// generic spinner)". Each export mirrors the shape of what it's standing
// in for so the layout doesn't jump when real data arrives.

export function SkeletonRow() {
  return (
    <div className="skeleton-row">
      <span className="skeleton-block skeleton-block--sm" />
      <span className="skeleton-block skeleton-block--lg" />
      <span className="skeleton-block skeleton-block--sm" />
    </div>
  )
}

export function SkeletonList({ rows = 5 }) {
  return (
    <div className="skeleton-list">
      {Array.from({ length: rows }).map((_, i) => <SkeletonRow key={i} />)}
    </div>
  )
}

export function SkeletonCard() {
  return (
    <div className="skeleton-card">
      <span className="skeleton-block skeleton-block--title" />
      <span className="skeleton-block skeleton-block--text" />
      <span className="skeleton-block skeleton-block--text" style={{ width: "70%" }} />
    </div>
  )
}

export function SkeletonGrid({ rows = 6, cols = 4 }) {
  return (
    <div className="skeleton-grid">
      {Array.from({ length: rows }).map((_, r) => (
        <div className="skeleton-grid-row" key={r}>
          {Array.from({ length: cols }).map((_, c) => (
            <span className="skeleton-block" key={c} />
          ))}
        </div>
      ))}
    </div>
  )
}
