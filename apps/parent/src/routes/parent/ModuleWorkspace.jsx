import { ApiWorkspace } from "@edulink/ui"
import { api } from "../../lib/api.js"

const modules = {
  messages: {
    title: "School messages", description: "Read school notices sent to your registered parent number and manage optional notification preferences.",
    actions: [
      { label: "Inbox", method: "GET", path: "/api/parent/messages" },
      { label: "Notification settings", method: "GET", path: "/api/parent/notification-settings" },
      { label: "Update preferences", method: "PUT", path: "/api/parent/notification-settings", body: JSON.stringify({ push_enabled: false }, null, 2) },
      { label: "Mark notice read", method: "POST", path: "/api/parent/messages/:noticeId/read", pathFields: [{ name: "noticeId", label: "Notice ID", defaultValue: "1" }], body: "{}" },
    ],
  },
}

export default function ParentModuleWorkspace({ module }) {
  const config = modules[module]
  if (!config) return <p className="muted">Unknown module.</p>
  return <ApiWorkspace {...config} api={api} />
}
