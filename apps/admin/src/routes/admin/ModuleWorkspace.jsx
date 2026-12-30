import { ApiWorkspace } from "@edulink/ui"
import { api } from "../../lib/api.js"
import AdminUNEB from "./UNEB.jsx"

const year = new Date().getFullYear()
const Q = (name, label, value = "") => ({ name, label, defaultValue: String(value) })
const P = (name, label, value = "") => ({ name, label, defaultValue: String(value) })
const endpoint = (label, method, path, options = {}) => ({ label, method, path, ...options })

const MODULES = {
  fees: {
    title: "Bursar & fees", description: "Manage fee structures, UGX payments, receipt records, balances and reminders. PDF receipt downloads are available from the receipt endpoint.",
    actions: [
      endpoint("Overview", "GET", "/api/admin/bursar/overview", { queryFields: [Q("term", "Term", "Term 1"), Q("year", "Year", year)] }),
      endpoint("Fee structure", "GET", "/api/admin/bursar/fee-structure", { queryFields: [Q("term", "Term", "Term 1"), Q("year", "Year", year)] }),
      endpoint("Save structure", "PUT", "/api/admin/bursar/fee-structure", { queryFields: [Q("term", "Term", "Term 1"), Q("year", "Year", year)], body: JSON.stringify({ due_date: "2027-03-31", items: [{ name: "Tuition", amount_ugx: 250000, applies_to: [], optional: false, sort_order: 1 }], brought_forward: {} }, null, 2) }),
      endpoint("Defaulters", "GET", "/api/admin/bursar/defaulters", { queryFields: [Q("term", "Term", "Term 1"), Q("year", "Year", year)] }),
      endpoint("Record payment", "POST", "/api/admin/bursar/payments", { body: JSON.stringify({ student_id: 1, term: "Term 1", year, amount_ugx: 100000, method: "mobile_money", reference: "", client_id: "replace-with-unique-id-001" }, null, 2) }),
      endpoint("Add adjustment", "POST", "/api/admin/bursar/adjustments", { body: JSON.stringify({ student_id: 1, term: "Term 1", year, label: "Bursary", amount_ugx: -50000, reason: "Approved bursary" }, null, 2) }),
      endpoint("Send reminders", "POST", "/api/admin/bursar/defaulters/reminders", { body: JSON.stringify({ student_ids: [1], term: "Term 1", year }, null, 2) }),
      endpoint("Payments", "GET", "/api/admin/bursar/payments", { queryFields: [Q("term", "Term", "Term 1"), Q("year", "Year", year)] }),
    ],
  },
  attendance: {
    title: "Attendance", description: "Review attendance completion, chronic absence patterns and teacher correction requests.",
    actions: [
      endpoint("Overview", "GET", "/api/admin/attendance/overview"),
      endpoint("Chronic absentees", "GET", "/api/admin/attendance/chronic"),
      endpoint("Corrections", "GET", "/api/admin/attendance/corrections"),
      endpoint("Resolve correction", "POST", "/api/admin/attendance/corrections/:correctionId/resolve", { pathFields: [P("correctionId", "Correction ID", "1")], body: JSON.stringify({ action: "approve", choose: "a" }, null, 2) }),
    ],
  },
  timetable: {
    title: "Timetable & cover", description: "Configure periods and class slots, and approve or resolve teacher cover requests.",
    actions: [
      endpoint("Current timetable", "GET", "/api/admin/timetable", { queryFields: [Q("class_name", "Class", "P1")] }),
      endpoint("Periods", "GET", "/api/admin/periods"),
      endpoint("Save periods", "PUT", "/api/admin/periods", { body: JSON.stringify({ periods: [{ number: 1, start: "08:00", end: "08:40" }, { number: 2, start: "08:40", end: "09:20" }] }, null, 2) }),
      endpoint("Create / update slot", "PUT", "/api/admin/timetable/slot", { body: JSON.stringify({ class_name: "P1", day: 1, period: 1, subject: "English", teacher_id: 1 }, null, 2) }),
      endpoint("Cover requests", "GET", "/api/admin/cover-requests"),
      endpoint("Resolve cover", "POST", "/api/admin/cover-requests/:requestId/resolve", { pathFields: [P("requestId", "Request ID", "1")], body: JSON.stringify({ action: "confirm", winner_id: 1 }, null, 2) }),
    ],
  },
  discipline: {
    title: "Discipline", description: "Review escalations, manage parent visibility, follow up incidents and extend the school's category list.",
    actions: [
      endpoint("Incident log", "GET", "/api/admin/discipline"),
      endpoint("Categories", "GET", "/api/admin/discipline/categories"),
      endpoint("Add category", "POST", "/api/admin/discipline/categories", { body: JSON.stringify({ name: "Positive conduct" }, null, 2) }),
      endpoint("Log incident", "POST", "/api/admin/discipline", { body: JSON.stringify({ student_id: 1, date: new Date().toISOString().slice(0, 10), category: "Other", severity: "minor", description: "Describe the incident factually.", action_taken: "Counselling", notify_parent: false, parent_visible: false }, null, 2) }),
      endpoint("Review incident", "PUT", "/api/admin/discipline/:incidentId", { pathFields: [P("incidentId", "Incident ID", "1")], body: JSON.stringify({ severity: "moderate", action_taken: "Parent meeting arranged", parent_visible: true, notify_parent: true, status: "reviewed" }, null, 2) }),
      endpoint("Repeat incidents", "GET", "/api/admin/discipline/repeat", { queryFields: [Q("term", "Term", "Term 1"), Q("year", "Year", year)] }),
    ],
  },
  communications: {
    title: "Communications", description: "Preview recipient counts, issue parent/staff notices and review channel delivery states. Push is intentionally marked unavailable until provisioned.",
    actions: [
      endpoint("Summary", "GET", "/api/admin/communications/summary"),
      endpoint("Notice history", "GET", "/api/admin/communications/notices"),
      endpoint("Send notice", "POST", "/api/admin/communications/notices", { queryFields: [Q("dry_run", "Dry run (true to preview)", "false")], body: JSON.stringify({ audience_type: "school_parents", audience_value: null, subject: "School notice", body: "Enter the notice text here.", priority: "general", channels: ["in_app", "sms"], send_at: null, source: "manual" }, null, 2), description: "To preview first, append ?dry_run=true to the request path using the API documentation." }),
      endpoint("Process scheduled", "POST", "/api/admin/communications/process-due", { body: "{}" }),
      endpoint("Notice details", "GET", "/api/admin/communications/notices/:noticeId", { pathFields: [P("noticeId", "Notice ID", "1")] }),
      endpoint("Cancel scheduled", "POST", "/api/admin/communications/notices/:noticeId/cancel", { pathFields: [P("noticeId", "Notice ID", "1")], body: "{}" }),
    ],
  },
  analytics: {
    title: "Analytics & reports", description: "School-wide performance, class/subject trends, attendance and asynchronous PDF report jobs. PDFs require an enabled plan and private object storage in production.",
    actions: [
      endpoint("Summary", "GET", "/api/admin/analytics/summary", { queryFields: [Q("term", "Term", "Term 1"), Q("year", "Year", year)] }),
      endpoint("By class", "GET", "/api/admin/analytics/by-class", { queryFields: [Q("term", "Term", "Term 1"), Q("year", "Year", year)] }),
      endpoint("By subject", "GET", "/api/admin/analytics/by-subject", { queryFields: [Q("term", "Term", "Term 1"), Q("year", "Year", year)] }),
      endpoint("Class ranking", "GET", "/api/admin/analytics/class-ranking", { queryFields: [Q("term", "Term", "Term 1"), Q("year", "Year", year)] }),
      endpoint("Subjects needing attention", "GET", "/api/admin/analytics/subjects-attention", { queryFields: [Q("term", "Term", "Term 1"), Q("year", "Year", year)] }),
      endpoint("Attendance analytics", "GET", "/api/admin/analytics/attendance"),
      endpoint("Queue school PDF", "POST", "/api/admin/reports/school/pdf", { queryFields: [Q("term", "Term", "Term 1"), Q("year", "Year", year)], body: "{}" }),
    ],
  },
  uneb: {
    title: "UNEB readiness", description: "Manage candidate subject assignments and review subject achievement, integration activity, project planning and implementation completeness. Export remains gated on loading and validating the official UNEB workbook template.",
    actions: [
      endpoint("Readiness", "GET", "/api/admin/uneb/readiness", { queryFields: [Q("year", "Year", year)] }),
      endpoint("Candidate list", "GET", "/api/admin/uneb/candidates", { queryFields: [Q("class_name", "Class", "S4"), Q("year", "Year", year)] }),
      endpoint("Set candidate subjects", "PUT", "/api/admin/uneb/candidates", { body: JSON.stringify({ class_name: "S4", year, assignments: [{ student_id: 1, subjects: ["Mathematics", "English"] }] }, null, 2) }),
      endpoint("Export (template gate)", "POST", "/api/admin/uneb/export", { body: "{}" }),
      endpoint("Component completeness", "GET", "/api/admin/uneb/completeness", { queryFields: [Q("class_name", "Class", "S4"), Q("subject", "Subject", "Mathematics"), Q("term", "Term", "Term 1"), Q("year", "Year", year)] }),
    ],
  },
  staff: {
    title: "Staff access & audit", description: "Create staff accounts with least-privilege page rights, review permissions and inspect append-only audit events.",
    actions: [
      endpoint("Staff list", "GET", "/api/admin/staff"),
      endpoint("My access", "GET", "/api/admin/me/access"),
      endpoint("Audit log", "GET", "/api/admin/audit"),
      endpoint("Create staff", "POST", "/api/admin/staff", { body: JSON.stringify({ name: "Staff member", phone: "+256700000000", access: { dashboard: "view", students: "view", teachers: "off" } }, null, 2) }),
      endpoint("Update access", "PUT", "/api/admin/staff/:teacherId/access", { pathFields: [P("teacherId", "Staff ID", "1")], body: JSON.stringify({ access: { dashboard: "view", students: "edit", teachers: "off" } }, null, 2) }),
      endpoint("Remove staff", "DELETE", "/api/admin/staff/:teacherId", { pathFields: [P("teacherId", "Staff ID", "1")] }),
    ],
  },
  subscription: {
    title: "School subscription & support", description: "Available to the school owner. Check expiry, feature access, payment instructions, schedule payments and open support threads.",
    actions: [
      endpoint("Subscription", "GET", "/api/admin/subscription"),
      endpoint("Schedule payment", "POST", "/api/admin/subscription/scheduled-payments", { body: JSON.stringify({ amount_ugx: 500000, expected_date: "2027-01-15", method: "mobile_money" }, null, 2) }),
      endpoint("Support messages", "GET", "/api/admin/subscription/messages"),
      endpoint("Contact support", "POST", "/api/admin/subscription/messages", { body: JSON.stringify({ subject: "Support request", body: "Describe the issue and steps to reproduce." }, null, 2) }),
    ],
  },
  grading: {
    title: "Grading profiles", description: "View the effective M15 grading profile and propose changes visible to staff according to the configured mirrors. Released result snapshots are not recalculated automatically.",
    actions: [
      endpoint("Effective settings", "GET", "/api/admin/grading/effective", { queryFields: [Q("class_name", "Class", "S1"), Q("term", "Term", "Term 1"), Q("year", "Year", year)] }),
      endpoint("Update grading profile", "PUT", "/api/admin/grading/profile", { body: JSON.stringify({ class_name: "S1", term: "Term 1", year, set: { pass_mark: 50 }, base_version: 0, reason: "Approved grading policy update" }, null, 2) }),
    ],
  },
  students: {
    title: "Student lifecycle & subjects", description: "Import preview and commit, promote learners, manage optional subject choices and record student lifecycle status. Use the Students page for everyday profiles.",
    actions: [
      endpoint("Import preview", "POST", "/api/admin/students/import-preview", { body: JSON.stringify({ rows: [{ name: "Example Student", class_name: "P1", parent_phone: "+256700000000" }] }, null, 2) }),
      endpoint("Commit import", "POST", "/api/admin/students/import", { body: JSON.stringify({ rows: [{ name: "Example Student", class_name: "P1", parent_phone: "+256700000000" }] }, null, 2) }),
      endpoint("Promotion preview", "POST", "/api/admin/students/promote/preview", { body: JSON.stringify({ from_class: "P1", to_class: "P2", year: year }, null, 2) }),
      endpoint("Promote class", "POST", "/api/admin/students/promote", { body: JSON.stringify({ from_class: "P1", to_class: "P2", year }, null, 2) }),
      endpoint("Change status", "POST", "/api/admin/students/:studentId/status", { pathFields: [P("studentId", "Student ID", "1")], body: JSON.stringify({ status: "inactive", note: "Transfer confirmed" }, null, 2) }),
      endpoint("Student subjects", "GET", "/api/admin/students/:studentId/subjects", { pathFields: [P("studentId", "Student ID", "1")], queryFields: [Q("year", "Year", year)] }),
    ],
  },
  teachers: {
    title: "Teacher management", description: "Import staff, assign class teachers and manage staff lifecycle. Use Teachers for everyday records and subject assignments.",
    actions: [
      endpoint("Teacher import preview", "POST", "/api/admin/teachers/import-preview", { body: JSON.stringify({ rows: [{ name: "Example Teacher", phone: "+256700000000", subject: "Mathematics" }] }, null, 2) }),
      endpoint("Commit teacher import", "POST", "/api/admin/teachers/import", { body: JSON.stringify({ rows: [{ name: "Example Teacher", phone: "+256700000000", subject: "Mathematics" }] }, null, 2) }),
      endpoint("Assign class teacher", "PUT", "/api/admin/teachers/:teacherId/class-teacher", { pathFields: [P("teacherId", "Teacher ID", "1")], body: JSON.stringify({ class_name: "P1" }, null, 2) }),
      endpoint("Remove teacher", "POST", "/api/admin/teachers/:teacherId/remove", { pathFields: [P("teacherId", "Teacher ID", "1")], body: JSON.stringify({ confirm_name: "Exact teacher name", reason: "Employment ended" }, null, 2) }),
    ],
  },
}

export default function AdminModuleWorkspace({ module }) {
  const config = MODULES[module]
  if (!config) return <p className="muted">Unknown module.</p>
  if (module === "uneb") return <AdminUNEB />
  return <ApiWorkspace {...config} api={api} />
}
