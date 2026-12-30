/** Install only EduLink's required native plugins into a generated Capacitor Java project. */
import fs from "node:fs"
import path from "node:path"

const PLUGINS = ["WebBundlePlugin", "NativeUpdaterPlugin", "NativeConfigPlugin"]

export function installNativePlugins({ mainDir, appId, sharedDir }) {
  if (!/^[a-z][a-z0-9]*(\.[a-z][a-z0-9]*)+$/.test(appId)) {
    throw new Error("Invalid Android application id")
  }
  const packageDir = path.join(mainDir, "java", ...appId.split("."))
  fs.mkdirSync(packageDir, { recursive: true })
  for (const name of PLUGINS) {
    const sourcePath = path.join(sharedDir, `${name}.java`)
    if (!fs.existsSync(sourcePath)) throw new Error(`Missing native plugin source: ${sourcePath}`)
    const source = fs.readFileSync(sourcePath, "utf8").replaceAll("__PACKAGE__", appId)
    fs.writeFileSync(path.join(packageDir, `${name}.java`), source)
  }
  const activity = path.join(packageDir, "MainActivity.java")
  const existing = fs.existsSync(activity) ? fs.readFileSync(activity, "utf8") : ""
  if (existing && !/extends\s+BridgeActivity/.test(existing)) {
    throw new Error(`${activity} does not extend BridgeActivity; refusing to replace an unexpected activity`)
  }
  const registrations = PLUGINS.map((name) => `        registerPlugin(${name}.class);`).join("\n")
  fs.writeFileSync(activity, `package ${appId};\n\nimport android.os.Bundle;\nimport com.getcapacitor.BridgeActivity;\n\npublic class MainActivity extends BridgeActivity {\n    @Override\n    public void onCreate(Bundle savedInstanceState) {\n${registrations}\n        super.onCreate(savedInstanceState);\n    }\n}\n`)
  return { packageDir, activity }
}
