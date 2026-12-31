import { useEffect, useId, useRef } from "react"
import { createPortal } from "react-dom"

const FOCUSABLE = 'a[href],button:not([disabled]),input:not([disabled]),select:not([disabled]),textarea:not([disabled]),[tabindex]:not([tabindex="-1"])'
const stack = []

/** Right-hand drawer on desktop, full screen on phones. Escape closes; focus is kept inside. */
export default function SidePanel({ title, onClose, children }) {
  const panel = useRef(null)
  const close = useRef(onClose)
  close.current = onClose
  const titleId = useId()

  useEffect(() => {
    const previous = document.activeElement
    const token = {}
    stack.push(token)
    panel.current?.focus()
    const onKey = (event) => {
      if (stack.at(-1) !== token) return
      if (event.key === "Escape") close.current()
      if (event.key !== "Tab") return
      const items = [...panel.current.querySelectorAll(FOCUSABLE)]
      if (!items.length) return
      const first = items[0]
      const last = items.at(-1)
      if (event.shiftKey && (document.activeElement === first || document.activeElement === panel.current)) { event.preventDefault(); last.focus() }
      else if (!event.shiftKey && document.activeElement === last) { event.preventDefault(); first.focus() }
    }
    document.addEventListener("keydown", onKey)
    return () => {
      document.removeEventListener("keydown", onKey)
      stack.splice(stack.indexOf(token), 1)
      previous?.focus?.()
    }
  }, [])

  return createPortal(
    <div className="panel-backdrop" onMouseDown={(event) => { if (event.target === event.currentTarget) onClose() }}>
      <section ref={panel} className="panel" role="dialog" aria-modal="true" aria-labelledby={titleId} tabIndex={-1}>
        <header className="panel__head">
          <h2 id={titleId}>{title}</h2>
          <button type="button" className="btn btn--ghost" onClick={onClose}>Close</button>
        </header>
        <div className="panel__body">{children}</div>
      </section>
    </div>,
    document.body,
  )
}
