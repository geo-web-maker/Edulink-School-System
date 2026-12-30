import { SyncStatus as SharedSyncStatus } from "@edulink/sync/SyncStatus"
import { ConnectionStatus } from "@edulink/sync/ConnectionStatus"
import { onSyncStatusChange, pendingCount } from "../lib/sync.js"
import { apiClient } from "../lib/api.js"

export default function SyncStatus() {
  return (
    <>
      <ConnectionStatus apiBaseUrl={apiClient.baseUrl} />
      <SharedSyncStatus onSyncStatusChange={onSyncStatusChange} pendingCount={pendingCount} />
    </>
  )
}
