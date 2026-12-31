import { useState } from "react"
import { DataList, SidePanel, parseTable, useAction } from "@edulink/ui"
import { send } from "../lib/ui.js"

/** Paste a spreadsheet, check it on the server, then import. */
export default function ImportPanel({ title, path, columns, toRow, onClose, onImported }) {
  const [text, setText] = useState("")
  const [preview, setPreview] = useState(null)
  const [allow, setAllow] = useState(false)
  const action = useAction()
  const rows = parseTable(text).map(toRow)

  const check = () => action.run(async () => {
    if (!rows.length) throw new Error("Paste a header row and at least one data row.")
    setPreview(await send(`${path}/import-preview`, "POST", { rows }))
  })
  const commit = () => action.run(async () => {
    const result = await send(`${path}/import`, "POST", { rows, allow_warnings: allow })
    onImported(`Imported ${result.created}; skipped ${result.skipped}.`)
    onClose()
  })

  return (
    <SidePanel title={title} onClose={onClose}>
      <label className="field">
        <span>Paste from a spreadsheet, with a header row: {columns.join(", ")}</span>
        <textarea className="code" rows={8} value={text} onChange={(e) => { setText(e.target.value); setPreview(null) }} />
      </label>
      <button type="button" className="btn btn--ghost" disabled={action.busy} onClick={check}>Check rows</button>
      {preview && <>
        <p role="status">{preview.ready} row(s) ready.</p>
        <DataList label="Import check" rows={preview.rows} rowKey={(r) => r.row} columns={[
          { key: "row", label: "Row" },
          { key: "status", label: "Status" },
          { key: "warnings", label: "Notes", render: (r) => [].concat(r.warnings || r.warning || []).join(", ") || "—" },
        ]} />
        <label className="field field--inline"><input type="checkbox" checked={allow} onChange={(e) => setAllow(e.target.checked)} /><span>Also import rows that have warnings</span></label>
        <button type="button" className="btn" disabled={action.busy} onClick={commit}>Import</button>
      </>}
      {action.notice}
    </SidePanel>
  )
}
