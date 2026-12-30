let state = typeof navigator !== "undefined" && !navigator.onLine ? "offline" : "online"
let activeBaseUrl = ""
let timer = null
let started = false
const listeners = new Set()

function publish(next) {
  if (state === next) return
  state = next
  for (const listener of listeners) listener()
}

export function getConnectionState() { return state }
export function subscribeConnection(listener) {
  listeners.add(listener)
  return () => listeners.delete(listener)
}

async function probe() {
  if (typeof navigator !== "undefined" && !navigator.onLine) {
    publish("offline")
    return state
  }
  const controller = new AbortController()
  const timeout = setTimeout(() => controller.abort(), 9000)
  try {
    const response = await fetch(`${String(activeBaseUrl || "").replace(/\/$/, "")}/api/health`, {
      cache: "no-store", signal: controller.signal,
    })
    publish(response.ok ? "online" : "unreachable")
  } catch {
    publish(typeof navigator !== "undefined" && !navigator.onLine ? "offline" : "unreachable")
  } finally {
    clearTimeout(timeout)
  }
  return state
}

export function installConnectionMonitor(apiBaseUrl = "") {
  activeBaseUrl = apiBaseUrl
  if (!started && typeof window !== "undefined") {
    started = true
    window.addEventListener("offline", () => publish("offline"))
    window.addEventListener("online", () => { void probe() })
    timer = window.setInterval(() => { void probe() }, 30_000)
    void probe()
  }
  return () => {
    // Deliberately one app-wide observer: multiple shell components share it.
    if (listeners.size === 0 && timer && typeof window !== "undefined") {
      window.clearInterval(timer)
      timer = null
      started = false
    }
  }
}
