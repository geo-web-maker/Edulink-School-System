const jsonHeaders = { Accept: "application/json" }

function getStorage() {
  try {
    return typeof window === "undefined" ? null : window.localStorage
  } catch {
    return null
  }
}

export class ApiError extends Error {
  constructor(status, body) {
    super(typeof body?.detail === "string" ? body.detail : "Request failed")
    this.name = "ApiError"
    this.status = status
    this.body = body
  }
}

export function createApiClient({ baseUrl, tokenStorageKey, userStorageKey, getClientBuild, isNativePlatform: detectNativePlatform }) {
  if (!tokenStorageKey || !userStorageKey) {
    throw new Error("createApiClient requires distinct tokenStorageKey and userStorageKey values")
  }

  const resolveBaseUrl = () => String(typeof baseUrl === "function" ? baseUrl() : baseUrl || "").replace(/\/$/, "")
  let nativePlatform = false
  let nativeSecureStorage = null
  let memoryToken = null
  let initialization
  let authenticatedApiSucceeded = false

  function getToken() {
    if (memoryToken) return memoryToken
    if (nativePlatform) return null
    return getStorage()?.getItem(tokenStorageKey) || null
  }

  function getStoredUser() {
    try {
      return JSON.parse(getStorage()?.getItem(userStorageKey) || "null")
    } catch {
      return null
    }
  }

  async function initialize() {
    if (initialization) return initialization
    initialization = (async () => {
      if (typeof detectNativePlatform === "function") {
        nativePlatform = Boolean(await detectNativePlatform())
      } else {
        const { Capacitor } = await import("@capacitor/core")
        nativePlatform = Capacitor.isNativePlatform()
      }
      const storage = getStorage()
      if (nativePlatform) {
        const loaded = await import("capacitor-secure-storage-plugin")
        const plugin = loaded.SecureStoragePlugin
        if (!plugin || typeof plugin.get !== "function" || typeof plugin.set !== "function") {
          throw new Error("Secure token storage is unavailable on this device.")
        }
        // A plain wrapper is intentional: Capacitor plugin proxies treat the
        // promise machinery's `.then` probe as a native method call.
        nativeSecureStorage = { api: plugin }
        try {
          const result = await nativeSecureStorage.api.get({ key: tokenStorageKey })
          memoryToken = typeof result?.value === "string" ? result.value : null
        } catch {
          memoryToken = null
        }
        // One-time migration from an older web/PWA install. Once copied, the
        // bearer token is removed from localStorage and remains native-only.
        const legacy = storage?.getItem(tokenStorageKey)
        if (!memoryToken && legacy) {
          await nativeSecureStorage.api.set({ key: tokenStorageKey, value: legacy })
          memoryToken = legacy
          storage?.removeItem(tokenStorageKey)
        }
      } else {
        memoryToken = storage?.getItem(tokenStorageKey) || null
      }
      return true
    })()
    try {
      return await initialization
    } catch (error) {
      initialization = null
      throw error
    }
  }

  async function getClientBuildNumber() {
    const value = typeof getClientBuild === "function" ? await getClientBuild() : getClientBuild
    const configuredBuild = typeof import.meta.env !== "undefined" ? import.meta.env.VITE_CLIENT_BUILD : 0
    const parsed = Number(value ?? configuredBuild ?? 0)
    return Number.isSafeInteger(parsed) && parsed > 0 ? parsed : 0
  }

  async function setSession(token, user) {
    await initialize()
    if (typeof token !== "string" || !token.trim()) throw new Error("A valid session token is required")
    const storage = getStorage()
    if (nativePlatform) {
      await nativeSecureStorage.api.set({ key: tokenStorageKey, value: token })
    } else {
      try {
        if (!storage) return false
        storage.setItem(tokenStorageKey, token)
      } catch {
        return false
      }
    }
    memoryToken = token
    try {
      storage?.setItem(userStorageKey, JSON.stringify(user))
    } catch {
      // User presentation data is a convenience cache; the secure token is
      // authoritative and the API remains usable if localStorage is blocked.
    }
    return true
  }

  async function clearSession() {
    await initialize()
    const storage = getStorage()
    if (nativePlatform && nativeSecureStorage) {
      try { await nativeSecureStorage.api.remove({ key: tokenStorageKey }) } catch { /* already absent */ }
    } else {
      try { storage?.removeItem(tokenStorageKey) } catch { /* unavailable */ }
    }
    memoryToken = null
    try { storage?.removeItem(userStorageKey) } catch { /* unavailable */ }
  }

  async function request(path, options = {}, expectBlob = false) {
    await initialize()
    const token = getToken()
    const clientBuild = await getClientBuildNumber()
    const headers = {
      ...jsonHeaders,
      ...(clientBuild > 0 ? { "X-Client-Build": String(clientBuild) } : {}),
      ...(options.body && !(typeof FormData !== "undefined" && options.body instanceof FormData) ? { "Content-Type": "application/json" } : {}),
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
      ...options.headers,
    }
    const response = await fetch(`${resolveBaseUrl()}${path}`, { ...options, headers })
    if (!response.ok) {
      const body = await response.json().catch(() => ({}))
      const error = new ApiError(response.status, body)
      if (response.status === 426 && typeof window !== "undefined") {
        window.dispatchEvent(new CustomEvent("edulink:update-required", { detail: body }))
      }
      throw error
    }
    if (token) {
      authenticatedApiSucceeded = true
      if (typeof window !== "undefined") window.dispatchEvent(new Event("edulink:authenticated-api-success"))
    }
    if (expectBlob) {
      const disposition = response.headers.get("Content-Disposition") || ""
      const match = disposition.match(/filename="?([^";]+)"?/)
      return { blob: await response.blob(), filename: match ? match[1] : "download.pdf" }
    }
    return response.json().catch(() => ({}))
  }

  const client = {
    tokenStorageKey,
    userStorageKey,
    initialize,
    getToken,
    getStoredUser,
    setSession,
    clearSession,
    hasAuthenticatedApiSuccess: () => authenticatedApiSucceeded,
    api: (path, options = {}) => request(path, options),
    apiBlob: (path) => request(path, {}, true),
  }
  Object.defineProperty(client, "baseUrl", { enumerable: true, get: resolveBaseUrl })
  return Object.freeze(client)
}
