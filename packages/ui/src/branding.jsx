import { createContext, useContext, useEffect, useState } from "react"
import { applyBrandPalette } from "./theme/branding-colors.js"

const BrandingContext = createContext({ name: null, logoUrl: null, schoolId: null, loading: false })

export function useBranding() {
  return useContext(BrandingContext)
}

export function BrandingProvider({ apiBaseUrl, schoolSlug, children }) {
  const [branding, setBranding] = useState({ name: null, logoUrl: null, schoolId: null, loading: true })

  useEffect(() => {
    const query = schoolSlug ? `?slug=${encodeURIComponent(schoolSlug)}` : ""
    fetch(`${String(apiBaseUrl || "").replace(/\/$/, "")}/api/schools/branding${query}`)
      .then((response) => response.ok ? response.json() : null)
      .then((data) => {
        if (!data) {
          setBranding({ name: null, logoUrl: null, schoolId: null, loading: false })
          return
        }
        applyBrandPalette(data.primary_color, data.secondary_color)
        setBranding({
          name: data.name,
          logoUrl: data.logo_url,
          schoolId: data.school_id,
          primaryColor: data.primary_color,
          secondaryColor: data.secondary_color,
          loading: false,
        })
      })
      .catch(() => setBranding({ name: null, logoUrl: null, schoolId: null, loading: false }))
  }, [apiBaseUrl, schoolSlug])

  return <BrandingContext.Provider value={branding}>{children}</BrandingContext.Provider>
}
