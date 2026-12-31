import { useState } from "react"
import { Badge, Card, DataList, Page, TERMS, useLoad } from "@edulink/ui"
import { api } from "../../lib/api.js"
import { useAuth } from "../../lib/auth"
import { thisYear } from "../../lib/ui.js"

export default function TeacherProfile() {
  const { user } = useAuth()
  const [term, setTerm] = useState("Term 1")
  const submissions = useLoad(() => api(`/api/teacher/submission-status?term=${encodeURIComponent(term)}&year=${thisYear}`).then((d) => d.submissions), [term])
  return (
    <Page title="Profile" filter={{ label: "Term", value: term, onChange: setTerm, options: TERMS.map((t) => ({ value: t, label: t })) }}>
      <Card title={user?.name || "Teacher"}>
        <span className="muted">{user?.subject}</span>
        <span className="muted">{user?.phone}</span>
      </Card>
      <h2>Submissions, {term} {thisYear}</h2>
      <DataList label="Submissions" rows={submissions.data} error={submissions.error} onRetry={submissions.reload} emptyTitle="No submissions this term" columns={[
        { key: "class_name", label: "Class" }, { key: "subject", label: "Subject" },
        { key: "status", label: "Status", render: (s) => <Badge tone={s.status}>{s.status}</Badge> },
      ]} />
    </Page>
  )
}
