import fs from "node:fs"
import path from "node:path"
import { fileURLToPath, pathToFileURL } from "node:url"
import { installNativePlugins } from "./lib/webBundleAndroid.mjs"

export function validateAndroidAppId(appId) {
  if (!/^[a-z][a-z0-9]*(\.[a-z][a-z0-9]*)+$/.test(String(appId || ""))) {
    throw new Error("Android application id must have lowercase alphanumeric segments, each beginning with a letter")
  }
  return appId
}

export function mergeManifest(generated, override) {
  let result = generated
  const permissionRx = /<uses-permission\s+android:name="([^"]+)"\s*\/>/g
  for (const match of override.matchAll(permissionRx)) {
    const permission = match[1]
    if (!result.includes(`android:name="${permission}"`)) {
      result = result.replace(/<\/manifest>/, `    <uses-permission android:name="${permission}" />\n</manifest>`)
    }
  }
  const application = override.match(/<application\b[\s\S]*?<\/application>/)
  if (application) {
    const provider = application[0].match(/<provider\b[\s\S]*?<\/provider>/)
    if (provider && !result.includes("${applicationId}.fileprovider")) {
      result = result.replace(/<\/application>/, `    ${provider[0]}\n</application>`)
    }
    if (!/android:usesCleartextTraffic=/.test(result)) {
      result = result.replace(/<application\b/, '<application android:usesCleartextTraffic="false"')
    }
    if (!/android:networkSecurityConfig=/.test(result)) {
      result = result.replace(/<application\b/, '<application android:networkSecurityConfig="@xml/network_security_config"')
    }
  }
  return result
}

function patchVersion(gradle, versionCode, versionName) {
  if (!/versionCode\s+\d+/.test(gradle) || !/versionName\s+"[^"]*"/.test(gradle)) {
    throw new Error("Generated app/build.gradle lacks the expected versionCode/versionName fields")
  }
  return gradle.replace(/versionCode\s+\d+/, `versionCode ${versionCode}`)
    .replace(/versionName\s+"[^"]*"/, `versionName "${versionName}"`)
}

function addReleaseSigning(gradle) {
  if (gradle.includes("EDULINK_KEYSTORE_PATH")) return gradle
  const signing = `\n    def edulinkSigningProperties = new Properties()\n    def edulinkSigningPropertiesFile = System.getenv("EDULINK_SIGNING_PROPERTIES_FILE")\n    if (edulinkSigningPropertiesFile) {\n        edulinkSigningProperties.load(new FileInputStream(edulinkSigningPropertiesFile))\n    }\n    signingConfigs {\n        release {\n            storeFile file(System.getenv("EDULINK_KEYSTORE_PATH"))\n            storePassword edulinkSigningProperties["storePassword"]\n            keyAlias edulinkSigningProperties["keyAlias"]\n            keyPassword edulinkSigningProperties["keyPassword"]\n        }\n    }\n`
  if (!/android\s*\{/.test(gradle)) throw new Error("Could not find the Android Gradle configuration block")
  gradle = gradle.replace(/android\s*\{/, (match) => `${match}${signing}`)
  if (!/buildTypes\s*\{[\s\S]*?release\s*\{/.test(gradle)) {
    throw new Error("Could not find the release build type to attach signing configuration")
  }
  const buildTypesIndex = gradle.indexOf("buildTypes")
  const releaseIndex = gradle.indexOf("release {", buildTypesIndex)
  if (buildTypesIndex < 0 || releaseIndex < 0) throw new Error("Could not locate buildTypes.release to attach the school signing key")
  const insertAt = releaseIndex + "release {".length
  return `${gradle.slice(0, insertAt)}\n            signingConfig signingConfigs.release${gradle.slice(insertAt)}`
}

export function applyAndroidOverrides({ androidDir, overridesDir, versionCode, versionName, appId }) {
  validateAndroidAppId(appId)
  if (!Number.isSafeInteger(Number(versionCode)) || Number(versionCode) < 1) throw new Error("versionCode must be a positive integer")
  if (!/^\d+\.\d+\.\d+$/.test(versionName)) throw new Error("versionName must use apk.a.b format")
  const mainDir = path.join(androidDir, "app", "src", "main")
  const manifestPath = path.join(mainDir, "AndroidManifest.xml")
  const gradlePath = path.join(androidDir, "app", "build.gradle")
  if (!fs.existsSync(manifestPath) || !fs.existsSync(gradlePath)) throw new Error("Missing Android project files; run npx cap add android first")
  const overrideManifest = fs.readFileSync(path.join(overridesDir, "AndroidManifest.xml"), "utf8")
  fs.writeFileSync(manifestPath, mergeManifest(fs.readFileSync(manifestPath, "utf8"), overrideManifest))
  fs.mkdirSync(path.join(mainDir, "res", "xml"), { recursive: true })
  fs.copyFileSync(path.join(overridesDir, "network_security_config.xml"), path.join(mainDir, "res", "xml", "network_security_config.xml"))
  fs.copyFileSync(path.join(overridesDir, "update_file_paths.xml"), path.join(mainDir, "res", "xml", "update_file_paths.xml"))
  let gradle = patchVersion(fs.readFileSync(gradlePath, "utf8"), Number(versionCode), versionName)
  gradle = addReleaseSigning(gradle)
  fs.writeFileSync(gradlePath, gradle)
  const applicationMatch = gradle.match(/applicationId\s+["']([^"']+)["']/)
  if (!applicationMatch || applicationMatch[1] !== appId) {
    // Capacitor writes the app id from capacitor.config.ts; verify rather than silently patching a mismatch.
    throw new Error("Android Gradle applicationId does not match CAP_APP_ID")
  }
  const sharedDir = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..", "android-shared")
  installNativePlugins({ mainDir, appId, sharedDir })
  return { manifestPath, gradlePath, versionCode: Number(versionCode), versionName }
}

function main() {
  const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..")
  const app = process.env.APP || "parent"
  if (!["parent", "teacher", "admin"].includes(app)) throw new Error(`No Android app for ${app}`)
  const appDir = path.join(root, "apps", app)
  const appId = validateAndroidAppId(process.env.CAP_APP_ID || `ug.edulink.preview.${app}`)
  const packageJson = JSON.parse(fs.readFileSync(path.join(appDir, "package.json"), "utf8"))
  const result = applyAndroidOverrides({
    androidDir: path.join(appDir, "android"),
    overridesDir: path.join(root, "apps", "parent", "android-overrides"), // shared by all three
    versionCode: Number(process.env.ANDROID_VERSION_CODE || process.env.GITHUB_RUN_NUMBER || 1),
    versionName: process.env.APP_VERSION || packageJson.version,
    appId,
  })
  console.log(`Applied EduLink Android overrides: ${result.versionName} (${result.versionCode})`)
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  try { main() } catch (error) {
    console.error(error instanceof Error ? error.message : "Android override failed")
    process.exit(1)
  }
}
