import test from "node:test"
import assert from "node:assert/strict"
import { contrastRatio, createBrandPalette } from "../src/theme/branding-colors.js"

const difficultBrandColors = [
  "#ffffff",
  "#000000",
  "#ffff00",
  "#ff0000",
  "#00ff00",
  "#0000ff",
  "#777777",
  "#f0e68c",
  "#7f1d1d",
  "#0b3d91",
  "#123456",
]

test("branding always chooses primary button text with WCAG AA contrast", () => {
  for (const primary of difficultBrandColors) {
    const palette = createBrandPalette(primary, "#22c55e", "light")
    assert.ok(contrastRatio(palette.primary, palette.foreground) >= 4.5, `${primary} had insufficient button-text contrast`)
    assert.ok(contrastRatio(palette.accentText, "#ffffff") >= 4.5, `${primary} had insufficient light-surface link contrast`)
    const darkPalette = createBrandPalette(primary, "#ffff00", "dark")
    assert.ok(contrastRatio(darkPalette.accentText, "#1e293b") >= 4.5, `${primary} had insufficient dark-surface link contrast`)
    assert.ok(contrastRatio(darkPalette.secondaryText, "#1e293b") >= 4.5, `${primary} had insufficient dark-surface secondary contrast`)
  }
})

test("invalid school colours fall back to a readable palette", () => {
  const palette = createBrandPalette("not-a-colour", "invalid", "dark")
  assert.equal(palette.primary, "#2563eb")
  assert.ok(contrastRatio(palette.primary, palette.foreground) >= 4.5)
})

test("light and dark brand surfaces are generated separately", () => {
  const light = createBrandPalette("#2563eb", "#0f766e", "light")
  const dark = createBrandPalette("#2563eb", "#0f766e", "dark")
  assert.notEqual(light.tint, dark.tint)
  assert.notEqual(light.tintStrong, dark.tintStrong)
})
