import { useEffect, useRef } from "react"
import { useLocation, useNavigate } from "react-router-dom"
import { App as CapacitorApp } from "@capacitor/app"
import { Capacitor } from "@capacitor/core"

/** Android back button. Updates are handled by @edulink/ui/updates. */
export default function NativeUpdateLifecycle() {
  const location = useLocation()
  const navigate = useNavigate()
  const locationRef = useRef(location.pathname)
  useEffect(() => { locationRef.current = location.pathname }, [location.pathname])

  useEffect(() => {
    if (!Capacitor.isNativePlatform()) return undefined
    let handle
    CapacitorApp.addListener("backButton", ({ canGoBack }) => {
      if (canGoBack && locationRef.current !== "/home") navigate(-1)
      else void CapacitorApp.exitApp()
    }).then((value) => { handle = value })
    return () => { void handle?.remove() }
  }, [navigate])

  return null
}
