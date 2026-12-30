import React from "react"
import ReactDOM from "react-dom/client"
import App from "./App.jsx"
import "@edulink/ui/styles"
import { registerEduLinkServiceWorker } from "@edulink/config/native"
import { initializeAppConfig } from "./lib/config.js"
import { apiClient } from "./lib/api.js"

async function start() {
  await initializeAppConfig()
  await apiClient.initialize()
  await registerEduLinkServiceWorker()
  ReactDOM.createRoot(document.getElementById("root")).render(
    <React.StrictMode><App /></React.StrictMode>,
  )
}

start().catch((error) => {
  const root = document.getElementById("root")
  if (root) root.textContent = error instanceof Error ? error.message : "EduLink could not start securely."
})
