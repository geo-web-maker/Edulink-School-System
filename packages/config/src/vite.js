import react from "@vitejs/plugin-react"
import { VitePWA } from "vite-plugin-pwa"
import { defineConfig } from "vite"

export function createEduLinkViteConfig(role) {
  const titles = {
    parent: "EduLink Parent",
    teacher: "EduLink Teacher",
    admin: "EduLink Admin",
    superadmin: "EduLink Superadmin",
  }
  if (!titles[role]) throw new Error(`Unknown EduLink role: ${role}`)
  const ports = { parent: 5173, teacher: 5174, admin: 5175, superadmin: 5176 }
  const nativeBuild = process.env.VITE_NATIVE_APP === "true"
  const plugins = [react()]
  if (!nativeBuild) {
    plugins.push(VitePWA({
      registerType: "prompt",
      injectRegister: null,
      manifest: {
        name: titles[role],
        short_name: titles[role].replace("EduLink ", ""),
        description: "EduLink school services",
        theme_color: "#1d4ed8",
        background_color: "#ffffff",
        display: "standalone",
        start_url: "/",
        icons: [
          { src: "/icons/edulink-192.png", sizes: "192x192", type: "image/png", purpose: "any" },
          { src: "/icons/edulink-512.png", sizes: "512x512", type: "image/png", purpose: "any" },
          { src: "/icons/edulink-512.png", sizes: "512x512", type: "image/png", purpose: "maskable" },
          { src: "/icons/edulink.svg", sizes: "any", type: "image/svg+xml", purpose: "any" },
        ],
      },
      // Lets a new version take over open tabs once it is told to.
      workbox: { clientsClaim: true, cleanupOutdatedCaches: true },
      // Authenticated API responses are never cached by a service worker.
    }))
  }
  return defineConfig({
    define: {
      __BUNDLE_VERSION__: JSON.stringify(process.env.VITE_BUNDLE_VERSION || "0.0.0"),
      __BUILD_LABEL__: JSON.stringify(process.env.VITE_BUNDLE_VERSION || process.env.VERCEL_GIT_COMMIT_SHA?.slice(0, 7) || new Date().toISOString().slice(0, 10)),
    },
    plugins,
    server: {
      port: ports[role],
      strictPort: true,
      proxy: {
        "/api": { target: process.env.VITE_API_URL || "http://localhost:8000", changeOrigin: true },
      },
    },
  })
}
