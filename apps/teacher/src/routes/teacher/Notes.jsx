import { useState } from "react"
import { Badge, DataList, FormPanel, Page, SidePanel, matchesSearch, useLoad } from "@edulink/ui"
import { api } from "../../lib/api.js"

const create = (values) => {
  const body = new FormData()
  Object.entries(values).forEach(([key, value]) => body.append(key, value))
  return api("/api/teacher/notes", { method: "POST", body })
}

export default function TeacherNotes() {
  const [filter, setFilter] = useState("all")
  const [search, setSearch] = useState("")
  const [panel, setPanel] = useState(null)
  const notes = useLoad(() => api(`/api/teacher/notes?share_level=${filter}`).then((d) => d.notes), [filter])
  const open = notes.data?.find((n) => n.id === panel)
  return (
    <Page title="Notes" search={search} onSearch={setSearch} searchLabel="Search notes"
      filter={{ label: "Show", value: filter, onChange: setFilter, options: [{ value: "all", label: "All" }, { value: "mine", label: "Mine" }, { value: "school", label: "School" }] }}
      action={{ label: "Add note", onClick: () => setPanel("new") }}>
      <DataList label="Notes" rows={notes.data?.filter((n) => matchesSearch(n, search, ["title", "subject", "class_name", "content"]))} error={notes.error} onRetry={notes.reload} emptyTitle="No notes yet" columns={[
        { key: "title", label: "Title" }, { key: "subject", label: "Subject" }, { key: "class_name", label: "Class" }, { key: "teacher_name", label: "By" },
        { key: "share_level", label: "Sharing", render: (n) => <Badge>{n.share_level}</Badge> },
      ]} actions={(n) => <button type="button" className="btn btn--small btn--ghost" aria-label={`Read ${n.title}`} onClick={() => setPanel(n.id)}>Read</button>} />
      {open && <SidePanel title={open.title} onClose={() => setPanel(null)}><p style={{ whiteSpace: "pre-wrap" }}>{open.content}</p></SidePanel>}
      {panel === "new" && <FormPanel title="Add note" submitLabel="Add note" onClose={() => setPanel(null)} onDone={notes.reload} onSubmit={create} fields={[
        { name: "title", label: "Title", required: true },
        { name: "subject", label: "Subject", required: true },
        { name: "class_name", label: "Class", required: true },
        { name: "share_level", label: "Sharing", type: "select", required: true, value: "private", options: [{ value: "private", label: "Private" }, { value: "school", label: "School" }] },
        { name: "content", label: "Content", type: "textarea", required: true, rows: 8 },
      ]} />}
    </Page>
  )
}
