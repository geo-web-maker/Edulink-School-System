import { useState } from "react"
import { DataList, Page, matchesSearch, shortDate, titleCase, useLoad } from "@edulink/ui"
import { api } from "../../lib/api.js"

export default function TeacherMessages() {
  const messages = useLoad(() => api("/api/teacher/messages").then((d) => d.messages), [])
  const [search, setSearch] = useState("")
  return (
    <Page title="Messages" search={search} onSearch={setSearch} searchLabel="Search messages">
      <DataList label="Staff messages" rows={messages.data?.filter((m) => matchesSearch(m, search, ["subject", "body"]))} error={messages.error} onRetry={messages.reload} emptyTitle="No messages" columns={[
        { key: "created_at", label: "Date", render: (m) => shortDate(m.created_at) }, { key: "subject", label: "Subject" },
        { key: "body", label: "Message" }, { key: "priority", label: "Priority", render: (m) => titleCase(m.priority) },
      ]} />
    </Page>
  )
}
