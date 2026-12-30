const PATHS = {
  Schools: "M3 10l9-5 9 5-9 5zM7 12v5c3 2 7 2 10 0v-5",
  "Mobile builds": "M7 3h10v18H7zM11 18h2",
  Subscriptions: "M3 6h18v12H3zM3 10h18",
  "Grading console": "M4 7h16M4 17h16M9 4v6M15 14v6",
  More: "M5 12h.01M12 12h.01M19 12h.01",
}

export const hasIcon = (name) => Boolean(PATHS[name])

export default function Icon({ name, size = 20 }) {
  if (!PATHS[name]) return null
  return (
    <svg aria-hidden="true" width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
      <path d={PATHS[name]} />
    </svg>
  )
}
