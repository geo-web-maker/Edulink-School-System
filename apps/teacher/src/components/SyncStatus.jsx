import { useEffect, useRef } from "react"
import { SyncStatus as SharedSyncStatus } from "@edulink/sync/SyncStatus"
import { ConnectionStatus } from "@edulink/sync/ConnectionStatus"
import { onSyncStatusChange, pendingCount } from "../lib/sync.js"
import { api, apiClient, getToken } from "../lib/api.js"

/** Tell the server how many writes are still waiting on this device. */
function useReportPending() {
  const reported = useRef(null)
  useEffect(() => {
    const report = async () => {
      if (!navigator.onLine || !getToken()) return
      try {
        const pending = await pendingCount()
        if (pending === reported.current) return
        await api("/api/teacher/sync-status", { method: "POST", body: JSON.stringify({ pending }) })
        reported.current = pending
      } catch { /* offline or signed out: the next change tries again */ }
    }
    void report()
    window.addEventListener("online", report)
    const unsubscribe = onSyncStatusChange(() => void report())
    return () => {
      window.removeEventListener("online", report)
      unsubscribe()
    }
  }, [])
}

export default function SyncStatus() {
  useReportPending()
  return (
    <>
      <ConnectionStatus apiBaseUrl={apiClient.baseUrl} />
      <SharedSyncStatus onSyncStatusChange={onSyncStatusChange} pendingCount={pendingCount} />
    </>
  )
}
