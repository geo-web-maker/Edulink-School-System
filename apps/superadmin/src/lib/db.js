import { createDatabase, cacheAll as readCacheAll, cachePut as writeCachePut } from "@edulink/sync"
import { getOfflineDatabaseName } from "@edulink/config"
import { apiClient } from "./api.js"

const databases = new Map()

export function getDb() {
  const databaseName = getOfflineDatabaseName("superadmin", apiClient.getStoredUser() || {})
  if (!databases.has(databaseName)) databases.set(databaseName, createDatabase(databaseName))
  return databases.get(databaseName)
}

export const cacheAll = (table) => readCacheAll(getDb(), table)
export const cachePut = (table, rows) => writeCachePut(getDb(), table, rows)
