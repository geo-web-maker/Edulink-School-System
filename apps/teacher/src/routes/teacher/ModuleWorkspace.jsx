import { ApiWorkspace } from "@edulink/ui"
import { api } from "../../lib/api.js"
import TeacherUNEB from "./UNEB.jsx"

const year = new Date().getFullYear()
const Q = (name, label, value = "") => ({ name, label, defaultValue: String(value) })
const P = (name, label, value = "") => ({ name, label, defaultValue: String(value) })
const ep = (label, method, path, options = {}) => ({ label, method, path, ...options })
const modules = {
  attendance: { title: "Class attendance", description: "Open your attendance context, record a register and inspect correction requests. Class and period authority is checked by the server.", actions: [
    ep("Attendance context", "GET", "/api/teacher/attendance/context", { queryFields: [Q("class_name", "Class", "P1"), Q("date", "Date", new Date().toISOString().slice(0, 10)), Q("period", "Period", 1)] }),
    ep("Read register", "GET", "/api/teacher/attendance/register", { queryFields: [Q("class_name", "Class", "P1"), Q("date", "Date", new Date().toISOString().slice(0, 10)), Q("period", "Period", 1)] }),
    ep("Save register", "POST", "/api/teacher/attendance/register", { body: JSON.stringify({ class_name: "P1", date: new Date().toISOString().slice(0, 10), period: 1, entries: [{ student_id: 1, status: "present", note: "" }], client_id: `attendance-${Date.now()}` }, null, 2) }),
    ep("Absentees", "GET", "/api/teacher/attendance/absentees", { queryFields: [Q("date", "Date", new Date().toISOString().slice(0, 10))] }),
  ] },
  discipline: { title: "Discipline follow-up", description: "Teachers can log and follow up their own incidents. New records remain private to the teacher until an administrator reviews them.", actions: [
    ep("My incidents", "GET", "/api/teacher/discipline"),
    ep("Log incident", "POST", "/api/teacher/discipline", { body: JSON.stringify({ student_id: 1, category: "Other", description: "Describe the incident factually and briefly.", escalate: false, client_id: `incident-${Date.now()}` }, null, 2) }),
    ep("Add follow-up", "POST", "/api/teacher/discipline/:incidentId/follow-up", { pathFields: [P("incidentId", "Incident ID", "1")], body: JSON.stringify({ note: "Follow-up action taken" }, null, 2) }),
  ] },
  timetable: { title: "My timetable", description: "View your timetable and respond to cover requests. Unconfirmed cover cannot be used as attendance authority.", actions: [
    ep("Timetable snapshot", "GET", "/api/teacher/timetable/snapshot", { queryFields: [Q("date", "Date", new Date().toISOString().slice(0, 10))] }),
    ep("Declare cover", "POST", "/api/teacher/cover-requests/declare", { body: JSON.stringify({ date: new Date().toISOString().slice(0, 10), period: 1, class_name: "P1", original_teacher_id: 1, client_id: `cover-${Date.now()}` }, null, 2) }),
    ep("Respond to cover", "POST", "/api/teacher/cover-requests/:requestId/respond", { pathFields: [P("requestId", "Request ID", "1")], body: JSON.stringify({ accept: true }, null, 2) }),
  ] },
  messages: { title: "Staff messages", description: "Notices addressed to teaching staff.", actions: [ep("Messages", "GET", "/api/teacher/messages")] },
  analytics: { title: "My class analytics", description: "Subject/class analytics are restricted to your own assignments.", actions: [
    ep("Performance", "GET", "/api/teacher/analytics", { queryFields: [Q("class_name", "Class", "P1"), Q("subject", "Subject", "Mathematics"), Q("term", "Term", "Term 1"), Q("year", "Year", year)] }),
  ] },
  uneb: { title: "UNEB subjects", description: "View candidate classes and subjects assigned to you. Official exports remain blocked pending the validated template.", actions: [ep("My candidate subjects", "GET", "/api/teacher/uneb/subjects")] },
}

export default function TeacherModuleWorkspace({ module }) {
  const config = modules[module]
  if (!config) return <p className="muted">Unknown module.</p>
  if (module === "uneb") return <TeacherUNEB />
  return <ApiWorkspace {...config} api={api} />
}
