import { createSyncEngine } from "@edulink/sync"
import { apiClient } from "./api.js"
import { getDb } from "./db.js"

const syncEngine = createSyncEngine(apiClient, getDb)
if (typeof window !== "undefined") syncEngine.start()
export const { onSyncStatusChange, queueWrite, pendingCount, drainQueue } = syncEngine
