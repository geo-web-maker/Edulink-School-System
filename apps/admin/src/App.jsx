import { useEffect, useState } from "react"
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom"
import { StaffAuthProvider } from "@edulink/auth/staff"
import { BrandingProvider, ProtectedRoute, SidebarShell, ThemeProvider } from "@edulink/ui"
import StaffLoginPage from "@edulink/ui/login/staff"
import { api, apiClient } from "./lib/api.js"
import { ClientUpdateNotice } from "@edulink/ui/ClientUpdateNotice"
import { appConfig } from "./lib/config.js"
import SyncStatus from "./components/SyncStatus.jsx"
import AdminImpersonationHandoff from "./components/AdminImpersonationHandoff.jsx"
import AdminDashboard from "./routes/admin/Dashboard.jsx"
import AdminStudents from "./routes/admin/Students.jsx"
import AdminTeachers from "./routes/admin/Teachers.jsx"
import AdminSubmissions from "./routes/admin/Submissions.jsx"
import AdminSettings from "./routes/admin/Settings.jsx"
import MobileApps from "./routes/admin/MobileApps.jsx"
import SchoolDomains from "./routes/admin/SchoolDomains.jsx"
import AdminModuleWorkspace from "./routes/admin/ModuleWorkspace.jsx"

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
  { to: "/student-tools", label: "Student tools", page: "students" },
  { to: "/teacher-tools", label: "Teacher tools", page: "teachers" },
]

function AdminShell({ children }) {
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
  return <ProtectedRoute role="admin"><SidebarShell items={items} title="EduLink Admin" syncStatus={<SyncStatus />}>{children}</SidebarShell></ProtectedRoute>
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
      <Route path="/fees" element={<AdminShell><AdminModuleWorkspace module="fees" /></AdminShell>} />
      <Route path="/attendance" element={<AdminShell><AdminModuleWorkspace module="attendance" /></AdminShell>} />
      <Route path="/timetable" element={<AdminShell><AdminModuleWorkspace module="timetable" /></AdminShell>} />
      <Route path="/discipline" element={<AdminShell><AdminModuleWorkspace module="discipline" /></AdminShell>} />
      <Route path="/communications" element={<AdminShell><AdminModuleWorkspace module="communications" /></AdminShell>} />
      <Route path="/analytics" element={<AdminShell><AdminModuleWorkspace module="analytics" /></AdminShell>} />
      <Route path="/uneb" element={<AdminShell><AdminModuleWorkspace module="uneb" /></AdminShell>} />
      <Route path="/staff-access" element={<AdminShell><AdminModuleWorkspace module="staff" /></AdminShell>} />
      <Route path="/subscription" element={<AdminShell><AdminModuleWorkspace module="subscription" /></AdminShell>} />
      <Route path="/grading-profile" element={<AdminShell><AdminModuleWorkspace module="grading" /></AdminShell>} />
      <Route path="/student-tools" element={<AdminShell><AdminModuleWorkspace module="students" /></AdminShell>} />
      <Route path="/teacher-tools" element={<AdminShell><AdminModuleWorkspace module="teachers" /></AdminShell>} />
      <Route path="/" element={<Navigate to="/dashboard" replace />} />
      <Route path="*" element={<Navigate to="/dashboard" replace />} />
    </Routes>
  )
}

export default function App() {
  return (
    <>
    <ClientUpdateNotice />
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
