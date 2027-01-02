import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom"
import { SuperadminAuthProvider } from "@edulink/auth/superadmin"
import { ProtectedRoute, SidebarShell, ThemeProvider } from "@edulink/ui"
import SuperadminLoginPage from "@edulink/ui/login/superadmin"
import { apiClient } from "./lib/api.js"
import Updates from "@edulink/ui/updates"
import AppCenter from "@edulink/ui/app-center"
import { appConfig } from "./lib/config.js"
import SyncStatus from "./components/SyncStatus.jsx"
import SuperadminSchools from "./routes/superadmin/Schools.jsx"
import SuperadminMobileBuilds from "./routes/superadmin/MobileBuilds.jsx"
import Subscriptions from "./routes/superadmin/Subscriptions.jsx"
import Grading from "./routes/superadmin/Grading.jsx"
import Diagnostics from "./routes/superadmin/Diagnostics.jsx"

const NAV = [{ to: "/schools", label: "Schools" }, { to: "/mobile-builds", label: "Mobile builds" }, { to: "/subscriptions", label: "Subscriptions" }, { to: "/grading", label: "Grading console" }, { to: "/diagnostics", label: "Diagnostics" }, { to: "/app-center", label: "App Center" }]

function AppRoutes() {
  return (
    <Routes>
      <Route path="/login" element={<SuperadminLoginPage />} />
      <Route path="/schools" element={<ProtectedRoute role="superadmin"><SidebarShell compactStatus items={NAV} title="EduLink Superadmin" syncStatus={<SyncStatus />}><SuperadminSchools /></SidebarShell></ProtectedRoute>} />
      <Route path="/mobile-builds" element={<ProtectedRoute role="superadmin"><SidebarShell compactStatus items={NAV} title="EduLink Superadmin" syncStatus={<SyncStatus />}><SuperadminMobileBuilds /></SidebarShell></ProtectedRoute>} />
      <Route path="/subscriptions" element={<ProtectedRoute role="superadmin"><SidebarShell compactStatus items={NAV} title="EduLink Superadmin" syncStatus={<SyncStatus />}><Subscriptions /></SidebarShell></ProtectedRoute>} />
      <Route path="/grading" element={<ProtectedRoute role="superadmin"><SidebarShell compactStatus items={NAV} title="EduLink Superadmin" syncStatus={<SyncStatus />}><Grading /></SidebarShell></ProtectedRoute>} />
      <Route path="/diagnostics" element={<ProtectedRoute role="superadmin"><SidebarShell compactStatus items={NAV} title="EduLink Superadmin" syncStatus={<SyncStatus />}><Diagnostics /></SidebarShell></ProtectedRoute>} />
      <Route path="/app-center" element={<ProtectedRoute role="superadmin"><SidebarShell compactStatus items={NAV} title="EduLink Superadmin" syncStatus={<SyncStatus />}><AppCenter /></SidebarShell></ProtectedRoute>} />
      <Route path="/" element={<Navigate to="/schools" replace />} />
      <Route path="*" element={<Navigate to="/schools" replace />} />
    </Routes>
  )
}

export default function App() {
  return (
    <>
    <Updates app="superadmin" apiBaseUrl={appConfig.apiBaseUrl} client={apiClient} />
    <SuperadminAuthProvider apiClient={apiClient} adminAppUrl={appConfig.adminAppUrl}>
      <ThemeProvider role="superadmin">
        <BrowserRouter><AppRoutes /></BrowserRouter>
      </ThemeProvider>
    </SuperadminAuthProvider>
    </>
  )
}
