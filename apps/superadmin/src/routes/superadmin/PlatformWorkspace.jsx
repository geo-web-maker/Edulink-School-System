import { ApiWorkspace } from "@edulink/ui"
import { api } from "../../lib/api.js"

const year = new Date().getFullYear()
const Q = (name, label, value = "") => ({ name, label, defaultValue: String(value) })
const P = (name, label, value = "") => ({ name, label, defaultValue: String(value) })
const ep = (label, method, path, options = {}) => ({ label, method, path, ...options })
const modules = {
  subscriptions: {
    title: "School subscriptions & billing", description: "Superadmin control plane for school plans, expiry, feature overrides, invoices, payment reconciliation, support and SMS credit top-ups.",
    actions: [
      ep("School subscription", "GET", "/api/superadmin/schools/:schoolId/subscription", { pathFields: [P("schoolId", "School ID", "1")] }),
      ep("Update plan", "PUT", "/api/superadmin/schools/:schoolId/subscription", { pathFields: [P("schoolId", "School ID", "1")], body: JSON.stringify({ plan: "standard", access_start: new Date().toISOString().slice(0, 10), access_end: `${year}-12-31`, status: "active", grace_days: 7 }, null, 2) }),
      ep("Feature flags", "GET", "/api/superadmin/schools/:schoolId/features", { pathFields: [P("schoolId", "School ID", "1")] }),
      ep("Set feature flags", "PUT", "/api/superadmin/schools/:schoolId/features", { pathFields: [P("schoolId", "School ID", "1")], body: JSON.stringify({ features: { attendance: true, bursar: true, analytics: false, pdf_reports: false, communications: true, discipline: true, timetable: true, uneb: true } }, null, 2) }),
      ep("Billing overview", "GET", "/api/superadmin/schools/:schoolId/billing", { pathFields: [P("schoolId", "School ID", "1")] }),
      ep("Create invoice", "POST", "/api/superadmin/schools/:schoolId/invoices", { pathFields: [P("schoolId", "School ID", "1")], body: JSON.stringify({ period: "2027 annual plan", amount_ugx: 1200000, due_date: "2027-01-31" }, null, 2) }),
      ep("Record payment", "POST", "/api/superadmin/schools/:schoolId/payments", { pathFields: [P("schoolId", "School ID", "1")], body: JSON.stringify({ invoice_id: 1, amount_ugx: 1200000, method: "mobile_money", reference: "TRANSACTION-REF", extends_access_to: "2027-12-31" }, null, 2) }),
      ep("Top up SMS credits", "POST", "/api/superadmin/schools/:schoolId/sms-credits", { pathFields: [P("schoolId", "School ID", "1")], body: JSON.stringify({ credits: 100, reference: "SMS-CREDIT-PURCHASE" }, null, 2) }),
      ep("Platform payment instructions", "GET", "/api/superadmin/platform-settings"),
      ep("Update payment instructions", "PUT", "/api/superadmin/platform-settings", { body: JSON.stringify({ how_to_pay: "Enter verified EduLink payment instructions here." }, null, 2) }),
    ],
  },
  grading: {
    title: "Superadmin grading console", description: "Create shared grading presets, apply them to schools/scopes, manage profile versions and mirrors, and explicitly re-release previously published results with an audit reason.",
    actions: [
      ep("Grading presets", "GET", "/api/superadmin/grading/presets"),
      ep("Create preset", "POST", "/api/superadmin/grading/presets", { body: JSON.stringify({ name: "Example grading preset", description: "Review and replace the illustrative grade bands before applying.", data: { pass_mark: 50, outcome_type: "letter", bands: [{ label: "A", min_percent: 80, max_percent: 100 }, { label: "B", min_percent: 65, max_percent: 79.99 }, { label: "C", min_percent: 50, max_percent: 64.99 }, { label: "F", min_percent: 0, max_percent: 49.99 }] } }, null, 2) }),
      ep("School grading profiles", "GET", "/api/superadmin/schools/:schoolId/grading", { pathFields: [P("schoolId", "School ID", "1")] }),
      ep("Update school profile", "PUT", "/api/superadmin/schools/:schoolId/grading/profile", { pathFields: [P("schoolId", "School ID", "1")], body: JSON.stringify({ scope_type: "school", scope_value: null, term: null, year: null, set: { pass_mark: 50 }, reason: "Approved national grading policy adjustment" }, null, 2) }),
      ep("Mirror settings", "PUT", "/api/superadmin/schools/:schoolId/grading/mirror", { pathFields: [P("schoolId", "School ID", "1")], body: JSON.stringify([{ scope_type: "school", scope_value: null, setting_key: "pass_mark", access: "view" }], null, 2) }),
      ep("Grading history", "GET", "/api/superadmin/schools/:schoolId/grading/history", { pathFields: [P("schoolId", "School ID", "1")] }),
      ep("Re-release results", "POST", "/api/superadmin/schools/:schoolId/grading/rerelease", { pathFields: [P("schoolId", "School ID", "1")], queryFields: [Q("class_name", "Class", "S1"), Q("term", "Term", "Term 1"), Q("year", "Year", year)], body: JSON.stringify({ reason: "Corrections approved by school management; re-release authorized." }, null, 2) }),
      ep("Apply preset", "POST", "/api/superadmin/grading/presets/:presetId/apply", { pathFields: [P("presetId", "Preset ID", "1")], body: JSON.stringify({ school_ids: [1], scopes: [{ scope_type: "school", scope_value: null }], term: null, year: null, force: false, reason: "Approved standardization" }, null, 2) }),
    ],
  },
}

export default function PlatformWorkspace({ module }) {
  const config = modules[module]
  if (!config) return <p className="muted">Unknown platform workspace.</p>
  return <ApiWorkspace {...config} api={api} />
}
