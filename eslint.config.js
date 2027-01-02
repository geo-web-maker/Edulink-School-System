const browserGlobals = {
  alert: "readonly",
  Blob: "readonly",
  document: "readonly",
  fetch: "readonly",
  FormData: "readonly",
  localStorage: "readonly",
  navigator: "readonly",
  URL: "readonly",
  URLSearchParams: "readonly",
  window: "readonly",
}

export default [
  { ignores: ["**/dist/**", "**/node_modules/**", "test-results/**"] },
  {
    files: ["apps/**/*.{js,jsx}", "packages/**/*.{js,jsx}", "playwright.config.js", "tests/e2e/**/*.js", "tests/full/**/*.js", "playwright.full.config.js"],
    languageOptions: {
      ecmaVersion: "latest",
      sourceType: "module",
      parserOptions: { ecmaFeatures: { jsx: true } },
      globals: { ...browserGlobals, process: "readonly", Buffer: "readonly" },
    },
    rules: {
      "constructor-super": "error",
      "no-async-promise-executor": "error",
      "no-constant-binary-expression": "error",
      "no-dupe-args": "error",
      "no-dupe-keys": "error",
      "no-unreachable": "error",
      "no-unsafe-finally": "error",
      "valid-typeof": "error",
    },
  },
]
