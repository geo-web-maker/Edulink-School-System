import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom"
import { StaffAuthProvider } from "@edulink/auth/staff"
import { BrandingProvider, ProtectedRoute, SidebarShell, ThemeProvider } from "@edulink/ui"
import StaffLoginPage from "@edulink/ui/login/staff"
import { apiClient } from "./lib/api.js"
import Updates from "@edulink/ui/updates"
import AppCenter from "@edulink/ui/app-center"
import { appConfig } from "./lib/config.js"
import SyncStatus from "./components/SyncStatus.jsx"
import TeacherMarks from "./routes/teacher/Marks.jsx"
import TeacherNotes from "./routes/teacher/Notes.jsx"
import TeacherProfile from "./routes/teacher/Profile.jsx"
import TeacherAttendance from "./routes/teacher/Attendance.jsx"
import TeacherDiscipline from "./routes/teacher/Discipline.jsx"
import TeacherTimetable from "./routes/teacher/Timetable.jsx"
import TeacherMessages from "./routes/teacher/Messages.jsx"
import TeacherAnalytics from "./routes/teacher/Analytics.jsx"
import TeacherUNEB from "./routes/teacher/UNEB.jsx"

const NAV = [
  { to: "/marks", label: "Marks" },
  { to: "/notes", label: "Notes" },
  { to: "/profile", label: "Profile" },
  { to: "/attendance", label: "Attendance" },
  { to: "/discipline", label: "Discipline" },
  { to: "/timetable", label: "Timetable" },
  { to: "/messages", label: "Messages" },
  { to: "/analytics", label: "Analytics" },
  { to: "/uneb", label: "UNEB" },
  { to: "/app-center", label: "App Center" }
]

function AppRoutes() {
  return (
    <Routes>
      <Route path="/login" element={<StaffLoginPage role="teacher" />} />
      <Route path="/marks" element={<ProtectedRoute role="teacher"><SidebarShell compactStatus items={NAV} title="EduLink Teacher" syncStatus={<SyncStatus />}><TeacherMarks /></SidebarShell></ProtectedRoute>} />
      <Route path="/notes" element={<ProtectedRoute role="teacher"><SidebarShell compactStatus items={NAV} title="EduLink Teacher" syncStatus={<SyncStatus />}><TeacherNotes /></SidebarShell></ProtectedRoute>} />
      <Route path="/profile" element={<ProtectedRoute role="teacher"><SidebarShell compactStatus items={NAV} title="EduLink Teacher" syncStatus={<SyncStatus />}><TeacherProfile /></SidebarShell></ProtectedRoute>} />
      <Route path="/attendance" element={<ProtectedRoute role="teacher"><SidebarShell compactStatus items={NAV} title="EduLink Teacher" syncStatus={<SyncStatus />}><TeacherAttendance /></SidebarShell></ProtectedRoute>} />
      <Route path="/discipline" element={<ProtectedRoute role="teacher"><SidebarShell compactStatus items={NAV} title="EduLink Teacher" syncStatus={<SyncStatus />}><TeacherDiscipline /></SidebarShell></ProtectedRoute>} />
      <Route path="/timetable" element={<ProtectedRoute role="teacher"><SidebarShell compactStatus items={NAV} title="EduLink Teacher" syncStatus={<SyncStatus />}><TeacherTimetable /></SidebarShell></ProtectedRoute>} />
      <Route path="/messages" element={<ProtectedRoute role="teacher"><SidebarShell compactStatus items={NAV} title="EduLink Teacher" syncStatus={<SyncStatus />}><TeacherMessages /></SidebarShell></ProtectedRoute>} />
      <Route path="/analytics" element={<ProtectedRoute role="teacher"><SidebarShell compactStatus items={NAV} title="EduLink Teacher" syncStatus={<SyncStatus />}><TeacherAnalytics /></SidebarShell></ProtectedRoute>} />
      <Route path="/uneb" element={<ProtectedRoute role="teacher"><SidebarShell compactStatus items={NAV} title="EduLink Teacher" syncStatus={<SyncStatus />}><TeacherUNEB /></SidebarShell></ProtectedRoute>} />
      <Route path="/app-center" element={<ProtectedRoute role="teacher"><SidebarShell compactStatus items={NAV} title="EduLink Teacher" syncStatus={<SyncStatus />}><AppCenter /></SidebarShell></ProtectedRoute>} />
      <Route path="/" element={<Navigate to="/marks" replace />} />
      <Route path="*" element={<Navigate to="/marks" replace />} />
    </Routes>
  )
}

export default function App() {
  return (
    <>
    <Updates app="teacher" apiBaseUrl={appConfig.apiBaseUrl} client={apiClient} />
    <StaffAuthProvider apiClient={apiClient} role="teacher">
      <ThemeProvider role="teacher">
        <BrandingProvider apiBaseUrl={appConfig.apiBaseUrl} schoolSlug={appConfig.schoolSlug}>
          <BrowserRouter><AppRoutes /></BrowserRouter>
        </BrandingProvider>
      </ThemeProvider>
    </StaffAuthProvider>
    </>
  )
}
