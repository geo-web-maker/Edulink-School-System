import type { CapacitorConfig } from "@capacitor/cli"

function normalizedAppId(value: string | undefined): string {
  const fallback = "ug.edulink.preview.teacher"
  const candidate = String(value || fallback).toLowerCase()
  if (!/^[a-z][a-z0-9]*(\.[a-z][a-z0-9]*)+$/.test(candidate)) {
    throw new Error("CAP_APP_ID must use lowercase letters/digits in each segment and no segment may start with a digit")
  }
  return candidate
}

const config: CapacitorConfig = {
  appId: normalizedAppId(process.env.CAP_APP_ID),
  appName: process.env.APP_NAME || "EduLink Teacher",
  webDir: "dist",
  server: {
    androidScheme: "https",
  },
  android: {
    allowMixedContent: false,
  },
}

export default config
