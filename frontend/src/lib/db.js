import Dexie from "dexie"

// Guide S3/S2: Dexie (IndexedDB) backs the offline layer. Two kinds of
// tables here:
//   - cached reads (students, submissions, notes, results...) written
//     by lib/api.js's cache-through helpers so screens can render from
//     IndexedDB the instant they mount, before the network responds.
//   - pendingWrites: the local write queue lib/sync.js drains on
//     reconnect. Every offline mutation becomes one row here instead of
//     being fired-and-forgotten against a flaky connection.
export const db = new Dexie("edulink")

db.version(1).stores({
  cachedStudents: "id, school_id, class_name",
  cachedSubmissions: "id, school_id, teacher_id, status",
  cachedNotes: "id, school_id, teacher_id",
  cachedResults: "student_id",
  // Queue entries: auto-incrementing local id, plus indexes used to
  // show "N pending" badges scoped to what the current screen cares about.
  pendingWrites: "++localId, endpoint, entityType, entityId, createdAt",
})

export async function cachePut(table, rows) {
  if (!rows?.length) return
  await db.table(table).bulkPut(rows)
}

export async function cacheAll(table) {
  return db.table(table).toArray()
}
