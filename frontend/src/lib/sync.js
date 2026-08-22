import { api, ApiError } from "./api"
import { db } from "./db"

// Guide S3/S4/S6: the offline write queue. A mutation made while
// offline (or that we just choose to queue rather than block the UI
// on) becomes a row in db.pendingWrites; this module is the only thing
// that ever POSTs those rows to the server, and it's the only thing
// that has to understand the server's optimistic-locking conflicts
// (StudentMark/SubjectSubmission `version` column -- see
// backend/routers/teacher.py:submit_marks).

let listeners = []
export function onSyncStatusChange(fn) {
  listeners.push(fn)
  return () => { listeners = listeners.filter((l) => l !== fn) }
}
function emit(status) {
  listeners.forEach((l) => l(status))
}

export async function queueWrite({ endpoint, method = "POST", body, entityType, entityId }) {
  await db.pendingWrites.add({
    endpoint, method, body, entityType, entityId, createdAt: new Date().toISOString(),
  })
  emit("pending")
  if (navigator.onLine) drainQueue()
}

export async function pendingCount(entityType) {
  if (!entityType) return db.pendingWrites.count()
  return db.pendingWrites.where("entityType").equals(entityType).count()
}

let draining = false

export async function drainQueue() {
  if (draining) return
  draining = true
  emit("syncing")
  try {
    const rows = await db.pendingWrites.orderBy("createdAt").toArray()
    for (const row of rows) {
      try {
        await api(row.endpoint, { method: row.method, body: JSON.stringify(row.body) })
        await db.pendingWrites.delete(row.localId)
      } catch (err) {
        if (err instanceof ApiError && err.status === 409) {
          // Conflict: someone else's edit landed first (guide S4's
          // version-based optimistic locking). We deliberately do NOT
          // auto-resolve -- silently overwriting a colleague's marks is
          // the exact failure mode S6 warns about for name-matching,
          // and it applies just as much here. Leave the row queued and
          // surface it; the grid shows a conflict badge and lets the
          // teacher re-open the row against current server state.
          emit("conflict")
          continue
        }
        // Any other error (still offline, 5xx, etc.) -- stop draining,
        // try again on the next reconnect/interval tick.
        break
      }
    }
  } finally {
    draining = false
    const remaining = await db.pendingWrites.count()
    emit(remaining > 0 ? "pending" : "synced")
  }
}

if (typeof window !== "undefined") {
  window.addEventListener("online", drainQueue)
  window.addEventListener("offline", () => emit("offline"))
}
