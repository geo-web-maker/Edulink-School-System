import { useEffect, useState } from "react"
import { onSyncStatusChange, pendingCount } from "../lib/sync"

// Guide S8: "Consistent across both [shells]: the sync status indicator
// (Up to date / Syncing / Offline - showing saved data)".
export default function SyncStatus() {
  const [status, setStatus] = useState(navigator.onLine ? "synced" : "offline")
  const [pending, setPending] = useState(0)

  useEffect(() => {
    const unsub = onSyncStatusChange(setStatus)
    pendingCount().then(setPending)
    const interval = setInterval(() => pendingCount().then(setPending), 4000)
    return () => { unsub(); clearInterval(interval) }
  }, [])

  const label = {
    synced: "Up to date",
    syncing: "Syncing...",
    pending: pending > 0 ? `${pending} pending` : "Pending",
    offline: "Offline - showing saved data",
    conflict: "Sync conflict - review needed",
  }[status] || "Up to date"

  const dotColor = {
    synced: "#22c55e",
    syncing: "#eab308",
    pending: "#eab308",
    offline: "#94a3b8",
    conflict: "#ef4444",
  }[status] || "#22c55e"

  return (
    <div className="sync-status" title={label}>
      <span className="sync-dot" style={{ backgroundColor: dotColor }} />
      <span className="sync-label">{label}</span>
    </div>
  )
}
