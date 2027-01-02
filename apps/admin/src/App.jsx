import { useEffect, useState } from "react"
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom"
import { useAuth } from "@edulink/auth/context"
import { StaffAuthProvider } from "@edulink/auth/staff"
import { BrandingProvider, ProtectedRoute, SidebarShell, ThemeProvider } from "@edulink/ui"
import StaffLoginPage from "@edulink/ui/login/staff"
import { api, apiClient } from "./lib/api.js"
import Updates from "@edulink/ui/updates"
import AppCenter from "@edulink/ui/app-center"
import { appConfig } from "./lib/config.js"
import SyncStatus from "./components/SyncStatus.jsx"
import VisitBanner from "./components/VisitBanner.jsx"
import AdminImpersonationHandoff from "./components/AdminImpersonationHandoff.jsx"
import AdminDashboard from "./routes/admin/Dashboard.jsx"
import AdminStudents from "./routes/admin/Students.jsx"
import AdminTeachers from "./routes/admin/Teachers.jsx"
import AdminSubmissions from "./routes/admin/Submissions.jsx"
import AdminSettings from "./routes/admin/Settings.jsx"
import MobileApps from "./routes/admin/MobileApps.jsx"
import SchoolDomains from "./routes/admin/SchoolDomains.jsx"
import Fees from "./routes/admin/Fees.jsx"
import Attendance from "./routes/admin/Attendance.jsx"
import Timetable from "./routes/admin/Timetable.jsx"
import Discipline from "./routes/admin/Discipline.jsx"
import Communications from "./routes/admin/Communications.jsx"
import Analytics from "./routes/admin/Analytics.jsx"
import StaffAccess from "./routes/admin/StaffAccess.jsx"
import Subscription from "./routes/admin/Subscription.jsx"
import GradingProfile from "./routes/admin/GradingProfile.jsx"
import AdminUNEB from "./routes/admin/UNEB.jsx"

const NAV = [
  { to: "/dashboard", label: "Dashboard", page: "dashboard" },
  { to: "/students", label: "Students", page: "students" },
  { to: "/teachers", label: "Teachers", page: "teachers" },
  { to: "/submissions", label: "Submissions", page: "submissions", feature: "uneb" },
  { to: "/settings", label: "Settings", page: "settings" },
  { to: "/mobile-apps", label: "Mobile apps", page: "settings" },
  { to: "/domains", label: "Domains", page: "settings" },
  { to: "/fees", label: "Fees", page: "bursar", feature: "bursar" },
  { to: "/attendance", label: "Attendance", page: "attendance", feature: "attendance" },
  { to: "/timetable", label: "Timetable", page: "timetable", feature: "timetable" },
  { to: "/discipline", label: "Discipline", page: "discipline", feature: "discipline" },
  { to: "/communications", label: "Messages", page: "communications", feature: "communications" },
  { to: "/analytics", label: "Analytics", page: "analytics", feature: "analytics" },
  { to: "/uneb", label: "UNEB", page: "submissions", feature: "uneb" },
  { to: "/staff-access", label: "Staff access", page: "staff" },
  { to: "/subscription", label: "Subscription", ownerOnly: true },
  { to: "/grading-profile", label: "Grading profile", page: "settings" },
  { to: "/app-center", label: "App Center" },
]

function AdminShell({ children }) {
  const { user } = useAuth()
  const [accessState, setAccessState] = useState(null)
  useEffect(() => {
    let active = true
    api("/api/admin/me/access").then((data) => {
      if (active) setAccessState(data)
    }).catch(() => {
      if (active) setAccessState({ access: {}, features: {}, is_owner: false })
    })
    return () => { active = false }
  }, [])
  const isOwner = Boolean(accessState?.is_owner)
  const access = accessState?.access || {}
  const features = accessState?.features || {}
  const items = NAV.filter((item) => {
    if (item.ownerOnly) return isOwner
    if (!isOwner && item.page && !["view", "edit"].includes(access[item.page])) return false
    if (item.feature && features[item.feature] === false) return false
    return true
  })
  return <ProtectedRoute role="admin"><SidebarShell banner={user?.impersonated_by ? <VisitBanner /> : null} compactStatus items={items} title="EduLink Admin" syncStatus={<SyncStatus />}>{children}</SidebarShell></ProtectedRoute>
}

function AppRoutes() {
  return (
    <Routes>
      <Route path="/handoff" element={<AdminImpersonationHandoff apiClient={apiClient} />} />
      <Route path="/login" element={<StaffLoginPage role="admin" />} />
      <Route path="/dashboard" element={<AdminShell><AdminDashboard /></AdminShell>} />
      <Route path="/students" element={<AdminShell><AdminStudents /></AdminShell>} />
      <Route path="/teachers" element={<AdminShell><AdminTeachers /></AdminShell>} />
      <Route path="/submissions" element={<AdminShell><AdminSubmissions /></AdminShell>} />
      <Route path="/settings" element={<AdminShell><AdminSettings /></AdminShell>} />
      <Route path="/mobile-apps" element={<AdminShell><MobileApps /></AdminShell>} />
      <Route path="/domains" element={<AdminShell><SchoolDomains /></AdminShell>} />
      <Route path="/fees" element={<AdminShell><Fees /></AdminShell>} />
      <Route path="/attendance" element={<AdminShell><Attendance /></AdminShell>} />
      <Route path="/timetable" element={<AdminShell><Timetable /></AdminShell>} />
      <Route path="/discipline" element={<AdminShell><Discipline /></AdminShell>} />
      <Route path="/communications" element={<AdminShell><Communications /></AdminShell>} />
      <Route path="/analytics" element={<AdminShell><Analytics /></AdminShell>} />
      <Route path="/uneb" element={<AdminShell><AdminUNEB /></AdminShell>} />
      <Route path="/staff-access" element={<AdminShell><StaffAccess /></AdminShell>} />
      <Route path="/subscription" element={<AdminShell><Subscription /></AdminShell>} />
      <Route path="/grading-profile" element={<AdminShell><GradingProfile /></AdminShell>} />
      <Route path="/app-center" element={<AdminShell><AppCenter /></AdminShell>} />
      <Route path="/student-tools" element={<Navigate to="/students" replace />} />
      <Route path="/teacher-tools" element={<Navigate to="/teachers" replace />} />
      <Route path="/" element={<Navigate to="/dashboard" replace />} />
      <Route path="*" element={<Navigate to="/dashboard" replace />} />
    </Routes>
  )
}

export default function App() {
  return (
    <>
    <Updates app="admin" apiBaseUrl={appConfig.apiBaseUrl} client={apiClient} />
    <StaffAuthProvider apiClient={apiClient} role="admin">
      <ThemeProvider role="admin">
        <BrandingProvider apiBaseUrl={appConfig.apiBaseUrl} schoolSlug={appConfig.schoolSlug}>
          <BrowserRouter><AppRoutes /></BrowserRouter>
        </BrandingProvider>
      </ThemeProvider>
    </StaffAuthProvider>
    </>
  )
}
