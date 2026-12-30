import { getEnvironmentConfig } from "@edulink/config"
import { loadNativeRuntimeConfig } from "@edulink/config/native"

export let appConfig = getEnvironmentConfig("superadmin")

export async function initializeAppConfig() {
  const nativeConfig = await loadNativeRuntimeConfig()
  if (nativeConfig) {
    appConfig = Object.freeze({
      ...appConfig,
      ...nativeConfig,
      tokenStorageKey: appConfig.tokenStorageKey,
      userStorageKey: appConfig.userStorageKey,
      home: appConfig.home,
      title: nativeConfig.appName || appConfig.title,
    })
  }
  return appConfig
}
