/** Status shown for a school's subscription. Mirrors the server's 14-day warning window. */
export function subscriptionSummary(school, now = new Date()) {
  if (school.status === "suspended") return { key: "suspended", label: "Suspended", tone: "danger" }
  if (!school.access_end) return { key: "open", label: "No expiry set", tone: "default" }
  const today = new Date(now)
  today.setHours(0, 0, 0, 0)
  const end = new Date(`${String(school.access_end).slice(0, 10)}T00:00:00`)
  if (Number.isNaN(end.getTime())) return { key: "invalid", label: "Invalid expiry date", tone: "danger" }
  const days = Math.round((end.getTime() - today.getTime()) / 86400000)
  if (days < 0) return { key: "expired", label: "Expired", tone: "danger" }
  if (days <= 14) return { key: "expiring", label: `Expires in ${days} day${days === 1 ? "" : "s"}`, tone: "submitted" }
  return { key: "active", label: "Active", tone: "approved" }
}

export const cycles = (school) =>
  [school.offers_o_level && "O-level", school.offers_a_level && "A-level"].filter(Boolean).join(", ")

/**
 * Build the one-use admin handoff URL. VITE_ADMIN_APP_URL may contain {slug}
 * for per-school domains, e.g. https://admin.{slug}.edulink.example.
 * The code goes in the fragment so it never reaches web server logs.
 */
export function handoffUrl(template, school, code, origin, back = "") {
  const base = String(template || "/").replaceAll("{slug}", encodeURIComponent(school?.slug || ""))
  const url = new URL(base, origin)
  url.pathname = `${url.pathname.replace(/\/$/, "")}/handoff`
  url.hash = `code=${encodeURIComponent(code)}${back ? `&back=${encodeURIComponent(back)}` : ""}`
  return url.toString()
}
