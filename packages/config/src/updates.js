// One place that notices new versions of the web app and the Android app.
// Open and in use: say so and wait. Idle, in the background or just opened: update quietly.
import { Capacitor, registerPlugin } from "@capacitor/core"
import { loadNativeRuntimeConfig } from "./native.js"

const WEB_CHECK_MS = 5 * 60 * 1000
const NATIVE_CHECK_MS = 15 * 60 * 1000
const HIDDEN_IDLE_MS = 60 * 1000
const INPUT_IDLE_MS = 5 * 60 * 1000
const JUST_OPENED_MS = 8 * 1000

let state = Object.freeze({
  native: false, webReady: false, screens: null, apk: null, installed: null,
  phase: "idle", progress: 0, error: "", checkedAt: null,
})
const listeners = new Set()
const set = (patch) => { state = Object.freeze({ ...state, ...patch }); listeners.forEach((listener) => listener()) }
export const getUpdateState = () => state
export const subscribeUpdates = (listener) => { listeners.add(listener); return () => listeners.delete(listener) }

// -- Is anyone using the app right now? ---------------------------------------

let hiddenSince = 0
let lastInput = 0
let unsavedPath = null

function watchActivity() {
  const touched = () => { lastInput = Date.now() }
  for (const name of ["pointerdown", "keydown", "touchstart", "wheel"]) window.addEventListener(name, touched, { passive: true })
  // Typed-in text that has not been submitted must survive: never reload over it.
  document.addEventListener("input", (event) => {
    if (event.target?.type !== "search") unsavedPath = window.location.pathname
  }, true)
  document.addEventListener("submit", () => { unsavedPath = null }, true)
  if (document.visibilityState === "hidden") hiddenSince = Date.now()
}

export function isIdle(now = Date.now()) {
  if (unsavedPath === window.location.pathname) return false
  if (hiddenSince) return now - hiddenSince >= HIDDEN_IDLE_MS
  if (!lastInput) return performance.now() < JUST_OPENED_MS
  return now - lastInput >= INPUT_IDLE_MS
}

// -- Web ------------------------------------------------------------------------

let registration = null
let requested = false

export function applyWebUpdate() {
  requested = true
  set({ phase: "installing" })
  // No waiting worker means another tab already switched; this one only needs to reload.
  if (registration?.waiting) registration.waiting.postMessage({ type: "SKIP_WAITING" })
  else window.location.reload()
}

function webReady() {
  set({ webReady: true })
  if (isIdle()) applyWebUpdate()
}

async function startWeb() {
  if (!import.meta.env.PROD || !("serviceWorker" in navigator)) return
  let controlled = Boolean(navigator.serviceWorker.controller)
  navigator.serviceWorker.addEventListener("controllerchange", () => {
    if (!controlled) { controlled = true; return } // first install, nothing to replace
    if (requested || isIdle()) window.location.reload()
    else set({ webReady: true })
  })
  registration = await navigator.serviceWorker.register("/sw.js", { updateViaCache: "none" })
  const watch = (worker) => worker?.addEventListener("statechange", () => {
    if (worker.state === "installed" && navigator.serviceWorker.controller) webReady()
  })
  registration.addEventListener("updatefound", () => watch(registration.installing))
  watch(registration.installing)
  if (registration.waiting && navigator.serviceWorker.controller) webReady()
}

/** Drop the cached copy and load fresh, at most once a minute so it cannot loop. */
export async function reloadFresh() {
  if (!navigator.onLine) return
  try {
    const last = Number(sessionStorage.getItem("edulink:fresh-reload") || 0)
    if (Date.now() - last < 60 * 1000) return
    sessionStorage.setItem("edulink:fresh-reload", String(Date.now()))
    const workers = (await navigator.serviceWorker?.getRegistrations?.()) || []
    await Promise.all(workers.map((worker) => worker.unregister()))
    if (typeof caches !== "undefined") await Promise.all((await caches.keys()).map((key) => caches.delete(key)))
  } catch {
    return
  }
  window.location.reload()
}

/** A page left over from an older deploy asks for files that no longer exist. */
function recoverMissingFiles() {
  window.addEventListener("vite:preloadError", () => void reloadFresh())
  window.addEventListener("error", (event) => {
    const element = event.target
    if (element?.tagName === "LINK" && element.rel === "stylesheet" && element.href.includes("/assets/")) void reloadFresh()
  }, true)
  // The stylesheet may have failed before this script ran.
  window.addEventListener("load", () => {
    for (const link of document.querySelectorAll('link[rel="stylesheet"][href*="/assets/"]')) {
      if (!link.sheet) void reloadFresh()
    }
  })
}

// -- Android app ------------------------------------------------------------------

const WebBundle = registerPlugin("WebBundle")
const NativeUpdater = registerPlugin("NativeUpdater")
const embeddedVersion = typeof __BUNDLE_VERSION__ === "string" ? __BUNDLE_VERSION__ : "0.0.0"
let options = null

