import { defineConfig } from "vite"
import react from "@vitejs/plugin-react"
import { VitePWA } from "vite-plugin-pwa"

// Guide S2: Vite + vite-plugin-pwa chosen over Next.js specifically
// because there's no SSR/SEO need behind auth, and Next's App Router +
// service-worker story fights an offline-first PWA rather than helping it.
export default defineConfig({
  plugins: [
    react(),
    VitePWA({
      registerType: "autoUpdate",
      manifest: {
        name: "EduLink",
        short_name: "EduLink",
        description: "Results, fees, marks and notes for EduLink schools",
        theme_color: "#0f172a",
        background_color: "#0f172a",
        display: "standalone",
        start_url: "/",
        icons: [
          { src: "icons/icon-192.png", sizes: "192x192", type: "image/png" },
          { src: "icons/icon-512.png", sizes: "512x512", type: "image/png" },
        ],
      },
      workbox: {
        // Stale-while-revalidate for reads (guide S2). Mutations never
        // go through the SW cache -- they're queued client-side by
        // lib/sync.js instead, which is a deliberate, visible queue
        // rather than a background Workbox background-sync black box.
        runtimeCaching: [
          {
            urlPattern: ({ url, request }) =>
              request.method === "GET" && url.pathname.startsWith("/api/"),
            handler: "StaleWhileRevalidate",
            options: { cacheName: "edulink-api-reads" },
          },
        ],
      },
    }),
  ],
  server: {
    proxy: {
      "/api": { target: process.env.VITE_API_URL || "http://localhost:8000", changeOrigin: true },
    },
  },
})
