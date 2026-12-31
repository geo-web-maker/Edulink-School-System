import { useState } from "react"
import { DataList, Page, Sections, Stat, saveBlob, useAction, useLoad } from "@edulink/ui"
import { api, apiBlob } from "../../lib/api.js"
import { currentTerm, send, thisYear } from "../../lib/ui.js"
import TermPicker from "../../components/TermPicker.jsx"

const BASE = "/api/admin/analytics"
const pct = (key) => (row) => (row[key] ?? null) === null ? "—" : `${row[key]}%`
const TABLES = {
  "by-class": { label: "By class", field: "classes", key: (r) => r.class_name, columns: [{ key: "class_name", label: "Class" }, { key: "count", label: "Students" }, { key: "average", label: "Average" }, { key: "pass_rate", label: "Pass rate", render: pct("pass_rate") }, { key: "highest", label: "Highest" }, { key: "lowest", label: "Lowest" }] },
  "by-subject": { label: "By subject", field: "subjects", key: (r) => r.subject, columns: [{ key: "subject", label: "Subject" }, { key: "count", label: "Marks" }, { key: "average", label: "Average" }, { key: "pass_rate", label: "Pass rate", render: pct("pass_rate") }] },
  "class-ranking": { label: "Ranking", field: "ranking", key: (r) => r.rank + (r.class_name || ""), columns: [{ key: "rank", label: "Rank" }, { key: "class_name", label: "Class" }, { key: "average", label: "Average" }] },
  "subjects-attention": { label: "Needs attention", field: "subjects", key: (r) => `${r.class_name}-${r.subject}`, columns: [{ key: "class_name", label: "Class" }, { key: "subject", label: "Subject" }, { key: "average", label: "Average" }, { key: "pass_mark", label: "Pass mark" }] },
}

export default function Analytics() {
  const [term, setTerm] = useState(currentTerm)
  const [year, setYear] = useState(thisYear)
  const [view, setView] = useState("by-class")
  const scope = `term=${encodeURIComponent(term)}&year=${year}`
  const summary = useLoad(() => api(`${BASE}/summary?${scope}`), [term, year])
  const table = TABLES[view]
  const data = useLoad(() => api(`${BASE}/${view}?${scope}`).then((d) => ({ view, rows: d[table.field] })), [view, term, year])
  const action = useAction()
  const s = summary.data

  const report = () => action.run(async () => {
    const job = await send(`/api/admin/reports/school/pdf?${scope}`, "POST", {})
    for (let attempt = 0; attempt < 30; attempt += 1) {
      const status = await api(`/api/admin/reports/jobs/${job.job_id}`)
      if (status.status === "ready") {
        const file = await apiBlob(`/api/admin/reports/jobs/${job.job_id}/pdf`)
        saveBlob({ blob: file.blob, filename: file.filename || "school-report.pdf" })
        return
      }
      if (status.status === "failed") throw new Error("The report could not be generated.")
      await new Promise((resolve) => setTimeout(resolve, 2000))
    }
    throw new Error("The report is still being prepared. Try again in a minute.")
  }, "Report downloaded.")

  return (
    <Page title="Analytics" action={{ label: action.busy ? "Preparing…" : "School report PDF", disabled: action.busy, onClick: report }}>
      <TermPicker term={term} year={year} onTerm={setTerm} onYear={setYear} />
      {action.notice}
      {s && (s.no_marks ? <p className="muted">No marks recorded for this term.</p> : <div className="card-grid">
        <Stat value={s.average ?? "—"} label="Average" /><Stat value={`${s.pass_rate ?? "—"}%`} label="Pass rate" />
        <Stat value={s.best_class?.class_name ?? s.best_class ?? "—"} label="Best class" /><Stat value={s.best_subject?.subject ?? s.best_subject ?? "—"} label="Best subject" />
      </div>)}
      <Sections label="Analytics tables" value={view} onChange={setView} items={Object.entries(TABLES).map(([value, t]) => ({ value, label: t.label }))} />
      <DataList label={table.label} rows={data.data?.view === view ? data.data.rows : null} error={data.error} onRetry={data.reload} rowKey={table.key} columns={table.columns} emptyTitle="No data for this term" />
    </Page>
  )
}
