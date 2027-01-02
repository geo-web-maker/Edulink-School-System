import test from "node:test"
import assert from "node:assert/strict"
import fs from "node:fs"
import os from "node:os"
import path from "node:path"
import { validateAndroidAppId, mergeManifest } from "../apply_android_overrides.mjs"
import { installNativePlugins } from "../lib/webBundleAndroid.mjs"

test("Android app id validation accepts school-specific ids and rejects unsafe segments", () => {
  assert.equal(validateAndroidAppId("ug.edulink.greenhill.parent"), "ug.edulink.greenhill.parent")
  assert.throws(() => validateAndroidAppId("ug.edulink.9school.parent"))
  assert.throws(() => validateAndroidAppId("ug.edulink.school/parent"))
})

test("manifest merge adds secure updater permissions and FileProvider once", () => {
  const generated = '<manifest xmlns:android="http://schemas.android.com/apk/res/android"><application android:label="EduLink"></application></manifest>'
  const override = fs.readFileSync(new URL("../../apps/parent/android-overrides/AndroidManifest.xml", import.meta.url), "utf8")
  const merged = mergeManifest(generated, override)
  assert.match(merged, /android.permission.INTERNET/)
  assert.match(merged, /android.permission.REQUEST_INSTALL_PACKAGES/)
  assert.match(merged, /android:usesCleartextTraffic="false"/)
  assert.match(merged, /android:networkSecurityConfig="@xml\/network_security_config"/)
  assert.match(merged, /androidx.core.content.FileProvider/)
  assert.equal(mergeManifest(merged, override), merged)
})

test("native plugin generation installs only the required EduLink plugins", () => {
  const temp = fs.mkdtempSync(path.join(os.tmpdir(), "edulink-native-plugin-"))
  try {
    const mainDir = path.join(temp, "src", "main")
    const sharedDir = path.resolve("android-shared")
    const result = installNativePlugins({ mainDir, appId: "ug.edulink.greenhill.parent", sharedDir })
    assert.ok(fs.existsSync(result.activity))
    const activity = fs.readFileSync(result.activity, "utf8")
    assert.match(activity, /registerPlugin\(WebBundlePlugin.class\)/)
    assert.match(activity, /registerPlugin\(NativeUpdaterPlugin.class\)/)
    assert.match(activity, /registerPlugin\(NativeConfigPlugin.class\)/)
    assert.doesNotMatch(activity, /AppSwitch|VisitTracker|Nurse/)
  } finally {
    fs.rmSync(temp, { recursive: true, force: true })
  }
})


test("native school identity is read from the APK asset and persisted outside OTA files", () => {
  const plugin = fs.readFileSync(new URL("../../android-shared/NativeConfigPlugin.java", import.meta.url), "utf8")
  assert.match(plugin, /open\("native-config\.json"\)/)
  assert.match(plugin, /SharedPreferences/)
  assert.match(plugin, /putString\(CONFIG, config\)\.commit\(\)/)
  assert.match(plugin, /64 \* 1024/)
})

test("native secure update path requires HTTPS and a SHA-256 digest", () => {
  const updater = fs.readFileSync(new URL("../../android-shared/NativeUpdaterPlugin.java", import.meta.url), "utf8")
  assert.match(updater, /url\.startsWith\("https:\/\/"\)/)
  assert.match(updater, /expectedSha\.matches\("\^\[0-9a-fA-F\]\{64\}\$"\)/)
  assert.match(updater, /rejectDifferentCertificateForSamePackage/)
})

test("Capacitor runtime does not register a service worker", () => {
  const native = fs.readFileSync(new URL("../../packages/config/src/native.js", import.meta.url), "utf8")
  assert.match(native, /Capacitor\.isNativePlatform\(\)/)
  const updates = fs.readFileSync(new URL("../../packages/config/src/updates.js", import.meta.url), "utf8")
  assert.match(updates, /if \(native\) \{[\s\S]*\} else \{[\s\S]*startWeb\(\)/)
})


test("native APK web build disables PWA service-worker generation", () => {
  const vite = fs.readFileSync(new URL("../../packages/config/src/vite.js", import.meta.url), "utf8")
  assert.match(vite, /process\.env\.VITE_NATIVE_APP === "true"/)
  assert.match(vite, /if \(!nativeBuild\) \{[\s\S]*plugins\.push\(VitePWA/)
  const workflow = fs.readFileSync(new URL("../../.github/workflows/android-build.yml", import.meta.url), "utf8")
  assert.match(workflow, /VITE_NATIVE_APP: "true"/)
})


test("Android release workflow generates the approved icon and splash assets", () => {
  const workflow = fs.readFileSync(new URL("../../.github/workflows/android-build.yml", import.meta.url), "utf8")
  const addProject = workflow.indexOf("run: npx cap add android")
  const generateAssets = workflow.indexOf("run: npm run assets:android --workspace=")
  const syncCapacitor = workflow.indexOf("run: npx cap sync android")
  assert.ok(addProject >= 0 && generateAssets > addProject && syncCapacitor > generateAssets)
})
