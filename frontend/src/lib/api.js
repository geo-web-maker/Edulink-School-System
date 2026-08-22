// Guide S3: "port from teacher_portal's existing pattern" -- same shape
// as the old teacher_portal's `api()` helper, generalized to one token
// key shared across all roles instead of three separate localStorage
// schemes (teacher_token / parent_token / admin session).

const API = import.meta.env.VITE_API_URL || "http://localhost:8000"

export function getToken() {
  return localStorage.getItem("edulink_token")
}

export function setSession(token, user) {
  localStorage.setItem("edulink_token", token)
  localStorage.setItem("edulink_user", JSON.stringify(user))
}

export function clearSession() {
  localStorage.removeItem("edulink_token")
  localStorage.removeItem("edulink_user")
}

export function getStoredUser() {
  try {
    return JSON.parse(localStorage.getItem("edulink_user"))
  } catch {
    return null
  }
}

class ApiError extends Error {
  constructor(status, body) {
    super(typeof body?.detail === "string" ? body.detail : "Request failed")
    this.status = status
    this.body = body
  }
}

export async function api(path, opts = {}) {
  const token = getToken()
  const res = await fetch(`${API}${path}`, {
    ...opts,
    headers: {
      ...(opts.body && !(opts.body instanceof FormData) ? { "Content-Type": "application/json" } : {}),
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
      ...opts.headers,
    },
  })
  const body = await res.json().catch(() => ({}))
  if (!res.ok) throw new ApiError(res.status, body)
  return body
}

export { ApiError, API }

export async function apiBlob(path) {
  const token = getToken()
  const res = await fetch(`${API}${path}`, { headers: token ? { Authorization: `Bearer ${token}` } : {} })
  if (!res.ok) {
    const body = await res.json().catch(() => ({}))
    throw new ApiError(res.status, body)
  }
  const disposition = res.headers.get("Content-Disposition") || ""
  const match = disposition.match(/filename="?([^"]+)"?/)
  return { blob: await res.blob(), filename: match ? match[1] : "download.pdf" }
}
