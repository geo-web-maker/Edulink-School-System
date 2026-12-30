import { ApiError } from "../../api-client/src/index.js"

/**
 * Sync queued writes only with the session that owned the queue when draining
 * began. If the user signs out or switches accounts mid-drain, the remaining
 * rows stay in the original account's database for that account's next sign-in.
 */
export function createSyncEngine(apiClient, databaseOrGetter) {
  const listeners = []
  const drainingDatabases = new WeakSet()
  let stopped = false

  const resolveDatabase = () => (
    typeof databaseOrGetter === "function" ? databaseOrGetter() : databaseOrGetter
  )
  const emit = (status) => listeners.forEach((listener) => listener(status))

  function onSyncStatusChange(listener) {
    listeners.push(listener)
    return () => {
      const index = listeners.indexOf(listener)
      if (index >= 0) listeners.splice(index, 1)
    }
  }

  async function queueWrite({ endpoint, method = "POST", body, entityType, entityId }) {
    if (!apiClient.getToken()) throw new Error("Sign in before queueing offline changes")
    const db = resolveDatabase()
    await db.pendingWrites.add({
      endpoint,
      method,
      body,
      entityType,
      entityId,
      createdAt: new Date().toISOString(),
    })
    emit("pending")
    if (typeof navigator !== "undefined" && navigator.onLine) void drainQueue()
  }

  async function pendingCount(entityType) {
    const db = resolveDatabase()
    if (!entityType) return db.pendingWrites.count()
    return db.pendingWrites.where("entityType").equals(entityType).count()
  }

  async function drainQueue() {
    const sessionToken = apiClient.getToken()
    if (stopped || !sessionToken) return

    const db = resolveDatabase()
    // The token and current account database must still describe the same
    // session after the database resolver has read the stored user identity.
    if (apiClient.getToken() !== sessionToken) return
    if (drainingDatabases.has(db)) return
    if (typeof navigator !== "undefined" && !navigator.onLine) {
      emit("offline")
      return
    }

    drainingDatabases.add(db)
    emit("syncing")
    try {
      const rows = await db.pendingWrites.orderBy("createdAt").toArray()
      for (const row of rows) {
        // Stop immediately on an account switch. Pending rows remain in the
        // original database and cannot be submitted using the new account.
        if (apiClient.getToken() !== sessionToken) break
        try {
          await apiClient.api(row.endpoint, {
            method: row.method,
            body: JSON.stringify(row.body),
            // ApiClient merges caller headers last. Pin this request to the
            // captured session even if localStorage changes before fetch().
            headers: { Authorization: `Bearer ${sessionToken}` },
          })
          await db.pendingWrites.delete(row.localId)
        } catch (error) {
          if (error instanceof ApiError && error.status === 409) {
            emit("conflict")
            continue
          }
          break
        }
      }
    } finally {
      drainingDatabases.delete(db)
      const remaining = await db.pendingWrites.count()
      emit(remaining > 0 ? "pending" : "synced")
    }
  }

  function start() {
    if (typeof window === "undefined") return () => {}
    const onOnline = () => void drainQueue()
    const onOffline = () => emit("offline")
    window.addEventListener("online", onOnline)
    window.addEventListener("offline", onOffline)
    return () => {
      stopped = true
      window.removeEventListener("online", onOnline)
      window.removeEventListener("offline", onOffline)
    }
  }

  return { onSyncStatusChange, queueWrite, pendingCount, drainQueue, start }
}
