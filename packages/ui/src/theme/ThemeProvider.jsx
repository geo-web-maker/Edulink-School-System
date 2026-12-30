import { createContext, useContext, useEffect, useMemo, useRef, useState } from "react"
import { useAuth } from "@edulink/auth/context"
import { applyBrandPalette } from "./branding-colors.js"

const ThemeContext = createContext({ theme: "system", setTheme: () => {} })
const THEMES = new Set(["system", "light", "dark"])

function readPreference(key) {
  try {
    const stored = window.localStorage.getItem(key)
    return THEMES.has(stored) ? stored : "system"
  } catch {
    return "system"
  }
}

function savePreference(key, value) {
  try {
    window.localStorage.setItem(key, value)
  } catch {
    // Theme selection remains in memory when storage is unavailable.
  }
}

export function ThemeProvider({ role, children }) {
  const auth = useAuth()
  const identity = auth?.user?.id ?? auth?.user?.phone ?? auth?.user?.username ?? "anonymous"
  const storageKey = `edulink_theme_${role}_${String(identity).replace(/[^a-zA-Z0-9_-]/g, "_")}`
  const [theme, setThemeState] = useState(() => readPreference(storageKey))
  const previousStorageKey = useRef(storageKey)
  const skipNextWrite = useRef(false)

  useEffect(() => {
    if (previousStorageKey.current !== storageKey) {
      previousStorageKey.current = storageKey
      skipNextWrite.current = true
      setThemeState(readPreference(storageKey))
    }
  }, [storageKey])

  useEffect(() => {
    if (typeof document !== "undefined") {
      document.documentElement.setAttribute("data-theme", theme)
    }
    if (skipNextWrite.current) {
      skipNextWrite.current = false
      return
    }
    savePreference(storageKey, theme)
  }, [storageKey, theme])

  useEffect(() => {
    if (typeof document === "undefined") return undefined
    const apply = () => {
      const root = document.documentElement
      const primary = root.style.getPropertyValue("--brand-primary")
      const secondary = root.style.getPropertyValue("--brand-secondary")
      if (primary) applyBrandPalette(primary, secondary || "#0f766e")
    }
    apply()
    const media = typeof window !== "undefined" ? window.matchMedia?.("(prefers-color-scheme: dark)") : null
    media?.addEventListener?.("change", apply)
    return () => media?.removeEventListener?.("change", apply)
  }, [theme])

  const value = useMemo(() => ({
    theme,
    setTheme(nextTheme) {
      if (THEMES.has(nextTheme)) setThemeState(nextTheme)
    },
  }), [theme])

  return <ThemeContext.Provider value={value}>{children}</ThemeContext.Provider>
}

export function useTheme() {
  return useContext(ThemeContext)
}

export function ThemeControl() {
  const { theme, setTheme } = useTheme()
  return (
    <label className="theme-control">
      <span className="sr-only">Colour theme</span>
      <select aria-label="Colour theme" value={theme} onChange={(event) => setTheme(event.target.value)}>
        <option value="system">System</option>
        <option value="light">Light</option>
        <option value="dark">Dark</option>
      </select>
    </label>
  )
}
