import { createElement, useCallback, useEffect, useRef, useState } from "react"
import { errorMessage } from "./logic/format.js"

/** Load data when deps change. Pass a null loader to stay idle. Late responses are ignored. */
export function useLoad(loader, deps = []) {
  const [state, setState] = useState({ data: null, error: "" })
  const latest = useRef(0)
  const loaderRef = useRef(loader)
  loaderRef.current = loader
  const run = useCallback(async (keep) => {
    const id = ++latest.current
    if (!keep) setState({ data: null, error: "" })
    if (!loaderRef.current) return
    try {
      const data = await loaderRef.current()
      if (id === latest.current) setState({ data, error: "" })
    } catch (error) {
      if (id === latest.current) setState({ data: null, error: errorMessage(error) })
    }
  }, [])
  useEffect(() => {
    void run(false)
    return () => { latest.current += 1 }
    // The caller owns the dependency list.
  }, deps)
  return { ...state, reload: useCallback(() => run(true), [run]) }
}

/** Run one-off actions with a visible status message. */
export function useAction() {
  const [busy, setBusy] = useState(false)
  const [message, setMessage] = useState(null)
  const run = async (task, success) => {
    setBusy(true)
    setMessage(null)
    try {
      const result = await task()
      if (success) setMessage({ tone: "ok", text: typeof success === "function" ? success(result) : success })
      return result
    } catch (error) {
      setMessage({ tone: "error", text: errorMessage(error) })
      return undefined
    } finally {
      setBusy(false)
    }
  }
  // createElement, not JSX: Vite only parses JSX in .jsx files.
  const notice = message && createElement("p", {
    role: message.tone === "error" ? "alert" : "status",
    className: message.tone === "error" ? "auth-error" : "notice",
  }, message.text)
  return { busy, run, notice }
}

export function saveBlob({ blob, filename }) {
  const url = URL.createObjectURL(blob)
  const link = document.createElement("a")
  link.href = url
  link.download = filename
  document.body.appendChild(link)
  link.click()
  link.remove()
  window.setTimeout(() => URL.revokeObjectURL(url), 1500)
}
