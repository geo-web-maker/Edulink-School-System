import { todayIso } from "@edulink/ui"
import { api } from "./api.js"

export const send = (path, method = "POST", body) => api(path, { method, body: body === undefined ? undefined : JSON.stringify(body) })
export const thisYear = Number(todayIso().slice(0, 4))
export const currentTerm = () => ["Term 1", "Term 2", "Term 3"][Math.min(2, Math.floor((Number(todayIso().slice(5, 7)) - 1) / 4))]
export const phoneRule = (phone) => {
  if (!/^\+2567\d{8}$/.test(phone)) throw new Error("Phone must look like +2567XXXXXXXX.")
}