async function getJson(path) {
  const base = String(options.apiBaseUrl()).replace(/\/$/, "")
  const response = await fetch(`${base}/api/app-bundles/${options.app}${path}`, { cache: "no-store" })
  if (!response.ok) throw new Error(`The update service answered ${response.status}.`)
  return response.json()
}

async function checkScreens(current) {
  if (current.staged) return current.staged
  const running = current.running || embeddedVersion
  const latest = await getJson(`/latest?native_code=${current.nativeCode}&current=${encodeURIComponent(running)}`)
  if (!latest.update || !latest.url || !latest.sha256 || latest.version === current.bad || latest.version === running) return null
  await WebBundle.download({ url: latest.url, sha256: latest.sha256, version: latest.version })
  await WebBundle.stage({ version: latest.version })
  return latest.version
}

export async function applyScreens() {
  set({ phase: "installing", error: "" })
  try { await WebBundle.applyStaged() } // reloads into the new screens
  catch { set({ phase: "idle", error: "Could not restart. Close the app and open it again." }) }
}

export async function installApk() {
  if (!state.apk) return
  set({ phase: "downloading", progress: 0, error: "" })
  try {
    const { url, sha256, version } = state.apk
    await NativeUpdater.downloadAndInstall({ url, sha256, fileName: `edulink-${options.app}-${version}.apk` }, (event) => {
      if (event?.type === "progress") set({ progress: event.total > 0 ? Math.round((event.loaded / event.total) * 100) : 0 })
      else if (event?.type === "done") set({ phase: "idle" }) // Android's installer is open
    })
  } catch (error) {
    set({ phase: "idle", error: error?.message || "The update could not be installed." })
  }
}

async function checkNative() {
  const config = await loadNativeRuntimeConfig()
  const current = await WebBundle.current()
  set({ installed: { nativeCode: current.nativeCode, screens: current.running || embeddedVersion } })
  const [apk, screens] = await Promise.allSettled([
    getJson(`/apk?school_id=${config.schoolId}&native_code=${current.nativeCode}`),
    checkScreens(current),
  ])
  if (apk.status === "fulfilled") set({ apk: apk.value.update ? apk.value : null })
  if (screens.status === "fulfilled") set({ screens: screens.value })
  if (apk.status === "rejected" && screens.status === "rejected") throw apk.reason
  if (screens.status === "fulfilled" && screens.value && isIdle()) await applyScreens()
}

/** Tell the native side these screens work, so it does not roll them back. */
function confirmScreens() {
  const client = options.client
  const root = document.getElementById("root")
  if (!root?.firstElementChild || !root.textContent?.trim()) return
  if (client?.getToken() && !client.hasAuthenticatedApiSuccess()) return
  WebBundle.confirm().catch(() => undefined)
}

// -- Both ---------------------------------------------------------------------------

let lastCheck = 0

export async function checkForUpdates({ manual = false } = {}) {
  if (!options || !navigator.onLine) {
    if (manual) set({ error: "You are offline." })
    return
  }
  if (!manual && Date.now() - lastCheck < (state.native ? NATIVE_CHECK_MS : WEB_CHECK_MS) - 1000) return
  lastCheck = Date.now()
  set({ phase: "checking", error: "" })
  try {
    if (state.native) await checkNative()
    else {
      await registration?.update()
      if (registration?.waiting) webReady()
    }
    set({ checkedAt: new Date() })
  } catch (error) {
    if (manual) set({ error: error?.message || "Could not check for updates." })
  } finally {
    if (state.phase === "checking") set({ phase: "idle" })
  }
}

function applyWhenIdle() {
  if (state.phase !== "idle" || !isIdle()) return
  if (state.webReady) applyWebUpdate()
  else if (state.native && state.screens) void applyScreens()
}

export function startUpdates({ app, apiBaseUrl, client }) {
  if (options || typeof window === "undefined") return
  options = { app, apiBaseUrl, client }
  const native = Capacitor.isNativePlatform()
  set({ native })
  watchActivity()
  document.addEventListener("visibilitychange", () => {
    if (document.visibilityState === "hidden") { hiddenSince = Date.now(); return }
    const away = hiddenSince ? Date.now() - hiddenSince : 0
    hiddenSince = 0
    // Coming back after a while counts as opening it afresh.
    if (away >= INPUT_IDLE_MS && unsavedPath !== window.location.pathname) {
      if (state.webReady) return applyWebUpdate()
      if (native && state.screens) return void applyScreens()
    }
    lastCheck = 0
    void checkForUpdates()
  })
  window.addEventListener("online", () => { lastCheck = 0; void checkForUpdates() })
  window.setInterval(() => { applyWhenIdle(); if (document.visibilityState === "visible") void checkForUpdates() }, 30 * 1000)

  if (native) {
    window.addEventListener("edulink:authenticated-api-success", confirmScreens)
    window.setTimeout(confirmScreens, 5000)
    window.setTimeout(() => void checkForUpdates(), 3000)
  } else {
    recoverMissingFiles()
    // The server refused this copy as too old: fetch the current one.
    window.addEventListener("edulink:update-required", () => void reloadFresh())
    void startWeb().catch(() => undefined) // the app still works without a service worker
  }
}
