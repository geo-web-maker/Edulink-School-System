import { useEffect, useState } from "react"
import { createPortal } from "react-dom"

/** Renders a page's own search, filters and main action inside the top bar. */
export default function PageToolbar({ children }) {
  const [slot, setSlot] = useState(null)
  useEffect(() => setSlot(document.getElementById("page-toolbar")), [])
  return slot ? createPortal(children, slot) : null
}
