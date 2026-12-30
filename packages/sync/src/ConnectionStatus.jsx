import { useEffect, useSyncExternalStore } from "react"
import { getConnectionState, installConnectionMonitor, subscribeConnection } from "./connection.js"

const labels = {
  online: "Connected",
  offline: "Offline · cached data available",
  unreachable: "Network connected · server unreachable",
}

export function ConnectionStatus({ apiBaseUrl = "" }) {
  const state = useSyncExternalStore(subscribeConnection, getConnectionState, getConnectionState)
  useEffect(() => installConnectionMonitor(apiBaseUrl), [apiBaseUrl])
  return <span className={`connection-status connection-status--${state}`} role="status" aria-live="polite">{labels[state]}</span>
}
