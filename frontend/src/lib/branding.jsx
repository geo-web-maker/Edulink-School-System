import { createContext, useContext, useEffect, useState } from "react"
import { API } from "./api"

// Guide-driven addition: colors/logo are data, editable anytime from the
// superadmin panel -- not baked into a frontend build. VITE_SCHOOL_SLUG
// is the one build-time knob (which school this deploy belongs to);
// everything else about the look is resolved live from the backend so
// a color change never needs a redeploy.
const BrandingCtx = createContext({ name: null, logoUrl: null, loading: false })

export function useBranding() {
  return useContext(BrandingCtx)
}

export function BrandingProvider({ children }) {
  const [branding, setBranding] = useState({ name: null, logoUrl: null, loading: true })

  useEffect(() => {
    const slug = import.meta.env.VITE_SCHOOL_SLUG
    if (!slug) {
      setBranding({ name: null, logoUrl: null, loading: false })
      return
    }
    fetch(`${API}/api/schools/branding?slug=${encodeURIComponent(slug)}`)
      .then((res) => (res.ok ? res.json() : null))
      .then((data) => {
        if (!data) {
          setBranding({ name: null, logoUrl: null, loading: false })
          return
        }
        document.documentElement.style.setProperty("--accent", data.primary_color)
        document.documentElement.style.setProperty("--accent-2", data.secondary_color)
        setBranding({ name: data.name, logoUrl: data.logo_url, schoolId: data.school_id, loading: false })
      })
      .catch(() => setBranding({ name: null, logoUrl: null, loading: false }))
  }, [])

  return <BrandingCtx.Provider value={branding}>{children}</BrandingCtx.Provider>
}
