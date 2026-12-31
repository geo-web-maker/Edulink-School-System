import { useState } from "react"
import { Badge, Card, DataList, Page, SidePanel, matchesSearch, shortDate, useAction, useLoad } from "@edulink/ui"
import { api } from "../../lib/api.js"

export default function ParentMessages() {
  const messages = useLoad(() => api("/api/parent/messages").then((d) => d.messages), [])
  const settings = useLoad(() => api("/api/parent/notification-settings"), [])
  const [search, setSearch] = useState("")
  const [openId, setOpenId] = useState(null)
  const action = useAction()
  const open = messages.data?.find((m) => m.id === openId)
  const read = (message) => {
    setOpenId(message.id)
    if (!message.read) action.run(async () => { await api(`/api/parent/messages/${message.id}/read`, { method: "POST" }); messages.reload() })
  }
  const setPush = (push_enabled) => action.run(async () => {
    await api("/api/parent/notification-settings", { method: "PUT", body: JSON.stringify({ push_enabled }) })
    settings.reload()
  }, "Preference saved.")

  return (
    <Page title="Messages" search={search} onSearch={setSearch} searchLabel="Search messages">
      {action.notice}
      <DataList label="School messages" rows={messages.data?.filter((m) => matchesSearch(m, search, ["subject", "body"]))} error={messages.error} onRetry={messages.reload} emptyTitle="No messages" columns={[
        { key: "subject", label: "Subject" }, { key: "created_at", label: "Date", render: (m) => shortDate(m.created_at) },
        { key: "read", label: "Status", render: (m) => <Badge tone={m.read ? "default" : "submitted"}>{m.read ? "Read" : "New"}</Badge> },
      ]} actions={(m) => <button type="button" className="btn btn--small btn--ghost" aria-label={`Read ${m.subject}`} onClick={() => read(m)}>Read</button>} />
      {settings.data && <Card title="Notifications">
        <span className="muted">Number: {settings.data.phone}</span>
        <label className="field field--inline"><input type="checkbox" checked={Boolean(settings.data.push_enabled)} disabled={!settings.data.push_available || action.busy} onChange={(e) => setPush(e.target.checked)} /><span>Push notifications</span></label>
        {settings.data.note && <span className="muted">{settings.data.note}</span>}
      </Card>}
      {open && <SidePanel title={open.subject} onClose={() => setOpenId(null)}><p style={{ whiteSpace: "pre-wrap" }}>{open.body}</p></SidePanel>}
    </Page>
  )
}
