import { Capacitor, registerPlugin } from "@capacitor/core"

let nativeConfigPromise

export async function loadNativeRuntimeConfig() {
  if (!Capacitor.isNativePlatform()) return null
  if (!nativeConfigPromise) {
    nativeConfigPromise = (async () => {
      const NativeConfig = registerPlugin("EduLinkConfig")
      const result = await NativeConfig.getConfig()
      if (!result || typeof result.apiBaseUrl !== "string" || !result.apiBaseUrl.startsWith("https://")) {
        throw new Error("This EduLink installation has an invalid native school configuration.")
      }
      return Object.freeze({ ...result, nativeApp: true })
    })()
  }
  return nativeConfigPromise
}

export async function registerEduLinkServiceWorker() {
  if (Capacitor.isNativePlatform() || typeof navigator === "undefined" || !("serviceWorker" in navigator)) return
  try {
    const { registerSW } = await import("virtual:pwa-register")
    registerSW({ immediate: true })
  } catch {
    // A web app remains usable without offline shell registration.
  }
}
