import { newClientId, todayIso, useLoad } from "@edulink/ui"
import { api } from "./api.js"

export const send = (path, method = "POST", body) => api(path, { method, body: body === undefined ? undefined : JSON.stringify(body) })
export const thisYear = Number(todayIso().slice(0, 4))
export { newClientId }
export const useAssignments = () => useLoad(() => api("/api/teacher/marks-assignments").then((d) => d.assignments || []), [])
export const CATEGORIES = ["Fighting", "Bullying", "Absenteeism", "Late to class", "Disruptive behavior", "Missing homework", "Dress code", "Vandalism", "Other"]
