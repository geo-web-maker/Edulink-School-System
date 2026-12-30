import { createApiClient } from "@edulink/api-client"
import { appConfig } from "./config.js"

export const apiClient = createApiClient({
  baseUrl: () => appConfig.apiBaseUrl,
  tokenStorageKey: appConfig.tokenStorageKey,
  userStorageKey: appConfig.userStorageKey,
  getClientBuild: () => appConfig.nativeCode,
})
export const api = apiClient.api
export const apiBlob = apiClient.apiBlob
export const API = appConfig.apiBaseUrl
export const { getToken, setSession, clearSession, getStoredUser } = apiClient
