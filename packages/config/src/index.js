export const APP_ROLES = Object.freeze(["parent", "teacher", "admin", "superadmin"])

export const ROLE_CONFIG = Object.freeze({
  parent: { title: "EduLink Parent", tokenStorageKey: "edulink_parent_token", userStorageKey: "edulink_parent_user", home: "/home" },
  teacher: { title: "EduLink Teacher", tokenStorageKey: "edulink_teacher_token", userStorageKey: "edulink_teacher_user", home: "/marks" },
  admin: { title: "EduLink Admin", tokenStorageKey: "edulink_admin_token", userStorageKey: "edulink_admin_user", home: "/dashboard" },
  superadmin: { title: "EduLink Superadmin", tokenStorageKey: "edulink_superadmin_token", userStorageKey: "edulink_superadmin_user", home: "/schools" },
})

export function getRoleConfig(role) {
  const config = ROLE_CONFIG[role]
  if (!config) throw new Error(`Unknown EduLink app role: ${role}`)
  return config
}

export function deriveApiBaseUrl(hostname = globalThis.location?.hostname || "") {
  const host = String(hostname).trim().toLowerCase().replace(/\.$/, "")
  if (!host || host === "localhost" || host === "127.0.0.1") return ""
  // Hosting providers' own addresses are never school domains.
  if (host.endsWith(".vercel.app") || host.endsWith(".onrender.com")) return ""
  const labels = host.split(".")
  if (labels.length >= 3 && ["parent", "teacher", "admin", "superadmin"].includes(labels[0])) {
    return `https://api.${labels.slice(1).join(".")}`
  }
  return ""
}

export function getEnvironmentConfig(role, env = (typeof import.meta.env !== "undefined" ? import.meta.env : {})) {
  const roleConfig = getRoleConfig(role)
  return {
    ...roleConfig,
    // Production bundles are school-neutral. A web app derives the API host
    // from its own verified role domain; a native app replaces this value with
    // the immutable config stored by the Android shell before React mounts.
    // A school's own domain wins, so one deployment can serve those schools and
    // still use VITE_API_URL on its shared address.
    apiBaseUrl: (role === "superadmin" ? "" : deriveApiBaseUrl()) || env.VITE_API_URL || deriveApiBaseUrl(),
    schoolSlug: env.VITE_SCHOOL_SLUG || "",
    adminAppUrl: env.VITE_ADMIN_APP_URL || "/",
    nativeCode: Number(env.VITE_CLIENT_BUILD || 0),
    nativeApp: false,
  }
}

function hashOfflineIdentity(value) {
  let first = 2166136261
  let second = 0x9e3779b9
  for (let index = 0; index < value.length; index += 1) {
    const code = value.charCodeAt(index)
    first = Math.imul(first ^ code, 16777619)
    second = Math.imul(second ^ code, 2246822519)
  }
  return `${(first >>> 0).toString(36)}${(second >>> 0).toString(36)}`
}

export function getOfflineDatabaseName(role, user = {}) {
  getRoleConfig(role)
  const identity = [
    user.role || role,
    user.school_id ?? "global",
    user.id ?? user.phone ?? user.username ?? "anonymous",
  ].join("|")
  return `edulink-${role}-${hashOfflineIdentity(identity)}`
}
