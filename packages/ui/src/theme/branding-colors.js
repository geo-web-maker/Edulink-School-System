const FALLBACK_PRIMARY = "#2563eb"

function parseHex(value) {
  if (typeof value !== "string") return null
  const hex = value.trim().replace(/^#/, "")
  if (/^[0-9a-fA-F]{3}$/.test(hex)) {
    return hex.split("").map((part) => Number.parseInt(part + part, 16))
  }
  if (/^[0-9a-fA-F]{6}$/.test(hex)) {
    return [0, 2, 4].map((index) => Number.parseInt(hex.slice(index, index + 2), 16))
  }
  return null
}

function linearize(channel) {
  const srgb = channel / 255
  return srgb <= 0.04045 ? srgb / 12.92 : ((srgb + 0.055) / 1.055) ** 2.4
}

export function relativeLuminance(color) {
  const rgb = Array.isArray(color) ? color : parseHex(color)
  if (!rgb) throw new TypeError("Expected a 3- or 6-digit hexadecimal colour")
  return 0.2126 * linearize(rgb[0]) + 0.7152 * linearize(rgb[1]) + 0.0722 * linearize(rgb[2])
}

export function contrastRatio(first, second) {
  const a = relativeLuminance(first)
  const b = relativeLuminance(second)
  const lighter = Math.max(a, b)
  const darker = Math.min(a, b)
  return (lighter + 0.05) / (darker + 0.05)
}

function rgbToHex([red, green, blue]) {
  return `#${[red, green, blue].map((channel) => Math.max(0, Math.min(255, Math.round(channel))).toString(16).padStart(2, "0")).join("")}`
}

function mix(first, second, amount) {
  const a = parseHex(first)
  const b = parseHex(second)
  return rgbToHex(a.map((channel, index) => channel * (1 - amount) + b[index] * amount))
}

export function readableTextColor(background) {
  const safeBackground = parseHex(background) ? background : FALLBACK_PRIMARY
  const whiteContrast = contrastRatio(safeBackground, "#ffffff")
  const blackContrast = contrastRatio(safeBackground, "#000000")
  return blackContrast >= whiteContrast ? "#000000" : "#ffffff"
}

export function readableBrandText(brandColor, surface) {
  const safeBrand = parseHex(brandColor) ? brandColor : FALLBACK_PRIMARY
  const safeSurface = parseHex(surface) ? surface : "#ffffff"
  if (contrastRatio(safeBrand, safeSurface) >= 4.5) return rgbToHex(parseHex(safeBrand))

  const target = readableTextColor(safeSurface)
  let low = 0
  let high = 1
  // Find the smallest shift toward black/white that reaches WCAG AA.
  for (let attempt = 0; attempt < 24; attempt += 1) {
    const middle = (low + high) / 2
    if (contrastRatio(mix(safeBrand, target, middle), safeSurface) >= 4.5) high = middle
    else low = middle
  }
  return mix(safeBrand, target, high)
}

export function createBrandPalette(primary, secondary, theme = "light") {
  const safePrimary = parseHex(primary) ? primary : FALLBACK_PRIMARY
  const safeSecondary = parseHex(secondary) ? secondary : "#0f766e"
  const surface = theme === "dark" ? "#1e293b" : "#ffffff"
  return Object.freeze({
    primary: rgbToHex(parseHex(safePrimary)),
    secondary: rgbToHex(parseHex(safeSecondary)),
    foreground: readableTextColor(safePrimary),
    accentText: readableBrandText(safePrimary, surface),
    secondaryText: readableBrandText(safeSecondary, surface),
    tint: mix(safePrimary, surface, theme === "dark" ? 0.82 : 0.90),
    tintStrong: mix(safePrimary, surface, theme === "dark" ? 0.68 : 0.80),
  })
}

export function applyBrandPalette(primary, secondary) {
  if (typeof document === "undefined") return
  const root = document.documentElement
  const selectedTheme = root.getAttribute("data-theme") || "system"
  const systemDark = typeof window !== "undefined" && window.matchMedia?.("(prefers-color-scheme: dark)")?.matches
  const theme = selectedTheme === "dark" || (selectedTheme === "system" && systemDark) ? "dark" : "light"
  const palette = createBrandPalette(primary, secondary, theme)
  root.style.setProperty("--brand-primary", palette.primary)
  root.style.setProperty("--brand-secondary", palette.secondary)
  root.style.setProperty("--accent-foreground", palette.foreground)
  root.style.setProperty("--accent-text", palette.accentText)
  root.style.setProperty("--accent-2-text", palette.secondaryText)
  root.style.setProperty("--accent-soft", palette.tint)
  root.style.setProperty("--accent-soft-strong", palette.tintStrong)
}
