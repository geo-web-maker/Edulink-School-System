const SCHOOL = "M3 10l9-5 9 5-9 5zM7 12v5c3 2 7 2 10 0v-5"
const PHONE = "M7 3h10v18H7zM11 18h2"
const CARD = "M3 6h18v12H3zM3 10h18"
const SLIDERS = "M4 7h16M4 17h16M9 4v6M15 14v6"
const USERS = "M9 4a4 4 0 100 8 4 4 0 000-8zM2 20c0-4 3-6 7-6s7 2 7 6M17 5a3 3 0 010 6M18 14c3 .5 4 3 4 6"
const PERSON = "M12 4a4 4 0 100 8 4 4 0 000-8zM4 21c0-4 4-6 8-6s8 2 8 6"
const INBOX = "M4 4h16v16H4zM4 14h5l1 3h4l1-3h5"
const CHART = "M4 20V4M4 20h16M8 20v-7M13 20V8M18 20v-10"
const CALENDAR = "M4 5h16v15H4zM4 10h16M8 3v4M16 3v4"
const CHECK = "M4 4h16v16H4zM8 12l3 3 5-6"
const FLAG = "M5 21V4M5 4h12l-2 4 2 4H5"
const CHAT = "M4 4h16v12H9l-5 4z"
const GLOBE = "M12 3a9 9 0 100 18 9 9 0 000-18zM3 12h18M12 3c3 3 3 15 0 18M12 3c-3 3-3 15 0 18"
const PEN = "M4 20l4-1L19 8l-3-3L5 16zM14 7l3 3"
const DOC = "M6 3h9l4 4v14H6zM9 13h7M9 17h7"
const HOME = "M3 11l9-7 9 7M6 10v10h12V10"
const KEY = "M8 11a4 4 0 100 8 4 4 0 000-8zM11 12l9-9M17 6l3 3"
const GEAR = "M12 9a3 3 0 100 6 3 3 0 000-6zM12 2v4M12 18v4M2 12h4M18 12h4M5 5l3 3M16 16l3 3M19 5l-3 3M8 16l-3 3"

const PATHS = {
  Schools: SCHOOL, "Mobile builds": PHONE, Subscriptions: CARD, "Grading console": SLIDERS, Diagnostics: "M3 12h4l3-8 4 16 3-8h4",
  Dashboard: HOME, Students: USERS, Teachers: PERSON, Submissions: INBOX, Settings: GEAR,
  "Mobile apps": PHONE, Domains: GLOBE, Fees: CARD, Attendance: CHECK, Timetable: CALENDAR,
  Discipline: FLAG, Messages: CHAT, Analytics: CHART, UNEB: DOC, "Staff access": KEY,
  Subscription: CARD, "Grading profile": SLIDERS, Marks: PEN, Notes: DOC, Profile: PERSON, Home: HOME,
  "App Center": "M12 4v10M8 10l4 4 4-4M5 19h14",
  More: "M5 12h.01M12 12h.01M19 12h.01",
}

export const hasIcon = (name) => Boolean(PATHS[name])

export default function Icon({ name, size = 20 }) {
  if (!PATHS[name]) return null
  return (
    <svg aria-hidden="true" width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
      <path d={PATHS[name]} />
    </svg>
  )
}
