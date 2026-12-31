import { useEffect, useState } from "react"

export function SyncStatus({ onSyncStatusChange, pendingCount }) {
  const [status, setStatus] = useState("synced")
  const [pending, setPending] = useState(0)

  useEffect(() => {
    let active = true
    const refresh = async () => {
      const count = await pendingCount()
      if (active) setPending(count)
    }
    void refresh()
    const unsubscribe = onSyncStatusChange((next) => {
      setStatus(next)
      void refresh()
    })
    return () => {
      active = false
      unsubscribe()
    }
  }, [onSyncStatusChange, pendingCount])

  useEffect(() => {
    // The app shell shows this as the ring on the account button.
    window.dispatchEvent(new CustomEvent("edulink:sync-status", { detail: status }))
  }, [status])

  const labels = { synced: "Synced", pending: `${pending} pending`, syncing: "Syncing...", offline: "Offline", conflict: "Needs review" }
  const dotColor = status === "synced" ? "var(--accent-2)" : status === "conflict" ? "var(--danger)" : "#eab308"
  return (
    <div className="sync-status" aria-live="polite">
      <span className="sync-dot" style={{ background: dotColor }} />
      {labels[status] || status}
    </div>
  )
}
