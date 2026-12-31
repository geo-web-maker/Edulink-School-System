import { Link } from "react-router-dom"
import { Card, DataList, ErrorState, Loading, Page, Stat, useLoad } from "@edulink/ui"
import { api } from "../../lib/api.js"

export default function AdminDashboard() {
  const dash = useLoad(() => api("/api/admin/dashboard"), [])
  if (dash.error) return <ErrorState message={dash.error} onRetry={dash.reload} />
  if (!dash.data) return <Loading />
  const data = dash.data
  const cards = data.cards || {}
  const days = cards.subscription_renewal?.days_left
  return (
    <Page title="Dashboard">
      <div className="card-grid">
        <Stat value={data.student_count} label="Students" />
        <Stat value={data.teacher_count} label="Teachers" />
        {cards.pending_submissions && <Stat value={cards.pending_submissions.count} label="Pending review" />}
        {cards.missing_registers && <Stat value={cards.missing_registers.count} label="Missing registers today" />}
        {cards.open_attendance_corrections && <Stat value={cards.open_attendance_corrections.count} label="Open attendance corrections" />}
      </div>
      {cards.subscription_renewal && <Card title="Subscription renewal">
        <p role="status">{days < 0 ? `Your subscription expired ${Math.abs(days)} day(s) ago.` : days === 0 ? "Your subscription expires today." : `Your subscription expires in ${days} day(s).`}</p>
        <Link to="/subscription" className="btn btn--small">View subscription</Link>
      </Card>}
      {cards.pending_submissions && <Card title="Awaiting review" actions={<Link to="/submissions" className="btn btn--small">Review submissions</Link>}>
        <DataList label="Awaiting review" rows={data.pending_review || []} emptyTitle="Nothing pending" columns={[
          { key: "class_name", label: "Class" }, { key: "subject", label: "Subject" },
          { key: "term", label: "Term", render: (s) => `${s.term} ${s.year}` },
        ]} />
      </Card>}
    </Page>
  )
}
