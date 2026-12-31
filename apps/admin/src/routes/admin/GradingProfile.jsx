import { useState } from "react"
import { DataList, FormPanel, Page, useLoad } from "@edulink/ui"
import { api } from "../../lib/api.js"
import { currentTerm, send, thisYear } from "../../lib/ui.js"
import TermPicker from "../../components/TermPicker.jsx"

const show = (value) => (typeof value === "object" ? JSON.stringify(value) : String(value))

export default function GradingProfile() {
  const [className, setClassName] = useState("S1")
  const [term, setTerm] = useState(currentTerm)
  const [year, setYear] = useState(thisYear)
  const [editing, setEditing] = useState(null)
  const data = useLoad(() => api(`/api/admin/grading/effective?class_name=${encodeURIComponent(className)}&term=${encodeURIComponent(term)}&year=${year}`), [className, term, year])
  const simple = editing && typeof editing.value !== "object"
  return (
    <Page title="Grading profile" subtitle="Settings EduLink has made visible to your school." search={className} onSearch={setClassName} searchLabel="Class name">
      <TermPicker term={term} year={year} onTerm={setTerm} onYear={setYear} />
      <DataList label="Grading settings" rows={data.data?.settings} error={data.error} onRetry={data.reload} rowKey={(s) => s.key} emptyTitle="No settings are visible for this class" columns={[
        { key: "label", label: "Setting" }, { key: "value", label: "Value", render: (s) => <span className="mono">{show(s.value)}</span> }, { key: "access", label: "Access", render: (s) => (s.access === "edit" ? "Can edit" : "View only") },
      ]} actions={(s) => s.access === "edit" && <button type="button" className="btn btn--small btn--ghost" aria-label={`Edit ${s.label}`} onClick={() => setEditing(s)}>Edit</button>} />
      {editing && <FormPanel title={editing.label} onClose={() => setEditing(null)} onDone={data.reload} fields={[
        { name: "value", label: simple ? "Value" : "Value (JSON)", type: simple ? "text" : "textarea", rows: 8, required: true, value: simple ? String(editing.value) : JSON.stringify(editing.value, null, 2) },
        { name: "reason", label: "Reason", required: true },
      ]} onSubmit={(v) => {
        let value = v.value
        if (!simple) {
          try { value = JSON.parse(v.value) } catch { throw new Error("That is not valid JSON.") }
        } else if (typeof editing.value === "number") {
          value = Number(v.value)
          if (!Number.isFinite(value)) throw new Error("Enter a number.")
        } else if (typeof editing.value === "boolean") value = v.value === "true"
        return send("/api/admin/grading/profile", "PUT", { class_name: className, term, year, set: { [editing.key]: value }, base_version: data.data.version, reason: v.reason })
      }} />}
    </Page>
  )
}
