import test from "node:test"
import assert from "node:assert/strict"
import { existsSync, readFileSync } from "node:fs"
import { fileURLToPath } from "node:url"
import { dirname, resolve } from "node:path"

const here = dirname(fileURLToPath(import.meta.url))
const root = resolve(here, "../../..")
const roles = ["parent", "teacher", "admin", "superadmin"]

function pngDimensions(file) {
  const bytes = readFileSync(file)
  assert.deepEqual([...bytes.subarray(0, 8)], [137, 80, 78, 71, 13, 10, 26, 10], "valid PNG signature")
  assert.equal(bytes.toString("ascii", 12, 16), "IHDR", "PNG begins with an IHDR chunk")
  return { width: bytes.readUInt32BE(16), height: bytes.readUInt32BE(20) }
}

test("each role app includes install-ready EduLink PWA and touch icons", () => {
  for (const role of roles) {
    const directory = resolve(root, "apps", role, "public", "icons")
    const expected = [
      ["edulink-192.png", 192],
      ["edulink-512.png", 512],
      ["apple-touch-icon.png", 180],
    ]
    for (const [name, size] of expected) {
      const file = resolve(directory, name)
      assert.ok(existsSync(file), `${role} is missing ${name}`)
      assert.deepEqual(pngDimensions(file), { width: size, height: size }, `${role}/${name} has expected dimensions`)
    }
    const svg = readFileSync(resolve(directory, "edulink.svg"), "utf8")
    assert.match(svg, /viewBox="0 0 512 512"/)
    assert.match(svg, /EduLink/)
    assert.match(svg, /#0f766e/)
    assert.doesNotMatch(svg, /<path d="M35 53h122v18H35/)
  }
})


test("Parent native asset sources are ready for the Android asset generator", () => {
  const directory = resolve(root, "apps", "parent", "resources")
  assert.deepEqual(pngDimensions(resolve(directory, "icon.png")), { width: 1024, height: 1024 })
  assert.deepEqual(pngDimensions(resolve(directory, "splash.png")), { width: 2732, height: 2732 })
})

test("PWA manifest uses installable PNG sizes and includes a maskable icon", () => {
  const viteConfig = readFileSync(resolve(root, "packages", "config", "src", "vite.js"), "utf8")
  assert.match(viteConfig, /edulink-192\.png/)
  assert.match(viteConfig, /edulink-512\.png/)
  assert.match(viteConfig, /purpose: "maskable"/)
})


test("Parent Capacitor asset generation is pinned and available as a workspace script", () => {
  const parentPackage = JSON.parse(readFileSync(resolve(root, "apps", "parent", "package.json"), "utf8"))
  const rootPackage = JSON.parse(readFileSync(resolve(root, "package.json"), "utf8"))
  assert.equal(parentPackage.devDependencies["@capacitor/assets"], "4.0.0")
  assert.equal(parentPackage.scripts["assets:android"], "capacitor-assets generate --android")
  assert.equal(rootPackage.scripts["assets:parent:android"], "npm run assets:android --workspace=@edulink/parent")
})

test("a school domain takes priority over VITE_API_URL, hosting addresses do not", () => {
  const before = globalThis.location
  const apiFor = (hostname) => {
    globalThis.location = { hostname }
    return getEnvironmentConfig("admin", { VITE_API_URL: "https://shared.example.test" }).apiBaseUrl
  }
  try {
    assert.equal(apiFor("admin.greenhill.sc.ug"), "https://api.greenhill.sc.ug")
    assert.equal(apiFor("admin.vercel.app"), "https://shared.example.test")
  } finally {
    globalThis.location = before
  }
})
