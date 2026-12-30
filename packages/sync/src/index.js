import Dexie from "dexie"
export { createSyncEngine } from "./engine.js"

export function createDatabase(databaseName) {
  const db = new Dexie(databaseName)
  db.version(1).stores({
    cachedStudents: "id, school_id, class_name",
    cachedSubmissions: "id, school_id, teacher_id, status",
    cachedNotes: "id, school_id, teacher_id",
    cachedResults: "student_id",
    pendingWrites: "++localId, endpoint, entityType, entityId, createdAt",
  })
  return db
}

export async function cachePut(db, table, rows) {
  if (!rows?.length) return
  await db.table(table).bulkPut(rows)
}

export async function cacheAll(db, table) {
  return db.table(table).toArray()
}
