import { useEffect, useRef } from "react"
import { useLocation, useNavigate } from "react-router-dom"
import { App as CapacitorApp } from "@capacitor/app"
import { Capacitor, registerPlugin } from "@capacitor/core"
import { apiClient } from "../lib/api.js"
import { appConfig } from "../lib/config.js"

const WebBundle = registerPlugin("WebBundle")
const CHECK_INTERVAL_MS = 30 * 60 * 1000
const APPLY_AFTER_BACKGROUND_MS = 5 * 60 * 1000
const FIRST_CHECK_DELAY_MS = 10 * 1000
const EMBEDDED_BUNDLE_VERSION = typeof __BUNDLE_VERSION__ === "string" ? __BUNDLE_VERSION__ : "0.0.0"

async function checkForWebBundle(force = false, lastCheckRef) {
  if (!Capacitor.isNativePlatform() || !navigator.onLine) return
  const now = Date.now()
  if (!force && now - lastCheckRef.current < CHECK_INTERVAL_MS) return
  lastCheckRef.current = now
  try {
    const state = await WebBundle.current()
    if (state.staged) return
    const current = state.running || EMBEDDED_BUNDLE_VERSION
    const url = `${String(appConfig.apiBaseUrl).replace(/\/$/, "")}/api/app-bundles/parent/latest?native_code=${state.nativeCode}&current=${encodeURIComponent(current)}`
    const response = await fetch(url, { cache: "no-store" })
    if (!response.ok) return
    const latest = await response.json()
    if (!latest.update || !latest.url || !latest.sha256 || latest.version === state.bad || latest.version === current) return
    await WebBundle.download({ url: latest.url, sha256: latest.sha256, version: latest.version })
    await WebBundle.stage({ version: latest.version })
  } catch {
    // An unavailable update service never interrupts the currently installed app.
  }
}

export default function NativeUpdateLifecycle({ apiClient: client = apiClient }) {
  const location = useLocation()
  const navigate = useNavigate()
  const locationRef = useRef(location.pathname)
  const lastCheckRef = useRef(0)
  const backgroundAtRef = useRef(0)
  const applyingRef = useRef(false)

  useEffect(() => { locationRef.current = location.pathname }, [location.pathname])

  useEffect(() => {
    if (!Capacitor.isNativePlatform()) return undefined
    let disposed = false
    let intervalId
    let firstCheckId
    let appStateHandle
    let backButtonHandle

    const applyIfBackgrounded = async () => {
      if (applyingRef.current || !backgroundAtRef.current) return
      const away = Date.now() - backgroundAtRef.current
      if (away < APPLY_AFTER_BACKGROUND_MS) return
      applyingRef.current = true
      try {
        const state = await WebBundle.current()
        if (state.staged) await WebBundle.applyStaged()
      } catch {
        applyingRef.current = false
      }
    }

    const onVisibilityChange = () => {
      if (document.visibilityState === "hidden") {
        backgroundAtRef.current = Date.now()
        return
      }
      void (async () => {
        await applyIfBackgrounded()
        await checkForWebBundle(true, lastCheckRef)
      })()
    }

    const onAuthenticatedApiSuccess = () => { void confirmWhenHealthy() }
    const confirmWhenHealthy = async () => {
      const root = document.getElementById("root")
      if (disposed || !root?.firstElementChild || !root.textContent?.trim()) return
      // A signed-in installation must complete a protected API call before an
      // OTA bundle is marked good. Logged-out login screens may confirm after
      // their first route has actually rendered.
      if (client.getToken() && !client.hasAuthenticatedApiSuccess()) return
      try { await WebBundle.confirm() } catch { /* next native launch will roll back */ }
    }

    const onNetworkResume = () => { void checkForWebBundle(true, lastCheckRef) }
    window.addEventListener("visibilitychange", onVisibilityChange)
    window.addEventListener("edulink:authenticated-api-success", onAuthenticatedApiSuccess)
    window.addEventListener("online", onNetworkResume)

    firstCheckId = window.setTimeout(() => { void checkForWebBundle(false, lastCheckRef) }, FIRST_CHECK_DELAY_MS)
    intervalId = window.setInterval(() => {
      if (document.visibilityState === "visible") void checkForWebBundle(false, lastCheckRef)
    }, CHECK_INTERVAL_MS)

    CapacitorApp.addListener("appStateChange", ({ isActive }) => {
      if (!isActive) {
        backgroundAtRef.current = Date.now()
        return
      }
      void (async () => {
        await applyIfBackgrounded()
        await checkForWebBundle(true, lastCheckRef)
      })()
    }).then((handle) => { appStateHandle = handle })

    CapacitorApp.addListener("backButton", ({ canGoBack }) => {
      if (canGoBack && locationRef.current !== "/home") navigate(-1)
      else void CapacitorApp.exitApp()
    }).then((handle) => { backButtonHandle = handle })

    return () => {
      disposed = true
      window.clearTimeout(firstCheckId)
      window.clearInterval(intervalId)
      window.removeEventListener("visibilitychange", onVisibilityChange)
      window.removeEventListener("edulink:authenticated-api-success", onAuthenticatedApiSuccess)
      window.removeEventListener("online", onNetworkResume)
      void appStateHandle?.remove()
      void backButtonHandle?.remove()
    }
  }, [client, navigate])

  useEffect(() => {
    if (!Capacitor.isNativePlatform()) return
    const frame = window.requestAnimationFrame(() => {
      // A rendered route is the first health signal; authenticated sessions
      // additionally wait for the API-success event above.
      const root = document.getElementById("root")
      if (root?.firstElementChild && root.textContent?.trim() && (!client.getToken() || client.hasAuthenticatedApiSuccess())) {
        void WebBundle.confirm().catch(() => undefined)
      }
    })
    return () => window.cancelAnimationFrame(frame)
  }, [client, location.pathname])

  return null
}
